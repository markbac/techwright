"""The wiki's index of a workspace: pages, their sections for search, wiki links, tags and tasks.

It is a cache, in ``.techwright/index.sqlite`` in the workspace: deleting it and indexing again gives the same
index. A saved file is indexed again at once; the rest is brought up to date by modification time when the
server starts, and ``techwright hub index`` rebuilds it all. Sections are split with techwright's Markdown parser
(as ``techwright diff`` splits them), so a search hit is ``Install > Windows`` in a page, not just a file.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
from pathlib import Path, PurePosixPath

import yaml

from .. import wiki
from ..analysis.diff import sections
from ..markdown import ParseError

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    path TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    stamp REAL NOT NULL,
    front TEXT NOT NULL DEFAULT '{}',
    tags TEXT NOT NULL DEFAULT ''
);
CREATE VIRTUAL TABLE IF NOT EXISTS sections USING fts5(path UNINDEXED, line UNINDEXED, heading, body, tokenize='porter unicode61');
CREATE TABLE IF NOT EXISTS links (path TEXT NOT NULL, line INTEGER NOT NULL, target TEXT NOT NULL, raw TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS links_target ON links (target);
CREATE TABLE IF NOT EXISTS tasks (
    path TEXT NOT NULL, line INTEGER NOT NULL, text TEXT NOT NULL, done INTEGER NOT NULL, due TEXT
);
"""

VERSION = 2  # 2: [[c4:…]] links are filed as c4:identifier

_TASK = re.compile(r"^\s*[-*+]\s+\[(?P<mark>[ xX])\]\s+(?P<text>.+?)\s*$")
_DUE = re.compile(r"\bdue:(?P<date>\d{4}-\d{2}-\d{2})\b")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def index_file(root: Path) -> Path:
    return Path(root) / ".techwright" / "index.sqlite"


