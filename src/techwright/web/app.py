"""The web server: the page, its files, and the API the page uses."""

from __future__ import annotations

import contextlib
import datetime
import functools
import json
import logging
import mimetypes
import os
import re
import secrets
import subprocess
import threading
from dataclasses import dataclass
from importlib import resources
from pathlib import Path, PurePosixPath

import anyio
from fastapi import FastAPI, File, Form, Query, Request, UploadFile, WebSocket
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel
from starlette.background import BackgroundTask

from ..blueprint import shipped
from .. import __version__
from ..config import CONFIG_NAMES
from ..hub.backup import nightly
from ..hub.reminders import daily as review_reminders
from ..hub.changes import Changes
from ..hub import webhook
from ..hub.github import GitHubApp
from ..hub.live import QUIET as LIVE_QUIET
from ..hub.index import Index
from ..hub.live import Live
from ..hub.roles import rank
from ..hub.saving import POLL, QUIET, Saver
from ..hub.notify import Notifier
from ..hub.spaces import Spaces
from ..hub.store import Store
from . import samples
from .jobs import Job, JobManager, techwright_command
from . import c4, control, diagrams, guide, library, linting, versions, wikis
from .people import People, git_identity, hub_file, install
from .preview import KINDS as PREVIEW_KINDS
from .preview import PreviewManager
from .render import KINDS as RENDER_KINDS
from .workspace import WEB_DIR, Workspace, WorkspaceError

logger = logging.getLogger(__name__)
INDEX_EVERY = 30  # seconds between looks for pages changed other than on the page
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}$")  # a project's folder name
CONVERT = {  # what one file converts to: the kind, the suffix, and how the page names it
    "docx": (".docx", "Word"),
    "pptx": (".pptx", "PowerPoint"),
    "pdf": (".pdf", "PDF"),
    "html": (".html", "HTML page"),
    "deck": (".deck.html", "HTML deck"),
    "poster": (".poster.html", "Poster"),
}
BUILD_FORMATS = ("docx", "html", "pdf", "pptx", "poster")
# Added to a preview page: keep the place on the page when it is built again. The page is sandboxed, so it
# tells the explorer where it is by message, and is told where to go back to by the address's #y=, or to a
# heading by its id with #a=, as when a link to one was followed.
SCROLL = """<script>(function(){var m=/[#&]y=(\\d+)/.exec(location.hash),h=/[#&]a=([^&]+)/.exec(location.hash);
if(h){var to=function(){var e=document.getElementById(decodeURIComponent(h[1]));if(e)e.scrollIntoView();};
addEventListener('load',to);setTimeout(to,300);}
else if(m){var y=+m[1];var go=function(){window.scrollTo(0,y);};go();addEventListener('load',go);setTimeout(go,300);}
addEventListener('load',function(){parent.postMessage({techwrightLoaded:document.title},'*');});
var t;addEventListener('scroll',function(){clearTimeout(t);t=setTimeout(function(){
parent.postMessage({techwrightScroll:Math.round(window.scrollY)},'*');},100);});})();</script>"""
# Added to a preview page too: a dark rendering, for when the explorer is dark. The page is inverted and turned
# back round the colour wheel, so its colours keep their hue; pictures and diagrams are turned back again, so
# they show as they will be printed. The explorer says which with #t=dark, and by message when it changes.
DARK = """<style>html.techwright-dark{filter:invert(.9) hue-rotate(180deg);background:#fff}
html.techwright-dark img,html.techwright-dark video,html.techwright-dark canvas,html.techwright-dark picture,html.techwright-dark iframe,
html.techwright-dark svg:not(svg svg),html.techwright-dark [style*="background-image"]{filter:invert(1) hue-rotate(180deg)}</style>
<script>(function(){function set(d){document.documentElement.classList.toggle('techwright-dark',d);}
set(/[#&]t=dark/.test(location.hash));
addEventListener('message',function(e){if(e.source===parent&&e.data&&typeof e.data.techwrightDark==='boolean'){
set(e.data.techwrightDark);}});})();</script>"""
# Added to a document's or poster's preview: a picture or diagram that is clicked is sent to the explorer, which
# shows it over the whole window, to zoom and pan. A diagram drawn in the page (SVG) is sent as its markup, which
# the explorer shows as a picture, so nothing in it runs; a picture is sent as its address.
ZOOM = """<style>img,svg{cursor:zoom-in}a img,svg svg{cursor:auto}</style>
<script>(function(){addEventListener('click',function(e){if(e.defaultPrevented||e.button)return;
var n=e.target.closest&&e.target.closest('img,svg');if(!n||n.closest('a'))return;
while(n.ownerSVGElement)n=n.ownerSVGElement;var r=n.getBoundingClientRect();if(r.width<40&&r.height<40)return;
var m={techwrightZoom:{title:(n.getAttribute('alt')||n.getAttribute('aria-label')||'').slice(0,200)}};
if(n.tagName.toLowerCase()==='img'){m.techwrightZoom.src=n.currentSrc||n.src;}
else{var c=n.cloneNode(true);c.setAttribute('xmlns','http://www.w3.org/2000/svg');
if(!c.getAttribute('viewBox')&&r.width)c.setAttribute('viewBox','0 0 '+r.width+' '+r.height);
c.setAttribute('width',Math.round(r.width));c.setAttribute('height',Math.round(r.height));
m.techwrightZoom.svg=new XMLSerializer().serializeToString(c);}
var f=n.closest('figure');if(f&&!m.techwrightZoom.title){var cap=f.querySelector('figcaption');
if(cap)m.techwrightZoom.title=cap.textContent.trim().slice(0,200);}
e.preventDefault();parent.postMessage(m,'*');});})();</script>"""
# Added to every preview but a model's: a link to another page of the project is sent to the explorer, which opens
# that page, as the sandboxed preview cannot; a link to another site opens in a new tab; one within the page works.
LINKS = """<script>(function(){addEventListener('click',function(e){if(e.defaultPrevented||e.button||e.ctrlKey||e.metaKey)return;
var a=e.target.closest&&e.target.closest('a[href]');if(!a)return;var h=a.getAttribute('href');if(!h||h.charAt(0)==='#')return;
e.preventDefault();if(/^[a-z][a-z0-9+.-]*:/i.test(h)){if(/^(https?|mailto):/i.test(h))window.open(h,'_blank','noopener');return;}
parent.postMessage({techwrightLink:h},'*');});})();</script>"""
WAITING = """<!doctype html><meta name="color-scheme" content="light dark">
<p style="font:15px sans-serif;color:#888;padding:1em">Building the preview...</p>
<script>if(/[#&]t=dark/.test(location.hash))document.documentElement.style.background='#1c2027';</script>"""


