"""Document control on the page: Request review, review comments, what approving a page would do, and Approve."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import anyio
from fastapi import FastAPI, Query, Request
from pydantic import BaseModel

from .. import approval, freeze
from ..hub.approving import approve_in_hub
from ..hub.changes import SEP, Changes
from ..hub.git import GitError, toplevel
from ..review import ReviewError
from ..hub.live import Live
from ..hub.releasing import publish, target
from ..hub.reminders import owner_of
from ..hub.reviewing import Reviews, ReviewFailed
from ..hub.roles import rank
from ..hub.saving import Saver
from .jobs import Job, JobManager
from .people import People
from .workspace import Workspace, WorkspaceError


class ApproveBody(BaseModel):
    path: str
    level: str | None = None
    version: str | None = None
    applies_to: str | None = None
    note: str = ""


class ReleaseBody(BaseModel):
    path: str  # the page, in the project (not a change)
    version: str | None = None


class RequestBody(BaseModel):
    path: str  # the change, or a page of it
    title: str = ""


class CommentBody(BaseModel):
    path: str  # a page of a change
    text: str
    quote: str = ""
    section: str | None = None


class ReplyBody(BaseModel):
    path: str
    comment: str
    text: str


class ResolveBody(BaseModel):
    path: str
    comment: str
    resolved: bool = True


def install(app: FastAPI, people: People, workspace: Workspace, saver: Saver, changes: Changes, live: Live,
            jobs: JobManager | None = None) -> None:  # fmt: skip
    def flush(folder: Path) -> None:
        anyio.from_thread.run(live.flush, folder.resolve())

    reviews = Reviews(saver, people.github, flush)
    app.state.reviews = reviews

    def start_freeze(main: Path, file: str, release: approval.Release, user) -> dict | None:
        """Build the release's frozen files in a job, then publish them (a GitHub Release, or a commit)."""
        if jobs is None:
            return None
        from .app import jobs_python

        on_github = reviews.where(main, user).kind == "github"
        folder = target(workspace.root, main, release, on_github)
        if (folder / freeze.RECORD).exists():
            return None
        command = [jobs_python(), "-m", "techwright", "release", str(main / file), "--version", release.version,
                   "--out", str(folder), "--format-output", "json"]  # fmt: skip

        def done(job: Job) -> None:
            if job.state != "ok":
                people.notify(user.id, "release", f"{release.tag} could not be frozen: see the job's log")
                return
            try:
                job.result = publish(main, folder, release, user, saver, reviews, latest=not _in_source_repo(main))
            except freeze.FreezeError as exc:
                people.notify(user.id, "release", f"{release.tag} was frozen but not published: {exc}")

        job = jobs.start(f"Freeze {release.tag}", main.name, command, main, after=done, owner=user.id)
        return job.summary()

    def split(path: str) -> tuple[str, str | None, str]:
        """(project, change slug or None, the file below the worktree)."""
        parts = PurePosixPath(path.replace("\\", "/").strip("/")).parts
        if len(parts) < 2:
            raise WorkspaceError("Choose a page")
        project, _, slug = parts[0].partition(SEP)
        return project, slug or None, "/".join(parts[1:])

    def in_change(path: str) -> tuple[Path, object, str]:
        """The project folder, the change and the page (below the worktree) of a path in a change."""
        project, slug, file = split(path if "/" in path.strip("/") else path.strip("/") + "/")
        if not slug:
            raise WorkspaceError("Review is of a change: start a change, and ask for review there")
        change = changes.get(project, slug)
        if change is None:
            raise WorkspaceError(f"No change {slug} in {project}", 404)
        return workspace.project_of(project), change, file

    def reviewed(call):
        try:
            return call()
        except (ReviewFailed, ReviewError, GitError) as exc:
            raise WorkspaceError(str(exc), 409) from None

    @app.get("/api/review")
    def review_status(request: Request, path: str = Query(...)):
        """Whether the change of ``path`` is in review, and its comments: those of the page when ``path`` is one."""
        people.need(request, path)
        main, change, file = in_change(path)
        user = request.state.user
        page = file if file and (change.path / file).is_file() else None
        return reviewed(lambda: {**reviews.status(main, change, user), "branch": change.branch,
                                 "comments": reviews.comments(main, change, user, page)})  # fmt: skip

    @app.post("/api/review")
    def request_review(body: RequestBody, request: Request):
        people.need(request, body.path, "author")
        main, change, file = in_change(body.path)
        user = request.state.user
        done = reviewed(lambda: reviews.request(main, change, user, body.title, file or None))
        space = people.spaces.at(body.path)
        for reviewer in people.store.users():
            if reviewer.id != user.id and rank(people.spaces.role(reviewer, space)) >= rank("reviewer"):
                people.notifier.notify(reviewer.id, "review", f"{user.name} asked for review of {change.branch}",
                                       link=f"/#{change.name}/{file}")  # fmt: skip
        return done

    @app.post("/api/review/comment")
    def add_comment(body: CommentBody, request: Request):
        people.need(request, body.path, "reviewer")
        main, change, file = in_change(body.path)
        return reviewed(lambda: reviews.comment(main, change, request.state.user, file, body.text, body.quote,
                                                body.section))  # fmt: skip

    @app.post("/api/review/reply")
    def add_reply(body: ReplyBody, request: Request):
        people.need(request, body.path, "author")
        main, change, _ = in_change(body.path)
        return reviewed(lambda: reviews.reply(main, change, request.state.user, body.comment, body.text))

    @app.post("/api/review/resolve")
    def resolve(body: ResolveBody, request: Request):
        people.need(request, body.path, "author")
        main, change, _ = in_change(body.path)
        return reviewed(lambda: reviews.resolve(main, change, request.state.user, body.comment, body.resolved))

    @app.get("/api/approval")
    def approval_plan(request: Request, path: str = Query(...), level: str | None = None, version: str | None = None):
        """What approving the page would do, and whether this user may."""
        space = people.need(request, path)
        full = workspace.resolve(path, must_exist=True)
        try:
            plan = approval.plan(full, level=level or None, version=version or None)
        except (approval.ApprovalError, GitError) as exc:
            raise WorkspaceError(str(exc)) from None
        _, role = people.role(request.state.user, path)
        found = approval.releases(plan.repo, plan.page.number) if plan.repo and plan.page.number else []
        return {**plan.public(), "space": space.id if space else None, "may_approve": rank(role) >= rank("approver"),
                "releases": [r.public() for r in reversed(found)]}  # fmt: skip

    @app.post("/api/approve")
    def approve(body: ApproveBody, request: Request):
        people.need(request, body.path, "approver")
        user = request.state.user
        project, slug, file = split(body.path)
        main = workspace.project_of(project)
        if toplevel(main) != main.resolve():
            raise WorkspaceError(f"{project} is not a Git repository of its own, so nothing can be tagged in it")
        change = None
        if slug:
            change = changes.get(project, slug)
            if change is None:
                raise WorkspaceError(f"No change {slug} in {project}", 404)
        try:
            done = approve_in_hub(main, file, user, saver, flush, change, body.level or None, body.version or None,
                                  body.applies_to or None, body.note, reviews)  # fmt: skip
        except (approval.ApprovalError, GitError, ReviewFailed) as exc:
            raise WorkspaceError(str(exc), 409) from None
        release = done.release
        page = main / file
        owner = owner_of(people.store, approval.control.read(page).owner) if page.is_file() else None
        if owner is not None and owner.id != user.id:
            people.notifier.notify(owner.id, "approved",
                                   f"{user.name} approved {release.number} version {release.version}",
                                   link=f"/#{project}/{file}")  # fmt: skip
        frozen = start_freeze(main, file, release, user)
        return {**release.public(), "merged": done.merged, "pushed": done.pushed, "page": f"{project}/{file}",
                "freeze": frozen}  # fmt: skip

    @app.post("/api/release")
    def release_again(body: ReleaseBody, request: Request):
        """Freeze a release that is not frozen yet, such as one whose job failed."""
        people.need(request, body.path, "approver")
        if jobs is None:
            raise WorkspaceError("This server does not freeze releases: run techwright release", 409)
        project, slug, file = split(body.path)
        if slug:
            raise WorkspaceError("Releases are of the project's pages, not of a change")
        main = workspace.project_of(project)
        try:
            release = freeze.find_release(main, freeze.page_number(main / file), body.version)
        except freeze.FreezeError as exc:
            raise WorkspaceError(str(exc), 409) from None
        job = start_freeze(main, file, release, request.state.user)
        if job is None:
            raise WorkspaceError(f"{release.tag} is frozen already", 409)
        return job


def _in_source_repo(main: Path) -> bool:
    """Whether the project is a source repository with docs in it: then a document's GitHub Release is not
    marked as the repository's latest (see techwright.hub.source)."""
    from ..hub.source import is_source_repository

    return is_source_repository(main)
