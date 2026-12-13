"""The page's Git: changes, Save with message, page history and restore, and projects cloned from a remote."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

import anyio
import yaml
from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from pydantic import BaseModel

from ..hub.changes import SEP, Changes
from ..hub.git import GitError, branch, ensure_repository, git, has_commits, remote_url, toplevel, token_env
from ..hub.live import Live
from ..hub.saving import Saver, history, version
from .jobs import JobManager
from .people import People
from .workspace import Workspace, WorkspaceError

LFS_SIZE = 5 * 1024 * 1024  # an attachment larger than this goes through Git LFS
GIT_URL = re.compile(r"^(https://[\w.@:/~%+-]+|git@[\w.-]+:[\w./~-]+|ssh://[\w.@:/~%+-]+)$")


class ChangeBody(BaseModel):
    project: str
    title: str
    space: str | None = None  # a space id of the project; the project's own when not given


class CommitBody(BaseModel):
    path: str  # a project, a change (project~change) or anything in one
    message: str


class RestoreBody(BaseModel):
    path: str
    commit: str


class SyncBody(BaseModel):
    path: str  # a project, a change or anything in one


STATES = {"A": "added", "M": "modified", "D": "deleted", "R": "renamed", "?": "added", "U": "clash"}


def _details(top: Path, prefix: str) -> dict:
    """The edited files of a worktree (paths below the workspace), its distance from its upstream and its last
    commits."""
    edited = []
    for line in git(top, "status", "--porcelain", "-uall", check=False).splitlines():
        if len(line) < 4:
            continue
        staged, unstaged = line[0], line[1]
        code = staged if staged != " " else unstaged  # "??" is a file Git does not know yet
        path = line[3:].split(" -> ")[-1].strip('"')
        edited.append({"path": f"{prefix}/{path}", "state": STATES.get(code, "modified")})
    ahead = behind = 0
    upstream = git(top, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False).strip() or None
    if upstream:
        counts = git(top, "rev-list", "--left-right", "--count", f"{upstream}...HEAD", check=False).split()
        if len(counts) == 2:
            behind, ahead = int(counts[0]), int(counts[1])
    recent = []
    for line in git(top, "log", "-8", "--format=%h%x1f%an%x1f%at%x1f%s", check=False).splitlines():
        parts = line.split("\x1f")
        if len(parts) == 4:
            recent.append({"commit": parts[0], "author": parts[1], "time": int(parts[2]), "message": parts[3]})
    return {"edited": edited[:200], "ahead": ahead, "behind": behind, "upstream": upstream, "recent": recent}


class CloneBody(BaseModel):
    name: str
    url: str
    sparse: bool = False  # only the folders of the spaces its techwright.yml names, and the files at the top


def install(
    app: FastAPI, people: People, workspace: Workspace, saver: Saver, changes: Changes, jobs: JobManager, live: Live
) -> None:
    def flush(folder: Path) -> None:
        """Write the live documents of a folder to their files, from a request's thread, as before a commit."""
        anyio.from_thread.run(live.flush, folder.resolve())

    def worktree(path: str) -> tuple[Path, str]:
        """The worktree a path is in (a project or a change), and the path below it."""
        top = workspace.project_of(path)
        parts = PurePosixPath(path.replace("\\", "/").strip("/")).parts
        return top, "/".join(parts[1:])

    def git_project(path: str) -> Path:
        top = workspace.project_of(path)
        if toplevel(top) != top.resolve():
            raise WorkspaceError(
                f"{top.name} is not a Git repository of its own yet: it becomes one when a file is saved"
            )
        return top

    @app.get("/api/git")
    def status(request: Request, project: str = Query(...)):
        """A project's or change's Git, for the status bar and the Changes tab: its branch and remote, the files
        edited since the last commit, how far it is ahead of and behind its remote (as last fetched), and its
        recent commits."""
        people.need(request, project)
        top = workspace.project_of(project)
        repo = toplevel(top) == top.resolve() and has_commits(top)
        name = project.split("/", 1)[0].split(SEP, 1)[0]
        found = {
            "repository": repo, "branch": branch(top) if repo else None, "remote": remote_url(top) if repo else None,
            "waiting": saver.waiting(top), "changes": [c.public() for c in changes.list(name)] if repo or SEP in project else [],
            "edited": [], "ahead": 0, "behind": 0, "upstream": None, "recent": [],
        }  # fmt: skip
        if repo:
            found.update(_details(top, workspace.relative(top)))
        return found

    @app.post("/api/sync")
    def sync(body: SyncBody, request: Request):
        """Commit what is waiting, bring in the remote's changes and send this branch's own: Sync in the status bar."""
        people.need(request, body.path, "author")
        top, _ = worktree(body.path)
        if not (toplevel(top) == top.resolve() and has_commits(top)):
            raise WorkspaceError(f"{top.name} has no history yet: it starts with the first save")
        flush(top)
        saver.commit(top)
        if not remote_url(top):
            return {"state": "no remote", "pushed": False}
        try:
            pulled = saver.pull(top)
        except GitError as exc:
            raise WorkspaceError(f"Could not bring in the remote's changes: {exc}", 409) from None
        if pulled == "clash":
            raise WorkspaceError("The remote changed the same lines: it was not merged. See the notifications", 409)
        return {"state": pulled, "pushed": saver.push(top)}

    @app.post("/api/changes")
    def start_change(body: ChangeBody, request: Request):
        project = body.project.split(SEP, 1)[0]
        space = people.spaces.by_id(body.space or project)
        if space is None or space.project != project:
            raise WorkspaceError(f"No space {body.space} in {project}", 404)
        people.need(request, space.folder, "author")
        user = request.state.user
        try:
            change = changes.start(project, space.id.split(":", 1)[-1], body.title, user.name, user.email)
        except GitError as exc:
            raise WorkspaceError(str(exc), 409) from None
        return change.public()

    @app.delete("/api/changes/{name}")
    def close_change(name: str, request: Request):
        project, _, slug = name.partition(SEP)
        people.need(request, project, "author")
        flush(changes.folder(project, slug))
        saver.commit(changes.folder(project, slug))  # nothing typed is lost
        try:
            changes.close(project, slug)
        except GitError as exc:
            raise WorkspaceError(str(exc), 404) from None
        return {"closed": name}

    @app.post("/api/commit")
    def save_with_message(body: CommitBody, request: Request):
        people.need(request, body.path, "author")
        if not body.message.strip():
            raise WorkspaceError("Say what the checkpoint is")
        top, _ = worktree(body.path)
        flush(top)
        sha = saver.commit(top, body.message.strip(), request.state.user)
        if sha is None:
            raise WorkspaceError("It could not be committed: see the notifications", 409)
        return {"commit": sha}

    @app.post("/api/leave")
    def leave(request: Request):
        flush(workspace.root)
        saver.left(request.state.user)
        return {"ok": True}

    @app.get("/api/history")
    def page_history(request: Request, path: str = Query(...)):
        people.need(request, path)
        top, below = worktree(path)
        if not below:
            raise WorkspaceError("Choose a file")
        return history(git_project(path), below) if toplevel(top) == top.resolve() else []

    @app.get("/api/version")
    def page_version(request: Request, path: str = Query(...), commit: str = Query(...)):
        people.need(request, path)
        _, below = worktree(path)
        try:
            text = version(git_project(path), commit, below)
        except GitError as exc:
            raise WorkspaceError(str(exc)) from None
        if text is None:
            raise WorkspaceError("The file was not there then", 404)
        return {"path": path, "commit": commit, "text": text}

    @app.post("/api/restore")
    def restore(body: RestoreBody, request: Request):
        """A file as it was at a commit, saved as a new edit: history is never rewritten."""
        people.need(request, body.path, "author")
        old = page_version(request, body.path, body.commit)["text"]
        full = workspace.write_text(body.path, old)
        top, _ = worktree(body.path)
        saver.edited(top, full, request.state.user)
        return {"path": body.path, "modified": full.stat().st_mtime}

    @app.post("/api/attach")
    def attach(request: Request, page: str = Form(...), file: UploadFile = File(...)):
        """A file pasted or dropped into a page: kept in assets/ beside the page, under a name not yet taken.
        Returns the link to put in the page."""
        folder = PurePosixPath(page.replace("\\", "/")).parent / "assets"
        people.need(request, str(folder), "author")
        stem, suffix = _safe_name(file.filename or "file")
        name = f"{stem}{suffix}"
        for number in range(2, 1000):
            if not workspace.resolve(f"{folder}/{name}").exists():
                break
            name = f"{stem}-{number}{suffix}"
        full = workspace.write_bytes(f"{folder}/{name}", file.file)
        top, below = worktree(str(folder / name))
        written = [full]
        if full.stat().st_size > LFS_SIZE:
            written += _track_with_lfs(top, below, people, request.state.user)
        for path in written:
            saver.edited(top, path, request.state.user)
        return {"path": workspace.relative(full), "link": f"assets/{name}"}

    @app.post("/api/clone")
    def clone(body: CloneBody, request: Request):
        """A project cloned from a Git remote, as a job. A GitHub remote is reached with the user's token."""
        name = body.name.strip()
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$", name):
            raise WorkspaceError("A project name is letters, digits, dots, dashes and underscores")
        if not GIT_URL.match(body.url.strip()):
            raise WorkspaceError("Give an https://, ssh:// or git@ address of a Git repository")
        if workspace.resolve(name).exists():
            raise WorkspaceError(f"{name} already exists", 409)
        user = request.state.user
        command = ["git", "clone", "--progress", *(["--filter=blob:none", "--sparse"] if body.sparse else []),
                   body.url.strip(), name]  # fmt: skip
        target = workspace.root / name

        def done(job) -> None:
            if job.state != "ok":
                return
            if not people.single_user:
                people.store.grant(name, user.id, "admin")
            if body.sparse:
                job.result = {"sparse": sparse(target)}

        env = {"GIT_TERMINAL_PROMPT": "0", **token_env(saver._token(user))}
        job = jobs.start(f"Clone {name}", name, command, workspace.root, after=done, owner=user.id, env=env)
        return job.summary()


