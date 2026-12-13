"""The tool image: where its definition lives, how it is tagged, and how it is built.

The ``Dockerfile`` and the files it copies ship inside the package (``runtime/definition/``). The image
tag is a hash of that folder, so a new techwright release that changes the toolchain gets a new tag and
rebuilds, and one that does not reuses the image.

An image that is not here is first pulled from a registry, by the same hash: techwright's own CI publishes
both images to ``ghcr.io/markbac`` (see ``tools.yml``). Only when the registry does not have it, or cannot be
reached, is it built. ``runtime.image`` in techwright.yml (or ``TECHWRIGHT_IMAGE_REGISTRY``) names another
registry, or ``none`` to always build.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..errors import ConversionError, EnvironmentProblem, ToolTimeout
from .engine import Runtime

logger = logging.getLogger(__name__)

IMAGE_NAME = "techwright-tools"
OLD_IMAGE_NAME = "py-doc-tools"  # its name when techwright was called py-doc: listed as older, and pruned
IMAGE_DIR = Path(__file__).parent / "definition"
LOCK_FILE = IMAGE_DIR / "tools.lock"
BUILD_TIMEOUT = 3 * 3600.0
REGISTRY = "ghcr.io/markbac"  # where techwright's CI publishes the images, by hash
REGISTRY_VARIABLE = "TECHWRIGHT_IMAGE_REGISTRY"
NO_REGISTRY = ("none", "off", "false", "")
_PROXY_VARIABLES = ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy")


def _files(folder: Path) -> list[Path]:
    """The files of ``folder``, in the order of their relative names as text.

    Sorting the ``Path`` objects themselves would not do: Windows compares them without case, so a
    ``Dockerfile`` comes in a different place there, and the same folder would hash differently.
    """
    found = [p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    return sorted(found, key=lambda p: p.relative_to(folder).as_posix())


def _definition_files() -> list[Path]:
    return _files(IMAGE_DIR)


def _hash_folder(digest, folder: Path) -> None:
    for path in _files(folder):
        digest.update(path.relative_to(folder).as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")  # the same hash after a Windows checkout


def content_hash() -> str:
    """A short hash of every file in the image folder: names and bytes, in a fixed order on every system."""
    digest = hashlib.sha256()
    _hash_folder(digest, IMAGE_DIR)
    return digest.hexdigest()[:12]


def image_ref() -> str:
    return f"{IMAGE_NAME}:{content_hash()}"


# The science image: the tool image with the scientific Python libraries a few fences need. It is optional: it is
# built the first time a fence needs it, so a project that draws none of those fences never downloads them.
SCIENCE_NAME = "techwright-science"
SCIENCE_DIR = Path(__file__).parent / "science"


def science_ref() -> str:
    """The science image's tag: a hash of its folder and of the tool image's, so a change to either rebuilds it."""
    digest = hashlib.sha256(content_hash().encode("utf-8"))
    _hash_folder(digest, SCIENCE_DIR)
    return f"{SCIENCE_NAME}:{digest.hexdigest()[:12]}"


def registry(setting: str | None = None) -> str | None:
    """The registry images are pulled from: the environment's, else the setting, else techwright's own.
    None when pulling is turned off."""
    chosen = os.environ.get(REGISTRY_VARIABLE)
    if chosen is None:
        chosen = setting if setting is not None else REGISTRY
    chosen = chosen.strip().rstrip("/")
    return None if chosen.lower() in NO_REGISTRY else chosen


def remote_ref(local: str, where: str) -> str:
    """The name in a registry of a local image name: ``ghcr.io/markbac/techwright-tools:<hash>``."""
    return f"{where}/{local}"


def pull(runtime: Runtime, local: str, where: str | None) -> bool:
    """Pull ``local`` (name:hash) from the registry and give it its local name. False when the registry does
    not have it or cannot be reached: the caller builds it."""
    if not where:
        return False
    remote = remote_ref(local, where)
    logger.info("Pulling %s, the image for this techwright, instead of building it", remote)
    try:
        found = runtime.engine(["pull", "--quiet", remote], check=False, timeout=BUILD_TIMEOUT)
    except ToolTimeout:
        logger.warning("Pulling %s took too long: building it instead", remote)
        return False
    if found.returncode != 0:
        logger.info("%s is not in the registry (or it cannot be reached): building it instead", remote)
        return False
    runtime.engine(["tag", remote, local], timeout=STARTUP_TIMEOUT)
    return True


def push(runtime: Runtime, local: str, where: str, extra_tags: list[str] | None = None) -> list[str]:
    """Push a local image to a registry under its hash tag, and under each extra tag (a version, such as
    ``v0.2.0``, or a moving major tag, ``v0``). Returns the names pushed."""
    name = local.split(":", 1)[0]
    pushed = []
    for tag in [local.split(":", 1)[1], *(extra_tags or [])]:
        remote = f"{where}/{name}:{tag}"
        runtime.engine(["tag", local, remote], timeout=STARTUP_TIMEOUT)
        runtime.engine(["push", "--quiet", remote], timeout=BUILD_TIMEOUT)
        pushed.append(remote)
    return pushed


def science_exists(runtime: Runtime) -> bool:
    found = runtime.engine(["image", "inspect", science_ref()], check=False, timeout=STARTUP_TIMEOUT)
    return found.returncode == 0


def build_science(runtime: Runtime, *, no_cache: bool = False) -> None:
    """Build the science image on top of the tool image, building that first when it is not there."""
    ensure(runtime, where=getattr(runtime, "registry", None))
    with tempfile.TemporaryDirectory(prefix="techwright-science-") as folder:
        context = Path(folder) / "context"
        shutil.copytree(SCIENCE_DIR, context, ignore=shutil.ignore_patterns("__pycache__"))
        for path in context.rglob("*"):
            if path.is_file():
                path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
        where = runtime.container_path(context)
        args = ["build", "--progress=plain", "--tag", science_ref(), "--build-arg", f"BASE={runtime.image}"]
        args += ["--file", f"{where}/Dockerfile"]
        for name in _PROXY_VARIABLES:
            if os.environ.get(name):
                args += ["--build-arg", f"{name}={os.environ[name]}"]
        if no_cache:
            args.append("--no-cache")
        logger.info("Building %s, the science image: its libraries are a few hundred MB", science_ref())
        progress = BuildProgress()
        runtime.engine([*args, where], timeout=BUILD_TIMEOUT, on_line=progress)
    logger.info("Built %s in %s", science_ref(), progress.elapsed())


def ensure_science(runtime: Runtime) -> str:
    """The science image's tag, building the image first when it is not here."""
    if not science_exists(runtime) and not pull(runtime, science_ref(), getattr(runtime, "registry", None)):
        logger.info(
            "A fence needs the science image %s, which is not built here yet, so it is being built now", science_ref()
        )
        build_science(runtime)
    return science_ref()


