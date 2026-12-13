"""Frozen releases: the outputs of an approved version, built once from its tag, with SHA-256 checksums.

A release of a document is its tag (:mod:`techwright.approval`). Freezing it builds the page as it is at the
tag into the formats asked for (DOCX and PDF by default; any of DOCX, PDF and HTML), and writes them with
``SHA256SUMS`` and ``release.json`` (what was released, when, by whom, and each file's checksum) into
``releases/<number>/<version>/``. A version that is frozen is never built again: freezing it a second time is
refused, so the files people downloaded stay the files that were approved.

The formats are the page's ``release_formats`` front matter, else the space's ``release_formats`` in
``techwright.yml``, else DOCX and PDF.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import approval, control
from .hub.git import GitError, git

FORMATS = {"docx": ".docx", "pdf": ".pdf", "html": ".html"}
DEFAULT_FORMATS = ("docx", "pdf")
FOLDER = "releases"
SUMS = "SHA256SUMS"
RECORD = "release.json"

Render = Callable[[str, Path, Path], None]  # render(kind, source, output)


class FreezeError(Exception):
    """The release cannot be frozen; the message says why."""


@dataclass
class Frozen:
    folder: Path
    release: approval.Release
    files: list[dict] = field(default_factory=list)  # name, sha256, size (and url, once uploaded)

    def record(self) -> dict:
        return {**self.release.public(), "frozen": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
                .isoformat().replace("+00:00", "Z"), "files": self.files}  # fmt: skip


def formats_for(page: Path, configured: list[str] | None = None) -> list[str]:
    """The formats a page is released in: its front matter's ``release_formats``, else ``configured``, else
    DOCX and PDF."""
    from .lint.structure import front_matter

    meta, _ = front_matter(Path(page).read_text(encoding="utf-8-sig"))
    raw = meta.get("release_formats") or configured or list(DEFAULT_FORMATS)
    wanted = [str(f).strip().lower().lstrip(".") for f in (raw if isinstance(raw, list) else str(raw).split(","))]
    wrong = [f for f in wanted if f not in FORMATS]
    if wrong:
        raise FreezeError(f"release_formats takes {', '.join(FORMATS)}, not {', '.join(wrong)}")
    return list(dict.fromkeys(f for f in wanted if f))


def folder_of(root: Path, number: str, version: str) -> Path:
    return Path(root) / FOLDER / number / version


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def render_with_techwright(kind: str, source: Path, output: Path) -> None:
    """Build one page into one format, as the web page's Convert does, in a process of its own."""
    done = subprocess.run([sys.executable, "-m", "techwright.web.render", kind, str(source), str(output)],
                          cwd=source.parent, capture_output=True, text=True, encoding="utf-8", errors="replace")  # fmt: skip
    if done.returncode != 0 or not output.is_file():
        tail = (done.stderr or done.stdout).strip().splitlines()[-5:]
        raise FreezeError(f"{source.name} could not be built as {kind}: " + " ".join(tail))


def _generate_for(source: Path) -> None:
    """Write the generated pages ``source`` includes, at any depth, which are not in Git: an arc42 chapter
    includes generated/context.md, which its project's generators write from the C4 model of the tag."""
    from .config import ConfigError, find_config, load_config
    from .directives import included
    from .generators import GeneratorError, run_generators

    found = find_config(source.parent)
    if found is None:
        return
    try:
        config = load_config(found)
        wanted = included([source])
        names = [spec.name for spec in config.generators if spec.output.resolve() in wanted]
        if names:
            run_generators(config, names)
    except (ConfigError, GeneratorError) as exc:
        raise FreezeError(f"{source.name}: the pages it includes could not be generated: {exc}") from None


def find_release(repo: Path, number: str, version: str | None = None) -> approval.Release:
    found = approval.releases(repo, number)
    if not found:
        raise FreezeError(f"{number} has no release: approve it first")
    if version is None:
        return found[-1]
    match = next((r for r in found if r.version == version), None)
    if match is None:
        raise FreezeError(f"{number} has no version {version}: it has {', '.join(r.version for r in found)}")
    return match


def freeze(repo: Path, number: str, version: str | None = None, formats: list[str] | None = None,
           into: Path | None = None, render: Render | None = None, configured: list[str] | None = None) -> Frozen:  # fmt: skip
    """Build release ``version`` (default the latest) of document ``number`` from its tag, into ``into``
    (default ``releases/<number>/<version>/`` of the repository)."""
    release = find_release(repo, number, version)
    folder = Path(into) if into else folder_of(repo, number, release.version)
    if (folder / RECORD).exists():
        raise FreezeError(f"{number} {release.version} is frozen already: its files are never built again")
    if not release.path:
        raise FreezeError(f"The tag {release.tag} does not say which page it released")
    render = render or render_with_techwright
    scratch = Path(tempfile.mkdtemp(prefix="techwright-release-"))
    tree = scratch / "tree"
    try:
        git(repo, "worktree", "add", "-q", "--detach", str(tree), release.tag)
        source = tree / release.path
        if not source.is_file():
            raise FreezeError(f"{release.path} is not in {release.tag}")
        _generate_for(source)
        kinds = formats or formats_for(source, configured)
        built = scratch / "out"
        built.mkdir()
        stem = f"{number}-v{release.version}"
        for kind in kinds:
            render(kind, source, built / f"{stem}{FORMATS[kind]}")
        folder.mkdir(parents=True, exist_ok=True)
        files = []
        for kind in kinds:
            name = f"{stem}{FORMATS[kind]}"
            shutil.copy2(built / name, folder / name)
            files.append({"name": name, "sha256": sha256(folder / name), "size": (folder / name).stat().st_size})
    except GitError as exc:
        raise FreezeError(str(exc)) from None
    finally:
        git(repo, "worktree", "remove", "--force", str(tree), check=False)
        shutil.rmtree(scratch, ignore_errors=True)
    frozen = Frozen(folder, release, files)
    (folder / SUMS).write_text("".join(f"{f['sha256']}  {f['name']}\n" for f in files), encoding="utf-8")
    write_record(frozen)
    return frozen


def write_record(frozen: Frozen) -> None:
    (frozen.folder / RECORD).write_text(json.dumps(frozen.record(), indent=2) + "\n", encoding="utf-8")


def read_record(folder: Path) -> dict | None:
    path = Path(folder) / RECORD
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def verify(folder: Path) -> list[str]:
    """What is wrong with a frozen folder: files missing or changed since they were frozen."""
    record = read_record(folder)
    if record is None:
        return [f"{folder} has no {RECORD}"]
    problems = []
    for entry in record.get("files", []):
        path = Path(folder) / entry["name"]
        if not path.is_file():
            if not entry.get("url"):
                problems.append(f"{entry['name']} is missing")
        elif sha256(path) != entry["sha256"]:
            problems.append(f"{entry['name']} has changed since it was frozen")
    return problems


def page_number(page: Path) -> str:
    number = control.read(page).number
    if not number:
        raise FreezeError(f"{Path(page).name} has no document_number")
    return number
