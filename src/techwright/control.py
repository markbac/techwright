"""Document control, chosen per space: ``control: none | light | controlled`` in ``techwright.yml``.

``none``
    Personal notes: nothing is checked.
``light``
    Team documents. Every page has an ``owner`` and a ``status`` from :data:`STATUSES`; a ``review_due`` date
    that has passed is reported, and so is a document number that ``doc-numbers.yml`` does not list or that two
    pages use. The ``register`` generator and ``techwright register`` list the documents.
``controlled``
    As ``light``, and a page also needs a ``document_number``, its ``approvers`` and a ``review_due`` date, and a
    ``version`` must be ``MAJOR.MINOR.PATCH``. (Review, approval and frozen releases build on this.)

A page whose front matter says ``control: none`` is left out, such as a space's index. So are the pages that
generators write. The level is set at the top level of ``techwright.yml`` for the project's folder, or under a
space of ``spaces:``; the deepest folder that sets one wins.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .markdown.frontmatter import CONTROL_FIELDS, STATUSES

LEVELS = ("none", "light", "controlled")
CLOSED = ("Superseded", "Withdrawn")  # no longer reviewed, so review_due is not checked
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
NUMBER_KEYS = ("document_number", "document-number", "document_id", "document-id")

__all__ = ["CONTROL_FIELDS", "LEVELS", "STATUSES", "Finding", "Page", "check_page", "level_of", "pages", "read"]


@dataclass(frozen=True)
class Finding:
    line: int
    kind: str  # "field" (a missing or wrong field) or "overdue"
    message: str


@dataclass
class Page:
    """What document control reads from one page's front matter."""

    path: Path
    title: str
    number: str | None
    version: str | None
    status: str | None
    owner: str | None
    approvers: list[str]
    review_due: datetime.date | None
    review_due_text: str | None  # as written, when it is not a date
    applies_to: str | None
    superseded_by: str | None
    places: dict[str, int]
    opted_out: bool

    def overdue(self, today: datetime.date) -> bool:
        return self.review_due is not None and self.review_due < today and self.canonical_status not in CLOSED

    @property
    def canonical_status(self) -> str | None:
        """The status as :data:`STATUSES` spells it, or as written when it is not one of them."""
        if self.status is None:
            return None
        return next((s for s in STATUSES if s.lower() == self.status.lower()), self.status)


def level_of(path: Path, levels: dict[Path, str]) -> str:
    """The control level of a page: that of the deepest folder holding it that sets one, else ``none``."""
    path = Path(path).resolve()
    held = [(folder, level) for folder, level in levels.items() if folder in path.parents]
    return max(held, key=lambda item: len(item[0].parts))[1] if held else "none"


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    return str(value).strip() or None


def _date(value: Any) -> tuple[datetime.date | None, str | None]:
    if isinstance(value, datetime.datetime):
        return value.date(), None
    if isinstance(value, datetime.date):
        return value, None
    text = _text(value)
    if text is None:
        return None, None
    try:
        return datetime.date.fromisoformat(text), None
    except ValueError:
        return None, text


def _people(value: Any) -> list[str]:
    if value is None:
        return []
    items = value if isinstance(value, (list, tuple)) else str(value).split(",")
    return [str(item).strip() for item in items if str(item).strip()]


def read(path: Path, text: str | None = None) -> Page:
    """The control fields of a page. A page with no front matter, or front matter that is not YAML, has none."""
    from . import wiki
    from .lint.structure import front_matter

    path = Path(path)
    if text is None:
        text = path.read_text(encoding="utf-8-sig")
    meta, places = front_matter(text)
    lowered = {str(k).strip().lower(): v for k, v in meta.items()}
    number_key = next((k for k in NUMBER_KEYS if lowered.get(k) is not None), None)
    due, due_text = _date(lowered.get("review_due"))
    title = wiki.read_page(path).title
    return Page(
        path=path, title=_text(lowered.get("title")) or title,
        number=_text(lowered.get(number_key)) if number_key else None,
        version=_text(lowered.get("version")), status=_text(lowered.get("status")),
        owner=_text(lowered.get("owner")), approvers=_people(lowered.get("approvers")),
        review_due=due, review_due_text=due_text, applies_to=_text(lowered.get("applies_to")),
        superseded_by=_text(lowered.get("superseded_by")),
        places={("document_number" if k == number_key else k): v for k, v in places.items()},
        opted_out=str(lowered.get("control", "")).strip().lower() == "none",
    )  # fmt: skip


