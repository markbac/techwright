"""Saving to Git: edits are committed when they go quiet, pushed, and the remote's changes pulled in.

A worktree is a project folder or a change's worktree. Each save records which file changed and who changed
it. When a worktree has had no edits for a while (about two minutes), or someone leaves the page, its edited
files, and only those, are committed. The author is whoever made the most edits; the others are
``Co-authored-by:``. A commit is pushed to the remote with the author's GitHub token, or with the server's own
Git credentials for anyone else. The remote is fetched about every minute, and a worktree with no edits waiting
is fast-forwarded or merged. A merge that clashes is left alone, and the people who edited there are told.
History is never rewritten.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ..analysis.diff import diff_markdown
from .git import (
    GitError, author_env, branch, ensure_repository, git, git_exists, has_commits, remote_url, token_env, toplevel,
)  # fmt: skip
from .github import GitHubApp, GitHubError
from .notify import Notifier
from .store import Store, User

logger = logging.getLogger(__name__)

QUIET = 120  # seconds with no edits before a worktree's edits are committed
POLL = 60  # seconds between fetches of a remote
SERVER = ("techwright", "techwright@localhost")  # who commits what the server does itself, such as a merge
CHECKPOINT = "Techwright-Checkpoint"  # the trailer of a commit made with "Save with message"


@dataclass
class Pending:
    paths: set[str] = field(default_factory=set)  # below the worktree, with / separators
    edits: Counter = field(default_factory=Counter)  # user id: saves
    people: dict[int, User] = field(default_factory=dict)
    last: float = 0.0


class Saver:
    def __init__(self, store: Store, notifier: Notifier, github: GitHubApp | None = None, solo: User | None = None,
                 quiet: float = QUIET, poll: float = POLL) -> None:  # fmt: skip
        self.store, self.notifier, self.github, self.solo = store, notifier, github, solo
        self.quiet, self.poll = quiet, poll
        self.pending: dict[Path, Pending] = {}
        self.polled: dict[Path, float] = {}
        self.outside: dict[Path, bool] = {}  # worktree: whether it is inside another repository
        self.lock = threading.RLock()
        self.repo_locks: dict[Path, threading.Lock] = {}
        self._stop = threading.Event()

    # --- recording edits -----------------------------------------------------------------------------

    def edited(self, worktree: Path, path: Path, user: User) -> None:
        """``user`` changed ``path``, in the worktree ``worktree``: it is committed when the worktree is quiet."""
        worktree = worktree.resolve()
        relative = path.resolve().relative_to(worktree).as_posix()
        if relative.split("/", 1)[0] == ".techwright" or not self._own_history(worktree):
            return  # the server's own files (previews, reports, caches), or a folder inside another repository
        with self.lock:
            entry = self.pending.setdefault(worktree, Pending())
            entry.paths.add(relative)
            entry.edits[user.id] += 1
            entry.people[user.id] = user
            entry.last = time.monotonic()

    def _own_history(self, worktree: Path) -> bool:
        """Whether the worktree is, or can become, a repository of its own. Not one inside another repository:
        that one's history is not this server's to write."""
        if worktree not in self.outside:
            top = toplevel(worktree)
            self.outside[worktree] = top is not None and top != worktree
            if self.outside[worktree]:
                logger.warning("%s is inside the Git repository %s, so its edits are not committed", worktree, top)
        return not self.outside[worktree]

    def waiting(self, worktree: Path) -> list[str]:
        with self.lock:
            entry = self.pending.get(worktree.resolve())
            return sorted(entry.paths) if entry else []

    # --- committing ----------------------------------------------------------------------------------

    def _repo_lock(self, worktree: Path) -> threading.Lock:
        with self.lock:
            return self.repo_locks.setdefault(worktree, threading.Lock())

    def commit(self, worktree: Path, message: str | None = None, user: User | None = None) -> str | None:
        """Commit the worktree's edits now. With a message, a checkpoint, made even with nothing new.
        Returns the commit's hash, or None when there was nothing to commit."""
        worktree = worktree.resolve()
        with self.lock:
            entry = self.pending.pop(worktree, None) or Pending()
        if not entry.paths and message is None:
            return None
        if user is not None and user.id not in entry.people:
            entry.people[user.id], entry.edits[user.id] = user, 0
        with self._repo_lock(worktree):
            try:
                done = self._commit(worktree, entry, message)
            except GitError as exc:
                with self.lock:  # keep the edits, to try again
                    self.pending.setdefault(worktree, Pending()).paths |= entry.paths
                self._tell(entry.people.values(), "save", f"Could not commit in {worktree.name}: {exc}")
                return None
        if done:
            self.push(worktree, entry)
        return done

    def _commit(self, worktree: Path, entry: Pending, message: str | None) -> str | None:
        ensure_repository(worktree)
        people = sorted(entry.people.values(), key=lambda u: -entry.edits[u.id]) or [self.solo]
        first = None
        if not has_commits(worktree):  # a new repository starts with the project's other files as they are
            git(worktree, "add", "-A", "--", ".", *(f":(exclude,literal){path}" for path in entry.paths))
            git(worktree, "commit", "-q", "--allow-empty", "-m", "The project's files as they were",
                env=author_env(people[0].name, people[0].email))  # fmt: skip
            first = git(worktree, "rev-parse", "HEAD").strip()
        if entry.paths:
            git(worktree, "add", "-A", "--", *sorted(entry.paths))
        staged = git(worktree, "diff", "--cached", "--name-only").split()
        if not staged and message is None:
            return first
        author, others = people[0], people[1:]
        lines = [message or _summary(staged)]
        trailers = [f"Co-authored-by: {u.name} <{u.email}>" for u in others]
        if message:
            trailers.append(f"{CHECKPOINT}: yes")
        if trailers:
            lines += ["", *trailers]
        args = ["commit", "-q", "-m", "\n".join(lines)] + (["--allow-empty"] if message else [])
        git(worktree, *args, env=author_env(author.name, author.email))
        return git(worktree, "rev-parse", "HEAD").strip()

    def left(self, user: User) -> None:
        """Someone left the page: commit what they edited now."""
        with self.lock:
            worktrees = [w for w, entry in self.pending.items() if user.id in entry.people]
        for worktree in worktrees:
            self.commit(worktree)

    # --- the remote ----------------------------------------------------------------------------------

    def _token(self, user: User | None) -> str | None:
        """The user's GitHub token, renewed when it has expired; None for anyone without one."""
        if user is None or not user.id:
            return None
        saved = self.store.token(user.id)
        if not saved:
            return None
        if saved["expires"] and saved["expires"] < time.time() + 60 and saved["refresh"] and self.github:
            try:
                fresh = self.github.refresh(saved["refresh"])
            except GitHubError as exc:
                logger.warning("The GitHub token of %s could not be renewed: %s", user.login, exc)
                return None
            self.store.save_token(user.id, fresh["access"], fresh["refresh"], fresh["expires"])
            return fresh["access"]
        return saved["access"]

    def _any_token(self) -> str | None:
        """Some GitHub user's token, to fetch with."""
        for saved in self.store.tokens():
            token = self._token(self.store.user(saved["user_id"]))
            if token:
                return token
        return None

    def push(self, worktree: Path, entry: Pending | None = None) -> bool:
        if not remote_url(worktree):
            return False
        people = sorted((entry.people.values() if entry else []), key=lambda u: -entry.edits[u.id]) if entry else []
        author = people[0] if people else None
        name = branch(worktree)
        try:
            git(worktree, "push", "-q", "-u", "origin", f"HEAD:refs/heads/{name}", env=token_env(self._token(author)))
            return True
        except GitError as exc:
            self._tell(people, "push", f"Could not push {name} of {worktree.name}: {exc}")
            return False

    def push_ref(self, worktree: Path, ref: str, user: User | None = None) -> bool:
        """Push one ref, such as a release tag, with the user's GitHub token. False when there is no remote."""
        if not remote_url(worktree):
            return False
        try:
            git(worktree, "push", "-q", "origin", ref, env=token_env(self._token(user)))
            return True
        except GitError as exc:
            self._tell([user] if user else [], "push", f"Could not push {ref} of {worktree.name}: {exc}")
            return False

    def pull(self, worktree: Path) -> str:
        """Bring the remote's changes into the worktree: "up to date", "fast-forward", "merged", "clash",
        "waiting" (edits not committed yet) or "no remote"."""
        worktree = worktree.resolve()
        if not remote_url(worktree) or not has_commits(worktree):
            return "no remote"
        with self._repo_lock(worktree):
            git(worktree, "fetch", "-q", "origin", env=token_env(self._any_token()))
            if self.waiting(worktree) or git(worktree, "status", "--porcelain", "--untracked-files=no").strip():
                return "waiting"
            upstream = git(worktree, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False).strip()
            if not upstream:
                return "no remote"
            behind, ahead = (
                int(n) for n in git(worktree, "rev-list", "--left-right", "--count", f"{upstream}...HEAD").split()
            )
            if not behind:
                return "up to date"
            if not ahead:
                git(worktree, "merge", "-q", "--ff-only", upstream)
                return "fast-forward"
            identity = author_env(
                *((self.solo.name, self.solo.email) if self.solo else SERVER)
            )  # a merge is the server's
            git(worktree, "merge", "-q", "--no-edit", upstream, env=identity, check=False)
            if git(worktree, "diff", "--name-only", "--diff-filter=U").strip():
                git(worktree, "merge", "--abort", check=False)
                return "clash"
        self.push(worktree)
        return "merged"

    # --- the background loop -------------------------------------------------------------------------

    def due(self, worktree: Path) -> None:
        """Pull the worktree at the next tick, as when a webhook says its branch was pushed."""
        self.polled.pop(worktree.resolve(), None)

    def tick(self, worktrees: list[Path]) -> None:
        """Commit the worktrees that have gone quiet, and pull the ones not pulled lately."""
        now = time.monotonic()
        with self.lock:
            quiet = [w for w, entry in self.pending.items() if now - entry.last >= self.quiet]
        for worktree in quiet:
            self.commit(worktree)
        for worktree in worktrees:
            worktree = worktree.resolve()
            if now - self.polled.get(worktree, -self.poll) < self.poll:
                continue
            self.polled[worktree] = now
            try:
                if self.pull(worktree) == "clash":
                    self._clash(worktree)
            except GitError as exc:
                logger.warning("Could not bring in the remote's changes to %s: %s", worktree, exc)

    def _clash(self, worktree: Path) -> None:
        recent = git(worktree, "log", "-20", "--format=%ae").split()
        people = [u for u in self.store.users() if u.email in recent or u.admin]
        self._tell(people, "clash", f"{worktree.name} changed elsewhere in a way that clashes with the edits here. "
                                    "Its files are as they were here; merge the branches with Git")  # fmt: skip

    def run(self, worktrees, every: float = 15) -> None:
        """Tick every few seconds until stopped. ``worktrees()`` lists the worktrees to pull."""
        while not self._stop.wait(every):
            try:
                self.tick(worktrees())
            except Exception:  # the loop must outlive any one bad repository
                logger.exception("Saving to Git failed")

    def stop(self) -> None:
        self._stop.set()

    def _tell(self, people, kind: str, text: str) -> None:
        for user in people:
            if user and user.id:
                self.notifier.notify(user.id, kind, text, once=True)
        logger.warning("%s", text)


