"""The pages of a site: each source file of each document becomes one page, in a folder per document.

A page keeps its source's place below the folder that holds the document's sources (``cloud/kafka.md`` stays
``<document>/cloud/kafka.md``), or takes the ``site_path`` of its source, and the navigation nests by folder.

The Markdown goes through the same steps as every other output (includes, variables, conditions, generated
C4 chapters, diagrams drawn as SVG) and then through pandoc with ``site.lua``, which writes Markdown the
site's own tool reads: admonitions for MkDocs, asides for Starlight. Pictures are copied beside the pages,
links between source files point at the pages made from them, and nothing techwright did not write itself is
ever replaced (a manifest in the site folder lists what it wrote).
"""

from __future__ import annotations

import hashlib
import html
import json
import logging
import os
import posixpath
import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import quote, unquote

import yaml

from techwright import wiki
from techwright.build import _combine_metadata, blocks_theme
from techwright.c4 import source as c4_source
from techwright.config import DECKS_FOLDER, POSTERS_FOLDER, ProjectConfig
from techwright.diagrams import render_parts
from techwright.errors import ConversionError
from techwright.hub.git import GitError, git, toplevel
from techwright.pandoc.engine import INPUT_FORMAT, RESOURCES
from techwright.pandoc.source import first_heading, join_sources
from techwright.runtime import Mount, Runtime

from .engines import Engine, NavPage, NavSection, engine_for, site_file

logger = logging.getLogger(__name__)

MANIFEST = ".techwright-site.json"
DOWNLOAD_LABELS = {"pdf": "PDF", "docx": "Word", "pptx": "PowerPoint", "html": "HTML"}
FILTERS = ("listtable.lua", "admonitions.lua", "pagebreak.lua", "markers.lua", "site.lua")
OUTPUT_FORMAT = "gfm"  # pipe tables, task lists and raw HTML. site.lua writes the maths
TIMEOUT = 900
# A link, or the end of one whose text ends in code: the text after the code starts ](target)
_LINK = re.compile(r"(?P<lead>(?:!?\[(?:[^\]\\]|\\.)*|\A)\]\()(?P<target><[^>]*>|[^)\s]+)(?P<rest>[^)]*\))")
_HTML_SRC = re.compile(r'(?P<lead><img\b[^>]*?\bsrc=")(?P<target>[^"]+)(?P<rest>")')
# Code first, else a run of text up to the next backtick or fence. A fence may be indented, or follow the marker of a
# list item; every line to its end is then indented too. Inline code stays in its paragraph, and an escaped backtick is
# text: without these, one loose backtick hides the links and pictures of every paragraph up to the next.
_CODE_OR_TEXT = re.compile(
    r"""(?P<code>
        ^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[^\n]*\n
            (?:[ \t]*\n|(?P=indent)(?=[^\n]*\S)[^\n]*\n)*?
            (?P=indent)(?P=fence)[ \t]*$
        |^[ \t]*(?:[-*+]|\d+[.)])[ \t]+(?P<item>`{3,}|~{3,})[^\n]*\n
            (?:[ \t]*\n|[ \t]+(?=\S)[^\n]*\n)*?
            [ \t]+(?P=item)[ \t]*$
        |(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\n).)+?(?<!`)(?P=ticks)(?!`)
    )|(?P<text>
        (?:\\[^\n]|[^`\\\n]|\n(?![ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?(?:`{3}|~{3})))+
        |`+|\\|\n
    )""",
    re.MULTILINE | re.DOTALL | re.VERBOSE,
)


@dataclass
class Page:
    document: str
    source: Path
    slug: str  # below the document's folder, without .md: overview, or cloud/kafka
    title: str
    order: int
    markdown: str = ""
    pictures: dict[str, Path] = field(default_factory=dict)
    downloads: list[tuple[str, Path]] = field(default_factory=list)  # (label, built file), on a document's first page
    version: str | None = None
    meta: dict = field(default_factory=dict)  # the document's properties, in the front matter of its first page

    @property
    def path(self) -> str:
        """Below the content folder: guide/overview.md."""
        return f"{self.document}/{self.slug}.md"

    @property
    def url(self) -> str:
        """Starlight's address of the page: an index page is its folder's address."""
        return "/" + f"{self.document}/{self.slug}".removesuffix("/index") + "/"


