"""Lint as you type: the page sends the text in the editor, a moment after the last key, and shows the issues in it.

Only techwright's own rules run, in this process, as they take milliseconds: Vale and markdownlint run in the tool
container, too slowly to run on every pause, so they stay with Lint (the Check group) and the lint command.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from fastapi import FastAPI, Request
from pydantic import BaseModel

from techwright.config import find_config, load_config
from techwright.lint.config import LintConfig
from techwright.lint.linter import DocLinter
from techwright.markdown import ParseError

from .people import People
from .workspace import Workspace, WorkspaceError

logger = logging.getLogger(__name__)
LARGEST = 1_000_000  # characters: a longer page is left to Lint
MOST = 200  # issues sent back: more would only crowd the page


class TypedBody(BaseModel):
    path: str
    text: str


class Configs:
    """Each project's lint settings, read again when its techwright.yml changes."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.seen: dict[Path, tuple[float, LintConfig]] = {}

    def of(self, file: Path) -> LintConfig:
        path = find_config(file.parent)
        if path is None:
            return LintConfig(root=file.parent)
        stamp = path.stat().st_mtime
        with self.lock:
            known = self.seen.get(path)
            if known and known[0] == stamp:
                return known[1]
        try:
            config = load_config(path).lint
        except Exception as exc:  # a techwright.yml being written: the built-in rules meanwhile
            logger.debug(f"{path}: {exc}")
            return LintConfig(root=path.parent)
        with self.lock:
            self.seen[path] = (stamp, config)
        return config


def install(app: FastAPI, people: People, workspace: Workspace) -> None:
    configs = Configs()

    @app.post("/api/lint/text")
    def lint_text(body: TypedBody, request: Request):
        """The issues in a page's text as it is in the editor, which may not be saved yet."""
        people.need(request, body.path, "reader")
        file = workspace.resolve(body.path)
        if file.suffix.lower() not in (".md", ".markdown"):
            raise WorkspaceError("Only a Markdown page is linted as you type")
        if len(body.text) > LARGEST:
            return {"issues": [], "skipped": "The page is too long to lint as you type: use Lint."}
        linter = DocLinter(config=configs.of(file), engine="builtin")
        try:
            issues = linter.lint_text(body.text, file)
        except ParseError as exc:
            return {"issues": [{"line": getattr(exc, "line", 1) or 1, "column": None, "severity": "error",
                                "rule": "parse", "message": str(exc), "suggestion": None}]}  # fmt: skip
        found = [{"line": issue.line, "column": issue.column, "severity": issue.severity, "rule": issue.rule,
                  "message": issue.message, "suggestion": issue.suggestion}
                 for issue in issues if Path(issue.file).resolve() == file.resolve()]  # fmt: skip
        return {"issues": found[:MOST], "more": max(0, len(found) - MOST)}
