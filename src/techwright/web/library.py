"""The library: ``/library``, a read-only list of the approved versions of controlled documents and their frozen
files. Drafts stay in the editor. It is behind the same sign-in as the rest, and lists a document only to
people who may read its page.

A document is in the library once it has a release tag (``<number>/v<version>``). Its frozen files are those in
the project's ``releases/<number>/<version>/``, or, for a project on GitHub, the server's copy of what it
attached to the GitHub Release.
"""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, HTMLResponse

from .. import approval, control, freeze
from ..hub.git import git, toplevel
from ..hub.releasing import SERVER_FOLDER
from .people import People
from .workspace import Workspace, WorkspaceError

TAG = re.compile(r"^(.+)/v(\d+\.\d+\.\d+)$")


def numbers(repo: Path) -> list[str]:
    """The document numbers that have a release tag in a repository."""
    out = git(repo, "for-each-ref", "--format=%(refname:strip=2)", "refs/tags/", check=False)
    return sorted({m.group(1) for line in out.splitlines() if (m := TAG.match(line.strip()))})


def frozen_folder(root: Path, project: Path, number: str, version: str) -> Path | None:
    for folder in (freeze.folder_of(project, number, version), root / SERVER_FOLDER / project.name / number / version):
        if (folder / freeze.RECORD).is_file():
            return folder
    return None


def install(app: FastAPI, people: People, workspace: Workspace) -> None:
    static = resources.files("techwright.web") / "static"

    @app.get("/library", response_class=HTMLResponse)
    def library_page():
        return HTMLResponse(static.joinpath("library.html").read_text(encoding="utf-8"),
                            headers={"Cache-Control": "no-store"})  # fmt: skip

    @app.get("/api/library")
    def library(request: Request):
        """Every document with an approved version that the user may read, newest version first."""
        user = request.state.user
        found = []
        for entry in workspace.projects():
            project = workspace.root / entry["name"]
            if toplevel(project) != project.resolve():
                continue
            for number in numbers(project):
                versions = approval.releases(project, number)
                if not versions:
                    continue
                latest = versions[-1]
                page = f"{entry['name']}/{latest.path}" if latest.path else entry["name"]
                if not people.readable(user, page):
                    continue
                current = project / latest.path if latest.path else None
                status = control.read(current).canonical_status if current and current.is_file() else None
                found.append({
                    "project": entry["name"], "number": number, "title": latest.title, "page": page,
                    "status": status if status in control.CLOSED else "Approved",
                    "versions": [_version(workspace.root, project, r) for r in reversed(versions)],
                })  # fmt: skip
        return sorted(found, key=lambda d: (d["project"], _natural(d["number"])))

    @app.get("/api/library/file")
    def library_file(request: Request, project: str = Query(...), number: str = Query(...),
                     version: str = Query(...), name: str = Query(...)):  # fmt: skip
        folder_project = workspace.project_of(project)
        latest = next((r for r in approval.releases(folder_project, number) if r.version == version), None)
        if latest is None:
            raise WorkspaceError("No such release", 404)
        people.need(request, f"{project}/{latest.path}" if latest.path else project)
        folder = frozen_folder(workspace.root, folder_project, number, version)
        record = freeze.read_record(folder) if folder else None
        if record is None or name not in {f["name"] for f in record.get("files", [])} | {freeze.SUMS}:
            raise WorkspaceError("That file is not part of the release", 404)
        return FileResponse(folder / name, filename=name)


def _version(root: Path, project: Path, release: approval.Release) -> dict:
    folder = frozen_folder(root, project, release.number, release.version)
    record = freeze.read_record(folder) if folder else None
    files = []
    for entry in (record or {}).get("files", []):
        files.append({"name": entry["name"], "sha256": entry["sha256"], "size": entry.get("size"),
                      "url": entry.get("url")})  # fmt: skip
    return {**release.public(), "frozen": record is not None, "files": files,
            "sums": bool(folder and (folder / freeze.SUMS).is_file()),
            "release_url": (record or {}).get("release_url")}  # fmt: skip


def _natural(text: str) -> list:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]