def slug(text: str) -> str:
    """A page or folder name both MkDocs and Starlight keep as it is: lower case letters, digits and -."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "page"


def generate_site(
    config: ProjectConfig,
    runtime: Callable[[], Runtime],
    variables: dict | None = None,
    conditions: dict | None = None,
) -> tuple[Engine, list[Path]]:
    """Write the pages and the navigation of ``config.site``. Returns the engine and the files written."""
    site = config.site
    if site is None:
        raise ConversionError("techwright.yml has no site section. Add one, such as `site: {engine: mkdocs}`")
    engine = engine_for(site.engine, site.dir)
    if not engine.exists():
        raise ConversionError(f"There is no {site.engine} site in {site.dir}. Run `techwright site init` to make one")
    names = site.documents or config.own_documents
    pages: list[Page] = []
    by_name: dict[str, NavSection] = {}
    for name in names:
        title, made = _pages_of(config, name, runtime, variables or {}, conditions or {})
        if made and site.downloads:
            made[0].downloads = _downloads(config, name, site.downloads, made[0].version)
        by_name[name] = NavSection(title, name, nav_items(made))
        pages += made
    sections = grouped(names, by_name, site.groups)
    _link_pages(pages, config.root)
    _convert(pages, site.engine, runtime())
    posters = _posters(config, engine, runtime) if site.posters else {}
    decks = _decks(config, engine, runtime, variables or {}, conditions or {}) if site.decks else {}
    written = _write(pages, engine, {**posters, **decks}, _source_of(config))
    for title, path in site.pages.items():
        if not (engine.content / path).is_file():
            logger.warning(f"site.pages lists {title}: {engine.content / path} is not there")
    nav_pages = {**site.pages, "Posters": f"{POSTERS_FOLDER}/index.md"} if posters else dict(site.pages)
    if decks:
        nav_pages["Decks"] = f"{DECKS_FOLDER}/index.md"
    written.append(engine.write_nav(sections, nav_pages))
    for target in site.targets.values() or [None]:
        for advice in engine.check(target):
            logger.warning(advice)
    return engine, written


def _pages_of(config: ProjectConfig, name: str, runtime, variables: dict, conditions: dict) -> tuple[str, list[Page]]:
    """The title and the pages of one document, with their diagrams drawn.

    The title is the document's own (techwright.yml, then the first source's front matter, then its first heading).
    A page break or a heading offset means nothing on a site, so both are left out.
    """
    doc = config.documents[name]
    sources = c4_source.expand(list(doc.sources), doc.id, config.root, runtime, config.c4)
    sources = [replace(s, heading_offset=0, page_break=False) for s in sources if s.include]
    joined = join_sources(sources, {**doc.variables, **variables}, {**doc.conditions, **conditions}, doc.id)
    metadata = _combine_metadata(doc, joined.metadata, joined.first_heading, config.root)
    slugs = _slugs(
        name, [file for file, _ in joined.parts], [s for s in doc.sources if s.include and s.structurizr is None]
    )
    pages: list[Page] = []
    for order, ((file, text), name_) in enumerate(zip(joined.parts, slugs, strict=True), start=1):
        title = first_heading(text) or (metadata.title if order == 1 else file.stem)
        if order == 1 and metadata.title and not _own_heading(file):
            title = metadata.title  # a book page that only includes its chapters is named by its own title
        rendered = render_parts([(file, text)], "html", runtime, mermaid=config.mermaid, theme=blocks_theme(config))
        pages.append(
            Page(name, file, name_, title, order, rendered.markdown, rendered.pictures, version=metadata.version)
        )
    if pages:
        pages[0].meta = page_meta(metadata)
    return metadata.title or name, pages


def page_meta(metadata) -> dict:
    """The document properties a page's front matter carries: its description, number, version, status, author and date."""
    extra = metadata.extra or {}
    meta = {
        "description": extra.get("description") or metadata.subtitle,
        "document_number": metadata.document_number,
        "version": metadata.version,
        "status": metadata.status,
        "author": metadata.author,
        "date": metadata.date,
    }
    return {key: str(value) for key, value in meta.items() if value}