def sparse(project: Path) -> list[str]:
    """Check out only the top files and the folders the spaces of its techwright.yml name; all of it when it
    names none. Returns the folders."""
    config = next((project / n for n in ("techwright.yml", "py-doc.yml") if (project / n).is_file()), None)
    try:
        spaces = (yaml.safe_load(config.read_text(encoding="utf-8")) or {}).get("spaces") or {} if config else {}
    except yaml.YAMLError:
        spaces = {}
    folders = sorted({str(s.get("path", "")).strip("/") for s in spaces.values() if isinstance(s, dict)} - {"", "."})
    if folders:
        git(project, "sparse-checkout", "set", *folders)
    else:
        git(project, "sparse-checkout", "disable")
    return folders


def _safe_name(filename: str) -> tuple[str, str]:
    """A file name's stem and suffix, cut to letters, digits, dots, dashes and underscores."""
    name = PurePosixPath(filename.replace("\\", "/")).name
    stem, dot, suffix = name.rpartition(".")
    if not dot:
        stem, suffix = suffix, ""
    clean = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-.")[:60] or "file"
    return clean, ("." + re.sub(r"[^A-Za-z0-9]+", "", suffix)[:10].lower()) if suffix else ""


def _track_with_lfs(top: Path, below: str, people: People, user) -> list[Path]:
    """Track a large file with Git LFS, when it is installed. Returns .gitattributes, which changes."""
    try:
        ensure_repository(top)
        git(top, "lfs", "install", "--local")
        git(top, "lfs", "track", "--filename", below)
    except GitError as exc:
        people.notify(user.id, "save", f"{below} is over 5 MB, and Git LFS could not take it ({exc}). "
                                       "It is committed as an ordinary file")  # fmt: skip
        return []
    return [top / ".gitattributes"]