# --- tools.lock ----------------------------------------------------------------------------------


@dataclass
class LockEntry:
    name: str
    version: str
    url: str
    sha256: str

    @property
    def recorded(self) -> bool:
        return self.sha256 != "-"


def read_lock(path: Path | None = None) -> list[LockEntry]:
    path = path or LOCK_FILE
    entries = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 4:
            raise ConversionError(f"{path}:{number}: expected 'name version url sha256', got '{line}'")
        entries.append(LockEntry(*parts))
    return entries


def write_lock(entries: list[LockEntry], path: Path | None = None) -> None:
    path = path or LOCK_FILE
    header = [line for line in path.read_text(encoding="utf-8").splitlines() if line.lstrip().startswith("#")]
    rows = [f"{e.name} {e.version} {e.url} {e.sha256}" for e in entries]
    path.write_text("\n".join([*header, *rows]) + "\n", encoding="utf-8")


def unlocked(path: Path | None = None) -> list[str]:
    return [e.name for e in read_lock(path) if not e.recorded]


def lock(path: Path | None = None, *, opener=urllib.request.urlopen) -> list[str]:
    """Download each tool that has no recorded checksum and record it. Returns the names recorded.

    A checksum that is already recorded is never changed: the download is checked against it, and a
    difference is an error, because it means the file behind the url is no longer the one reviewed.
    """
    path = path or LOCK_FILE
    entries = read_lock(path)
    recorded = []
    for entry in entries:
        digest = hashlib.sha256()
        with opener(entry.url, timeout=120) as response:  # noqa: S310 - the urls are in tools.lock
            for block in iter(lambda: response.read(1 << 20), b""):
                digest.update(block)
        found = digest.hexdigest()
        if entry.recorded and entry.sha256 != found:
            raise ConversionError(
                f"{entry.name} {entry.version}: the file at {entry.url} has checksum {found}, "
                f"but tools.lock records {entry.sha256}. Check the change before updating the lock"
            )
        if not entry.recorded:
            entry.sha256 = found
            recorded.append(entry.name)
    write_lock(entries, path)
    return recorded


# --- building ------------------------------------------------------------------------------------


# The first engine call of a run may have to start WSL, systemd and Docker (and the containers Docker
# restarts), which can take minutes. Later calls find it running.
STARTUP_TIMEOUT = 300.0


def exists(runtime: Runtime) -> bool:
    try:
        found = runtime.engine(["image", "inspect", runtime.image], check=False, timeout=STARTUP_TIMEOUT)
    except ToolTimeout as exc:
        where = "Docker in WSL" if runtime.windows else "Docker"
        raise EnvironmentProblem(
            f"{where} did not answer within {STARTUP_TIMEOUT:g} seconds. It may be stuck: "
            + (
                "run `wsl --shutdown` and try again"
                if runtime.windows
                else "restart it, for example `sudo systemctl restart docker`"
            )
        ) from exc
    return found.returncode == 0