def check_page(page: Page, level: str, today: datetime.date | None = None) -> list[Finding]:
    """What a page of a space with this control level lacks or gets wrong."""
    if level not in ("light", "controlled") or page.opted_out:
        return []
    today = today or datetime.date.today()
    found: list[Finding] = []

    def at(key: str) -> int:
        return page.places.get(key, 1)

    if not page.owner:
        found.append(Finding(1, "field", f"No owner: under {level} document control a page names its owner"))
    if not page.status:
        found.append(Finding(1, "field", f"No status: set one of {', '.join(STATUSES)}"))
    elif page.canonical_status not in STATUSES:
        found.append(Finding(at("status"), "field", f"Status '{page.status}' is not one of {', '.join(STATUSES)}"))
    if page.review_due_text is not None:
        found.append(
            Finding(at("review_due"), "field", f"review_due '{page.review_due_text}' is not a date (YYYY-MM-DD)")
        )
    elif page.overdue(today):
        days = (today - page.review_due).days
        found.append(Finding(at("review_due"), "overdue",
                             f"Review was due on {page.review_due.isoformat()} ({days} day{'s' * (days != 1)} ago)"))  # fmt: skip
    if level == "controlled":
        if not page.number:
            found.append(Finding(1, "field", "No document_number: a controlled document has one from doc-numbers.yml"))
        if not page.approvers:
            found.append(Finding(1, "field", "No approvers: a controlled document names who may approve it"))
        if page.review_due is None and page.review_due_text is None:
            found.append(Finding(1, "field", "No review_due: a controlled document has a date for its next review"))
        if page.version and not SEMVER.match(page.version):
            found.append(Finding(at("version"), "field",
                                 f"Version '{page.version}' is not MAJOR.MINOR.PATCH, such as 1.2.0"))  # fmt: skip
        if page.canonical_status == "Superseded" and not page.superseded_by:
            found.append(Finding(at("status"), "field", "Superseded, but superseded_by does not say by what"))
    return found


def pages(folder: Path, skip: Iterable[Path] = ()) -> list[Page]:
    """The pages below ``folder`` that document control reads: not those generators write, nor ``control: none``."""
    from . import wiki

    skipped = {Path(p).resolve() for p in skip}
    found = []
    for path in wiki.markdown_files(Path(folder)):
        if path.resolve() in skipped:
            continue
        try:
            page = read(path)
        except (OSError, UnicodeDecodeError):
            continue
        if not page.opted_out:
            found.append(page)
    return found


# --- the register -------------------------------------------------------------------------------


@dataclass
class Problem:
    path: Path | None  # the page, or None for one of doc-numbers.yml itself
    message: str


@dataclass
class RegisterCheck:
    """The numbered pages below a folder, checked against the ``doc-numbers.yml`` of their repository."""

    root: Path  # the folder of doc-numbers.yml, or of the repository when there is none
    register: Any  # techwright.new.Register, or None when there is no doc-numbers.yml
    documents: list[Page]  # pages with a document number, by number
    problems: list[Problem]
    unregistered: list[Page]  # pages whose number doc-numbers.yml does not list


def check_register(folder: Path, skip: Iterable[Path] = ()) -> RegisterCheck:
    """Each numbered page below ``folder`` against the register: numbers missing from it, numbers on two pages, and
    register entries for a Markdown file that is gone or has another number."""
    from . import new

    folder = Path(folder).resolve()
    root = new.find_root(folder)
    register = new.load_register(root) if (root / new.REGISTER).is_file() else None
    documents = sorted((p for p in pages(folder, skip) if p.number), key=lambda p: (_natural(p.number), str(p.path)))
    problems: list[Problem] = []
    if register is None:
        problems.append(Problem(None, f"There is no {new.REGISTER} in {root}: `techwright register --add` makes one"))
    held: dict[str, list[Page]] = {}
    for page in documents:
        held.setdefault(page.number, []).append(page)
    for number, found in held.items():
        if len(found) > 1:
            names = ", ".join(_relative(p.path, root) for p in found)
            problems.append(Problem(found[0].path, f"{number} is used by {len(found)} pages: {names}"))
    listed = {e.number: e for e in (register.entries or [])} if register else {}
    unregistered = [p for p in documents if register is not None and p.number not in listed]
    problems += [Problem(p.path, f"{p.number} is not in {new.REGISTER}") for p in unregistered]
    for number, files in (register.clashes() if register else {}).items():
        problems.append(Problem(None, f"{new.REGISTER} gives {number} to {', '.join(files)}"))
    numbers = {p.path.resolve(): p.number for p in documents}
    for entry in (register.entries or []) if register else []:
        if not entry.file.lower().endswith((".md", ".markdown")):
            continue  # a legacy build file: techwright new checks those
        file = (root / entry.file).resolve()
        if folder != file and folder not in file.parents:
            continue
        if not file.is_file():
            problems.append(Problem(None, f"{new.REGISTER} lists {entry.file} for {entry.number}, which is not there"))
        elif numbers.get(file) not in (None, entry.number):
            problems.append(Problem(file, f"{new.REGISTER} lists it as {entry.number}, its front matter says "
                                          f"{numbers[file]}"))  # fmt: skip
    return RegisterCheck(root, register, documents, problems, unregistered)


def add_to_register(check: RegisterCheck) -> list[Page]:
    """Write the numbers of ``check.unregistered`` into doc-numbers.yml (made when there is none). Returns them."""
    from . import new

    register = check.register or new.Register(check.root / new.REGISTER, "", [])
    pages_added = [p for p in check.documents if check.register is None or p in check.unregistered]
    seen = {e.number for e in register.entries or []}
    added = []
    for page in pages_added:
        if page.number in seen:
            continue
        seen.add(page.number)
        register.entries = [*(register.entries or []),
                            new.Entry(page.number, page.title, _relative(page.path, check.root))]  # fmt: skip
        added.append(page)
    register.save()
    check.register = register
    return added


def _relative(path: Path, root: Path) -> str:
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _natural(text: str) -> list:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]
