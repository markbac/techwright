"""``techwright approve``, ``techwright releases`` and ``techwright release``: approve a controlled document, list
its releases, and freeze one."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from . import approval, control
from ._logging import configure_logging
from .hub.git import GitError, git

APPROVE_EXAMPLES = """examples:
  techwright approve docs/procedures/replace-battery.md --dry-run     what it would do, and why
  techwright approve docs/procedures/replace-battery.md               approve with the suggested version
  techwright approve docs/x.md --level major                          another level than the one suggested
  techwright approve docs/x.md --version 2.0.0 --applies-to v3.1.0    a version and code version of your own

The page is compared with its last release, section by section, as techwright diff does: a section removed,
renamed or moved is MAJOR, one added or rewritten is MINOR, wording only is PATCH. A version set by hand in
the front matter, higher than the last release, wins. Approving sets version and status: Approved, commits
the page alone, and tags the commit <document_number>/v<version>. Push the tag with git push --tags.
Exit status: 0 approved (or would be), 1 it cannot be approved, 2 an error."""

RELEASES_EXAMPLES = """examples:
  techwright releases docs/procedures/replace-battery.md
  techwright releases docs/x.md --format json"""


def _approve_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="techwright approve",
        description="Approve a controlled document: the next version, a commit and a release tag",
        epilog=APPROVE_EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("page", help="The Markdown page to approve")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--level", choices=approval.BUMPS, help="The level of the bump instead of the suggested one")
    how.add_argument("--version", help="The version, MAJOR.MINOR.PATCH, instead of a bump")
    parser.add_argument(
        "--applies-to", help="The code version the page describes (default: front matter, else the latest code tag)"
    )
    parser.add_argument("--note", default="", help="A line for the commit and the tag")
    parser.add_argument("--name", help="The approver's name (default: git config user.name)")
    parser.add_argument("--email", help="The approver's email (default: git config user.email)")
    parser.add_argument("-n", "--dry-run", action="store_true", help="Say what it would do, and do nothing")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("-q", "--quiet", action="store_true")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def _identity(repo: Path, name: str | None, email: str | None) -> tuple[str, str]:
    name = name or git(repo, "config", "user.name", check=False).strip()
    email = email or git(repo, "config", "user.email", check=False).strip()
    if not name or not email:
        raise approval.ApprovalError("Say who approves it: --name and --email, or git config user.name and user.email")
    return name, email


def _show_plan(plan: approval.Plan) -> None:
    last = f"{plan.last.version} ({plan.last.date})" if plan.last else "none"
    print(f"page      {plan.file}  {plan.page.number or '-'}  {plan.page.title}")
    print(f"last      {last}")
    if plan.suggested:
        print(f"suggested {plan.suggested}")
    print(f"version   {plan.version} ({plan.how})")
    print(f"tag       {plan.tag}")
    print(f"applies   {plan.applies_to or '-'}")
    for reason in plan.reasons:
        print(f"  {reason}")
    for problem in plan.problems:
        print(f"problem   {problem}")


def run_approve(argv: Sequence[str] | None = None) -> int:
    args = _approve_parser().parse_args(argv)
    configure_logging(quiet=args.quiet, verbose=args.verbose)
    page = Path(args.page)
    if not page.is_file():
        print(f"Error: {page} is not a file", file=sys.stderr)
        return 2
    try:
        plan = approval.plan(page, level=args.level, version=args.version, applies_to=args.applies_to)
        release = None
        if not args.dry_run and not plan.problems:
            name, email = _identity(plan.repo, args.name, args.email)
            release = approval.approve(plan, name, email, args.note)
    except (approval.ApprovalError, GitError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({**plan.public(), "approved": release.public() if release else None}, indent=2))
    else:
        if not args.quiet or plan.problems:
            _show_plan(plan)
        if release:
            print(f"approved  {release.tag} by {release.approver}: push it with git push origin {release.tag}")
    return 1 if plan.problems else 0


def _releases_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="techwright releases",
        description="List the approved versions of a controlled document, from its release tags",
        epilog=RELEASES_EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("page", help="The Markdown page")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def run_releases(argv: Sequence[str] | None = None) -> int:
    args = _releases_parser().parse_args(argv)
    page = Path(args.page).resolve()
    if not page.is_file():
        print(f"Error: {page} is not a file", file=sys.stderr)
        return 2
    from .hub.git import toplevel

    info = control.read(page)
    repo = toplevel(page.parent)
    if repo is None or not info.number:
        print(f"Error: {page.name} needs a document_number and a Git repository", file=sys.stderr)
        return 2
    found = approval.releases(repo, info.number)
    if args.format == "json":
        print(json.dumps([r.public() for r in found], indent=2))
        return 0
    for release in reversed(found):
        print(f"{release.version:<10} {release.date}  {release.approver}  {release.applies_to or ''}")
    if not found:
        print(f"{info.number} has no release yet")
    return 0


RELEASE_EXAMPLES = """examples:
  techwright release docs/procedures/replace-battery.md            freeze the latest approved version
  techwright release docs/x.md --version 1.1.0 --format pdf        one version, PDF only
  techwright release docs/x.md --commit                            and commit releases/<number>/<version>/
  techwright release docs/x.md --verify                            check the frozen files' checksums

