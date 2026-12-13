"""Approving a controlled document: its next version, suggested from ``techwright diff``, and a release tag.

A release of a document is an annotated Git tag ``<document_number>/v<MAJOR.MINOR.PATCH>`` on the commit that
approves it. The tag's message carries trailers: who approved it, the page's path, the code version the page
describes (``applies_to``) and the level of the bump. Everything else (the revision history, the library) is
read back from those tags, so nobody keeps a list by hand.

The level of the bump is suggested by comparing the page with its last release, section by section:

``major``
    a section removed, renamed or moved;
``minor``
    a section added, or a section whose text changed by more than wording;
``patch``
    wording only: every changed section changed by at most a quarter of its words, and at most
    :data:`WORDING_WORDS` words.

The approver confirms or changes it. A ``version`` set by hand in the front matter, higher than the last
release, wins over the suggestion. The first release is the front matter's version when it is
``MAJOR.MINOR.PATCH``, else ``1.0.0``.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import control
from .analysis.diff import SectionChange, diff_markdown
from .hub.git import GitError, author_env, git, toplevel

BUMPS = ("patch", "minor", "major")
FIRST = "1.0.0"
WORDING_WORDS = 50  # a changed section with more words changed than this is more than wording
WORDING_SHARE = 0.25  # ... and so is one with more than this share of its words changed
CODE_TAG = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
TRAILER = re.compile(r"^([A-Za-z][A-Za-z-]*):\s*(.*)$")
APPROVED_BY, PATH, APPLIES_TO, LEVEL = "Approved-by", "Path", "Applies-to", "Level"


class ApprovalError(Exception):
    """The page cannot be approved as asked; the message says why."""


def parse_version(text: str | None) -> tuple[int, int, int] | None:
    if not text or not control.SEMVER.match(str(text).strip()):
        return None
    major, minor, patch = (int(part) for part in str(text).strip().split("."))
    return major, minor, patch


def bump(version: str, level: str) -> str:
    """``version`` raised by ``level``: patch, minor or major."""
    parts = parse_version(version)
    if parts is None:
        raise ApprovalError(f"{version} is not a version MAJOR.MINOR.PATCH")
    major, minor, patch = parts
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    if level == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ApprovalError(f"The level is one of {', '.join(BUMPS)}, not {level}")


def tag_name(number: str, version: str) -> str:
    return f"{number}/v{version}"


# --- suggesting the level ------------------------------------------------------------------------


def _section_words(change: SectionChange) -> int:
    texts = [s.body for s in (change.old, change.new) if s is not None]
    return max((len(t.split()) for t in texts), default=0)


def is_wording(change: SectionChange) -> bool:
    """Whether a changed section changed by wording only."""
    if change.kind != "changed" or (change.old and change.new and change.old.level != change.new.level):
        return False
    changed = max(change.words_added, change.words_removed)
    return changed <= WORDING_WORDS and changed <= max(1, _section_words(change)) * WORDING_SHARE


def suggest(old_text: str, new_text: str) -> tuple[str, list[SectionChange], list[str]]:
    """The level a page's changes call for, the section changes, and the reasons, one per change that sets it."""
    changes = diff_markdown(old_text, new_text)
    major = [c for c in changes if c.kind in ("removed", "renamed", "moved")]
    if major:
        return "major", changes, [c.describe() for c in major]
    minor = [c for c in changes if c.kind == "added" or (c.kind == "changed" and not is_wording(c))]
    if minor:
        return "minor", changes, [c.describe() for c in minor]
    reasons = [c.describe() for c in changes] or ["No section changed: front matter or layout only"]
    return "patch", changes, reasons


# --- releases, from the tags ---------------------------------------------------------------------


@dataclass
class Release:
    number: str
    version: str
    tag: str
    commit: str
    date: str  # YYYY-MM-DD
    approver: str  # "Name <email>", or the tagger when the tag has no trailer
    path: str | None  # the page, below the repository, when it was approved
    applies_to: str | None
    level: str | None
    subject: str = ""

    def public(self) -> dict:
        return {"number": self.number, "version": self.version, "tag": self.tag, "commit": self.commit,
                "date": self.date, "approver": self.approver, "path": self.path, "applies_to": self.applies_to,
                "level": self.level, "subject": self.subject}  # fmt: skip

    @property
    def title(self) -> str:
        """The page's title when it was approved, from the subject "Approve N vX: Title"."""
        return self.subject.split(": ", 1)[1] if ": " in self.subject else self.number


def _trailers(message: str) -> dict[str, str]:
    found = {}
    for line in message.splitlines():
        match = TRAILER.match(line.strip())
        if match:
            found.setdefault(match.group(1).lower(), match.group(2).strip())
    return found