@dataclass
class Settings:
    root: Path
    workers: int = 1  # jobs run at the same time
    timeout: float = 1800  # seconds a job may take
    output_dir: str = "out"  # where single-file conversions go, inside the project
    default_role: str = "author"  # a signed-in user's role in a shared space that gives them none: none, reader, author
    github: GitHubApp | None = None  # the server's GitHub App, for signing in with GitHub
    ntfy_url: str = "https://ntfy.sh"  # where notifications are sent, to each user's own topic
    url: str | None = None  # the address people open the page at, for links in notifications and GitHub's callback
    notify_send: object = None  # how ntfy messages are sent; replaced in tests
    quiet: float = QUIET  # seconds with no edits before they are committed
    poll: float = POLL  # seconds between fetches of a project's remote
    git_loop: bool = True  # commit, push, pull and back up in the background; tests drive it themselves
    backup_dir: Path | None = None  # where the nightly backups go (default: .techwright/backups in the workspace)
    backup_hour: int = 2  # the hour of the night they are made, local time
    reminder_hour: int = 8  # when owners are told of documents due for review, local time (document control)
    freeze_on_approve: bool = True  # build an approved version's frozen files in a job, then publish them
    webhook_secret: str = ""  # GitHub's webhook secret: /hooks/github brings a push in at once (through a relay)
    live_quiet: float = LIVE_QUIET  # seconds with no live edits before the document is written to its file
    arranger: object = None  # what starts Structurizr Local to arrange views (an Arranger); replaced in tests