def _summary(paths: list[str]) -> str:
    names = [Path(p).name for p in paths]
    if len(names) == 1:
        return f"Edit {names[0]}"
    return f"Edit {names[0]} and {len(names) - 1} more"


# --- page history ------------------------------------------------------------------------------------


def history(worktree: Path, path: str, limit: int = 100) -> list[dict]:
    """The commits that changed a file, newest first, each with the file's path then and, for Markdown, the
    sections it changed."""
    if not has_commits(worktree):
        return []
    fmt = "%x1e%H%x1f%an%x1f%ae%x1f%at%x1f%s%x1f%(trailers:key=" + CHECKPOINT + ",valueonly)"
    out = git(worktree, "log", f"-{limit}", "--follow", f"--format={fmt}", "--name-only", "--", path)
    entries = []
    for record in filter(str.strip, out.split("\x1e")):
        head, *names = [line for line in record.split("\n") if line.strip()]
        commit, name, email, when, subject, checkpoint = head.split("\x1f")
        entries.append({"commit": commit, "author": name, "email": email, "time": int(when), "message": subject,
                        "checkpoint": bool(checkpoint.strip()), "path": names[-1] if names else path})  # fmt: skip
    for index, entry in enumerate(entries):  # each version against the one before it
        older = entries[index + 1] if index + 1 < len(entries) else None
        if path.endswith((".md", ".markdown")):
            new = version(worktree, entry["commit"], entry["path"]) or ""
            old = version(worktree, older["commit"], older["path"]) or "" if older else ""
            entry["sections"] = [change.as_dict() for change in diff_markdown(old, new)]
        else:
            entry["sections"] = []
    return entries


def version(worktree: Path, commit: str, path: str) -> str | None:
    """A file's text at a commit, or None when it was not there."""
    if not commit.isalnum():
        raise GitError("Not a commit")
    if not git_exists(worktree, f"{commit}:{path}"):
        return None
    return git(worktree, "show", f"{commit}:{path}")