def releases(repo: Path, number: str) -> list[Release]:
    """The releases of document ``number`` in the repository ``repo``, oldest version first."""
    fmt = "%(refname:strip=2)%1f%(objectname)%1f%(*objectname)%1f%(creatordate:short)%1f%(taggername) %(taggeremail)%1f%(contents)%1e"
    out = git(repo, "for-each-ref", f"--format={fmt}", f"refs/tags/{number}/", check=False)
    found = []
    for record in out.split("\x1e"):
        fields = record.strip("\n").split("\x1f")
        if len(fields) != 6:
            continue
        tag, obj, peeled, date, tagger, message = fields
        version = tag.removeprefix(f"{number}/v")
        if tag == version or parse_version(version) is None:
            continue
        trailers = _trailers(message)
        found.append(Release(
            number=number, version=version, tag=tag, commit=peeled or obj, date=date,
            approver=trailers.get(APPROVED_BY.lower()) or tagger.strip(), path=trailers.get(PATH.lower()),
            applies_to=trailers.get(APPLIES_TO.lower()), level=trailers.get(LEVEL.lower()),
            subject=message.strip().splitlines()[0] if message.strip() else "",
        ))  # fmt: skip
    return sorted(found, key=lambda r: parse_version(r.version))


def code_version(repo: Path) -> str | None:
    """The latest code tag reachable from HEAD, ``v1.2.3`` or ``1.2.3``: the code a document describes by default.
    Document tags (``number/v…``) are not code tags."""
    tags = git(repo, "tag", "--merged", "HEAD", "--list", check=False).split()
    code = [(tuple(int(g) for g in m.groups()), t) for t in tags if "/" not in t and (m := CODE_TAG.match(t))]
    return max(code)[1] if code else None


def text_at(repo: Path, revision: str, path: str) -> str | None:
    """A file's text at a revision, or None when the revision has no such file."""
    try:
        return git(repo, "show", f"{revision}:{path}")
    except GitError:
        return None


# --- planning and approving ----------------------------------------------------------------------


@dataclass
class Plan:
    """What approving a page would do: the version, how it was chosen, and what stops it."""

    page: control.Page
    repo: Path | None
    file: str  # the page below the repository, with / separators
    last: Release | None
    suggested: str | None  # the level the changes call for; None for a first release
    level: str | None  # the level used
    version: str
    how: str  # first, suggested, chosen, front matter, given
    applies_to: str | None
    changes: list[SectionChange] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def tag(self) -> str:
        return tag_name(self.page.number or "?", self.version)

    def public(self) -> dict:
        return {
            "path": self.file, "number": self.page.number, "title": self.page.title,
            "status": self.page.canonical_status, "last": self.last.public() if self.last else None,
            "suggested": self.suggested, "level": self.level, "version": self.version, "how": self.how,
            "tag": self.tag, "applies_to": self.applies_to, "reasons": self.reasons,
            "changes": [c.as_dict() for c in self.changes], "problems": self.problems,
        }  # fmt: skip


def plan(path: Path, level: str | None = None, version: str | None = None, applies_to: str | None = None,
         text: str | None = None) -> Plan:  # fmt: skip
    """What approving the page at ``path`` would do. ``level`` or ``version`` overrides the suggestion."""
    path = Path(path).resolve()
    if level is not None and level not in BUMPS:
        raise ApprovalError(f"The level is one of {', '.join(BUMPS)}, not {level}")
    if version is not None and parse_version(version) is None:
        raise ApprovalError(f"{version} is not a version MAJOR.MINOR.PATCH")
    text = path.read_text(encoding="utf-8-sig") if text is None else text
    page = control.read(path, text)
    repo = toplevel(path.parent)
    file = path.relative_to(repo).as_posix() if repo else path.name
    problems: list[str] = []
    if repo is None:
        problems.append(f"{path.name} is not in a Git repository, so it cannot be tagged")
    if not page.number:
        problems.append("The page has no document_number: give it one from doc-numbers.yml")
    if page.canonical_status in control.CLOSED:
        problems.append(f"The page is {page.canonical_status}: it is not approved again")

    found = releases(repo, page.number) if repo and page.number else []
    last = found[-1] if found else None
    suggested, changes, reasons, old = None, [], [], ""
    hand = parse_version(page.version)
    if last is None:
        how, chosen = ("front matter", page.version) if hand else ("first", FIRST)
        if level:
            reasons.append("A first release: the level is not used")
    else:
        old = text_at(repo, last.tag, last.path or file) or text_at(repo, last.tag, file) or ""
        suggested, changes, reasons = suggest(old, text)
        if hand and hand > parse_version(last.version):
            how, chosen = "front matter", page.version
        else:
            how, chosen = (
                ("chosen", bump(last.version, level)) if level else ("suggested", bump(last.version, suggested))
            )
    if last is not None and not changes and _body(old) == _body(text):
        problems.append(f"Nothing has changed since version {last.version}")
    if version is not None:
        how, chosen = "given", version
    if last is not None and parse_version(chosen) <= parse_version(last.version):
        problems.append(f"Version {chosen} is not higher than the last release, {last.version}")
    if page.number and repo:
        if not _ref_ok(repo, tag_name(page.number, chosen)):
            problems.append(f"{page.number} cannot be part of a Git tag name: give the page a plainer number")
        elif git(
            repo, "rev-parse", "-q", "--verify", f"refs/tags/{tag_name(page.number, chosen)}", check=False
        ).strip():
            problems.append(f"The tag {tag_name(page.number, chosen)} is there already")
    applies = applies_to or page.applies_to or (code_version(repo) if repo else None)
    used = level if (level and last is not None and how == "chosen") else (suggested if how == "suggested" else None)
    return Plan(page=page, repo=repo, file=file, last=last, suggested=suggested, level=used, version=chosen,
                how=how, applies_to=applies, changes=changes, reasons=reasons, problems=problems)  # fmt: skip


