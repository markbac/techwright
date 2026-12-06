"""Wiki links between pages: ``[[Page]]``, ``[[Page|text]]``, ``[[Page#Heading]]`` and ``[[space:Page]]``.

A directive is ``[[KEYWORD]]`` or ``[[KEYWORD: ...]]`` with KEYWORD one of techwright's fourteen, in capitals.
Anything else in double square brackets is a link. A link names a page by its file name without ``.md``, or
by its title (``title`` in its front matter, else its first heading), ignoring case, spaces, dashes and
underscores; or by its path below the space, such as ``[[guide/install]]``, when names clash. It finds pages in its own space: the deepest folder of the project that the project's
``techwright.yml`` names under ``spaces:``, or that has a ``techwright.yml`` of its own, else the project.
``[[name:Page]]`` finds it in the space ``name`` of the same project instead. Nothing in a fenced code block
or an inline code span is a link.

``[[c4:Identifier]]`` names an element of a Structurizr workspace of the project by its identifier in the DSL
(``parent.child`` under ``!identifiers hierarchical``), ignoring case. It links to the element's row of the
generated element catalogue.

In every output a link becomes an ordinary link to the page, or its text when the page is not in that output.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import yaml

KEYWORDS = frozenset({
    "LANDSCAPE", "PORTRAIT", "PAGEBREAK", "STYLE", "CAPTION", "INCLUDE", "INCLUDE-CODE", "INSERTCONTENT",
    "LISTTABLE", "BLOCK", "ENDBLOCK", "IF", "NOT", "ENDIF",
})  # fmt: skip
CONFIG_NAMES = ("techwright.yml", "techwright.yaml", "py-doc.yml", "py-doc.yaml")
SKIPPED = {"node_modules", "build", "dist", "site", "out", "__pycache__"}  # folders whose files are not pages
MARKDOWN = (".md", ".markdown")
NESTED_DEPTH = 3
C4 = "c4"  # [[c4:Identifier]] names an element of a Structurizr model, not a page of a space called c4

_LINK = re.compile(r"\[\[(?P<body>[^\[\]\n]+?)\]\]")
_DIRECTIVE = re.compile(r"^(?P<name>[A-Z][A-Z-]*)(?::.*)?$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_CODE_SPAN = re.compile(r"(`+).+?\1")
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(?P<text>.*?)(?:[ \t]+#+)?[ \t]*(?:\{[^}]*\})?[ \t]*$")
_FRONT_TITLE = re.compile(r"^title:\s*(?P<title>.+?)\s*$", re.M)


@dataclass
class Link:
    line: int  # from 1
    start: int  # where [[ is in the line
    end: int  # just after ]]
    raw: str  # [[...]] as written
    page: str
    heading: str | None = None
    space: str | None = None
    label: str | None = None  # the text after |

    @property
    def text(self) -> str:
        """What the link shows: its own text, else the heading or page as written."""
        return self.label or self.heading or self.page

    @property
    def element(self) -> str | None:
        """The identifier of the C4 element a ``[[c4:Identifier]]`` link names, else None."""
        return self.page if self.space == C4 else None


def normalize(name: str) -> str:
    """A page name as links compare it: lower case, with spaces, dashes and underscores alike."""
    return re.sub(r"[\s_-]+", " ", name).strip().casefold()


def is_directive(body: str) -> bool:
    found = _DIRECTIVE.match(body.strip())
    return bool(found) and found.group("name") in KEYWORDS


def links(text: str) -> Iterator[Link]:
    """The wiki links of a Markdown text, outside code."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        opened = _FENCE.match(line)
        if fence:
            if (
                opened
                and opened.group(1)[0] == fence[0]
                and len(opened.group(1)) >= len(fence)
                and not line.strip(" `~")
            ):
                fence = None
            continue
        if opened:
            fence = opened.group(1)
            continue
        code = [m.span() for m in _CODE_SPAN.finditer(line)]
        for found in _LINK.finditer(line):
            if any(a <= found.start() < b for a, b in code) or is_directive(found.group("body")):
                continue
            yield _parse(number, found)


def _parse(number: int, found: re.Match) -> Link:
    body = found.group("body")
    target, _, label = body.partition("|")
    target = target.removesuffix("\\")  # [[page\|text]]: the pipe escaped, as it must be in a table cell
    target, _, heading = target.partition("#")
    space = None
    if ":" in target:
        space, _, target = target.partition(":")
        space = space.strip() or None
    return Link(number, found.start(), found.end(), found.group(0), target.strip(), heading.strip() or None, space,
                label.strip() or None)  # fmt: skip


def misspelt_directive(link: Link) -> str | None:
    """The directive a link in capitals was probably meant to be, such as LANDSCAPE for [[LANDSCAPEE]]."""
    name = link.page
    if link.space or link.heading or link.label or name != name.upper() or not re.fullmatch(r"[A-Z][A-Z-]*", name):
        return None
    close = difflib.get_close_matches(name, KEYWORDS, n=1, cutoff=0.75)
    return close[0] if close else None


