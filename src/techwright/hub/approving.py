"""Approve in the hub: a page of a change is merged into the project's branch, then approved and tagged there.

Approving is one step for the approver. Where the page is in a change (its own branch and worktree), the
change's edits are committed and the branch is squash-merged into the project's branch (normally main), as
decision 6 has PRs squash-merge. A merge that clashes is undone and refused. The page is then approved on the
project's branch (:func:`techwright.approval.approve`), and the branch and the release tag are pushed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .. import approval
from .changes import Change
from .git import GitError, author_env, branch, git
from .github import GitHubError
from .reviewing import Reviews
from .saving import Saver
from .source import is_source_repository, outside_docs
from .store import User


@dataclass
class Approved:
    release: approval.Release
    merged: str | None  # the change's branch, when it was merged first
    pushed: bool
    pull: dict | None = None  # the change's pull request on GitHub, merged there


def merge_change(main: Path, change: Change, user: User) -> bool:
    """Squash-merge the change's branch into the project's branch. False when it brought nothing new."""
    try:
        git(main, "merge", "--squash", "-q", change.branch)
    except GitError as exc:
        git(main, "reset", "-q", "--merge", check=False)
        raise approval.ApprovalError(
            f"{change.branch} clashes with {branch(main)}: settle the clash in the change first ({exc})"
        ) from None
    if not git(main, "diff", "--cached", "--name-only").strip():
        return False
    message = f"{change.slug.replace('-', ' ').capitalize()} (change {change.branch})"
    git(main, "commit", "-q", "-m", message, env=author_env(user.name, user.email))
    return True


def merge_on_github(main: Path, change: Change, pull: dict, user: User, reviews: Reviews) -> None:
    """Squash-merge a change's pull request on GitHub. In a source repository, only one that touches nothing but
    the spaces' folders, and as the App where it has its key, so a ruleset that names the App as a bypass actor
    lets it through."""
    place = reviews.where(main, user)
    github, number = reviews.github, pull["number"]
    token = place.token
    try:
        if is_source_repository(main):
            outside = outside_docs(main, github.pull_files(place.token, place.owner, place.repo, number))
            if outside:
                shown = ", ".join(outside[:5]) + (" …" if len(outside) > 5 else "")
                raise approval.ApprovalError(
                    f"Pull request #{number} changes files outside the docs folders ({shown}), so Approve does not "
                    "merge it: it follows the repository's own rules"
                )
            if github.app_id and github.private_key:
                token = github.installation_token(place.owner, place.repo)
        github.merge_pull(token, place.owner, place.repo, number,
                          f"{change.slug.replace('-', ' ').capitalize()} (#{number})")  # fmt: skip
    except GitHubError as exc:
        hint = (" In a repository whose branch needs reviews, add the techwright GitHub App to the ruleset's "
                "bypass list and give the server the App's id and key.") if "405" in str(exc) else ""  # fmt: skip
        raise approval.ApprovalError(f"GitHub did not merge pull request #{number}: {exc}.{hint}") from None


def approve_in_hub(
    main: Path,
    file: str,
    user: User,
    saver: Saver,
    flush: Callable[[Path], None],
    change: Change | None = None,
    level: str | None = None,
    version: str | None = None,
    applies_to: str | None = None,
    note: str = "",
    reviews: Reviews | None = None,
) -> Approved:
    """Approve the page ``file`` (below the project folder ``main``), merging ``change`` into the project first:
    on GitHub its pull request is squash-merged there, else the branch is squash-merged here."""
    merged, pull = None, None
    if change is not None:
        flush(change.path)
        saver.commit(change.path)
        ahead = approval.plan(change.path / file, level=level, version=version, applies_to=applies_to)
        if ahead.problems:  # refused before anything is merged
            raise approval.ApprovalError("; ".join(ahead.problems))
        if reviews is not None:
            pull = reviews.close_for_merge(main, change, user)
    flush(main)
    saver.commit(main)
    if pull is not None:
        merge_on_github(main, change, pull, user, reviews)
        if saver.pull(main) not in ("fast-forward", "merged", "up to date"):
            raise approval.ApprovalError(
                f"Pull request {pull['number']} is merged, but {branch(main)} here could not take it"
            )
        merged = change.branch
    with saver._repo_lock(main.resolve()):
        if change is not None and pull is None and merge_change(main, change, user):
            merged = change.branch
        plan = approval.plan(main / file, level=level, version=version, applies_to=applies_to)
        release = approval.approve(plan, user.name, user.email, note)
    pushed = saver.push(main)
    if pushed:
        saver.push_ref(main, f"refs/tags/{release.tag}", user)
    if pull is not None:
        place = reviews.where(main, user)
        record = (f"Approved in techwright by {user.name}: {release.number} version {release.version}, "
                  f"tag `{release.tag}`" + (f", applies to {release.applies_to}" if release.applies_to else "") + ".")  # fmt: skip
        try:
            reviews.github.comment_on_pull(place.token, place.owner, place.repo, pull["number"], record)
        except GitHubError:
            pass  # the tag is the record; the comment is a copy
    return Approved(release, merged, pushed, pull)
