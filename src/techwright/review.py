"""Review comments without a pull request: a review file, ``.reviews/<branch>.yml``, committed in the change's branch.

Each comment is anchored to a page, the path of the section it is about (``Pump > Install``, as ``techwright
diff`` names sections) and the text it quotes, so it is found again after the page is rewrapped or edited
around it. A comment has an author, a time, replies and a resolved flag. The file is removed from the branch
when the change is merged, and stays in the history.

A comment on GitHub (a pull request review comment) is shown the same way: :func:`anchor` places it, from the
line GitHub gives, in a section of the page.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from .analysis.diff import PREAMBLE, sections

FOLDER = ".reviews"
STATES = ("open", "approved", "withdrawn")


class ReviewError(Exception):
    """The review file cannot be read or changed as asked."""


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class Reply:
    author: str
    time: str
    text: str


@dataclass
class Comment:
    id: str
    page: str  # below the repository, with / separators
    section: str  # the section path, "A > B", or (preamble)
    quote: str  # the text it is about; may be empty for the whole section
    author: str
    time: str
    text: str
    resolved: bool = False
    replies: list[Reply] = field(default_factory=list)
    line: int | None = None  # where it is in the page now; worked out, never stored

    def public(self) -> dict:
        return asdict(self)


@dataclass
class Review:
    branch: str
    requested_by: str = ""
    requested: str = ""
    state: str = "open"
    title: str = ""
    comments: list[Comment] = field(default_factory=list)

    def comment(self, comment_id: str) -> Comment:
        found = next((c for c in self.comments if c.id == comment_id), None)
        if found is None:
            raise ReviewError(f"No comment {comment_id}")
        return found

    def open_comments(self) -> list[Comment]:
        return [c for c in self.comments if not c.resolved]

    def public(self) -> dict:
        return {"branch": self.branch, "requested_by": self.requested_by, "requested": self.requested,
                "state": self.state, "title": self.title, "comments": [c.public() for c in self.comments]}  # fmt: skip


def review_path(worktree: Path, branch: str) -> Path:
    """The review file of a branch: ``.reviews/docs/design/pump.yml`` for ``docs/design/pump``."""
    if not branch or ".." in branch.split("/"):
        raise ReviewError(f"Not a branch name: {branch}")
    return Path(worktree) / FOLDER / f"{branch}.yml"


def load(worktree: Path, branch: str) -> Review | None:
    path = review_path(worktree, branch)
    if not path.is_file():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ReviewError(f"{path.name} is not YAML: {exc}") from None
    comments = []
    for raw in data.get("comments") or []:
        replies = [Reply(str(r.get("author", "")), str(r.get("time", "")), str(r.get("text", "")))
                   for r in raw.get("replies") or []]  # fmt: skip
        comments.append(Comment(
            id=str(raw.get("id", "")), page=str(raw.get("page", "")), section=str(raw.get("section", PREAMBLE)),
            quote=str(raw.get("quote") or ""), author=str(raw.get("author", "")), time=str(raw.get("time", "")),
            text=str(raw.get("text", "")), resolved=bool(raw.get("resolved", False)), replies=replies,
        ))  # fmt: skip
    return Review(branch=str(data.get("branch", branch)), requested_by=str(data.get("requested_by", "")),
                  requested=str(data.get("requested", "")), state=str(data.get("state", "open")),
                  title=str(data.get("title", "")), comments=comments)  # fmt: skip


def save(worktree: Path, review: Review) -> Path:
    path = review_path(worktree, review.branch)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"branch": review.branch, "title": review.title, "requested_by": review.requested_by,
            "requested": review.requested, "state": review.state, "comments": []}  # fmt: skip
    for c in review.comments:
        entry = {"id": c.id, "page": c.page, "section": c.section, "quote": c.quote, "author": c.author,
                 "time": c.time, "text": c.text, "resolved": c.resolved}  # fmt: skip
        if c.replies:
            entry["replies"] = [asdict(r) for r in c.replies]
        data["comments"].append(entry)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
    return path


def start(worktree: Path, branch: str, who: str, title: str = "") -> Review:
    """Request review: the branch's review file, made if it is not there, open again if it was closed."""
    review = load(worktree, branch) or Review(branch=branch)
    review.requested_by, review.requested, review.state = who, now(), "open"
    review.title = title or review.title
    save(worktree, review)
    return review


def _next_id(review: Review) -> str:
    numbers = [int(m.group(1)) for c in review.comments if (m := re.match(r"^c(\d+)$", c.id))]
    return f"c{max(numbers, default=0) + 1}"


def add_comment(review: Review, page: str, text: str, who: str, section: str | None = None, quote: str = "",
                page_text: str | None = None) -> Comment:  # fmt: skip
    """A new comment. Without ``section``, the section is the one holding ``quote`` in ``page_text``."""
    if not text.strip():
        raise ReviewError("Say what the comment is")
    quote = " ".join(quote.split())
    if section is None:
        section = section_of(page_text or "", quote) if page_text is not None else PREAMBLE
    comment = Comment(id=_next_id(review), page=page, section=section, quote=quote, author=who, time=now(),
                      text=text.strip())  # fmt: skip
    review.comments.append(comment)
    return comment


def reply(review: Review, comment_id: str, text: str, who: str) -> Reply:
    if not text.strip():
        raise ReviewError("Say what the reply is")
    answer = Reply(who, now(), text.strip())
    review.comment(comment_id).replies.append(answer)
    return answer


def resolve(review: Review, comment_id: str, resolved: bool = True) -> Comment:
    comment = review.comment(comment_id)
    comment.resolved = resolved
    return comment


# --- anchors ---------------------------------------------------------------------------------------


def _collapsed(text: str) -> str:
    return " ".join(text.split())


def section_of(page_text: str, quote: str) -> str:
    """The section that holds ``quote`` (whitespace ignored), else the preamble."""
    wanted = _collapsed(quote)
    if wanted:
        for section in sections(page_text):
            if wanted in section.body or wanted in " ".join(section.path):
                return section.title
    return PREAMBLE


def section_at(page_text: str, line: int) -> str:
    """The section a line (from 1) is in."""
    found = PREAMBLE
    for section in sections(page_text):
        if section.level and section.line <= line:
            found = section.title
    return found


def anchor(page_text: str, section: str, quote: str = "") -> int | None:
    """The line (from 1) a comment belongs at now: the line of its quote in its section, else the section's
    heading, else the quote anywhere in the page. None when neither is there any more."""
    lines = page_text.splitlines()
    found = {s.title: s for s in sections(page_text)}
    wanted = _collapsed(quote)
    target = found.get(section)

    def find(first: int, last: int) -> int | None:
        if not wanted:
            return None
        head = wanted[:60]

        def holds(number: int) -> bool:
            return head in _collapsed(" ".join(lines[number - 1 : number + 3]))

        last = min(last, len(lines))
        for number in range(max(1, first), last + 1):
            if holds(number):  # the quote starts on the last line whose window still holds it
                while number < last and holds(number + 1):
                    number += 1
                return number
        return None

    if target is not None:
        ordered = sorted(found.values(), key=lambda s: s.line)
        after = [s.line for s in ordered if s.line > target.line]
        end = (after[0] - 1) if after else len(lines)
        return find(target.line, end) or (target.line if target.level else find(1, end) or 1)
    return find(1, len(lines))