def _body(text: str) -> str:
    """A page's text without its front matter, whitespace collapsed."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        end = next((i for i in range(1, len(lines)) if _FENCE.match(lines[i])), 0)
        lines = lines[end + 1 :]
    return " ".join(" ".join(lines).split())


def _ref_ok(repo: Path, tag: str) -> bool:
    try:
        git(repo, "check-ref-format", f"refs/tags/{tag}")
        return True
    except GitError:
        return False


def approve(plan: Plan, name: str, email: str, note: str = "", today: datetime.date | None = None) -> Release:
    """Approve the page as ``plan`` says: set its ``version`` and ``status: Approved``, commit the page alone,
    and tag the commit. ``name`` and ``email`` are the approver's; they author the commit and the tag."""
    if plan.problems:
        raise ApprovalError("; ".join(plan.problems))
    path, repo, number = plan.page.path, plan.repo, plan.page.number
    text = path.read_text(encoding="utf-8-sig")
    path.write_bytes(set_fields(text, {"version": plan.version, "status": "Approved"}).encode("utf-8"))
    who = f"{name} <{email}>"
    trailers = [f"{APPROVED_BY}: {who}", f"{PATH}: {plan.file}"]
    if plan.applies_to:
        trailers.append(f"{APPLIES_TO}: {plan.applies_to}")
    if plan.level:
        trailers.append(f"{LEVEL}: {plan.level}")
    subject = f"Approve {number} v{plan.version}: {plan.page.title}"
    message = "\n".join([subject, "", *([note.strip(), ""] if note.strip() else []), *trailers])
    env = author_env(name, email)
    git(repo, "add", "--", plan.file)
    git(repo, "commit", "-q", "--allow-empty", "-m", message, "--", plan.file, env=env)
    tag = tag_name(number, plan.version)
    git(repo, "tag", "-a", tag, "-m", message, env=env)
    commit = git(repo, "rev-parse", "HEAD").strip()
    date = (today or datetime.date.today()).isoformat()
    return Release(number=number, version=plan.version, tag=tag, commit=commit, date=date, approver=who,
                   path=plan.file, applies_to=plan.applies_to, level=plan.level, subject=subject)  # fmt: skip


# --- front matter ---------------------------------------------------------------------------------

_FENCE = re.compile(r"^(---|\.\.\.)[ \t]*$")


def _scalar(value: str) -> str:
    """A YAML scalar that reads back as the text ``value``."""
    import json

    import yaml

    try:
        plain = yaml.safe_load(value) == value and "#" not in value and ": " not in value
    except yaml.YAMLError:
        plain = False
    return value if plain and value.strip() == value and value else json.dumps(value)


def set_fields(text: str, fields: dict[str, str]) -> str:
    """``text`` with these top-level front matter fields set, each in place where it is, else added at the end
    of the front matter. Other lines are kept as they are. A page with no front matter gets one."""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        head = [f"{key}: {_scalar(value)}" for key, value in fields.items()]
        return newline.join(["---", *head, "---", *lines]) + (
            newline if text.endswith(("\n", "\r")) or not text else ""
        )
    end = next((i for i in range(1, len(lines)) if _FENCE.match(lines[i])), None)
    if end is None:
        raise ApprovalError("The page's front matter has no closing ---")
    body = lines[1:end]
    for key, value in fields.items():
        pattern = re.compile(rf"^{re.escape(key)}\s*:", re.IGNORECASE)
        at = next((i for i, line in enumerate(body) if pattern.match(line)), None)
        line = f"{key}: {_scalar(value)}"
        if at is None:
            body.append(line)
            continue
        stop = at + 1
        while stop < len(body) and body[stop].startswith((" ", "\t", "-")):
            stop += 1  # the rest of a value written over several lines
        body[at:stop] = [line]
    out = newline.join(["---", *body, *lines[end:]])
    return out + newline if text.endswith(("\n", "\r")) else out
