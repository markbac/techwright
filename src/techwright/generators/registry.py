"""Finding and running generators."""

from __future__ import annotations

import importlib
import logging
from collections.abc import Callable
from contextvars import ContextVar
from importlib.metadata import entry_points
from pathlib import Path
from typing import TYPE_CHECKING

from techwright.errors import ConversionError

if TYPE_CHECKING:
    from techwright.config import GeneratorSpec, ProjectConfig

logger = logging.getLogger(__name__)

ENTRY_POINT_GROUP = "techwright.generators"
Generator = Callable[["GeneratorSpec", "ProjectConfig"], str]


class GeneratorError(ConversionError):
    """A generator could not make its Markdown. The message names the generator."""


_RUNTIME: ContextVar[Callable | None] = ContextVar("generator_runtime", default=None)


def tool_runtime(project: ProjectConfig):
    """The tool container for a generator that runs a tool: the caller's, else one of the project's settings."""
    given = _RUNTIME.get()
    if given is not None:
        return given()
    if id(project) not in _CONNECTED:
        from techwright.runtime import connect

        _CONNECTED[id(project)] = connect(project.runtime)
    return _CONNECTED[id(project)]


_CONNECTED: dict[int, object] = {}


def _builtins() -> dict[str, Generator]:
    from . import builtin

    return dict(builtin.GENERATORS)


def available() -> dict[str, Generator]:
    """Every generator type: the built-in ones, then those packages register under ``techwright.generators``."""
    found = _builtins()
    for entry in entry_points(group=ENTRY_POINT_GROUP):
        if entry.name in found:
            logger.debug(f"The generator {entry.name} of {entry.value} is a built-in name, so it is not used")
            continue
        found[entry.name] = _lazy(entry)
    return found


def _lazy(entry) -> Generator:
    def run(spec, project):
        return entry.load()(spec, project)

    return run


def load_callable(target: str) -> Generator:
    """``package.module:function``."""
    module, _, name = target.partition(":")
    if not module or not name:
        raise GeneratorError(f"'{target}' is not module:function")
    try:
        return getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError) as exc:
        raise GeneratorError(f"Cannot load the generator {target}: {exc}") from exc


def for_documents(project: ProjectConfig, documents: list[str]) -> list[str]:
    """The generators whose output is a source of one of ``documents``, or is included by one at any depth, so a
    build of those runs only them."""
    from techwright.directives import included

    sources = included(s.file for name in documents for s in project.documents[name].sources)
    return [spec.name for spec in project.generators if spec.output.resolve() in sources]


def generate_included(source: Path, runtime: Callable | None = None) -> list[Path]:
    """Write the generated pages that ``source`` includes, at any depth, and that are not there yet, so the page
    builds on its own: an arc42 chapter includes generated/context.md, which is not in Git. Its project is the
    nearest techwright.yml. A page that is there already is left as it is (``techwright generate`` refreshes it).
    Returns the files written."""
    from techwright.config import find_config, load_config
    from techwright.directives import included

    found = find_config(Path(source).parent)
    if found is None:
        return []
    project = load_config(found)
    wanted = included([source])
    names = [s.name for s in project.generators if s.output.resolve() in wanted and not s.output.exists()]
    return run_generators(project, names, runtime=runtime) if names else []


def run_generators(
    project: ProjectConfig, names: list[str] | None = None, runtime: Callable | None = None
) -> list[Path]:
    """Run the generators of ``project`` (or the ones named), in order. Returns the files that changed.

    ``runtime`` returns the tool container, for the generators that run a tool. Without it, one is connected
    from the project's settings when a generator first needs it.
    """
    token = _RUNTIME.set(runtime)
    try:
        return _run_all(project, names)
    finally:
        _RUNTIME.reset(token)


def _run_all(project: ProjectConfig, names: list[str] | None) -> list[Path]:
    specs = project.generators
    if names:
        unknown = [name for name in names if name not in {spec.name for spec in specs}]
        if unknown:
            raise GeneratorError(
                f"Unknown generator(s): {', '.join(unknown)}. Defined: {', '.join(s.name for s in specs) or 'none'}"
            )
        specs = [spec for spec in specs if spec.name in names]
    registry = available()
    changed: list[Path] = []
    for spec in specs:
        generate = load_callable(spec.options["callable"]) if spec.type == "python" else registry.get(spec.type)
        if generate is None:
            raise GeneratorError(
                f"content.generators: '{spec.name}' has the unknown type '{spec.type}'. Types: {', '.join(sorted(registry))}"
            )
        logger.info(f"Generating {spec.name} ({spec.type})")
        try:
            text = generate(spec, project)
        except GeneratorError:
            raise
        except Exception as exc:  # a generator of someone else's must not hide where it failed
            raise GeneratorError(
                f"The generator {spec.name} ({spec.type}) failed: {type(exc).__name__}: {exc}"
            ) from exc
        if not isinstance(text, str):
            raise GeneratorError(
                f"The generator {spec.name} ({spec.type}) returned {type(text).__name__}, not Markdown text"
            )
        text = text.rstrip() + "\n"
        old = spec.output.read_text(encoding="utf-8") if spec.output.is_file() else None
        if old != text:
            spec.output.parent.mkdir(parents=True, exist_ok=True)
            spec.output.write_text(text, encoding="utf-8", newline="\n")
            changed.append(spec.output)
            logger.info(f"Wrote {spec.output}")
    return changed