def _slugs(document: str, files: list[Path], sources: list) -> list[str]:
    """The page path of each file, below the document's folder and without .md.

    A source file keeps its place below the folder that holds all of the document's source files, or takes its
    ``site_path``. Two source files that would make the same page stop the run. A generated file (a C4 chapter)
    goes at the top of the document's folder, with -2 added when its name is taken.
    """
    own = {source.file.resolve(): source.site_path for source in sources}
    try:
        base = Path(os.path.commonpath([file.parent for file in own])) if own else None
    except ValueError:  # on more than one drive: no folder holds them all
        base = None
    slugs: list[str | None] = []
    taken: dict[str, Path] = {}
    for file in files:
        key = file.resolve()
        if key not in own:
            slugs.append(None)
            continue
        if own[key]:
            parts = own[key].split("/")
        else:
            parts = key.relative_to(base).with_suffix("").parts if base else (key.stem,)
        path = "/".join(slug(part) for part in parts)
        if path in taken:
            raise ConversionError(
                f"{taken[path]} and {file} would both be the page {document}/{path}.md on the site. "
                "Rename one, or give one a site_path in techwright.yml"
            )
        taken[path] = file
        slugs.append(path)
    for index, file in enumerate(files):
        if slugs[index] is None:
            path = slug(file.stem)
            while path in taken:
                path += "-2"
            taken[path] = file
            slugs[index] = path
    return slugs  # type: ignore[return-value]


def grouped(names: list[str], sections: dict[str, NavSection], groups: dict[str, list[str]]) -> list[NavSection]:
    """The documents' sections in order, with each group (``site.groups``) where its first document would be."""
    group_of = {name: title for title, members in groups.items() for name in members}
    result: list[NavSection] = []
    placed: set[str] = set()
    for name in names:
        title = group_of.get(name)
        if title is None:
            result.append(sections[name])
        elif title not in placed:
            placed.add(title)
            result.append(NavSection(title, "", [sections[member] for member in groups[title] if member in sections]))
    return result


def _own_heading(file: Path) -> bool:
    """Whether ``file`` has a heading of its own, not one an ``[[INCLUDE:]]`` brings in."""
    try:
        return first_heading(Path(file).read_text(encoding="utf-8-sig")) is not None
    except OSError:
        return True


def nav_items(pages: list[Page]) -> list[NavPage | NavSection]:
    """The navigation of one document's pages, nested by folder in the order of the pages.

    A folder's index page leads its group and gives it its title. A folder without one is named after the folder.
    """
    items: list[NavPage | NavSection] = []
    groups: dict[str, NavSection] = {}
    for page in pages:
        *folders, leaf = page.slug.split("/")
        level, path = items, ""
        for folder in folders:
            path = f"{path}/{folder}" if path else folder
            if path not in groups:
                groups[path] = NavSection(folder.replace("-", " ").capitalize(), f"{page.document}/{path}", [])
                level.append(groups[path])
            level = groups[path].pages
        entry = NavPage(page.title, page.path)
        if folders and leaf == "index":
            groups[path].title = page.title
            level.insert(0, entry)
        else:
            level.append(entry)
    return items


