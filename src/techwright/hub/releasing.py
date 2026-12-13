"""Frozen releases in the hub: built in a job after Approve, then published.

Where the project is on GitHub (and the approver signed in with GitHub), the frozen files are built into the
server's own folder, ``.techwright/releases/<project>/<number>/<version>/``, and attached to a GitHub Release of
the tag; ``release.json`` there keeps each file's download address. Elsewhere they are built into the project's
``releases/<number>/<version>/`` and committed, authored by the approver, and pushed.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from .. import approval, freeze
from .git import GitError, author_env, git
from .github import GitHubError
from .reviewing import Reviews
from .saving import Saver
from .store import User

logger = logging.getLogger(__name__)
SERVER_FOLDER = Path(".techwright") / "releases"


def target(root: Path, main: Path, release: approval.Release, on_github: bool) -> Path:
    """Where a release's frozen files are built."""
    if on_github:
        return Path(root) / SERVER_FOLDER / main.name / release.number / release.version
    return freeze.folder_of(main, release.number, release.version)


def publish(main: Path, folder: Path, release: approval.Release, user: User, saver: Saver, reviews: Reviews,
            latest: bool = True) -> dict:  # fmt: skip
    """Publish a frozen folder: a GitHub Release with the files attached, else a commit of the folder."""
    record = freeze.read_record(folder)
    if record is None:
        raise freeze.FreezeError(f"{folder} has not been frozen")
    place = reviews.where(main, user)
    if place.kind == "github":
        title = record.get("subject", "").removeprefix("Approve ") or f"{release.number} v{release.version}"
        lines = [f"Approved by {release.approver} on {release.date}."]
        if release.applies_to:
            lines.append(f"Applies to {release.applies_to}.")
        lines += ["", "SHA-256:", "", "```", (folder / freeze.SUMS).read_text(encoding="utf-8").strip(), "```"]
        try:
            made = reviews.github.create_release(place.token, place.owner, place.repo, release.tag, title,
                                                 "\n".join(lines), latest)  # fmt: skip
            for entry in record["files"]:
                entry["url"] = reviews.github.upload_asset(place.token, made["upload_url"], folder / entry["name"])
            reviews.github.upload_asset(place.token, made["upload_url"], folder / freeze.SUMS, "text/plain")
        except GitHubError as exc:
            raise freeze.FreezeError(f"GitHub did not take the release: {exc}") from None
        record["release_url"] = made["url"]
        (folder / freeze.RECORD).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        return {"kind": "github", "url": made["url"], "files": record["files"]}
    below = folder.resolve().relative_to(main.resolve()).as_posix()
    with saver._repo_lock(main.resolve()):
        try:
            git(main, "add", "--", below)
            git(main, "commit", "-q", "-m", f"Release {release.number} v{release.version}: the frozen files", "--",
                below, env=author_env(user.name, user.email))  # fmt: skip
        except GitError as exc:
            raise freeze.FreezeError(str(exc)) from None
    saver.push(main)
    return {"kind": "folder", "folder": below, "files": record["files"]}
