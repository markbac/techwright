"""Review in the hub: "Request review" on a change, and comments shown against the sections of its pages.

Where the project's remote is on GitHub, the server's GitHub App is set up and the user signed in with GitHub,
a review is the change's pull request, and its comments are the pull request's review comments. Otherwise the
review is a file in the change's branch, ``.reviews/<branch>.yml`` (:mod:`techwright.review`). Both are given to
the page the same way: each comment with its page, section, the line it is at now, replies and resolved.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .. import review as rf
from ..analysis.diff import PREAMBLE
from .changes import Change
from .git import GitError, author_env, branch, git
from .github import GitHubApp, GitHubError, repository
from .saving import Saver
from .store import User


class ReviewFailed(Exception):
    """The review could not be read or changed; the message says why."""


@dataclass
class Where:
    """Where a change's review is: a pull request on GitHub, or the review file."""

    kind: str  # "github" or "file"
    owner: str | None = None
    repo: str | None = None
    token: str | None = None


def who(user: User) -> str:
    return f"{user.name} <{user.email}>"


class Reviews:
    def __init__(self, saver: Saver, github: GitHubApp | None, flush: Callable[[Path], None] | None = None) -> None:
        self.saver, self.github = saver, github
        self.flush = flush or (lambda folder: None)
        self.lock = threading.Lock()
        self.pulls: dict[str, int] = {}  # branch: its pull request's number, once found

    def where(self, main: Path, user: User | None) -> Where:
        found = repository(main)
        token = self.saver._token(user) if (found and self.github) else None
        if found and token:
            return Where("github", found[0], found[1], token)
        return Where("file")

    def _pull(self, place: Where, change: Change) -> dict | None:
        try:
            return self.github.find_pull(place.token, place.owner, place.repo, change.branch)
        except GitHubError as exc:
            raise ReviewFailed(str(exc)) from None

    # --- request ------------------------------------------------------------------------------------

    def request(self, main: Path, change: Change, user: User, title: str = "", page: str | None = None) -> dict:
        """Ask for review of a change. ``page`` (below the worktree), if given, gets ``status: In review``."""
        from .. import approval, control

        self.flush(change.path)
        if page:
            target = change.path / page
            if target.is_file() and control.read(target).status is not None:
                text = target.read_text(encoding="utf-8-sig")
                target.write_bytes(approval.set_fields(text, {"status": "In review"}).encode("utf-8"))
                self.saver.edited(change.path, target, user)
        title = title.strip() or change.slug.replace("-", " ").capitalize()
        place = self.where(main, user)
        if place.kind == "github":
            self.saver.commit(change.path, f"Request review: {title}", user)
            base = branch(main)
            try:
                pull = self.github.open_pull(place.token, place.owner, place.repo, change.branch, base, title,
                                             f"Review of the change {change.branch}, asked for in techwright by {user.name}.")  # fmt: skip
            except GitHubError as exc:
                raise ReviewFailed(str(exc)) from None
            self.pulls[change.branch] = pull["number"]
            return {"kind": "github", "number": pull["number"], "url": pull["url"], "branch": change.branch}
        with self.lock:
            made = rf.start(change.path, change.branch, who(user), title)
            self.saver.edited(change.path, rf.review_path(change.path, change.branch), user)
        self.saver.commit(change.path, f"Request review: {title}", user)
        return {"kind": "file", "branch": change.branch, "file": f"{rf.FOLDER}/{change.branch}.yml",
                "state": made.state}  # fmt: skip

    # --- reading --------------------------------------------------------------------------------------

    def status(self, main: Path, change: Change, user: User | None) -> dict:
        place = self.where(main, user)
        if place.kind == "github":
            pull = self._pull(place, change)
            return {"kind": "github", "requested": pull is not None, "number": pull and pull["number"],
                    "url": pull and pull["url"]}  # fmt: skip
        found = rf.load(change.path, change.branch)
        return {"kind": "file", "requested": found is not None and found.state == "open",
                "requested_by": found.requested_by if found else None}  # fmt: skip

    def comments(self, main: Path, change: Change, user: User | None, page: str | None = None) -> list[dict]:
        """The comments of a change, of one page if ``page`` is given, each placed at its line in the page now."""
        place = self.where(main, user)
        texts: dict[str, str] = {}

        def text_of(name: str) -> str:
            if name not in texts:
                path = change.path / name
                texts[name] = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
            return texts[name]

        out = []
        if place.kind == "github":
            pull = self._pull(place, change)
            if pull is None:
                return []
            try:
                found = self.github.pull_comments(place.token, place.owner, place.repo, pull["number"])
            except GitHubError as exc:
                raise ReviewFailed(str(exc)) from None
            replies: dict[int, list] = {}
            for c in found:
                if c["reply_to"]:
                    replies.setdefault(c["reply_to"], []).append(
                        {"author": c["author"], "time": c["time"], "text": c["text"]}
                    )
            for c in found:
                if c["reply_to"] or (page and c["path"] != page):
                    continue
                text = text_of(c["path"]) if c["path"] else ""
                section = rf.section_at(text, c["line"]) if c["line"] else PREAMBLE
                out.append({"id": str(c["id"]), "page": c["path"], "section": section, "quote": "", "author": c["author"],
                            "time": c["time"], "text": c["text"], "resolved": c["resolved"],
                            "replies": replies.get(c["id"], []), "line": c["line"]})  # fmt: skip
            return out
        found = rf.load(change.path, change.branch)
        for c in found.comments if found else []:
            if page and c.page != page:
                continue
            c.line = rf.anchor(text_of(c.page), c.section, c.quote)
            out.append(c.public())
        return out

    # --- writing --------------------------------------------------------------------------------------

    def _edit_file(self, change: Change, user: User, edit: Callable[[rf.Review], object]) -> object:
        with self.lock:
            found = rf.load(change.path, change.branch)
            if found is None:
                raise ReviewFailed("Request review first: the change has no review yet")
            result = edit(found)
            path = rf.save(change.path, found)
        self.saver.edited(change.path, path, user)
        return result

    def comment(self, main: Path, change: Change, user: User, page: str, text: str, quote: str = "",
                section: str | None = None) -> dict:  # fmt: skip
        page_path = change.path / page
        page_text = page_path.read_text(encoding="utf-8-sig") if page_path.is_file() else ""
        place = self.where(main, user)
        if place.kind == "github":
            pull = self._pull(place, change)
            if pull is None:
                raise ReviewFailed("Request review first: the change has no pull request yet")
            self.flush(change.path)
            self.saver.commit(change.path)  # GitHub comments on what it has
            section = section or rf.section_of(page_text, quote)
            line = rf.anchor(page_text, section, quote)
            head = git(change.path, "rev-parse", "HEAD").strip()
            body = text.strip() if not quote else f"> {' '.join(quote.split())}\n\n{text.strip()}"
            try:
                made = self.github.add_pull_comment(place.token, place.owner, place.repo, pull["number"], head, page,
                                                    line, body)  # fmt: skip
            except GitHubError as exc:
                raise ReviewFailed(str(exc)) from None
            return {"id": str(made), "page": page, "section": section, "line": line}
        made = self._edit_file(
            change, user, lambda r: rf.add_comment(r, page, text, who(user), section, quote, page_text)
        )
        made.line = rf.anchor(page_text, made.section, made.quote)
        return made.public()

    def reply(self, main: Path, change: Change, user: User, comment: str, text: str) -> dict:
        place = self.where(main, user)
        if place.kind == "github":
            pull = self._pull(place, change)
            if pull is None:
                raise ReviewFailed("The change has no pull request")
            try:
                made = self.github.reply_pull_comment(place.token, place.owner, place.repo, pull["number"],
                                                      int(comment), text.strip())  # fmt: skip
            except (GitHubError, ValueError) as exc:
                raise ReviewFailed(str(exc)) from None
            return {"id": str(made)}
        answer = self._edit_file(change, user, lambda r: rf.reply(r, comment, text, who(user)))
        return {"author": answer.author, "time": answer.time, "text": answer.text}

    def resolve(self, main: Path, change: Change, user: User, comment: str, resolved: bool = True) -> dict:
        place = self.where(main, user)
        if place.kind == "github":
            pull = self._pull(place, change)
            if pull is None:
                raise ReviewFailed("The change has no pull request")
            try:
                self.github.resolve_thread(place.token, place.owner, place.repo, pull["number"], int(comment), resolved)
            except (GitHubError, ValueError) as exc:
                raise ReviewFailed(str(exc)) from None
            return {"id": comment, "resolved": resolved}
        self._edit_file(change, user, lambda r: rf.resolve(r, comment, resolved))
        return {"id": comment, "resolved": resolved}

    # --- at approval ----------------------------------------------------------------------------------

    def close_for_merge(self, main: Path, change: Change, user: User) -> dict | None:
        """Before a change is merged: its review file, if it has one, is removed from the branch (it stays in the
        history). On GitHub the change's pull request is returned, so the approval can merge it there. None where
        there is no pull request."""
        path = rf.review_path(change.path, change.branch)
        if path.is_file():
            with self.lock:
                self.flush(change.path)
                self.saver.commit(change.path)
                try:
                    git(change.path, "rm", "-q", "-r", "--", rf.FOLDER)
                    git(change.path, "commit", "-q", "-m", "Review done: the review file stays in the history",
                        env=author_env(user.name, user.email))  # fmt: skip
                except GitError as exc:
                    raise ReviewFailed(str(exc)) from None
            self.saver.push(change.path)
        place = self.where(main, user)
        return self._pull(place, change) if place.kind == "github" else None