def _posters(config: ProjectConfig, engine: Engine, runtime: Callable[[], Runtime]) -> dict[Path, bytes]:
    """The posters of ``site.posters``, each a page of its own, and a Posters page that links them and their PDFs."""
    from techwright.poster import build as build_poster  # the poster modules are only needed by a site with posters

    folder, href = engine.posters(POSTERS_FOLDER)
    files: dict[Path, bytes] = {}
    lines = ["# Posters", ""] if engine.name == "mkdocs" else []  # Starlight shows the title itself
    for name in config.site.posters:
        poster = config.posters[name]
        page, ctx = build_poster(poster.source, runtime, poster.settings, config.poster, config.mermaid)
        files[folder / f"{name}.html"] = page.encode("utf-8")
        title = html.unescape(re.search(r"<title>(.*?)</title>", page).group(1))
        line = f"- [{title}]({href}{name}.html)"
        wanted = ctx.settings.get("pdf")
        pdf = wanted if isinstance(wanted, Path) else poster.output.with_suffix(".pdf")
        if pdf.is_file():  # printed by `techwright poster --pdf` or `techwright build`
            files[folder / f"{name}.pdf"] = pdf.read_bytes()
            line += f" · [PDF]({href}{name}.pdf)"
        lines.append(line)
    files[folder / ".gitignore"] = b"# Written by techwright site: built from the sources, so not kept in Git\n*\n"
    index = engine.content / POSTERS_FOLDER / "index.md"
    files[index] = ("---\ntitle: Posters\n---\n\n" + "\n".join(lines) + "\n").encode("utf-8")
    files[index.parent / ".gitignore"] = files[folder / ".gitignore"]
    return files


def _decks(
    config: ProjectConfig, engine: Engine, runtime: Callable[[], Runtime], variables, conditions
) -> dict[Path, bytes]:
    """The decks of ``site.decks``, each an HTML deck of its own, and a Decks page that links them and their PDFs."""
    from techwright.build import deck_options, deck_page  # the deck modules are only needed by a site with decks

    folder, href = engine.posters(DECKS_FOLDER)
    files: dict[Path, bytes] = {}
    lines = ["# Decks", ""] if engine.name == "mkdocs" else []  # Starlight shows the title itself
    for name in config.site.decks:
        doc = config.documents[name]
        page, title = deck_page(config, doc, runtime, variables, conditions)
        files[folder / f"{name}.html"] = page.encode("utf-8")
        line = f"- [{title}]({href}{name}.html)"
        pdf = config.output_path(doc, "html").with_suffix(".pdf")
        if deck_options(config, doc).get("pdf") and pdf.is_file():  # printed by `techwright build`
            files[folder / f"{name}.pdf"] = pdf.read_bytes()
            line += f" · [PDF]({href}{name}.pdf)"
        lines.append(line)
    files[folder / ".gitignore"] = b"# Written by techwright site: built from the sources, so not kept in Git\n*\n"
    index = engine.content / DECKS_FOLDER / "index.md"
    files[index] = ("---\ntitle: Decks\n---\n\n" + "\n".join(lines) + "\n").encode("utf-8")
    files[index.parent / ".gitignore"] = files[folder / ".gitignore"]
    return files


def _downloads(config: ProjectConfig, name: str, formats: list[str], version: str | None) -> list[tuple[str, Path]]:
    """The built files of a document that its pages link to. ``techwright build`` makes them; a missing one is left out."""
    doc = config.documents[name]
    found = []
    for fmt in formats:
        if fmt not in config.output_formats(doc):
            continue
        path = config.output_path(doc, fmt, version)
        if path.is_file():
            found.append((DOWNLOAD_LABELS[fmt], path))
        else:
            logger.warning(
                f"{name}: {path} is not there, so the pages do not link it. Run `techwright build {name}` first"
            )
    return found


def _link_pages(pages: list[Page], root: Path) -> None:
    """Wiki links made links to the pages' source files, which _relink points at their pages; text when the page
    is not on the site."""
    on_site = {page.source.resolve() for page in pages}
    resolver = wiki.Resolver(root)
    for page in pages:

        def target(link: wiki.Link, page: Page = page) -> str | None:
            if link.element is not None:  # [[c4:…]]: the element's row of the catalogue page that has it
                from techwright.c4.generate import anchor

                wanted = anchor(link.element)
                holder = next((p for p in pages if "{#" + wanted + "}" in p.markdown), None)
                if holder is None:
                    return None
                relative = posixpath.relpath(
                    holder.source.resolve().as_posix(), page.source.resolve().parent.as_posix()
                )
                return relative + "#" + wanted
            found = resolver.resolve(link, page.source)
            if len(found) != 1 or found[0].path.resolve() not in on_site:
                return None
            relative = posixpath.relpath(found[0].path.resolve().as_posix(), page.source.resolve().parent.as_posix())
            return relative + (f"#{wiki.anchor(link.heading)}" if link.heading else "")

        if "[[" in page.markdown:
            page.markdown = wiki.rewrite(page.markdown, target)