class SaveBody(BaseModel):
    path: str
    text: str


class PathBody(BaseModel):
    path: str


class MoveBody(BaseModel):
    source: str
    target: str


class SampleBody(BaseModel):
    name: str


class ProjectBody(BaseModel):
    name: str
    init: bool = False
    title: str | None = None
    blueprint: str | None = None  # a shipped blueprint, for techwright init


class ConvertBody(BaseModel):
    path: str
    kind: str


class BuildBody(BaseModel):
    project: str
    format: str | None = None
    documents: list[str] = []
    lint: bool = False
    site: bool = False
    combine: bool = False  # every document as PDF, joined into out/<project>.pdf


class LintBody(BaseModel):
    path: str  # a project, a folder or a file


class PreviewBody(BaseModel):
    path: str
    kind: str = "document"


SHUTDOWN_LIMIT = 15  # seconds the server's own shutdown may take before it ends at once


def _stop_now() -> None:
    logger.warning(f"The server took over {SHUTDOWN_LIMIT} s to stop, so it stops now")
    logging.shutdown()
    os._exit(0)


@functools.cache
def version_date() -> str:
    """The date of the running techwright as YYYY-MM-DD, for About: the last commit's in a git checkout,
    otherwise the day the package was installed (the Docker image's build)."""
    here = Path(__file__).resolve().parent
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%cs", "--", "."],
            cwd=here,
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        ).stdout.strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", out):
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    return datetime.date.fromtimestamp((here / "app.py").stat().st_mtime).isoformat()


