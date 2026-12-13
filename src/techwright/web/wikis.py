"""The page's wiki: search, the page picker, backlinks, links to pages that are not there yet, renames that
update the links, tasks, daily pages and the inbox."""

from __future__ import annotations

import datetime
import re
from pathlib import Path, PurePosixPath

from importlib import resources

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .. import wiki
from ..blueprint import Blueprint, BlueprintError, render, shipped, space_of
from ..blueprint import load as load_blueprint
from ..config import CONFIG_NAMES
from ..hub.index import Index
from ..hub.changes import SEP
from ..hub.spaces import PERSONAL
from .people import People
from .workspace import Workspace, WorkspaceError

DAILY = "daily"
INBOX = "inbox.md"


class NewPageBody(BaseModel):
    source: str  # the page with the link
    link: str  # the link's text inside [[...]]


class RenameBody(BaseModel):
    path: str
    to: str  # the new path, below the workspace


class CaptureBody(BaseModel):
    text: str


class TypedPageBody(BaseModel):
    path: str  # a folder or page of the space
    type: str
    title: str


class ArchiveBody(BaseModel):
    path: str


class UseBlueprintBody(BaseModel):
    path: str  # a folder: the space
    blueprint: str


def _date(value) -> datetime.date | None:
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def install(app: FastAPI, people: People, workspace: Workspace, index: Index, edited) -> None:
    """``edited(request, *paths)`` records files changed here, as the other routes do."""

    def readable(request: Request, path: str) -> bool:
        return people.readable(request.state.user, path)

    def resolver_for(path: str) -> wiki.Resolver:
        return wiki.Resolver(workspace.project_of(path))

    def parse_link(text: str) -> wiki.Link:
        found = next(wiki.links(f"[[{text}]]"), None)
        if found is None:
            raise WorkspaceError("That is a directive, not a link to a page")
        return found

    @app.get("/api/search")
    def search(request: Request, q: str = Query(...), project: str = Query("")):
        hits = [hit for hit in index.search(q, 200) if readable(request, hit["path"])]
        if project:
            hits = [hit for hit in hits if hit["path"].split("/", 1)[0] == project]
        return hits[:50]

    @app.get("/api/pages")
    def pages(request: Request):
        return [page for page in index.pages() if readable(request, page["path"])]

    @app.get("/api/backlinks")
    def backlinks(request: Request, path: str = Query(...)):
        people.need(request, path)
        full = workspace.resolve(path, must_exist=True)
        found = index.backlinks(full, resolver_for(path))
        return [hit for hit in found if readable(request, hit["path"])]

    @app.get("/api/resolve")
    def resolve(request: Request, source: str = Query(...), link: str = Query(...)):
        """Where a link in a page goes: a page, several (ambiguous), or nowhere yet."""
        people.need(request, source)
        found = parse_link(link)
        full = workspace.resolve(source, must_exist=True)
        if found.element is not None:  # [[c4:…]]: the line of the workspace that defines the element
            where = resolver_for(source).element(found)
            if where is None:
                raise WorkspaceError(f"No workspace of this project defines the element '{found.element}'", 404)
            return {"pages": [workspace.relative(where.file)], "heading": None, "line": where.line, "element": True}
        pages = resolver_for(source).resolve(found, full)
        return {"pages": [workspace.relative(p.path) for p in pages], "heading": found.heading}

    @app.post("/api/pages/new")
    def new_page(body: NewPageBody, request: Request):
        """The page a link names, made in the link's space, titled as the link names it."""
        found = parse_link(body.link)
        full = workspace.resolve(body.source, must_exist=True)
        resolver = resolver_for(body.source)
        if resolver.resolve(found, full):
            raise WorkspaceError(f"There is already a page called {found.page}", 409)
        folder = resolver.spaces.get(found.space) if found.space else resolver.scope(full)
        if folder is None:
            raise WorkspaceError(f"There is no space {found.space}", 404)
        name = found.page.strip("/")
        relative = name if "/" in name else _slug(name)
        target = folder / f"{relative}.md"
        path = workspace.relative(target)
        people.need(request, path, "author")
        title = PurePosixPath(name).name
        full_target = workspace.write_text(path, f"# {title}\n\n")
        edited(request, full_target)
        index.update(full_target)
        return {"path": path}

    def move_pages(request: Request, source: str, target: str) -> list[str]:
        """Move a page or a folder, and change the links to its pages that would no longer find them.

        Returns the pages whose links changed."""
        old = workspace.resolve(source, must_exist=True)
        pages = [old] if old.is_file() else list(wiki.markdown_files(old))
        resolver = resolver_for(source)
        linked: dict[str, dict[tuple[int, str], Path]] = {}  # source page: (line, link) -> the page it finds
        for page in pages:
            for hit in index.backlinks(page, resolver):
                linked.setdefault(hit["path"], {})[(hit["line"], hit["link"])] = page
        moved = workspace.move(source, target)

        def after(path: Path) -> Path:
            return moved if path == old else moved / path.relative_to(old) if old in path.parents else path

        fresh = wiki.Resolver(workspace.project_of(target))
        changed = []
        for name, links in sorted(linked.items()):
            source_path = after(workspace.resolve(name))
            text = source_path.read_text(encoding="utf-8")

            def renamed(link: wiki.Link, links=links, source_path=source_path) -> str | None:
                page = links.get((link.line, link.raw))
                if page is None or [p.path.resolve() for p in fresh.resolve(link, source_path)] == [
                    after(page).resolve()
                ]:
                    return None  # not one of them, or it still finds it as written
                return _written(link, after(page), fresh, source_path)

            new_text = _relink(text, renamed, {line for line, _ in links})
            if new_text != text:
                source_path.write_text(new_text, encoding="utf-8", newline="")
                changed.append(source_path)
        now = [after(page) for page in pages]
        edited(request, old, *pages, *now, *changed)
        for path in [*pages, *now, *changed]:
            index.update(path)
        return [workspace.relative(p) for p in changed]

    @app.post("/api/rename")
    def rename(body: RenameBody, request: Request):
        """Move a page, and change every link to it in its project to name it as it is now called."""
        people.need(request, body.path, "author")
        people.need(request, body.to, "author")
        old = workspace.resolve(body.path, must_exist=True)
        if old.suffix.lower() not in wiki.MARKDOWN or not body.to.lower().endswith(wiki.MARKDOWN):
            raise WorkspaceError("Rename a page to another .md name")
        return {"path": body.to, "updated": move_pages(request, body.path, body.to)}

    # --- blueprints ----------------------------------------------------------------------------------

    def blueprint_at(path: str) -> tuple[Path, Blueprint] | None:
        try:
            return space_of(workspace.resolve(path, must_exist=True), workspace.project_of(path))
        except BlueprintError as exc:
            raise WorkspaceError(str(exc)) from None

    @app.get("/api/blueprints")
    def blueprints():
        """The blueprints that come with techwright."""
        found = [load_blueprint(name, workspace.root) for name in shipped()]
        return [{"name": b.name, "title": b.title, "description": b.description} for b in found]

    @app.get("/api/blueprint")
    def blueprint(request: Request, path: str = Query(...)):
        """The blueprint of the space a path is in, with its page types; {} when it has none."""
        people.need(request, path)
        found = blueprint_at(path)
        if found is None:
            return {}
        space, used = found
        return {
            "name": used.name, "title": used.title, "space": workspace.relative(space),
            "types": [{"name": t.name, "title": t.title, "description": t.description, "folder": t.folder}
                      for t in used.types.values()],
            "archive": workspace.relative(space / used.archive) if used.archive else None,
        }  # fmt: skip

    @app.post("/api/pages/typed")
    def typed_page(body: TypedPageBody, request: Request):
        """A new page of a type of the space's blueprint, from its template, in the type's folder."""
        found = blueprint_at(body.path)
        if found is None:
            raise WorkspaceError("This space has no blueprint: name one with blueprint: in its techwright.yml", 404)
        if not body.title.strip():
            raise WorkspaceError("Give the page a title")
        space, used = found
        try:
            at = workspace.resolve(body.path) if body.path else space  # a numbered page goes in the category asked from
            relative, text = used.new_page(body.type, body.title.strip(), request.state.user.name, space=space, at=at)
        except BlueprintError as exc:
            raise WorkspaceError(str(exc)) from None
        path = workspace.relative(space / relative)
        people.need(request, path, "author")
        if workspace.resolve(path).exists():
            raise WorkspaceError(f"{path} is already there", 409)
        full = workspace.write_text(path, text)
        edited(request, full)
        if used.numbering:  # the ID it took is in the register: committed with the page
            from ..new import REGISTER, find_root

            register = find_root(space) / REGISTER
            if register.is_file() and (register == workspace.root or workspace.root in register.parents):
                edited(request, register)
        index.update(full)
        return {"path": path}

    @app.post("/api/archive")
    def archive(body: ArchiveBody, request: Request):
        """Move a page or folder to the archive folder of the space's blueprint, keeping the links to it working."""
        found = blueprint_at(body.path)
        if found is None or not found[1].archive:
            raise WorkspaceError("This space's blueprint has no archive")
        space, used = found
        full = workspace.resolve(body.path, must_exist=True)
        folder = space / used.archive
        if full in (space, folder) or folder in full.parents:
            raise WorkspaceError("That is already in the archive, or is the space itself")
        target = workspace.relative(folder / full.name)
        people.need(request, body.path, "author")
        people.need(request, target, "author")
        return {"path": target, "updated": move_pages(request, body.path, target)}

    @app.post("/api/blueprint/use")
    def use_blueprint(body: UseBlueprintBody, request: Request):
        """Give a folder a shipped blueprint: blueprint: in its techwright.yml, and the skeleton's missing files."""
        if body.blueprint not in shipped():
            raise WorkspaceError(f"There is no blueprint {body.blueprint}. Blueprints: {', '.join(shipped())}")
        people.need(request, body.path, "admin")
        folder = workspace.resolve(body.path, must_exist=True)
        if not folder.is_dir() or folder == workspace.root:
            raise WorkspaceError("Choose a project or a folder of one")
        used = load_blueprint(body.blueprint, folder)
        config = next((folder / n for n in CONFIG_NAMES if (folder / n).is_file()), folder / CONFIG_NAMES[0])
        text = config.read_text(encoding="utf-8") if config.is_file() else ""
        if re.search(r"^blueprint\s*:", text, re.M):
            raise WorkspaceError(f"{workspace.relative(config)} names a blueprint already", 409)
        written = [workspace.write_text(workspace.relative(config),
                                        text + ("\n" if text and not text.endswith("\n") else "")
                                        + f"blueprint: {body.blueprint}\n")]  # fmt: skip
        values = {"name": folder.name, "title": folder.name}
        for path in sorted(used.skeleton.rglob("*")) if used.skeleton.is_dir() else ():
            target = folder / path.relative_to(used.skeleton)
            if path.is_file() and not target.exists():
                written.append(workspace.write_text(workspace.relative(target),
                                                    render(path.read_text(encoding="utf-8"), values)))  # fmt: skip
        for name in [t.folder for t in used.types.values()] + ([used.archive] if used.archive else []):
            (folder / name).mkdir(parents=True, exist_ok=True)
        edited(request, *written)
        for path in written:
            index.update(path)
        return {"written": [workspace.relative(p) for p in written]}

    @app.get("/api/overview")
    def overview(request: Request, project: str = Query(...)):
        """A project's home page: its spaces with their blueprints and pages by status, the pages whose review is
        due, and the open tasks due within a week."""
        people.need(request, project)
        base = project.split(SEP, 1)[0]
        today = datetime.date.today()
        user = request.state.user
        spaces = []
        for space in people.spaces.of_project(base):
            if people.spaces.role(user, space) is None:
                continue
            folder = project + space.folder[len(base) :] if space.folder.startswith(base) else space.folder
            full = workspace.resolve(folder)
            if not full.is_dir():
                continue
            try:
                found = space_of(full, workspace.project_of(folder))
            except BlueprintError:
                found = None
            used = found[1] if found and found[0] == full.resolve() else None
            pages = [p for p in index.pages(folder + "/") if readable(request, p["path"])]
            statuses: dict[str, int] = {}
            for page in pages:
                key = page.get("status", "none").lower()
                statuses[key] = statuses.get(key, 0) + 1
            spaces.append({"id": space.id, "folder": folder, "role": people.spaces.role(user, space),
                           "blueprint": {"name": used.name, "title": used.title} if used else None,
                           "pages": len(pages), "statuses": statuses})  # fmt: skip
        overdue = []
        for page in index.pages(project + "/"):
            due = _date(page.get("review_due"))
            if due and due < today and readable(request, page["path"]):
                overdue.append({"path": page["path"], "title": page["title"], "due": due.isoformat()})
        soon = today + datetime.timedelta(days=7)
        tasks = [t for t in index.tasks(project + "/", False) if _date(t.get("due")) and _date(t.get("due")) <= soon
                 and readable(request, t["path"])]  # fmt: skip
        return {"project": project, "spaces": spaces, "overdue": overdue[:20], "tasks": tasks[:20]}

    @app.get("/api/tasks")
    def tasks(request: Request, project: str = Query(""), done: bool = Query(False)):
        prefix = f"{project}/" if project else ""
        return [task for task in index.tasks(prefix, done) if readable(request, task["path"])]

    def personal(request: Request) -> str:
        """The user's personal space, made when it is not there yet."""
        name = PERSONAL + request.state.user.login
        if not workspace.resolve(name).is_dir():
            workspace.resolve(name).mkdir(parents=True)
            if not people.single_user:
                people.store.grant(name, request.state.user.id, "admin")
        return name

    @app.post("/api/daily")
    def daily(request: Request):
        """Today's daily page in your personal space, made from the template the first time."""
        day = datetime.date.today()
        path = f"{personal(request)}/{DAILY}/{day.isoformat()}.md"
        if not workspace.resolve(path).is_file():
            full = workspace.write_text(path, f"# {day:%A %d %B %Y}\n\n## Notes\n\n## Tasks\n\n- [ ] \n")
            edited(request, full)
            index.update(full)
        return {"path": path}

    @app.get("/capture", response_class=HTMLResponse)
    def capture_page():
        """A small page for capturing a note from a phone; it can be added to the home screen as an app."""
        page = resources.files("techwright.web").joinpath("static", "capture.html").read_text(encoding="utf-8")
        return HTMLResponse(page, headers={"Cache-Control": "no-store"})

    @app.post("/api/capture")
    def capture(body: CaptureBody, request: Request):
        """A note for later, at the end of your inbox page."""
        text = " ".join(body.text.split())
        if not text:
            raise WorkspaceError("Write something to capture")
        path = f"{personal(request)}/{INBOX}"
        full = workspace.resolve(path)
        before = full.read_text(encoding="utf-8") if full.is_file() else "# Inbox\n\nNotes to sort out later.\n\n"
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        full = workspace.write_text(path, before.rstrip("\n") + f"\n- [ ] {text} ({stamp})\n")
        edited(request, full)
        index.update(full)
        return {"path": path}


def _slug(name: str) -> str:
    return re.sub(r"[^\w]+", "-", name.strip().lower()).strip("-") or "page"


def _written(link: wiki.Link, page: Path, resolver: wiki.Resolver, source: Path) -> str:
    """The link written to find ``page``: by its file name when that finds only it, or else by its path."""
    space = f"{link.space}:" if link.space else ""
    heading = f"#{link.heading}" if link.heading else ""
    label = f"|{link.label}" if link.label else ""
    candidate = ""
    for name in (page.stem, page.resolve().relative_to(resolver.scope(page)).with_suffix("").as_posix()):
        candidate = f"[[{space}{name}{heading}{label}]]"
        found = next(wiki.links(candidate), None)
        if found and [p.path.resolve() for p in resolver.resolve(found, source)] == [page.resolve()]:
            break
    return candidate


def _relink(text: str, renamed, lines: set[int]) -> str:
    """The text with the links on the given lines that renamed() gives a new form for written that way."""
    out = text.splitlines(keepends=True)
    for link in reversed([link for link in wiki.links(text) if link.line in lines]):
        new = renamed(link)
        if new:
            line = out[link.line - 1]
            out[link.line - 1] = line[: link.start] + new + line[link.end :]
    return "".join(out)