def _convert(pages: list[Page], engine: str, runtime: Runtime) -> None:
    """Run pandoc once, in one container, for every page."""
    if not pages:
        return
    with tempfile.TemporaryDirectory(prefix="techwright-site-") as folder:
        work = Path(folder)
        lines = ["set -e"]
        filters = " ".join(f"--lua-filter '{runtime.container_path(RESOURCES / name)}'" for name in FILTERS)
        for number, page in enumerate(pages):
            (work / f"{number}.md").write_text(page.markdown, encoding="utf-8", newline="\n")
            source, target = (
                runtime.container_path(work / f"{number}.md"),
                runtime.container_path(work / f"{number}.out"),
            )
            lines.append(
                f"pandoc '{source}' --from={INPUT_FORMAT} {filters} -M site-engine={engine} "
                f"--to={OUTPUT_FORMAT} --wrap=none --output '{target}'"
            )
        (work / "pages.sh").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        result = runtime.run(
            ["sh", work / "pages.sh"],
            mounts=[Mount(RESOURCES), Mount(work, writable=True)],
            workdir=work,
            timeout=TIMEOUT,
        )
        for line in result.stderr.splitlines():
            if line.startswith("[WARNING]"):
                logger.warning(f"pandoc: {line.removeprefix('[WARNING]').strip()}")
        for number, page in enumerate(pages):
            page.markdown = (work / f"{number}.out").read_text(encoding="utf-8")


def _write(
    pages: list[Page], engine: Engine, extra: dict[Path, bytes] | None = None, source: tuple[Path, str] | None = None
) -> list[Path]:
    """Put the pages, their pictures and their front matter in the content folder, replacing only techwright's own files.

    ``extra`` are other files techwright writes, such as the posters.
    """
    content = engine.content
    manifest = engine.root / site_file(engine.root, MANIFEST)
    before = set(json.loads(manifest.read_text(encoding="utf-8")).get("files", [])) if manifest.is_file() else set()
    by_source = {page.source.resolve(): page for page in pages}
    files: dict[Path, bytes] = dict(extra or {})
    for page in pages:
        text = _relink(page, by_source, engine.name, files, content, source)
        if page.downloads:
            text = _with_downloads(text, page, engine, files)
        front: dict = {"title": page.title}
        if engine.name == "starlight":
            # Starlight's schema has a description, but not the other document properties
            if "description" in page.meta:
                front["description"] = page.meta["description"]
            front["sidebar"] = {"order": page.order}
        else:
            front.update(page.meta)  # MkDocs makes every key page.meta, for a theme or a plugin
        header = "---\n" + yaml.safe_dump(front, allow_unicode=True, sort_keys=False) + "---\n\n"
        files[content / page.path] = (header + text.rstrip() + "\n").encode("utf-8")
        files[content / page.document / ".gitignore"] = (
            b"# Written by techwright site: built from the sources, so not kept in Git\n*\n"
        )

    def relative(path: Path) -> str:
        return path.relative_to(engine.root).as_posix()

    clashes = [path for path in files if path.exists() and relative(path) not in before]
    if clashes:
        raise ConversionError(
            f"{clashes[0]} is already there and techwright did not write it, so it is left alone. Move it, or leave the document out of site.documents"
        )
    for old in sorted(before - {relative(p) for p in files}):
        (engine.root / old).unlink(missing_ok=True)  # a page or picture of an earlier run that is gone now
    for path, data in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    manifest.write_text(json.dumps({"files": sorted(relative(p) for p in files)}, indent=1) + "\n", encoding="utf-8")
    logger.info(f"Wrote {len(pages)} page(s) to {content}")
    return sorted(files)


