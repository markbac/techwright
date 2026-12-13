"""Document control on the server: review reminders, and document numbers two repositories both use.

Once a day, every project of the workspace whose ``techwright.yml`` sets ``control: light`` or ``controlled`` (at the
top level or for a space) is read. The owner of each page whose ``review_due`` is within :data:`AHEAD` days, or has
passed, is told in the web page and by ntfy (once while the notification is unread). An owner is matched to a user
by login, name or email. A document number that pages of two projects use is told to the admins: each repository's
``doc-numbers.yml`` keeps its own numbers apart, but not from another repository's.
"""

from __future__ import annotations

import datetime
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .. import control
from ..config import CONFIG_NAMES, ConfigError, load_config
from .notify import Notifier
from .store import Store, User

logger = logging.getLogger(__name__)

AHEAD = 14  # days before review_due that the owner is first reminded


@dataclass
class Scan:
    due: list[tuple[str, control.Page]] = field(default_factory=list)  # (project, page) due within AHEAD days
    unowned: list[tuple[str, control.Page]] = field(default_factory=list)  # due, but the owner is no user
    clashes: dict[str, list[str]] = field(default_factory=dict)  # number -> the projects whose pages use it


def scan(root: Path, today: datetime.date | None = None, ahead: int = AHEAD) -> Scan:
    """The controlled pages of every project below ``root`` that are due for review, and numbers in two projects."""
    today = today or datetime.date.today()
    found = Scan()
    numbers: dict[str, set[str]] = {}
    for project in sorted(p for p in Path(root).iterdir() if p.is_dir() and not p.name.startswith(".")):
        config_file = next((project / n for n in CONFIG_NAMES if (project / n).is_file()), None)
        if config_file is None:
            continue
        try:
            config = load_config(config_file)
        except (ConfigError, OSError) as exc:
            logger.debug("%s: not read for document control: %s", config_file, exc)
            continue
        seen: set[Path] = set()
        for folder, level in config.lint.control.items():
            if level == "none":
                continue
            for page in control.pages(folder, skip=config.lint.generated):
                if page.path in seen or control.level_of(page.path, config.lint.control) == "none":
                    continue  # a deeper space may switch control off
                seen.add(page.path)
                if page.number:
                    numbers.setdefault(page.number, set()).add(project.name)
                if page.review_due and page.canonical_status not in control.CLOSED:
                    if page.review_due <= today + datetime.timedelta(days=ahead):
                        found.due.append((project.name, page))
    found.clashes = {number: sorted(projects) for number, projects in sorted(numbers.items()) if len(projects) > 1}
    return found


def owner_of(store: Store, owner: str | None) -> User | None:
    if not owner:
        return None
    wanted = owner.strip().lower()
    return next(
        (u for u in store.users() if wanted in (u.login.lower(), u.name.strip().lower(), u.email.strip().lower())),
        None,
    )


def remind(root: Path, store: Store, notifier: Notifier, today: datetime.date | None = None) -> Scan:
    """Tell owners of the documents due for review, and admins of numbers two projects use."""
    today = today or datetime.date.today()
    found = scan(root, today)
    for project, page in found.due:
        user = owner_of(store, page.owner)
        if user is None:
            found.unowned.append((project, page))
            continue
        relative = page.path.resolve().relative_to(Path(root).resolve()).as_posix()
        late = page.review_due < today
        when = "was due" if late else "is due"
        number = f" ({page.number})" if page.number else ""
        text = f"Review of {page.title}{number} {when} on {page.review_due.isoformat()}"
        notifier.notify(user.id, "review", text, "/#" + relative, once=True)
    admins = [u for u in store.users() if u.admin]
    for number, projects in found.clashes.items():
        text = f"Document number {number} is used in {' and '.join(projects)}: give one of them another number"
        logger.warning(text)
        for admin in admins:
            notifier.notify(admin.id, "register", text, once=True)
    if found.unowned:
        logger.info("%d document(s) due for review have an owner who is not a user", len(found.unowned))
    return found


def daily(root: Path, store: Store, notifier: Notifier, hour: int, stop: threading.Event) -> None:
    """Remind once at start, then every day at ``hour`` (local time), until ``stop`` is set."""
    while True:
        try:
            remind(root, store, notifier)
        except Exception:  # the next day tries again
            logger.exception("The review reminders failed")
        now = datetime.datetime.now()
        due = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if due <= now:
            due += datetime.timedelta(days=1)
        if stop.wait((due - now).total_seconds()):
            return
