"""C4 models in techwright web: their elements and the pages that mention them, what changed in a file's history,
and arranging views in Structurizr Local, shown under the server.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel

from ..hub.index import Index
from .arrange import CORS, SANDBOX, Arranger, project_image
from .people import People
from .workspace import Workspace, WorkspaceError

logger = logging.getLogger(__name__)


class ArrangeBody(BaseModel):
    path: str


def _project(file: Path):
    """The project settings for a file (its runtime and c4 settings), or None when it has no techwright.yml."""
    from ..config import ConfigError, find_config, load_config

    config = find_config(file.parent)
    if config is None:
        return None
    try:
        return load_config(config)
    except ConfigError:
        return None


def runtime_for(file: Path, tools: bool = True):
    """A function giving the container engine for a file's project, connected when first asked. ``tools``: with
    the tool image (structurizr-cli), which is not built here if missing; without, for Local's own image."""
    from ..runtime import RuntimeSettings, connect

    project = _project(file)
    settings = project.runtime if project else RuntimeSettings()
    box: list = []

    def runtime():
        box[:] = box or [connect(settings, build_image=False, tools=tools)]
        return box[0]

    return runtime


def install(app: FastAPI, people: People, workspace: Workspace, index: Index, layout_saved, arranger=None) -> Arranger:
    """``layout_saved(file, user)`` records a layout Structurizr Local saved. Returns the arranger, which the server
    runs (it watches for layouts and stops idle Locals) and closes when it stops."""
    arranger = arranger or Arranger(
        runtime_for(workspace.root / "techwright.yml", tools=False), layout_saved, image=project_image
    )

    def dsl(request: Request, path: str, role: str = "reader") -> Path:
        people.need(request, path, role)
        full = workspace.resolve(path, must_exist=True)
        if full.suffix.lower() not in (".dsl", ".json"):
            raise WorkspaceError("Choose a Structurizr workspace: a .dsl file or workspace.json")
        return full

    # --- elements and the pages that mention them ----------------------------------------------------------

    @app.get("/api/c4/elements")
    def elements(request: Request, path: str = Query(...)):
        """The elements a .dsl file and what it includes define, each with its line and the pages linking to it."""
        from ..c4.dsl import scan

        full = dsl(request, path)
        found = scan(full) if full.suffix.lower() == ".dsl" else None
        if found is None:
            return {"elements": []}
        project = workspace.project_of(path).name
        mentions = index.mentions(project, [d.identifier for d in found.elements if d.identifier])
        shown = []
        for d in found.elements:
            pages = [
                m for m in mentions.get(d.identifier.casefold(), []) if people.readable(request.state.user, m["path"])
            ]
            shown.append({"identifier": d.identifier, "kind": d.kind, "name": d.name, "path": workspace.relative(d.file),
                          "line": d.line, "mentions": pages})  # fmt: skip
        return {"elements": shown}

    # --- what changed in the model ------------------------------------------------------------------------------

    @app.get("/api/c4/diff")
    def model_diff(request: Request, path: str = Query(...), commit: str = Query(...), base: str = Query("")):
        """What changed in the model at ``commit``: against ``base``, else the commit before it that changed the
        workspace's folder. Reading an old version needs the tool container, so it takes a few seconds."""
        from ..c4.diff import diff, previous_commit, workspace_at
        from ..errors import ConversionError, EnvironmentProblem
        from ..c4.model import Workspace as Model

        full = dsl(request, path)
        project = _project(full)
        cache = (project.root if project else full.parent) / ".techwright" / "c4"
        runtime = runtime_for(full)
        try:
            before_commit = base or previous_commit(full, commit)
            after = workspace_at(full, commit, cache, runtime)
            before = workspace_at(full, before_commit, cache, runtime) if before_commit else None
        except EnvironmentProblem as exc:
            raise WorkspaceError(f"Reading the model needs the tool container: {exc}", 503) from None
        except ConversionError as exc:
            raise WorkspaceError(f"The model could not be read at that version: {exc}") from None
        if after is None:
            raise WorkspaceError("The workspace was not there at that version", 404)
        result = diff(before or Model(name=after.name), after)
        return {**result.to_dict(), "base": before_commit, "markdown": result.markdown()}

    # --- arranging views in Structurizr Local ------------------------------------------------------------------

    @app.post("/api/c4/arrange")
    def arrange(body: ArrangeBody, request: Request):
        """Start (or join) Structurizr Local for a workspace. It can take a minute the first time."""
        from ..errors import ConversionError, EnvironmentProblem

        full = dsl(request, body.path, "author")
        try:
            session = arranger.start(full, request.state.user)
        except EnvironmentProblem as exc:
            raise WorkspaceError(f"Arranging views needs the container engine: {exc}", 503) from None
        except ConversionError as exc:
            raise WorkspaceError(str(exc), 502) from None
        return session.public()

    @app.get("/api/c4/arrange")
    def arranging(request: Request, path: str = Query(...)):
        full = dsl(request, path)
        session = arranger.of_file(full)
        return session.public() if session else {"key": None}

    @app.delete("/api/c4/arrange")
    def stop_arranging(request: Request, path: str = Query(...)):
        full = dsl(request, path, "author")
        session = arranger.of_file(full)
        return {"stopped": bool(session) and arranger.stop(session.key)}

    # Local itself, under /c4/<key>/: the key is the session's random token, and the only thing that lets a request
    # through (see arrange.py). Its pages run in a sandbox, away from this site and its sign-in.
    @app.api_route("/c4/{key}/{rest:path}", methods=["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS"])
    async def local(key: str, rest: str, request: Request):
        session = arranger.get(key)
        if session is None:
            return Response("This Structurizr Local has stopped: start arranging again from the editor.", 404,
                            media_type="text/plain", headers=CORS)  # fmt: skip
        if request.method == "OPTIONS":
            return Response(status_code=204, headers=CORS)
        body = await request.body()
        status, headers, data = await run_in_threadpool(
            arranger.forward, session, request.method, rest, request.url.query, dict(request.headers), body
        )
        own = next((v for k, v in headers.items() if k.lower() == "content-security-policy"), "")
        headers = {k: v for k, v in headers.items() if k.lower() != "content-security-policy"}
        policy = f"{own.rstrip('; ')}; {SANDBOX}" if own else SANDBOX  # Local's own policy, and the sandbox
        return Response(data, status, headers={**headers, **CORS, "Content-Security-Policy": policy,
                                               "Cache-Control": "no-store"})  # fmt: skip

    return arranger