# --- pages -----------------------------------------------------------------------------------------------


@dataclass
class Page:
    path: Path
    title: str
    headings: list[str] = field(default_factory=list)


def read_page(path: Path) -> Page:
    """A page's title and headings, read as cheaply as links need them."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return Page(path, path.stem)
    title = None
    if text.startswith("---"):
        front, _, rest = text[3:].partition("\n---")
        found = _FRONT_TITLE.search(front)
        if found:
            title = found.group("title").strip("'\"")
        text = rest
    headings, fence = [], None
    for line in text.splitlines():
        opened = _FENCE.match(line)
        if fence:
            fence = None if opened and opened.group(1)[0] == fence[0] else fence
            continue
        if opened:
            fence = opened.group(1)
            continue
        heading = _HEADING.match(line)
        if heading:
            headings.append(heading.group("text").strip())
    return Page(path, title or (headings[0] if headings else path.stem), headings)


def markdown_files(folder: Path) -> Iterator[Path]:
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder).parts
        if path.suffix.lower() in MARKDOWN and path.is_file() and not any(
            part.startswith(".") or part in SKIPPED for part in relative[:-1]
        ):  # fmt: skip
            yield path


class Resolver:
    """Finds the pages links name, within a project."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self.spaces = _spaces(self.root)  # name: folder
        self._pages: dict[Path, list[Page]] = {}
        self._elements: dict | None = None

    @classmethod
    def for_file(cls, file: Path) -> Resolver:
        """The resolver of the project a file is in: the nearest folder above it with a techwright.yml."""
        file = Path(file).resolve()
        for folder in file.parents:
            if any((folder / name).is_file() for name in CONFIG_NAMES):
                outer = next((p for p in folder.parents if any((p / n).is_file() for n in CONFIG_NAMES)), None)
                return cls(outer if outer and _spaces(outer).get(folder.name) == folder else folder)
        return cls(file.parent)

    def scope(self, file: Path) -> Path:
        """The folder a file's links look in: its space."""
        file = Path(file).resolve()
        inside = [folder for folder in self.spaces.values() if folder in file.parents]
        return max(inside, key=lambda f: len(f.parts), default=self.root)

    def pages(self, folder: Path) -> list[Page]:
        """The pages of a space: its files, but not those of the spaces inside it."""
        if folder not in self._pages:
            inner = [f for f in self.spaces.values() if folder in f.parents]
            self._pages[folder] = [read_page(path) for path in markdown_files(folder)
                                   if not any(f in path.parents for f in inner)]  # fmt: skip
        return self._pages[folder]

    def resolve(self, link: Link, file: Path) -> list[Page]:
        """The pages a link can mean: none when it is broken, more than one when it is ambiguous."""
        if link.space:
            folder = self.spaces.get(link.space)
            if folder is None:
                return []
        else:
            folder = self.scope(file)
        if "/" in link.page:  # a path below the space, without .md: guide/install
            wanted_path = normalize(link.page.strip("/").removesuffix(".md"))
            return [p for p in self.pages(folder)
                    if normalize(p.path.relative_to(folder).with_suffix("").as_posix()) == wanted_path]  # fmt: skip
        wanted = normalize(link.page)
        by_name = [p for p in self.pages(folder) if normalize(p.path.stem) == wanted]
        return by_name or [p for p in self.pages(folder) if normalize(p.title) == wanted]

    def elements(self) -> dict:
        """The elements of the project's Structurizr workspaces (``.dsl`` files), by identifier in lower case, each
        as a ``techwright.c4.dsl.Definition``. Read once, without a container."""
        if self._elements is None:
            from .c4.dsl import scan
            from .c4.structurizr import find_workspaces

            self._elements = {}
            for workspace in find_workspaces(self.root):
                if workspace.suffix == ".dsl":
                    for identifier, definition in scan(workspace).identifiers.items():
                        self._elements.setdefault(identifier.casefold(), definition)
        return self._elements

    def element(self, link: Link):
        """Where the element a ``[[c4:…]]`` link names is defined, or None."""
        return self.elements().get(link.element.casefold()) if link.element else None

    def problems(self, text: str, file: Path, generated: frozenset[Path] = frozenset()) -> list[tuple[int, str, str]]:
        """(line, kind, message) for each link that is broken, ambiguous, or a misspelt directive, and each
        ``[[c4:…]]`` link to an element no workspace defines (kind ``c4``). A link to one of the ``generated`` files,
        which a generator writes before a build, is not broken while it is not written yet."""
        found = []
        for link in links(text):
            if link.element is not None:
                if self.element(link) is None:
                    known = sorted(d.identifier for d in self.elements().values())
                    close = difflib.get_close_matches(link.element, known, n=1, cutoff=0.6)
                    hint = (
                        f": did you mean [[c4:{close[0]}]]?"
                        if close
                        else ("" if known else ": the project has no Structurizr workspace (.dsl) that defines it")
                    )
                    found.append((link.line, "c4", f"{link.raw}: no element has the identifier '{link.element}'{hint}"))
                continue
            meant = misspelt_directive(link)
            if meant:
                found.append((link.line, "directive", f"{link.raw} is a link: did you mean the directive [[{meant}]]?"))
                continue
            pages = self.resolve(link, file)
            if link.space and link.space not in self.spaces:
                found.append((link.line, "broken", f"{link.raw}: there is no space '{link.space}'"))
            elif not pages:
                if not self._to_be_written(link, file, generated):
                    found.append((link.line, "broken", f"{link.raw}: no page is called '{link.page}'"))
            elif len(pages) > 1:
                folder = self.spaces.get(link.space) if link.space else self.scope(file)
                paths = [p.path.relative_to(folder).with_suffix("").as_posix() for p in pages]
                found.append((link.line, "ambiguous", f"{link.raw} could be any of {', '.join(paths)}: "
                                                      f"write the path, such as [[{paths[0]}]]"))  # fmt: skip
            elif link.heading and normalize(link.heading) not in {normalize(h) for h in pages[0].headings}:
                found.append((link.line, "broken", f"{link.raw}: '{pages[0].title}' has no heading '{link.heading}'"))
        return found

    def _to_be_written(self, link: Link, file: Path, generated: frozenset[Path]) -> bool:
        """Whether a link that finds no page means a generated file of its space that is not written yet."""
        folder = self.spaces.get(link.space) if link.space else self.scope(file)
        if folder is None:
            return False
        wanted = normalize(link.page.strip("/").removesuffix(".md"))
        for path in generated:
            if path.exists() or folder not in path.parents:
                continue
            below = normalize(path.relative_to(folder).with_suffix("").as_posix())
            if wanted in (below, normalize(path.stem)):
                return True
        return False