The page is built as it is at its release tag, into releases/<number>/<version>/ with SHA256SUMS and
release.json. A version that is frozen is never built again. The formats are the page's release_formats,
else techwright.yml's, else DOCX and PDF.
Exit status: 0 done, 1 the checksums do not match, 2 an error."""


def _release_parser() -> argparse.ArgumentParser:
    from .freeze import FORMATS

    parser = argparse.ArgumentParser(
        prog="techwright release",
        description="Freeze an approved version: build it once from its tag, with checksums",
        epilog=RELEASE_EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("page", help="The Markdown page")
    parser.add_argument("--version", help="The approved version (default: the latest)")
    parser.add_argument("--format", action="append", choices=sorted(FORMATS), help="A format (repeat for more)")
    parser.add_argument("--out", help="The folder to write to (default: releases/<number>/<version>/)")
    parser.add_argument("--commit", action="store_true", help="Commit the frozen folder")
    parser.add_argument("--verify", action="store_true", help="Only check the frozen files against their checksums")
    parser.add_argument("--format-output", dest="output", choices=("text", "json"), default="text")
    return parser


def _configured_formats(page: Path) -> list[str] | None:
    from .config import ConfigError, find_config, load_config, release_formats_of

    found = find_config(page.parent)
    if found is None:
        return None
    try:
        return release_formats_of(load_config(found), page)
    except (ConfigError, OSError):
        return None


def run_release(argv: Sequence[str] | None = None) -> int:
    from . import freeze
    from .hub.git import toplevel

    args = _release_parser().parse_args(argv)
    page = Path(args.page).resolve()
    if not page.is_file():
        print(f"Error: {page} is not a file", file=sys.stderr)
        return 2
    repo = toplevel(page.parent)
    try:
        if repo is None:
            raise freeze.FreezeError(f"{page.name} is not in a Git repository")
        number = freeze.page_number(page)
        if args.verify:
            release = freeze.find_release(repo, number, args.version)
            folder = Path(args.out) if args.out else freeze.folder_of(repo, number, release.version)
            problems = freeze.verify(folder)
            for problem in problems:
                print(f"problem   {problem}")
            if not problems:
                print(f"{number} {release.version}: every frozen file matches its checksum")
            return 1 if problems else 0
        done = freeze.freeze(repo, number, args.version, args.format, Path(args.out) if args.out else None,
                             configured=_configured_formats(page))  # fmt: skip
        if args.commit:
            below = done.folder.resolve().relative_to(repo).as_posix()
            git(repo, "add", "--", below)
            git(repo, "commit", "-q", "-m", f"Release {number} v{done.release.version}: the frozen files", "--", below)
    except (freeze.FreezeError, GitError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.output == "json":
        print(json.dumps(done.record(), indent=2))
    else:
        for entry in done.files:
            print(f"{entry['sha256']}  {entry['name']}")
        print(f"frozen    {number} {done.release.version} in {done.folder}")
    return 0
