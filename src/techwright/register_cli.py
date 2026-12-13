"""``techwright register``: list the numbered documents of a folder and check them against ``doc-numbers.yml``."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from . import control
from ._logging import configure_logging
from .new import REGISTER, NewError

EXAMPLES = f"""examples:
  techwright register                  the numbered documents here and below, and what is wrong with the register
  techwright register docs --add       also write the numbers {REGISTER} does not list yet into it
  techwright register --format json    for a script

A document's number is the document_number of its front matter. The check reports numbers {REGISTER} does
not list, numbers on two pages, and entries of {REGISTER} for a Markdown file that is gone or has another number.
Exit status: 0 no problems, 1 problems found, 2 the register cannot be read."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="techwright register",
        description=f"List the numbered documents and check them against {REGISTER}",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("folder", nargs="?", default=".", help="The folder to look in (default: here)")
    parser.add_argument("--add", action="store_true", help=f"Write the numbers it does not list into {REGISTER}")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("-q", "--quiet", action="store_true", help="Only the problems")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def _generated(folder: Path) -> list[Path]:
    """Pages the generators of the nearest techwright.yml write: not documents of their own."""
    from .config import ConfigError, find_config, load_config

    found = find_config(folder)
    if found is None:
        return []
    try:
        config = load_config(found)
    except (ConfigError, FileNotFoundError, OSError):
        return []
    return list(config.lint.generated)


def run_register(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(quiet=args.quiet, verbose=args.verbose)
    folder = Path(args.folder).resolve()
    if not folder.is_dir():
        print(f"Error: {folder} is not a folder", file=sys.stderr)
        return 2
    try:
        check = control.check_register(folder, skip=_generated(folder))
        added = control.add_to_register(check) if args.add else []
        if added:
            check = control.check_register(folder, skip=_generated(folder))
    except NewError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    today = datetime.date.today()
    if args.format == "json":
        print(json.dumps({
            "register": str(check.root / REGISTER) if check.register else None,
            "documents": [{
                "number": p.number, "title": p.title, "file": os.path.relpath(p.path, folder),
                "version": p.version, "status": p.canonical_status, "owner": p.owner,
                "review_due": p.review_due.isoformat() if p.review_due else p.review_due_text,
                "overdue": p.overdue(today),
            } for p in check.documents],
            "added": [p.number for p in added],
            "problems": [{"file": os.path.relpath(p.path, folder) if p.path else None, "message": p.message}
                         for p in check.problems],
        }, indent=2))  # fmt: skip
        return 1 if check.problems else 0
    if not args.quiet:
        for page in check.documents:
            due = page.review_due.isoformat() if page.review_due else ""
            late = " overdue" if page.overdue(today) else ""
            fields = [page.number, page.version or "-", page.canonical_status or "-", page.owner or "-", due + late]
            print(f"{'  '.join(fields):<60}  {os.path.relpath(page.path, folder)}")
        for page in added:
            print(f"added     {page.number} to {check.root / REGISTER}")
    for problem in check.problems:
        where = f"{os.path.relpath(problem.path, folder)}: " if problem.path else ""
        print(f"problem   {where}{problem.message}")
    if not args.quiet:
        print(f"{len(check.documents)} numbered document(s), {len(check.problems)} problem(s)")
    return 1 if check.problems else 0
