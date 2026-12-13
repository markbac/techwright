"""The user guide in the page: the ? of the header and of each dialog opens one of its pages in the right-hand pane.

The pages are docs/user of the techwright the server runs, from the same copy the example projects come from, so
they match its version and need no network. They are rendered here, with HTML in them left as text.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, Query
from markdown_it import MarkdownIt

from . import samples
from .workspace import WorkspaceError

SECTIONS = (("tutorials", "Tutorials"), ("how-to", "How-to guides"), ("reference", "Reference"),
            ("explanation", "Explanation"))  # fmt: skip
_MD = MarkdownIt("commonmark", {"html": False}).enable("table")
_NAME = re.compile(r"^[a-z0-9-]+(/[a-z0-9-]+)?$")
_DIRECTIVE = re.compile(r"^\s*\[\[[A-Z_]+:.*\]\]\s*$", re.MULTILINE)  # [[INCLUDE: …]] and the like: not for here
_TITLE = re.compile(r"^title:\s*[\"']?(.+?)[\"']?\s*$", re.MULTILINE)


def folder() -> Path | None:
    root = samples.source_root()
    found = root / "docs" / "user" if root else None
    return found if found and found.is_dir() else None


def _split(text: str) -> tuple[str, str]:
    """The front matter's title (or the first heading) and the body."""
    title = ""
    if text.startswith("---"):
        front, _, text = text[3:].partition("\n---")
        text = text.partition("\n")[2]
        match = _TITLE.search(front)
        title = match.group(1) if match else ""
    if not title:
        heading = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        title = heading.group(1).strip() if heading else ""
    return title, text


@lru_cache(maxsize=1)
def _contents(where: str) -> list[dict]:
    top = Path(where)
    found = []
    for name, label in SECTIONS:
        for page in sorted((top / name).glob("*.md")):
            title, _ = _split(page.read_text(encoding="utf-8"))
            found.append({"name": f"{name}/{page.stem}", "title": title or page.stem, "section": label})
    return found


def install(app: FastAPI) -> None:
    @app.get("/api/help")
    def contents():
        """The guide's pages, in its four sections; none when this techwright was installed without them."""
        top = folder()
        return {"available": top is not None, "pages": _contents(str(top)) if top else []}

    @app.get("/api/help/page")
    def page(name: str = Query("index")):
        top = folder()
        if top is None:
            raise WorkspaceError("The user guide is not installed with this techwright", 404)
        if not _NAME.match(name):
            raise WorkspaceError(f"No help page {name}", 404)
        path = top / f"{name}.md"
        if not path.is_file():
            raise WorkspaceError(f"No help page {name}", 404)
        title, body = _split(path.read_text(encoding="utf-8"))
        return {"name": name, "title": title, "html": _MD.render(_DIRECTIVE.sub("", body))}