def _spaces(root: Path) -> dict[str, Path]:
    """The spaces of a project: those its techwright.yml names, and folders with a techwright.yml of their own."""
    found: dict[str, Path] = {}
    level = [root]
    for _ in range(NESTED_DEPTH):
        below = []
        for folder in level:
            try:
                entries = [
                    e for e in folder.iterdir() if e.is_dir() and not e.name.startswith(".") and e.name not in SKIPPED
                ]
            except OSError:
                continue
            below += entries
            found.update({e.name: e.resolve() for e in entries if any((e / n).is_file() for n in CONFIG_NAMES)})
        level = below
    # The spaces the project's techwright.yml names, then those a project inside it names, where no other
    # has the name: a space of an inner project is a space of the outer one too
    for project in [root, *sorted(found.values(), key=lambda f: len(f.parts))]:
        for name, folder in _named_spaces(project).items():
            if project == root:
                found[name] = folder
            else:
                found.setdefault(name, folder)
    return found


def _named_spaces(project: Path) -> dict[str, Path]:
    """The spaces under ``spaces:`` in the techwright.yml of ``project`` that are folders below it."""
    config = next((project / n for n in CONFIG_NAMES if (project / n).is_file()), None)
    if config is None:
        return {}
    try:
        spaces = (yaml.safe_load(config.read_text(encoding="utf-8-sig")) or {}).get("spaces") or {}
    except (yaml.YAMLError, OSError, UnicodeDecodeError, AttributeError):
        return {}
    named = {}
    for name, settings in spaces.items() if isinstance(spaces, dict) else ():
        path = settings.get("path") if isinstance(settings, dict) else None
        if isinstance(path, str) and path.strip() not in ("", "."):
            folder = (project / path).resolve()
            if project.resolve() in folder.parents:
                named[str(name)] = folder
    return named


# --- outputs ---------------------------------------------------------------------------------------------


def rewrite(text: str, target: Callable[[Link], str | None]) -> str:
    """The text with each link made an ordinary Markdown link to ``target(link)``, or its text when that is None."""
    lines = text.splitlines(keepends=True)
    for link in reversed(list(links(text))):  # from the end, so earlier positions stay right
        line = lines[link.line - 1]
        url = target(link)
        shown = link.text.replace("[", "\\[").replace("]", "\\]")
        lines[link.line - 1] = line[: link.start] + (f"[{shown}]({url})" if url else shown) + line[link.end :]
    return "".join(lines)


def anchor(text: str) -> str:
    """The identifier pandoc gives a heading (its auto_identifiers extension)."""
    text = re.sub(r"[`*_~]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", text)
    text = re.sub(r"[^\w\s.-]", "", text.casefold())
    text = re.sub(r"\s+", "-", text.strip())
    text = re.sub(r"^[^a-z]+", "", text)
    return text or "section"