def create_app(settings: Settings, jobs: JobManager | None = None, previews: PreviewManager | None = None) -> FastAPI:
    workspace = Workspace(settings.root)
    jobs = jobs or JobManager(settings.workers, settings.timeout)
    previews = previews or PreviewManager()
    store = Store(hub_file(workspace.root))
    people = People(workspace, store, Spaces(workspace.root, store, settings.default_role),
                    Notifier(store, settings.ntfy_url, settings.url, settings.notify_send), settings.github)  # fmt: skip
    name, email = git_identity(workspace.root)
    people.solo.name, people.solo.email = name, email
    changes = Changes(workspace.root)
    saver = Saver(store, people.notifier, settings.github, people.solo, settings.quiet, settings.poll)

    def worktrees() -> list[Path]:
        """Every project that is a repository of its own, and every open change."""
        found = []
        for entry in workspace.root.iterdir():
            if entry.is_dir() and not entry.name.startswith(".") and (entry / ".git").is_dir():
                found += [entry, *(c.path for c in changes.list(entry.name))]
        return found

    def written_live(file: Path, editors: list) -> None:
        """A live document was written to its file: commit it in its editors' names, and build its preview."""
        top = workspace.project_of(workspace.relative(file))
        for user in editors:
            saver.edited(top, file, user)
        wiki_index.update(file)
        previews.changed(file)

    live = Live(written_live, settings.live_quiet)
    wiki_index = Index(workspace.root)  # not index: that is the page's route

    def keep_indexed(stop: threading.Event) -> None:
        """Index what changed while the server was off, then what changes by other means (a pull, a copy)."""
        while True:
            try:
                wiki_index.refresh()
            except Exception:  # the next round tries again
                logger.exception("Indexing the workspace failed")
            if stop.wait(INDEX_EVERY):
                return

    def edited(request: Request, *paths: Path) -> None:
        """Files changed on the page, to be committed when their worktree is quiet."""
        for full in paths:
            top = workspace.project_of(workspace.relative(full))
            saver.edited(top, full, request.state.user)
            wiki_index.update(full)

    def layout_saved(file: Path, user) -> None:
        """Structurizr Local saved the layouts someone arranged: their edit, committed in their name."""
        top = workspace.project_of(workspace.relative(file))
        saver.edited(top, file, user)
        previews.changed(file)

    def finished(job: Job) -> None:
        if job.owner and job.state in ("ok", "failed"):
            people.notify(job.owner, "job", f"{job.title}: {'done' if job.state == 'ok' else 'failed'}", "/")

    jobs.on_finish.append(finished)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        stop = threading.Event()
        await live.start()
        threading.Thread(target=keep_indexed, args=(stop,), daemon=True, name="index").start()
        if settings.git_loop:
            threading.Thread(target=saver.run, args=(worktrees,), daemon=True, name="git").start()
            target = settings.backup_dir or workspace.root / ".techwright" / "backups"
            threading.Thread(target=nightly, args=(workspace.root, hub_file(workspace.root), target, settings.backup_hour, stop),
                             daemon=True, name="backup").start()  # fmt: skip
            threading.Thread(target=review_reminders, args=(workspace.root, store, people.notifier, settings.reminder_hour,
                             stop), daemon=True, name="reminders").start()  # fmt: skip
        threading.Thread(target=app.state.arranger.run, args=(stop,), daemon=True, name="c4-arrange").start()
        yield
        # However the server stops, it stops: a step that hangs below (a commit waiting on Git) ends with it
        watchdog = threading.Timer(SHUTDOWN_LIMIT, _stop_now)
        watchdog.daemon = True
        watchdog.start()
        await live.stop()  # every live document is written to its file
        stop.set()
        app.state.arranger.close()  # every Structurizr Local it started stops with the server
        saver.stop()
        for worktree in list(saver.pending):  # what is waiting is committed before the server stops
            saver.commit(worktree)
        previews.close()  # the preview worker stops with the server

    app = FastAPI(title="techwright web", version=__version__, docs_url=None, redoc_url=None, lifespan=lifespan)

    @app.delete("/api/server")
    def quit_server(request: Request):
        """Stop the server: Quit in the account menu (an admin; a DELETE, which another site's page cannot send
        here), or ``techwright web stop`` with the token the server wrote beside its workspace."""
        token = getattr(app.state, "stop_token", None)
        sent = request.headers.get("X-Techwright-Stop")
        if not (token and sent and secrets.compare_digest(sent, token)):
            if not request.state.user.admin:
                raise WorkspaceError("Only an admin can stop the server", 403)
        stop = getattr(app.state, "quit", None)
        if stop is None:
            raise WorkspaceError("This server is not run by techwright web, so it cannot stop itself", 409)
        logger.info("Stopping, as asked")
        return JSONResponse({"stopping": True}, background=BackgroundTask(stop))

    @app.post(webhook.PATH)
    async def github_webhook(request: Request):
        """A delivery of GitHub's webhook, forwarded by a relay: a push to a branch here is pulled at once."""
        body = await request.body()
        if not webhook.signed(settings.webhook_secret, body, request.headers.get("X-Hub-Signature-256")):
            return JSONResponse({"error": "The signature does not match the webhook's secret"}, 401)
        event = request.headers.get("X-GitHub-Event", "")
        if event == "ping":
            return {"ok": True}
        try:
            payload = json.loads(body or b"{}")
        except ValueError:
            return JSONResponse({"error": "Not JSON"}, 400)
        found = await anyio.to_thread.run_sync(lambda: webhook.pushed(event, payload, worktrees()))
        for worktree in found:
            saver.due(worktree)
        return {"pulling": [workspace.relative(w) for w in found]}

    app.state.workspace, app.state.jobs, app.state.previews, app.state.people = workspace, jobs, previews, people
    app.state.saver, app.state.changes, app.state.live, app.state.index = saver, changes, live, wiki_index
    install(app, people)
    versions.install(app, people, workspace, saver, changes, jobs, live)
    control.install(app, people, workspace, saver, changes, live, jobs if settings.freeze_on_approve else None)
    library.install(app, people, workspace)
    wikis.install(app, people, workspace, wiki_index, edited)
    guide.install(app)
    linting.install(app, people, workspace)
    diagrams.install(app, people, workspace, edited)
    arranger = c4.install(app, people, workspace, wiki_index, layout_saved, settings.arranger)
    app.state.arranger = arranger
    need = people.need

    def owner(request: Request) -> int:
        return request.state.user.id

    @app.exception_handler(WorkspaceError)
    async def refused(_request: Request, exc: WorkspaceError):
        return JSONResponse({"error": str(exc)}, exc.status)

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    # --- the page ------------------------------------------------------------------------------

    static = resources.files("techwright.web") / "static"

    @app.get("/", response_class=HTMLResponse)
    def index():
        return HTMLResponse(static.joinpath("index.html").read_text(encoding="utf-8"), headers=_no_store())

    @app.get("/static/{name}")
    def asset(name: str):
        return _asset(static, name)

    @app.get("/static/nt/{name}")
    def kit_asset(name: str):
        """The Neutralino UI kit (static/nt/): the shared look, light and dark, Appearance and About."""
        return _asset(static.joinpath("nt"), name)

    def _asset(folder, name: str):
        if "/" in name or "\\" in name or name.startswith("."):
            return Response(status_code=404)
        item = folder.joinpath(name)
        if not item.is_file():
            return Response(status_code=404)
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
        return Response(item.read_bytes(), media_type=kind, headers=_no_store())

    @app.get("/api/info")
    def info():
        return {"version": __version__, "version_date": version_date(), "root": str(workspace.root), "convert": {k: v[1] for k, v in CONVERT.items()},
                "build_formats": BUILD_FORMATS, "preview_kinds": list(PREVIEW_KINDS)}  # fmt: skip

    # --- projects and files --------------------------------------------------------------------

    @app.get("/api/projects")
    def projects(request: Request):
        """The projects the user can see, each followed by its open changes (project~change)."""
        user = request.state.user
        shown = []
        for project in workspace.projects():
            if not any(people.spaces.role(user, space) for space in people.spaces.of_project(project["name"])):
                continue
            shown.append(project)
            for change in changes.list(project["name"]) if (workspace.root / project["name"] / ".git").exists() else []:
                shown.append({"name": change.name, "config": project["config"], "change": change.public()})
        return shown

    @app.get("/api/samples")
    def list_samples():
        return [
            {"name": s.name, "title": s.title, "description": s.description,
             "installed": workspace.resolve(s.name).exists()}
            for s in samples.available()
        ]  # fmt: skip

    def made(request: Request, project: str) -> None:
        """Whoever makes a project is an admin of it."""
        if not people.single_user:
            store.grant(project, owner(request), "admin")

    @app.post("/api/samples")
    def add_sample(body: SampleBody, request: Request):
        sample = next((s for s in samples.available() if s.name == body.name), None)
        if sample is None:
            raise WorkspaceError(f"No example project {body.name}", 404)
        name = sample.name
        for number in range(2, 100):  # a second copy is name-2, so an edited one is never overwritten
            if not workspace.resolve(name).exists():
                break
            name = f"{sample.name}-{number}"
        copied = samples.install(sample, workspace.resolve(name))
        made(request, name)
        return {"name": name, "files": len(copied)}

    @app.post("/api/projects")
    def new_project(body: ProjectBody, request: Request):
        name = body.name.strip()
        if not NAME.match(name) and not (name == "@" + request.state.user.login and not people.single_user):
            raise WorkspaceError("A project name is letters, digits, spaces, dots, dashes and underscores")
        path = workspace.resolve(name)
        if path.exists():
            raise WorkspaceError(f"{name} already exists", 409)
        if body.blueprint and body.blueprint not in shipped():
            raise WorkspaceError(f"There is no blueprint {body.blueprint}. Blueprints: {', '.join(shipped())}")
        made(request, name)
        if body.init:
            job = jobs.start(
                f"New project {name}", name,
                techwright_command("init", name, "--name", body.title or name, "-y",
                                   *(["--blueprint", body.blueprint] if body.blueprint else [])), workspace.root,
                owner=owner(request),
            )  # fmt: skip
            return {"name": name, "job": job.summary()}
        path.mkdir()
        return {"name": name}

    @app.get("/api/tree")
    def tree(request: Request, path: str = Query(...)):
        user = request.state.user
        if not any(people.spaces.role(user, s) for s in people.spaces.of_project(workspace.project_of(path).name)):
            need(request, path)
        found = workspace.tree(path)

        def shown(node: dict) -> bool:
            if node["type"] == "dir":
                node["children"] = [child for child in node["children"] if shown(child)]
                return bool(node["children"]) or people.readable(user, node["path"])
            return people.readable(user, node["path"])

        shown(found)
        return found

    @app.get("/api/file")
    def read_file(request: Request, path: str = Query(...)):
        space = need(request, path)
        full = workspace.resolve(path, must_exist=True)
        text = workspace.read_text(path)
        can_edit = space is not None and rank(people.spaces.role(request.state.user, space)) >= rank("author")
        return {"path": path, "text": text, "modified": full.stat().st_mtime, "live": can_edit,
                "people": live.people(path)}  # fmt: skip

    @app.websocket("/live/{path:path}")
    async def live_document(websocket: WebSocket, path: str):
        """A file's live document: Yjs's sync protocol. Readers may watch; only authors and above may edit."""
        user = people.user(websocket)
        try:
            space = need_websocket(user, path)
            full = workspace.resolve(path)
            workspace.read_text(path)  # a text file the editor may open, and not too large
        except WorkspaceError:
            await websocket.close(code=4403)
            return
        await websocket.accept()
        can_edit = rank(people.spaces.role(user, space)) >= rank("author")
        await live.serve(websocket, workspace.relative(full), full, user, can_edit)

    def need_websocket(user, path: str):
        if user is None:
            raise WorkspaceError("Sign in first", 401)
        space, have = people.role(user, path)
        if rank(have) < rank("reader"):
            raise WorkspaceError("No access", 403)
        return space

    @app.put("/api/file")
    def save_file(body: SaveBody, request: Request):
        need(request, body.path, "author")
        full = workspace.write_text(body.path, body.text)
        edited(request, full)
        previews.changed(full)
        return {"path": body.path, "modified": full.stat().st_mtime}

    @app.post("/api/mkdir")
    def mkdir(body: PathBody, request: Request):
        need(request, body.path, "author")
        workspace.mkdir(body.path)
        return {"path": body.path}

    @app.post("/api/move")
    def move(body: MoveBody, request: Request):
        need(request, body.source, "author")
        need(request, body.target, "author")
        source = workspace.resolve(body.source)
        moved = workspace.move(body.source, body.target)
        if workspace.project_of(body.source) == workspace.project_of(body.target):
            edited(request, source, moved)
        else:
            edited(request, source)
            edited(request, moved)
        previews.changed(moved)
        return {"path": body.target}

    @app.delete("/api/path")
    def delete(request: Request, path: str = Query(...)):
        if "/" not in path.strip("/") and not people.single_user:
            need(request, path, "admin")  # a whole project: only its admins
        need(request, path, "author")
        full = workspace.resolve(path, must_exist=True)
        whole = "/" not in path.strip("/")
        workspace.delete(path)
        if whole:  # a whole project: its history went with it, so there is nothing to commit
            wiki_index.forget(path.strip("/") + "/")
        else:
            edited(request, full)
        previews.changed(full)
        return {"deleted": path}

    @app.post("/api/upload")
    def upload(request: Request, folder: str = Form(...), files: list[UploadFile] = File(...),
               paths: str = Form("[]"), unzip: bool = Form(False)):  # fmt: skip
        """Files dropped on a folder. ``paths`` gives each file's path below the folder, for a dropped folder;
        a zip is unpacked when ``unzip`` is set."""
        relative = json.loads(paths) if paths else []
        need(request, folder, "author")
        written: list[str] = []
        for index, upload_file in enumerate(files):
            name = relative[index] if index < len(relative) and relative[index] else upload_file.filename or "file"
            name = name.replace("\\", "/").lstrip("/")
            if unzip and name.lower().endswith(".zip"):
                written += workspace.extract_zip(
                    upload_file.file, f"{folder}/{PurePosixPath(name).parent}".rstrip("/.")
                )
                continue
            path = f"{folder.rstrip('/')}/{name}"
            need(request, path, "author")
            workspace.write_bytes(path, upload_file.file)
            written.append(path)
        if written:
            edited(request, *(workspace.resolve(path) for path in written))
            previews.changed(workspace.resolve(written[0]))
        return {"written": written}

    @app.get("/api/download")
    def download(request: Request, path: str = Query(...)):
        need(request, path)
        full = workspace.resolve(path, must_exist=True)
        if full.is_dir():
            name, archive = workspace.zip_folder(path)
            return FileResponse(archive, filename=name, media_type="application/zip",
                                background=BackgroundTask(os.unlink, archive))  # fmt: skip
        return FileResponse(full, filename=full.name)

    @app.get("/raw/{path:path}")
    def raw(path: str, request: Request):
        """A file as it is, for the explorer's picture view and a page's links. HTML is shown as text unless
        it is a techwright output, so an uploaded page cannot act as this site."""
        need(request, path)
        full = workspace.resolve(path, must_exist=True)
        if not full.is_file():
            raise WorkspaceError(f"Not a file: {path}", 404)
        kind = mimetypes.guess_type(full.name)[0] or "application/octet-stream"
        headers = {"Cache-Control": "no-store", "Content-Security-Policy": "sandbox allow-scripts allow-popups"}
        return FileResponse(full, media_type=kind, headers=headers)

    # --- converting, building and linting -------------------------------------------------------

    @app.post("/api/convert")
    def convert(body: ConvertBody, request: Request):
        need(request, body.path, "author")
        if body.kind not in CONVERT:
            raise WorkspaceError(f"Convert to one of {', '.join(CONVERT)}")
        source = workspace.resolve(body.path, must_exist=True)
        if source.suffix.lower() not in (".md", ".markdown"):
            raise WorkspaceError("Only Markdown files are converted")
        project = workspace.project_of(body.path)
        below = source.relative_to(project).with_suffix("")
        output = project / settings.output_dir / f"{below.as_posix()}{CONVERT[body.kind][0]}"
        assert body.kind in RENDER_KINDS
        command = [jobs_python(), "-m", "techwright.web.render", body.kind, str(source), str(output)]

        def found(job: Job) -> None:
            if output.is_file():
                job.result = {"outputs": [workspace.relative(output)]}

        job = jobs.start(f"{source.name} to {CONVERT[body.kind][1]}", project.name, command, source.parent,
                         after=found, owner=owner(request))  # fmt: skip
        return job.summary()

    @app.post("/api/build")
    def build(body: BuildBody, request: Request):
        project = workspace.project_of(body.project)
        need(request, project.name, "author")
        if not any((project / name).is_file() for name in CONFIG_NAMES):
            raise WorkspaceError(f"{project.name} has no techwright.yml, so convert its files one at a time instead")
        args = ["build", *body.documents]
        combined = project / settings.output_dir / f"{project.name}.pdf"
        if body.combine:
            args += ["--combine", str(combined)]
        elif body.format:
            if body.format not in BUILD_FORMATS:
                raise WorkspaceError(f"Build one of {', '.join(BUILD_FORMATS)}")
            args += ["-f", body.format]
        if body.lint:
            args.append("--lint")
        args.append("--site" if body.site else "--no-site")
        title = f"Build {project.name}" + (f" ({body.format})" if body.format else "")

        def found(job: Job) -> None:
            if body.combine and combined.is_file() and job.state == "ok":
                job.result = {"outputs": [workspace.relative(combined)]}

        if body.combine:
            title = f"{project.name} as one PDF"
        return jobs.start(title, project.name, techwright_command(*args), project, after=found,
                          owner=owner(request)).summary()  # fmt: skip

    @app.post("/api/check")
    def check(body: PathBody, request: Request):
        project = workspace.project_of(body.path)
        need(request, project.name)
        return jobs.start(f"Check {project.name}", project.name, techwright_command("check"), project,
                          owner=owner(request)).summary()  # fmt: skip

    @app.post("/api/lint")
    def lint(body: LintBody, request: Request):
        need(request, body.path)
        target = workspace.resolve(body.path, must_exist=True)
        project = workspace.project_of(body.path)
        report = project / WEB_DIR / "lint.json"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.unlink(missing_ok=True)

        def read(job: Job) -> None:
            if not report.is_file():
                return
            data = json.loads(report.read_text(encoding="utf-8"))
            for issue in data.get("issues", []) + data.get("errors", []):
                issue["path"] = _workspace_path(workspace, issue.get("file"), project)
            job.result = {"lint": data}

        command = techwright_command("lint", str(target), "--format", "json", "--output", str(report))
        return jobs.start(f"Lint {workspace.relative(target)}", project.name, command, project, after=read,
                          owner=owner(request)).summary()  # fmt: skip

    def visible_job(request: Request, job: Job) -> bool:
        """Your own jobs (a clone's, before its project exists), and those of projects you can see."""
        user = request.state.user
        return job.owner == user.id or ((workspace.root / job.project).is_dir() and people.readable(user, job.project))

    def seen(request: Request, job: Job | None) -> Job:
        if job is None or not visible_job(request, job):
            raise WorkspaceError("No such job", 404)
        return job

    @app.get("/api/jobs")
    def list_jobs(request: Request):
        return [job.summary() for job in jobs.list() if visible_job(request, job)]

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str, request: Request, since: int = 0):
        job = seen(request, jobs.get(job_id))
        data = job.summary()
        data["log"], data["length"] = job.log[since:], len(job.log)
        return data

    @app.post("/api/jobs/{job_id}/stop")
    def stop_job(job_id: str, request: Request):
        job = seen(request, jobs.get(job_id))
        if job.owner != owner(request):
            need(request, job.project, "author")
        return {"stopped": jobs.stop(job_id)}

    # --- live previews -------------------------------------------------------------------------

    @app.post("/api/preview")
    def open_preview(body: PreviewBody, request: Request):
        need(request, body.path)
        source = workspace.resolve(body.path, must_exist=True)
        if body.kind not in PREVIEW_KINDS:
            raise WorkspaceError(f"A preview is one of {', '.join(PREVIEW_KINDS)}")
        if source.suffix.lower() == ".dsl" or body.kind == "c4":
            if source.suffix.lower() != ".dsl" or body.kind != "c4":
                raise WorkspaceError("A Structurizr workspace (.dsl) has the diagrams preview, and only it does")
        elif source.suffix.lower() not in (".md", ".markdown"):
            raise WorkspaceError("Only Markdown files and Structurizr workspaces have a preview")
        preview = previews.open(source.resolve(), workspace.project_of(body.path).resolve(), body.kind)
        return preview.status()

    def visible(request: Request, preview):
        """A preview of a file the user can read, else None."""
        if preview is None or not people.readable(request.state.user, workspace.relative(preview.source)):
            return None
        return preview

    @app.get("/api/preview/{preview_id}")
    def preview_status(preview_id: str, request: Request):
        preview = visible(request, previews.get(preview_id))
        if preview is None:
            raise WorkspaceError("That preview has ended; open it again", 404)
        data = preview.status()
        if preview.error:
            data["log"] = preview.log[-20000:]
        return data

    @app.get("/preview/{preview_id}")
    def preview_page(preview_id: str, request: Request):
        preview = visible(request, previews.get(preview_id))
        if preview is None or not preview.output.is_file():
            return HTMLResponse(WAITING, headers=_no_store())
        page = preview.output.read_text(encoding="utf-8", errors="replace")
        added = SCROLL + DARK + (ZOOM if preview.kind in ("document", "poster") else "")
        added += LINKS if preview.kind != "c4" else ""
        page = page.replace("</body>", added + "</body>", 1) if "</body>" in page else page + added
        # The page is the user's Markdown made HTML, so it runs in a sandbox of its own, away from this site
        headers = {**_no_store(), "Content-Security-Policy": "sandbox allow-scripts allow-popups allow-modals"}
        return HTMLResponse(page, headers=headers)

    return app


def jobs_python() -> str:
    import sys

    return sys.executable


def _no_store() -> dict:
    return {"Cache-Control": "no-store"}


def _workspace_path(workspace: Workspace, file: str | None, project: Path) -> str | None:
    """A file named in a lint report, relative to the workspace, or None when it is outside it."""
    if not file:
        return None
    path = Path(file)
    if not path.is_absolute():
        path = project / path
    try:
        return workspace.relative(path)
    except ValueError:
        return None
