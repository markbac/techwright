"""GitHub's webhooks, through an optional relay, in place of waiting for the next poll.

The server is reached on the home network or a VPN only, so GitHub cannot call it, and it polls each remote
about every minute (decision 4). Where a relay forwards GitHub's webhook path, and only that path, to the server
(such as a Cloudflare Tunnel with one public hostname for ``/hooks/github``), a push is brought in at once. Each
delivery is checked against the webhook's secret (``X-Hub-Signature-256``); one that does not match is refused.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable, Iterable
from pathlib import Path

from .github import repository
from .git import GitError, branch

PATH = "/hooks/github"


def signed(secret: str, body: bytes, signature: str | None) -> bool:
    """Whether a delivery's ``X-Hub-Signature-256`` is the HMAC of its body with the secret."""
    if not secret or not signature or not signature.startswith("sha256="):
        return False
    wanted = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(wanted, signature)


def pushed(event: str, payload: dict, worktrees: Iterable[Path],
           where: Callable[[Path], tuple[str, str] | None] = repository) -> list[Path]:  # fmt: skip
    """The worktrees a push event is for: those whose remote is the pushed repository and whose branch was pushed."""
    if event != "push":
        return []
    ref = str(payload.get("ref", ""))
    name = str((payload.get("repository") or {}).get("full_name", "")).lower()
    if not ref.startswith("refs/heads/") or not name:
        return []
    found = []
    for worktree in worktrees:
        remote = where(worktree)
        if not remote or f"{remote[0]}/{remote[1]}".lower() != name:
            continue
        try:
            if branch(worktree) == ref.removeprefix("refs/heads/"):
                found.append(worktree)
        except GitError:  # a repository with no commit yet
            continue
    return found
