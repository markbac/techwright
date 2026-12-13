"""``techwright ci``: small answers the reusable GitHub Actions workflows need, so their YAML stays short.

    techwright ci folders [--space NAME]          the folders to check: a space's, every space's, or .
    techwright ci page NUMBER                     the page with that document number
    techwright ci tag TAG                         a document tag split: number and version, as NAME=value lines
    techwright ci site-dir                        the folder techwright site build writes the site to
    techwright ci source-repo                     true when the project is a source repository with docs in it
    techwright ci review-due [--days N]           the documents due for review, as Markdown for an issue
    techwright ci diff-comment --rev REV [PATH]   the section changes of the changed pages, as Markdown for a PR

Each prints its answer on standard output. ``page`` and ``tag`` exit with status 1 when there is none.
"""

from __future__ import annotations

import argparse
import datetime
import io
import os
import re
import sys
from collections.abc import Sequence
from contextlib import redirect_stdout
from pathlib import Path

from . import control
from .config import ConfigError, find_config, load_config

TAG = re.compile(r"^(?:refs/tags/)?(.+)/v(\d+\.\d+\.\d+)$")
COMMENT_MARK = "<!-- techwright: section diff -->"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="techwright ci", description="Answers for the docs workflows of CI")
    commands = parser.add_subparsers(dest="action", metavar="action", required=True)
    folders = commands.add_parser("folders", help="The folders to check, one a line")
    folders.add_argument("--space", help="A space of techwright.yml (default: every space, else the project)")
    page = commands.add_parser("page", help="The page with a document number")
    page.add_argument("number")
    page.add_argument("--folder", default=".")
    tag = commands.add_parser("tag", help="A document tag's number and version")
    tag.add_argument("tag")
    commands.add_parser("site-dir", help="The folder techwright site build writes the site to")
    commands.add_parser("source-repo", help="true when the project is a source repository with docs in folders")
    due = commands.add_parser("review-due", help="The documents due for review, as Markdown")
    due.add_argument("folder", nargs="?", default=".")
    due.add_argument("--days", type=int, default=14, help="Due within this many days counts too (default: 14)")
    diff = commands.add_parser("diff-comment", help="The section changes of the changed pages, as Markdown")
    diff.add_argument("--rev", required=True, help="The base revision, such as origin/main")
    diff.add_argument("paths", nargs="*")
    return parser


def _config():
    found = find_config(Path.cwd())
    if found is None:
        return None
    try:
        return load_config(found)
    except (ConfigError, OSError):
        return None


def folders(space: str | None = None) -> list[str]:
    """The folders of a space, of every space, or ``.`` for the project, relative to here."""
    config = _config()
    if config is None or not config.spaces:
        if space:
            raise SystemExit(f"Error: there is no techwright.yml with a space {space} here")
        return ["."]
    chosen = [config.spaces[space]] if space else list(config.spaces.values())
    if space and space not in config.spaces:
        raise SystemExit(f"Error: techwright.yml has no space {space}")
    return sorted({os.path.relpath(s.path, Path.cwd()).replace("\\", "/") for s in chosen})


def due_markdown(folder: Path, days: int, today: datetime.date | None = None) -> str:
    """A Markdown list of the documents due for review within ``days``, or overdue; empty when there are none."""
    today = today or datetime.date.today()
    soon = today + datetime.timedelta(days=days)
    rows = []
    for page in control.pages(Path(folder)):
        if page.review_due is None or page.canonical_status in control.CLOSED or page.review_due > soon:
            continue
        late = page.review_due < today
        where = os.path.relpath(page.path, Path.cwd()).replace("\\", "/")
        rows.append((page.review_due, f"| {page.number or ''} | [{page.title}]({where}) | {page.owner or ''} | "
                                      f"{page.review_due.isoformat()}{' (overdue)' if late else ''} |"))  # fmt: skip
    if not rows:
        return ""
    head = ["| Number | Document | Owner | Review due |", "|---|---|---|---|"]
    return "\n".join(head + [row for _, row in sorted(rows)]) + "\n"


def _diff_comment(rev: str, paths: list[str]) -> str:
    from .analysis.cli import run_diff

    out = io.StringIO()
    with redirect_stdout(out):
        status = run_diff(["--rev", rev, *paths])
    text = out.getvalue().strip()
    if status not in (0, 1) or not text:
        return f"{COMMENT_MARK}\nNo section of a document changed.\n"
    return f"{COMMENT_MARK}\n### Section changes\n\n```text\n{text}\n```\n"


def run_ci(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.action == "folders":
        print("\n".join(folders(args.space)))
    elif args.action == "page":
        check = control.check_register(Path(args.folder))
        found = [p for p in check.documents if p.number == args.number]
        if not found:
            print(f"Error: no page has the document number {args.number}", file=sys.stderr)
            return 1
        print(os.path.relpath(found[0].path, Path.cwd()).replace("\\", "/"))
    elif args.action == "tag":
        match = TAG.match(args.tag)
        if not match:
            print(f"Error: {args.tag} is not a document tag NUMBER/vMAJOR.MINOR.PATCH", file=sys.stderr)
            return 1
        print(f"number={match.group(1)}\nversion={match.group(2)}")
    elif args.action == "site-dir":
        from .site.engines import engine_for

        config = _config()
        if config is None or config.site is None:
            print("Error: techwright.yml has no site", file=sys.stderr)
            return 1
        built = engine_for(config.site.engine, config.site.dir).site_dir()
        print(os.path.relpath(built, Path.cwd()).replace("\\", "/"))
    elif args.action == "source-repo":
        from .hub.source import is_source_repository

        print("true" if is_source_repository(Path.cwd()) else "false")
    elif args.action == "review-due":
        sys.stdout.write(due_markdown(Path(args.folder), args.days))
    elif args.action == "diff-comment":
        sys.stdout.write(_diff_comment(args.rev, args.paths))
    return 0
