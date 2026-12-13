"""Text directives that run before Markdown is parsed: includes, conditions and variables.

``[[INCLUDE: file.md]]``
    Put another Markdown file here. It is expanded in turn, and a file that includes itself is an error.
``[[INCLUDE-CODE: file.py]]``
    Put a file here as a fenced code block, verbatim. The language comes from the extension.
``[[IF: key]]``, ``[[IF: key == value]]``, ``[[NOT: key]]`` ... ``[[ENDIF]]``
    Keep the lines between only when the condition holds. Blocks may be nested.
``[[PAGEBREAK]]``
    A page break (a new slide in a deck), the same as a ``::: {.pagebreak}`` block.
``{{name}}``
    Replace with the value of a variable.
``[[LISTTABLE]]``, ``[[BLOCK: name]]`` ... ``[[ENDBLOCK]]``
    A table whose cells hold paragraphs, lists, merged cells and blocks: see :mod:`techwright.listtable`.
    Only when ``expand`` is asked for tables, as a document build does.

Directives on their own line, and ``{{name}}`` in running text, are the only forms recognised. Anything in
a fenced code block or an inline code span is left alone, so a document can show the syntax. Paths are
relative to the file that contains the directive. A mistake is an error that names the file and line,
never a silently dropped section; the one exception is an undefined variable, which is left as written
and reported, because ``{{`` is also ordinary text in many documents.
"""

from __future__ import annotations

import logging
import os
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from . import listtable
from .errors import ConversionError

logger = logging.getLogger(__name__)

MAX_DEPTH = 10

