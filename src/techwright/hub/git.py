"""Git for the server: a project is one repository, and its pages are committed, pushed and pulled.

Every call is ``git -C folder ...`` with prompts turned off, so a missing credential fails at once rather than
waiting for someone to type a password on the server.
"""

from __future__ import annotations

import base64
import os
import subprocess
from pathlib import Path

TIMEOUT = 300


class GitError(Exception):
    """Git failed; the message is its own."""


def git(folder: Path, *args: str, env: dict | None = None, check: bool = True, timeout: float = TIMEOUT) -> str:
    """Run git in ``folder`` and return what it printed."""
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", **(env or {})}
    try:
        done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=environment, timeout=timeout)  # fmt: skip
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitError(f"git {args[0]}: {exc}") from exc
    if check and done.returncode != 0:
        raise GitError((done.stderr or done.stdout).strip() or f"git {args[0]} failed ({done.returncode})")
    return done.stdout


def git_exists(folder: Path, revision: str) -> bool:
    """Whether a revision, or a file at one (``commit:path``), exists."""
    try:
        return subprocess.run(["git", "-C", str(folder), "cat-file", "-e", revision], capture_output=True,
                              timeout=TIMEOUT).returncode == 0  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return False


def toplevel(folder: Path) -> Path | None:
    """The top folder of the repository ``folder`` is in, or None."""
    out = git(folder, "rev-parse", "--show-toplevel", check=False).strip()
    return Path(out).resolve() if out else None


def ensure_repository(folder: Path) -> None:
    """Make ``folder`` a repository of its own, unless it is one. A folder inside another repository is refused,
    as its history belongs to that repository."""
    top = toplevel(folder)
    if top == folder.resolve():
        return
    if top is not None:
        raise GitError(f"{folder.name} is inside the Git repository {top}, so it has no history of its own here")
    git(folder, "init", "-q", "-b", "main")
    # Outputs and the server's own files stay out, without a .gitignore the project did not ask for
    (folder / ".git" / "info").mkdir(parents=True, exist_ok=True)
    (folder / ".git" / "info" / "exclude").write_text("build/\nout/\n.techwright/\n.structurizr/\n", encoding="utf-8")


def exclude(folder: Path, pattern: str) -> None:
    """Keep ``pattern`` out of the repository of ``folder`` in ``.git/info/exclude``, if it is not there already."""
    top = toplevel(folder)
    if top is None:
        return
    common = Path(git(top, "rev-parse", "--git-common-dir").strip())
    target = (common if common.is_absolute() else top / common) / "info" / "exclude"
    have = target.read_text(encoding="utf-8").splitlines() if target.is_file() else []
    if pattern not in have:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join([*have, pattern]) + "\n", encoding="utf-8")


def remote_url(folder: Path) -> str | None:
    return git(folder, "remote", "get-url", "origin", check=False).strip() or None


def branch(folder: Path) -> str:
    return git(folder, "rev-parse", "--abbrev-ref", "HEAD").strip()


def has_commits(folder: Path) -> bool:
    return bool(git(folder, "rev-parse", "--verify", "-q", "HEAD", check=False).strip())


def token_env(token: str | None) -> dict:
    """Settings that send a GitHub token with every request of one git command, without writing it anywhere."""
    if not token:
        return {}
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}"}  # fmt: skip


def author_env(name: str, email: str) -> dict:
    return {
        "GIT_AUTHOR_NAME": name,
        "GIT_AUTHOR_EMAIL": email,
        "GIT_COMMITTER_NAME": name,
        "GIT_COMMITTER_EMAIL": email,
    }