class Index:
    def __init__(self, root: Path, file: Path | None = None) -> None:
        self.root = Path(root).resolve()
        self.file = file or index_file(self.root)
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(self.file, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        if self.db.execute("PRAGMA user_version").fetchone()[0] < VERSION:
            # Filed differently before: forgetting every page makes the next refresh index them all again
            with self.db:
                for table in ("pages", "sections", "links", "tasks"):
                    self.db.execute(f"DELETE FROM {table}")
            self.db.execute(f"PRAGMA user_version = {VERSION}")

    def _run(self, sql: str, *args) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def relative(self, path: Path) -> str:
        return Path(path).resolve().relative_to(self.root).as_posix()

    # --- keeping it up to date -------------------------------------------------------------------------

    def files(self) -> list[Path]:
        """Every page of the workspace's projects (not the changes, which are branches of them)."""
        found = []
        for project in sorted(self.root.iterdir()):
            if project.is_dir() and not project.name.startswith("."):
                found += wiki.markdown_files(project)
        return found

    def update(self, path: Path) -> None:
        """Index a file again, or forget it when it is gone or not a page of a project."""
        path = Path(path)
        try:
            relative = self.relative(path)
        except ValueError:
            return
        if relative.split("/", 1)[0].startswith(".") or path.suffix.lower() not in wiki.MARKDOWN:
            return
        try:
            text = path.read_text(encoding="utf-8-sig") if path.is_file() else None
        except (OSError, UnicodeDecodeError):
            text = None
        if text is None:
            self.remove(relative)
            return
        page = wiki.read_page(path)
        front = _front(text)
        tags = front.get("tags") or []
        tags = [tags] if isinstance(tags, str) else [str(t) for t in tags] if isinstance(tags, list) else []
        with self.lock, self.db:  # forgetting and indexing again in one step, so two updates never interleave
            for table in ("pages", "sections", "links", "tasks"):
                self.db.execute(f"DELETE FROM {table} WHERE path = ?", (relative,))
            self.db.execute("INSERT INTO pages VALUES (?, ?, ?, ?, ?)", (relative, page.title, path.stat().st_mtime,
                            json.dumps(front, default=str), " ".join(tags)))  # fmt: skip
            for section in _sections(text):
                self.db.execute("INSERT INTO sections VALUES (?, ?, ?, ?)",
                                (relative, section.line, section.title if section.path else "", section.body))  # fmt: skip
            for link in wiki.links(text):
                self.db.execute("INSERT INTO links VALUES (?, ?, ?, ?)",
                                (relative, link.line, _target(link), link.raw))  # fmt: skip
            for line, task, done, due in _tasks(text):
                self.db.execute("INSERT INTO tasks VALUES (?, ?, ?, ?, ?)", (relative, line, task, int(done), due))

    def remove(self, relative: str) -> None:
        with self.lock, self.db:
            for table in ("pages", "sections", "links", "tasks"):
                self.db.execute(f"DELETE FROM {table} WHERE path = ?", (relative,))

    def forget(self, prefix: str) -> None:
        """Forget every page below a folder, as when a whole project is deleted."""
        with self.lock, self.db:
            for table in ("pages", "sections", "links", "tasks"):
                self.db.execute(f"DELETE FROM {table} WHERE substr(path, 1, ?) = ?", (len(prefix), prefix))

    def refresh(self) -> int:
        """Index what changed since last time, and forget what is gone. Returns how many files were indexed."""
        known = {row["path"]: row["stamp"] for row in self._run("SELECT path, stamp FROM pages")}
        count = 0
        present = set()
        for path in self.files():
            relative = self.relative(path)
            present.add(relative)
            if known.get(relative) != path.stat().st_mtime:
                self.update(path)
                count += 1
        for gone in set(known) - present:
            self.remove(gone)
        return count

    def rebuild(self) -> int:
        with self.lock, self.db:
            for table in ("pages", "sections", "links", "tasks"):
                self.db.execute(f"DELETE FROM {table}")
        return self.refresh()

    # --- asking it ---------------------------------------------------------------------------------------

    def search(self, words: str, limit: int = 50) -> list[dict]:
        """Sections matching every word (a word may be the start of one), best first."""
        terms = [f'"{w}"*' for w in re.findall(r"\w+", words)]
        if not terms:
            return []
        rows = self._run(
            "SELECT s.path, s.line, s.heading, snippet(sections, 3, '[', ']', '…', 12) AS snippet, p.title "
            "FROM sections s JOIN pages p ON p.path = s.path WHERE sections MATCH ? ORDER BY rank LIMIT ?",
            " ".join(terms), limit,
        )  # fmt: skip
        return [dict(row) for row in rows]

    def pages(self, prefix: str = "") -> list[dict]:
        """Each page's path, title and tags, with the status, version and number of its front matter when it
        has them, for the chips of the file tree."""
        rows = self._run("SELECT path, title, tags, front FROM pages WHERE path LIKE ? ORDER BY path", prefix + "%")
        found = []
        for row in rows:
            page = {"path": row["path"], "title": row["title"], "tags": row["tags"]}
            try:
                front = json.loads(row["front"] or "{}")
            except ValueError:
                front = {}
            for key in ("status", "version", "number", "review_due"):
                if isinstance(front.get(key), (str, int, float)) and str(front[key]).strip():
                    page[key] = str(front[key]).strip()
            found.append(page)
        return found

    def backlinks(self, path: Path, resolver: wiki.Resolver) -> list[dict]:
        """The links to a page, from any page: by its file name, title or path, as the resolver finds them."""
        page = wiki.read_page(path)
        scope = resolver.scope(path)
        names = {wiki.normalize(path.stem), wiki.normalize(page.title),
                 wiki.normalize(path.resolve().relative_to(scope).with_suffix("").as_posix())}  # fmt: skip
        found = []
        rows = self._run(f"SELECT * FROM links WHERE target IN ({','.join('?' * len(names))})", *names)
        for row in rows:
            source = self.root / row["path"]
            link = next(wiki.links(row["raw"]), None)
            if link and [p.path.resolve() for p in resolver.resolve(link, source)] == [path.resolve()]:
                found.append({"path": row["path"], "line": row["line"], "link": row["raw"]})
        return found

    def mentions(self, project: str, identifiers: list[str] | None = None) -> dict[str, list[dict]]:
        """The ``[[c4:…]]`` links in a project's pages, by element identifier (in lower case): every element's, or
        those of ``identifiers``."""
        rows = self._run("SELECT * FROM links WHERE target LIKE 'c4:%' AND path LIKE ? ORDER BY path, line",
                         project.rstrip("/") + "/%")  # fmt: skip
        wanted = {i.casefold() for i in identifiers} if identifiers is not None else None
        found: dict[str, list[dict]] = {}
        for row in rows:
            key = row["target"][3:]
            if wanted is None or key in wanted:
                found.setdefault(key, []).append({"path": row["path"], "line": row["line"], "link": row["raw"]})
        return found

    def tasks(self, prefix: str = "", done: bool | None = False) -> list[dict]:
        sql = "SELECT * FROM tasks WHERE path LIKE ?" + ("" if done is None else " AND done = ?")
        args = [prefix + "%"] + ([] if done is None else [int(done)])
        rows = self._run(sql + " ORDER BY due IS NULL, due, path, line", *args)
        return [dict(row) | {"done": bool(row["done"])} for row in rows]


def _target(link: wiki.Link) -> str:
    """What a link is filed under: the page name as links compare it, or ``c4:`` and the element's identifier."""
    return "c4:" + link.element.casefold() if link.element is not None else wiki.normalize(link.page)


def _front(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    front, _, _ = text[3:].partition("\n---")
    try:
        data = yaml.safe_load(front)
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def _sections(text: str):
    try:
        return sections(text)
    except ParseError:
        return []


def _tasks(text: str):
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        opened = _FENCE.match(line)
        if fence:
            fence = None if opened and opened.group(1)[0] == fence[0] else fence
            continue
        if opened:
            fence = opened.group(1)
            continue
        found = _TASK.match(line)
        if found:
            due = _DUE.search(found["text"])
            yield number, found["text"], found["mark"] != " ", due["date"] if due else None


def project_of(relative: str) -> str:
    return PurePosixPath(relative).parts[0]