def _with_downloads(text: str, page: Page, engine: Engine, files: dict[Path, bytes]) -> str:
    """Copy the document's built files beside the site and put a line of links under the page's first heading."""
    folder, href = engine.downloads(page.document)
    if not href.startswith("/"):  # beside the document's folder, so from a page in a folder below it, up first
        href = posixpath.relpath(f"{page.document}/{href}", posixpath.dirname(page.path))
    links = []
    for label, path in page.downloads:
        files[folder / path.name] = path.read_bytes()
        links.append(f"[{label}]({href}/{path.name})")
    line = "Download: " + " · ".join(links)
    first, sep, rest = text.partition("\n")
    if first.startswith("# "):
        return f"{first}\n\n{line}\n{sep}{rest}"
    return f"{line}\n\n{text}"


def _source_of(config: ProjectConfig) -> tuple[Path, str] | None:
    """The top of the project's files and where they are read on the web: site.source, or the GitHub remote."""
    if config.site and config.site.source:
        return config.root, config.site.source
    try:
        return _github_of(config.root)
    except GitError:  # no git here
        return None


def _github_of(root: Path) -> tuple[Path, str] | None:
    top = toplevel(root)
    if top is None:
        return None
    remote = git(top, "remote", "get-url", "origin", check=False).strip()
    found = re.match(
        r"^(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([^/]+/[^/]+?)(?:\.git)?/?$", remote or ""
    )
    if not found:
        return None
    branch = os.environ.get("GITHUB_REF_NAME") if os.environ.get("GITHUB_REF_TYPE") == "branch" else None
    # Else the remote's default branch, which has the files whatever branch is checked out here
    branch = branch or git(
        top, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False
    ).strip().removeprefix("origin/")
    branch = branch or "main"
    return top, f"https://github.com/{found[1]}/blob/{branch}"


def _relink(
    page: Page,
    by_source: dict[Path, Page],
    engine: str,
    files: dict[Path, bytes],
    content: Path,
    source: tuple[Path, str] | None = None,
) -> str:
    """Point links at the pages made from their source files, and copy the pictures the page shows. A link to a file
    of the project that is no page of the site goes to the file on the web, at ``source``, when there is one."""
    folder = (content / page.path).parent  # diagrams/ and media/ go beside the page

    def picture(target: str) -> str | None:
        if target in page.pictures:  # a diagram, drawn under diagrams/
            files[folder / target] = page.pictures[target].read_bytes()
            return target
        found = (page.source.parent / target).resolve()
        if not found.is_file():
            logger.warning(f"{page.source}: the picture {target} was not found")
            return None
        digest = hashlib.sha256(found.read_bytes()).hexdigest()[:8]
        name = f"media/{digest}-{found.name}"
        files[folder / name] = found.read_bytes()
        return name

    def on_the_web(path: str, anchor: str) -> str | None:
        if source is None:
            return None
        top, address = source
        found = (page.source.parent / unquote(path)).resolve()
        if not found.exists() or not found.is_relative_to(top.resolve()):
            return None
        return f"{address}/{quote(found.relative_to(top.resolve()).as_posix())}" + (f"#{anchor}" if anchor else "")

    def page_link(target: str) -> str | None:
        path, _, anchor = target.partition("#")
        if not path.lower().endswith((".md", ".markdown")):
            return on_the_web(path, anchor) if path else None
        other = by_source.get((page.source.parent / path).resolve())
        if other is None:
            return on_the_web(path, anchor)
        if engine == "starlight":
            url = other.url
        else:
            url = posixpath.relpath(other.path, posixpath.dirname(page.path))
        return url + (f"#{anchor}" if anchor else "")

    def swap(match: re.Match) -> str:
        target = match["target"].strip("<>")
        if re.match(r"^([a-z][a-z0-9+.-]*:|#|/)", target, re.IGNORECASE):
            return match.group(0)  # a web address, an anchor on this page, or a path from the site root
        if match["lead"].startswith("!") or match["lead"].startswith("<img"):
            new = picture(target)
        else:
            new = page_link(target)
        return f"{match['lead']}{new}{match['rest']}" if new else match.group(0)

    def outside_code(match: re.Match) -> str:
        if match["code"]:
            return match["code"]  # a fenced block or inline code shows the text as it is
        text = match["text"]
        return _HTML_SRC.sub(swap, _LINK.sub(swap, text))

    return _CODE_OR_TEXT.sub(outside_code, page.markdown)