_BUILDKIT_STEP = re.compile(r"^#(\d+) \[(?:[\w.-]+\s+)?\s*(\d+)/(\d+)\]\s+(.*)")
_CLASSIC_STEP = re.compile(r"^Step (\d+)/(\d+) : (.*)")
HEARTBEAT = 60.0


class BuildProgress:
    """Turns the build output into one line per step, plus a note every minute while a long step runs."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.started = self.last_note = clock()
        self.step = "starting"
        self._seen: set[str] = set()

    def __call__(self, line: str) -> None:
        match = _BUILDKIT_STEP.match(line)
        if match:
            key, number, total, text = match.groups()
        elif match := _CLASSIC_STEP.match(line):
            number, total, text = match.groups()
            key = number
        else:
            return self._heartbeat()
        if key not in self._seen:
            self._seen.add(key)
            self.step = f"step {number} of {total}"
            self.last_note = self.clock()
            logger.info("[%s/%s] %s (%s elapsed)", number, total, text.strip()[:90], self.elapsed())

    def _heartbeat(self) -> None:
        now = self.clock()
        if now - self.last_note >= HEARTBEAT:
            self.last_note = now
            logger.info("Still building, now on %s (%s elapsed)", self.step, self.elapsed())

    def elapsed(self) -> str:
        seconds = int(self.clock() - self.started)
        return f"{seconds // 60} min {seconds % 60:02d} s" if seconds >= 60 else f"{seconds} s"


def build(runtime: Runtime, *, ca_file: Path | None = None, no_cache: bool = False) -> None:
    """Build the image from the packaged definition. Slow the first time, cached after."""
    missing = unlocked()
    if missing:
        raise EnvironmentProblem(
            f"tools.lock has no checksum for {', '.join(missing)}. Run `techwright tools lock` to record them"
        )
    with tempfile.TemporaryDirectory(prefix="techwright-image-") as folder:
        context = Path(folder) / "context"
        shutil.copytree(IMAGE_DIR, context, ignore=shutil.ignore_patterns("__pycache__"))
        for path in context.rglob("*"):  # a Windows checkout may have CRLF, which breaks shell scripts in the image
            if path.is_file():
                path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
        if ca_file is not None:
            if not ca_file.is_file():
                raise EnvironmentProblem(f"Certificate file not found: {ca_file}")
            shutil.copy2(ca_file, context / "extra-ca" / "extra-ca.crt")
        where = runtime.container_path(context)
        args = ["build", "--progress=plain", "--tag", runtime.image, "--file", f"{where}/Dockerfile"]
        for name in _PROXY_VARIABLES:
            if os.environ.get(name):
                args += ["--build-arg", f"{name}={os.environ[name]}"]
        if no_cache:
            args.append("--no-cache")
        logger.info("Building %s. The first build downloads several GB and can take 10 to 30 minutes", runtime.image)
        progress = BuildProgress()
        runtime.engine([*args, where], timeout=BUILD_TIMEOUT, on_line=progress)
    logger.info("Built %s in %s", runtime.image, progress.elapsed())


def ensure(runtime: Runtime, *, allow_build: bool = True, where: str | None = None) -> None:
    """Make sure the image exists: pulled from the registry ``where`` when it has it, else built when allowed.
    Otherwise say what to run."""
    if exists(runtime):
        return
    if pull(runtime, runtime.image, where):
        return
    if not allow_build:
        raise EnvironmentProblem(f"The tool image '{runtime.image}' is not built here. Run `techwright tools build`")
    logger.info("The tool image %s is not built here yet, so it is being built now", runtime.image)
    build(runtime)


def tags(runtime: Runtime) -> list[str]:
    found = set()
    for name in (IMAGE_NAME, OLD_IMAGE_NAME):
        result = runtime.engine(["image", "ls", "--format", "{{.Repository}}:{{.Tag}}", name])
        found |= {line.strip() for line in result.stdout.splitlines() if line.strip().startswith(name + ":")}
    return sorted(found)


def prune(runtime: Runtime) -> list[str]:
    """Remove every techwright tool image except the current one. Returns what was removed."""
    old = [tag for tag in tags(runtime) if tag != runtime.image]
    for tag in old:
        runtime.engine(["image", "rm", tag])
    return old


def save(runtime: Runtime, target: Path) -> None:
    """Write the image to a file, for machines that cannot build it."""
    runtime.engine(["save", "--output", runtime.container_path(target), runtime.image], timeout=1800)


def load(runtime: Runtime, source: Path) -> None:
    if not source.is_file():
        raise EnvironmentProblem(f"Image file not found: {source}")
    runtime.engine(["load", "--input", runtime.container_path(source)], timeout=1800)