_INCLUDE = re.compile(r"^\[\[INCLUDE:\s*(?P<path>[^\]]+?)\s*\]\]\s*$")
_INCLUDE_CODE = re.compile(r"^\[\[INCLUDE-CODE:\s*(?P<path>[^\]]+?)\s*\]\]\s*$")
_IF = re.compile(r"^\[\[(?P<kind>IF|NOT):\s*(?P<expr>[^\]]+?)\s*\]\]\s*$")
_ENDIF = re.compile(r"^\[\[ENDIF\]\]\s*$")
_PAGEBREAK = re.compile(r"^\[\[PAGEBREAK\]\]\s*$")
_COMPARE = re.compile(r"""^(?P<key>\w+)\s*(?P<op>==|!=)\s*(?P<value>"[^"]*"|'[^']*'|\S+)$""")
_VARIABLE = re.compile(r"\{\{\s*(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_FENCE = re.compile(r"^ {0,3}(?P<fence>`{3,}|~{3,})")
_INLINE_CODE = re.compile(r"(?P<ticks>`+)(?P<body>.+?)(?P=ticks)")

_LANGUAGES = {
    ".yml": "yaml",
    ".md": "markdown",
    ".sh": "bash",
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
}


@dataclass(frozen=True)
class Problem:
    """A mistake in the directives of one file."""

    line: int
    message: str


class DirectiveError(ConversionError):
    """A directive cannot be applied. The message names the file and line."""


class Fence:
    """Tracks whether a line is inside a fenced code block, following CommonMark's closing rule."""

    def __init__(self) -> None:
        self.marker: str | None = None

    def inside(self, line: str) -> bool:
        """True for the lines of a fenced block, including the fences themselves."""
        match = _FENCE.match(line)
        if self.marker is None:
            if match:
                self.marker = match["fence"]
                return True
            return False
        closing = match and match["fence"][0] == self.marker[0] and len(match["fence"]) >= len(self.marker)
        if closing and not line.strip().strip(self.marker[0]):
            self.marker = None
        return True


def included(files) -> set[Path]:
    """``files`` and every file their ``[[INCLUDE:]]`` lines bring in, at any depth, resolved. A file that is not
    there yet (one a generator writes) is in the set, though what it would include is not."""
    seen: set[Path] = set()
    todo = [Path(f).resolve() for f in files]
    while todo:
        file = todo.pop()
        if file in seen:
            continue
        seen.add(file)
        try:
            text = file.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        fence = Fence()
        for line in text.splitlines():
            if not fence.inside(line) and (match := _INCLUDE.match(line)):
                todo.append((file.parent / match["path"]).resolve())
    return seen


def _truth(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false", "no", "off")
    return bool(value)


def _holds(expr: str, conditions: dict[str, Any]) -> bool:
    """Evaluate ``key`` or ``key == value``. A key that is not defined raises KeyError naming it."""
    match = _COMPARE.match(expr)
    key = match["key"] if match else expr
    if key not in conditions:
        raise KeyError(key)
    if not match:
        return _truth(conditions[key])
    same = str(conditions[key]) == match["value"].strip("\"'")
    return same if match["op"] == "==" else not same


def _substitute(line: str, variables: dict[str, Any], undefined: list[str]) -> str:
    """Replace ``{{name}}`` outside inline code spans."""

    def replace(match: re.Match) -> str:
        name = match["name"]
        if name in variables:
            return str(variables[name])
        undefined.append(name)
        return match[0]

    parts, last = [], 0
    for span in _INLINE_CODE.finditer(line):
        parts.append(_VARIABLE.sub(replace, line[last : span.start()]))
        parts.append(span[0])
        last = span.end()
    parts.append(_VARIABLE.sub(replace, line[last:]))
    return "".join(parts)


def _code_block(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig").rstrip("\r\n")
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    language = _LANGUAGES.get(path.suffix.lower(), path.suffix.lower().lstrip("."))
    return [f"{fence}{language}", *text.splitlines(), fence]


def expand(
    text: str,
    file: Path,
    variables: dict[str, Any] | None = None,
    conditions: dict[str, Any] | None = None,
    tables: bool = False,
) -> str:
    """Apply every directive in ``text``, which was read from ``file``. Raises :class:`DirectiveError`.

    With ``tables``, ``[[LISTTABLE]]`` tables become grid tables and ``[[BLOCK:]]`` definitions Divs.
    """
    shared = listtable.Shared.of(str(file)) if tables else None
    lines = _expand(text, Path(file), variables or {}, conditions or {}, (), 0, shared)
    for where, number, message in shared.problems() if shared else []:
        logger.warning(f"{where}:{number}: {message}")
    return "\n".join(lines) + ("\n" if lines and text.endswith("\n") else "")


def _substituted(line: str, variables, file: Path, number: int) -> str:
    undefined: list[str] = []
    line = _substitute(line, variables, undefined)
    for name in dict.fromkeys(undefined):
        logger.warning(f"{file}:{number}: variable '{name}' is not defined, so '{{{{{name}}}}}' is left as written")
    return line


def _expand(
    text, file: Path, variables, conditions, parents: tuple[Path, ...], depth: int, shared: listtable.Shared | None
) -> list[str]:
    """The lines of ``text``. ``shared`` holds the blocks of the source being expanded, or is None for no tables."""

    def fail(number: int, message: str) -> DirectiveError:
        return DirectiveError(f"{file}:{number}: {message}")

    if depth > MAX_DEPTH:
        raise DirectiveError(f"{file}: includes are nested more than {MAX_DEPTH} deep")
    out: list[str] = []
    fence = Fence()
    blocks: list[tuple[bool, int]] = []  # (condition held, line of the [[IF:]])
    rich = listtable.Tables(str(file), shared or listtable.Shared.of(str(file)))
    for number, line in enumerate(text.splitlines(), start=1):
        if rich.table is not None:
            if listtable.ROW.match(line):
                rich.table.add(number, _substituted(line, variables, file, number))
                continue
            out += rich.flush()
        if fence.inside(line):
            if all(held for held, _ in blocks):
                out.append(line)
            continue
        if match := _IF.match(line):
            try:
                held = _holds(match["expr"], conditions) != (match["kind"] == "NOT")
            except KeyError as exc:
                raise fail(number, f"condition '{exc.args[0]}' is not defined; add it under 'conditions'") from None
            blocks.append((held, number))
            continue
        if _ENDIF.match(line):
            if not blocks:
                raise fail(number, "[[ENDIF]] has no [[IF:]] or [[NOT:]] before it")
            blocks.pop()
            continue
        if not all(held for held, _ in blocks):
            continue
        if shared and (replaced := rich.directive(number, line)) is not None:
            out += replaced
            continue
        if _PAGEBREAK.match(line):
            out += ["", "::: {.pagebreak}", ":::", ""]
            continue
        if match := (_INCLUDE_CODE.match(line) or _INCLUDE.match(line)):
            target = (file.parent / match["path"]).resolve()
            if not target.is_file():
                raise fail(number, f"included file not found: {target}")
            if _INCLUDE_CODE.match(line):
                out += _code_block(target)
                continue
            if target in (file.resolve(), *parents):
                raise fail(number, f"{target.name} includes itself, directly or through other files")
            logger.debug(f"Including {target} from {file}:{number}")
            fragment = _without_front_matter(target.read_text(encoding="utf-8-sig"))
            lines = _expand(fragment, target, variables, conditions, (*parents, file.resolve()), depth + 1, shared)
            out += _rebased(lines, target.parent, file.parent)
            continue
        out.append(_substituted(line, variables, file, number))
    if blocks:
        raise fail(blocks[-1][1], "[[IF:]] or [[NOT:]] is never closed with [[ENDIF]]")
    out += rich.close()
    for number, message in rich.problems:
        logger.warning(f"{file}:{number}: {message}")
    if rich.errors:
        raise fail(*rich.errors[0])
    if rich.count:
        logger.info(f"{file}: {rich.count} [[LISTTABLE]] table(s) converted")
    return out


# A link or picture of Markdown, ](target) or ](<target> "title"), a reference definition, and an HTML src or href
_TARGETS = re.compile(
    r"(?P<lead>\]\(\s*<?)(?P<target>[^)\s>]+)|(?P<ref>^\s{0,3}\[[^\]]+\]:\s*<?)(?P<rtarget>\S+?)(?=>?(\s|$))"
    r"|(?P<attr>\b(?:src|href)=[\"'])(?P<atarget>[^\"']+)"
)


def _rebased(lines: list[str], source: Path, into: Path) -> list[str]:
    """The lines of a file in ``source`` with their relative links and pictures made relative to ``into``, the folder
    of the file that includes them, so they still point at the same files. Code is left as it is."""
    if source.resolve() == into.resolve():
        return lines
    prefix = Path(os.path.relpath(source, into)).as_posix()

    def move(target: str) -> str:
        if re.match(r"^([a-z][a-z0-9+.-]*:|#|/|\{|\$)", target, re.IGNORECASE):
            return target  # a web address, an anchor, a path from the root or a variable
        return posixpath.normpath(f"{prefix}/{target}") + ("/" if target.endswith("/") else "")

    def swap(match: re.Match) -> str:
        for lead, target in (("lead", "target"), ("ref", "rtarget"), ("attr", "atarget")):
            if match[lead] is not None:
                return match[lead] + move(match[target])
        return match.group(0)

    out, fence = [], Fence()
    for line in lines:
        if fence.inside(line):
            out.append(line)
            continue
        parts = line.split("`")  # inline code, between backticks, is left as it is
        out.append("`".join(_TARGETS.sub(swap, part) if i % 2 == 0 else part for i, part in enumerate(parts)))
    return out


def _without_front_matter(text: str) -> str:
    """An included file's front matter is its own: left in, pandoc would read it as the including document's
    metadata, and the last include's title would win. Blank lines take its place, so line numbers stay right."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip() != "---":
        return text
    for end in range(1, len(lines)):
        if lines[end].rstrip() in ("---", "..."):
            try:
                meta = yaml.safe_load("\n".join(lines[1:end]))
            except yaml.YAMLError:
                return text
            if not isinstance(meta, dict):  # Two horizontal rules, not front matter
                return text
            return "\n" * (end + 1) + "\n".join(lines[end + 1 :])
    return text


def check(text: str, file: Path, generated: frozenset[Path] = frozenset()) -> list[Problem]:
    """Mistakes in the directives of one file that do not need variables or conditions to find.

    That is: an [[ENDIF]] with nothing open, a block never closed, an include whose file is missing (unless it is
    one of the ``generated`` files, which a generator writes before a build), and the mistakes of [[LISTTABLE]]
    tables and their [[BLOCK:]]s.
    """
    problems: list[Problem] = []
    fence = Fence()
    open_lines: list[int] = []
    shared = listtable.Shared.of(str(file))
    rich = listtable.Tables(str(file), shared)
    for number, line in enumerate(text.splitlines(), start=1):
        if rich.table is not None:
            if listtable.ROW.match(line):
                rich.table.add(number, line)
                continue
            rich.flush()
        if fence.inside(line):
            continue
        if rich.directive(number, line) is not None:
            continue
        if _IF.match(line):
            open_lines.append(number)
        elif _ENDIF.match(line):
            if open_lines:
                open_lines.pop()
            else:
                problems.append(Problem(number, "[[ENDIF]] has no [[IF:]] or [[NOT:]] before it"))
        elif match := (_INCLUDE_CODE.match(line) or _INCLUDE.match(line)):
            target = (Path(file).parent / match["path"]).resolve()
            if not target.is_file() and target not in generated:
                problems.append(Problem(number, f"included file not found: {match['path']}"))
    problems += [Problem(n, "[[IF:]] or [[NOT:]] is never closed with [[ENDIF]]") for n in open_lines]
    rich.close()
    _block_names(text, Path(file), shared, (Path(file).resolve(),))
    problems += [Problem(number, message) for number, message in rich.problems + rich.errors]
    problems += [Problem(number, message) for where, number, message in shared.problems() if where == str(file)]
    return sorted(problems, key=lambda p: p.line)


_SLOT = re.compile(r"\[\[BLOCK:\s*(?P<name>[\w-]+)\s*\]\]")


def _block_names(text: str, file: Path, shared: listtable.Shared, seen: tuple[Path, ...]) -> None:
    """Add the blocks the files ``file`` includes define and use to ``shared``, so a block may be in either."""
    fence = Fence()
    for number, line in enumerate(text.splitlines(), start=1):
        if fence.inside(line):
            continue
        if seen[1:]:  # an included file: its own definitions and uses
            if match := listtable.BLOCK.match(line):
                shared.defined.setdefault(match["name"], (str(file), number))
            elif listtable.ROW.match(line):
                for slot in _SLOT.finditer(line):
                    shared.used.setdefault(slot["name"], (str(file), number))
        if match := _INCLUDE.match(line):
            target = (file.parent / match["path"]).resolve()
            if target.is_file() and target not in seen:
                _block_names(target.read_text(encoding="utf-8-sig"), target, shared, (*seen, target))
