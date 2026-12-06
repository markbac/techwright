"""Queries: a ```` ```query ```` fence becomes a table of the pages or tasks it asks for, in every output.

The language is small, parsed here, and runs no code::

    pages where type = "how-to" and status != "Approved" order by review_due
    show title, owner, status, review_due

    tasks where not done and due < today+7 order by due

``pages`` are the Markdown pages of the space the page with the query is in (not those of a space inside it) (``from "folder"`` limits them to a
folder, relative to that page), and ``tasks`` the lines ``- [ ] text`` of those pages, with ``due:YYYY-MM-DD``.

A page's fields are its front matter, and ``title``, ``path`` (below the space, without ``.md``), ``name`` (the
file name without ``.md``) and ``folder``. A task's are ``text``, ``done``, ``due``, ``page`` (its page's title),
``path`` and ``line``.

``where`` takes ``=``, ``!=``, ``<``, ``<=``, ``>``, ``>=``, ``contains`` (a word in a text, or an item of a list),
``in [a, b]``, ``and``, ``or``, ``not`` and brackets; a field alone is true when it has a value. Values are
``"text"``, numbers, dates (``2027-01-31``), ``today``, ``today+7`` and ``today-30`` (days), ``true`` and ``false``;
a field is named on the left of a comparison, and on its right a word without quotes is text (``status = draft``).
Text compares without regard to case. A field a page does not have equals nothing, so ``status != "Approved"``
includes pages with no status. ``order by`` takes fields, each ``asc`` (the default) or ``desc``, with pages that
lack the field last; ``limit N`` keeps the first N; ``show`` names the columns (by default ``title``, or ``text,
due, page`` for tasks). A ``title``, ``page`` or ``path`` column links to the page.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .directives import Fence

LANGUAGE = "query"
SOURCES = ("pages", "tasks")
DEFAULT_SHOW = {"pages": ["title"], "tasks": ["text", "due", "page"]}
LINKED = ("title", "page", "path")

_TOKEN = re.compile(
    r"""\s*(?:
        (?P<string>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
      | (?P<date>\d{4}-\d{2}-\d{2})(?![\w-])
      | (?P<number>-?\d+(?:\.\d+)?)(?![\w.-])
      | (?P<op><=|>=|!=|=|<|>|\(|\)|\[|\]|,|[+-])
      | (?P<word>[A-Za-z_][\w.-]*)
    )""",
    re.VERBOSE,
)
_KEYWORDS = {"from", "where", "order", "by", "asc", "desc", "limit", "show", "and", "or", "not", "in", "contains"}
_TASK = re.compile(r"^\s*[-*+]\s+\[(?P<mark>[ xX])\]\s+(?P<text>.+?)\s*$")
_DUE = re.compile(r"\s*\bdue:(?P<date>\d{4}-\d{2}-\d{2})\b")
_OPEN = re.compile(r"^(?P<indent> {0,3})(?P<fence>`{3,}|~{3,})\s*\{?\.?query\}?\s*$")


class QueryError(ValueError):
    """A query that cannot be read. The message says where and why."""


# --- the parsed query ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Value:
    kind: str  # field, text, number, date, today, bool, list
    value: Any = None


@dataclass(frozen=True)
class Condition:
    op: str  # and, or, not, truth, =, !=, <, <=, >, >=, contains, in
    parts: tuple = ()


@dataclass
class Query:
    source: str
    folder: str | None = None
    where: Condition | None = None
    order: list[tuple[str, bool]] = field(default_factory=list)  # (field, descending)
    limit: int | None = None
    show: list[str] = field(default_factory=list)

    @property
    def columns(self) -> list[str]:
        return self.show or DEFAULT_SHOW[self.source]


def _tokens(text: str) -> list[tuple[str, str]]:
    found, at = [], 0
    text = text.rstrip()
    while at < len(text):
        match = _TOKEN.match(text, at)
        if not match or match.end() == at:
            near = text[at:].strip()[:20]
            raise QueryError(f"cannot read the query at '{near}'")
        kind = match.lastgroup
        value = match.group(kind)
        if kind == "word" and value.lower() in _KEYWORDS:
            kind, value = "keyword", value.lower()
        found.append((kind, value))
        at = match.end()
    return found


class _Parser:
    def __init__(self, text: str) -> None:
        self.tokens = _tokens(text)
        self.at = 0

    def peek(self, kind: str | None = None, value: str | None = None) -> bool:
        if self.at >= len(self.tokens):
            return False
        got_kind, got = self.tokens[self.at]
        return (kind is None or got_kind == kind) and (value is None or got == value)

    def take(self, kind: str | None = None, value: str | None = None, what: str = "") -> str:
        if not self.peek(kind, value):
            near = self.tokens[self.at][1] if self.at < len(self.tokens) else "the end"
            raise QueryError(f"expected {what or value or kind} but found '{near}'")
        self.at += 1
        return self.tokens[self.at - 1][1]

    def parse(self) -> Query:
        source = self.take("word", what="pages or tasks").lower()
        if source not in SOURCES:
            raise QueryError(f"a query starts with pages or tasks, not '{source}'")
        query = Query(source)
        if self.peek("keyword", "from"):
            self.take()
            query.folder = _unquote(self.take("string", what="a folder in quotes"))
        if self.peek("keyword", "where"):
            self.take()
            query.where = self.condition()
        if self.peek("keyword", "order"):
            self.take()
            self.take("keyword", "by")
            while True:
                name = self.take("word", what="a field to order by")
                descending = False
                if self.peek("keyword", "asc") or self.peek("keyword", "desc"):
                    descending = self.take() == "desc"
                query.order.append((name, descending))
                if not self.peek("op", ","):
                    break
                self.take()
        if self.peek("keyword", "limit"):
            self.take()
            number = self.take("number", what="a number after limit")
            if not number.isdigit():
                raise QueryError(f"limit takes a whole number, not {number}")
            query.limit = int(number)
        if self.peek("keyword", "show"):
            self.take()
            query.show.append(self.take("word", what="a field to show"))
            while self.peek("op", ","):
                self.take()
                query.show.append(self.take("word", what="a field to show"))
        if self.at < len(self.tokens):
            raise QueryError(f"did not expect '{self.tokens[self.at][1]}' here")
        return query

    def condition(self) -> Condition:
        parts = [self.conjunction()]
        while self.peek("keyword", "or"):
            self.take()
            parts.append(self.conjunction())
        return parts[0] if len(parts) == 1 else Condition("or", tuple(parts))

    def conjunction(self) -> Condition:
        parts = [self.negation()]
        while self.peek("keyword", "and"):
            self.take()
            parts.append(self.negation())
        return parts[0] if len(parts) == 1 else Condition("and", tuple(parts))

    def negation(self) -> Condition:
        if self.peek("keyword", "not"):
            self.take()
            return Condition("not", (self.negation(),))
        if self.peek("op", "("):
            self.take()
            inner = self.condition()
            self.take("op", ")")
            return inner
        left = self.value()
        for op in ("=", "!=", "<", "<=", ">", ">="):
            if self.peek("op", op):
                self.take()
                return Condition(op, (left, self.value()))
        if self.peek("keyword", "contains"):
            self.take()
            return Condition("contains", (left, self.value()))
        if self.peek("keyword", "in"):
            self.take()
            return Condition("in", (left, self.list()))
        return Condition("truth", (left,))

    def list(self) -> Value:
        self.take("op", "[", what="[ to start a list")
        items = [] if self.peek("op", "]") else [self.value()]
        while self.peek("op", ","):
            self.take()
            items.append(self.value())
        self.take("op", "]", what="] to end the list")
        return Value("list", tuple(items))

    def value(self) -> Value:
        if self.peek("string"):
            return Value("text", _unquote(self.take()))
        if self.peek("date"):
            return Value("date", datetime.date.fromisoformat(self.take()))
        if self.peek("number"):
            raw = self.take()
            return Value("number", float(raw) if "." in raw else int(raw))
        word = self.take("word", what="a field or a value")
        if word.lower() == "today":
            days = 0
            if self.peek("op", "+") or self.peek("op", "-"):
                sign = 1 if self.take() == "+" else -1
                days = sign * int(self.take("number", what="a number of days"))
            return Value("today", days)
        if word.lower() in ("true", "false"):
            return Value("bool", word.lower() == "true")
        return Value("field", word)


def _unquote(text: str) -> str:
    return re.sub(r"\\(.)", r"\1", text[1:-1])


def parse(text: str) -> Query:
    """A query from its text. Raises :class:`QueryError`."""
    text = " ".join(line.split("#", 1)[0] if line.lstrip().startswith("#") else line for line in text.splitlines())
    if not text.strip():
        raise QueryError("the query is empty: start it with pages or tasks")
    return _Parser(text).parse()


# --- what a query reads ----------------------------------------------------------------------------------------


def _space(file: Path) -> tuple[Path, list[Path]]:
    """The space of a file, and the spaces inside it, whose pages are theirs and not its own."""
    from .wiki import Resolver

    resolver = Resolver.for_file(file)
    space = resolver.scope(file)
    return space, [folder for folder in resolver.spaces.values() if space in folder.parents]


def _pages(folder: Path, space: Path, inner: list[Path] = ()) -> Iterator[dict]:
    from .lint.structure import front_matter
    from .wiki import markdown_files, read_page

    for path in markdown_files(folder):
        if any(other in path.parents for other in inner):
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        meta, _ = front_matter(text)
        relative = path.relative_to(space).with_suffix("").as_posix()
        record = {key: value for key, value in meta.items() if isinstance(key, str)}
        record.update(title=read_page(path).title, path=relative, name=path.stem,
                      folder=path.parent.relative_to(space).as_posix())  # fmt: skip
        record["_file"], record["_text"] = path, text
        yield record


def _tasks(pages: list[dict]) -> Iterator[dict]:
    for page in pages:
        fence = Fence()
        for number, line in enumerate(page["_text"].splitlines(), 1):
            if fence.inside(line):
                continue
            found = _TASK.match(line)
            if not found:
                continue
            due = _DUE.search(found["text"])
            yield {
                "text": _DUE.sub("", found["text"]).strip(),
                "done": found["mark"] != " ",
                "due": datetime.date.fromisoformat(due["date"]) if due else None,
                "page": page["title"], "path": page["path"], "line": number, "_file": page["_file"],
            }  # fmt: skip


def run(query: Query, file: Path, today: datetime.date | None = None) -> list[dict]:
    """The records a query finds, for a query in ``file``."""
    file = Path(file).resolve()
    space, inner = _space(file)
    folder = space
    if query.folder is not None:
        folder = (file.parent / query.folder).resolve()
        if not folder.is_dir():
            raise QueryError(f'from "{query.folder}": there is no such folder beside {file.name}')
        if folder != space and space not in folder.parents:
            raise QueryError(f'from "{query.folder}": the folder is outside the space')
    pages = [p for p in _pages(folder, space, inner) if p["_file"] != file]
    records = list(_tasks(pages)) if query.source == "tasks" else pages
    today = today or datetime.date.today()
    if query.where is not None:
        records = [r for r in records if _holds(query.where, r, today)]
    for name, descending in reversed(query.order):
        present = [r for r in records if _get(r, name) not in (None, "")]
        missing = [r for r in records if _get(r, name) in (None, "")]
        present.sort(key=lambda r: _sortable(_get(r, name)), reverse=descending)
        records = present + missing
    if not query.order:
        records.sort(key=lambda r: (str(r.get("path", "")), r.get("line", 0)))
    return records[: query.limit] if query.limit is not None else records


def _get(record: dict, name: str) -> Any:
    if name in record:
        return record[name]
    lowered = {k.lower(): v for k, v in record.items() if isinstance(k, str)}
    return lowered.get(name.lower())


def _sortable(value: Any) -> tuple:
    if isinstance(value, bool):
        return (0, int(value), "")
    if isinstance(value, (int, float)):
        return (0, value, "")
    if isinstance(value, datetime.datetime):
        return (1, value.date().toordinal(), "")
    if isinstance(value, datetime.date):
        return (1, value.toordinal(), "")
    return (2, 0, str(value).casefold())


def _resolve(value: Value, record: dict, today: datetime.date, *, words: bool = False) -> Any:
    """The value in a record; with ``words``, a word without quotes is that text and not a field."""
    if value.kind == "field":
        return value.value if words else _get(record, value.value)
    if value.kind == "today":
        return today + datetime.timedelta(days=value.value)
    if value.kind == "list":
        return [_resolve(item, record, today, words=words) for item in value.value]
    return value.value


def _alike(left: Any, right: Any) -> tuple[Any, Any] | None:
    """The two values made comparable, or None when they cannot be."""
    if isinstance(left, datetime.datetime):
        left = left.date()
    if isinstance(right, datetime.datetime):
        right = right.date()
    for a, b, swap in ((left, right, False), (right, left, True)):
        if isinstance(a, datetime.date) and isinstance(b, str):
            try:
                b = datetime.date.fromisoformat(b.strip())
            except ValueError:
                return None
            return (b, a) if swap else (a, b)
        if isinstance(a, (int, float)) and not isinstance(a, bool) and isinstance(b, str):
            try:
                b = float(b)
            except ValueError:
                return None
            return (b, a) if swap else (a, b)
    if isinstance(left, str) and isinstance(right, str):
        return left.casefold(), right.casefold()
    if isinstance(left, bool) or isinstance(right, bool):
        return (left, right) if isinstance(left, bool) and isinstance(right, bool) else None
    if type(left) is type(right) or (isinstance(left, (int, float)) and isinstance(right, (int, float))):
        return left, right
    return None


def _equal(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None
    pair = _alike(left, right)
    return pair is not None and pair[0] == pair[1]


def _holds(condition: Condition, record: dict, today: datetime.date) -> bool:
    op = condition.op
    if op == "and":
        return all(_holds(part, record, today) for part in condition.parts)
    if op == "or":
        return any(_holds(part, record, today) for part in condition.parts)
    if op == "not":
        return not _holds(condition.parts[0], record, today)
    left = _resolve(condition.parts[0], record, today)
    if op == "truth":
        return left not in (None, "", [], False, 0)
    right = _resolve(condition.parts[1], record, today, words=True)
    if op == "=":
        return any(_equal(item, right) for item in left) if isinstance(left, list) else _equal(left, right)
    if op == "!=":
        return not (any(_equal(item, right) for item in left) if isinstance(left, list) else _equal(left, right))
    if op == "in":
        return any(_equal(left, item) for item in right)
    if op == "contains":
        if isinstance(left, list):
            return any(_equal(item, right) for item in left)
        return left is not None and right is not None and str(right).casefold() in str(left).casefold()
    if left is None or right is None:
        return False
    pair = _alike(left, right)
    if pair is None:
        return False
    a, b = pair
    return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


# --- the table ------------------------------------------------------------------------------------------------------


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, datetime.datetime):
        value = value.date()
    if isinstance(value, list):
        return ", ".join(_cell(item) for item in value)
    if isinstance(value, dict):
        return ", ".join(f"{k}: {_cell(v)}" for k, v in value.items())
    return " ".join(str(value).split()).replace("|", "\\|")


def _heading(name: str) -> str:
    return name.replace("_", " ").replace("-", " ").capitalize()


def table(query: Query, records: list[dict]) -> str:
    """The records as a Markdown table, with links to their pages as wiki links by path."""
    if not records:
        return f"*No {query.source} match this query.*"
    columns = query.columns
    lines = ["| " + " | ".join(_heading(c) for c in columns) + " |", "|" + "|".join("---" for _ in columns) + "|"]
    for record in records:
        cells = []
        for column in columns:
            value = _cell(_get(record, column))
            if column.lower() in LINKED and value and "path" in record:
                value = f"[[{record['path']}\\|{value}]]"  # \| keeps the table's cell whole
            cells.append(value)
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


# --- in a page ------------------------------------------------------------------------------------------------------


def blocks(text: str) -> Iterator[tuple[int, int, str]]:
    """Each query fence of a page: its first line and the line after its end (from 0), and its query."""
    lines = text.splitlines()
    fence = Fence()
    index = 0
    while index < len(lines):
        line = lines[index]
        opened = _OPEN.match(line) if fence.marker is None else None  # not inside another code block
        if opened:
            marker = opened["fence"]
            end = index + 1
            while end < len(lines) and not _closes(lines[end], marker):
                end += 1
            yield index, min(end + 1, len(lines)), "\n".join(lines[index + 1 : end])
            index = end + 1
            continue
        fence.inside(line)
        index += 1


def _closes(line: str, marker: str) -> bool:
    stripped = line.strip()
    return stripped.startswith(marker) and not stripped.strip(marker[0])


def expand(text: str, file: Path, today: datetime.date | None = None) -> str:
    """The page with each query fence replaced by the table it gives. A query that cannot be read or run is shown
    as a note that says why, so a build does not stop for it (lint reports it)."""
    found = list(blocks(text))
    if not found:
        return text
    lines = text.splitlines()
    out: list[str] = []
    last = 0
    for start, end, body in found:
        out += lines[last:start]
        try:
            query = parse(body)
            out.append(table(query, run(query, file, today)))
        except QueryError as exc:
            out.append(f"> **Query:** {exc}")
        last = end
    out += lines[last:]
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def problems(text: str) -> list[tuple[int, str]]:
    """``(line, message)`` for each query of a page that cannot be read: what lint reports."""
    found = []
    for start, _, body in blocks(text):
        try:
            parse(body)
        except QueryError as exc:
            found.append((start + 1, f"the query cannot be read: {exc}"))
    return found
