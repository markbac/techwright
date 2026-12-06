"""A light reading of the Structurizr DSL: where each element and relationship is defined, by file and line.

It is not a parser: structurizr-cli is the judge of what a workspace means. This only finds definitions, fast and
without a container, so that a finding about the model can be shown at its line, and so that ``[[c4:Identifier]]``
links can be checked as a page is linted. It follows ``!include`` of files and folders, and ``!identifiers
hierarchical``, under which a nested element is ``parent.child``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ELEMENTS = (
    "person", "softwareSystem", "container", "component", "deploymentNode", "infrastructureNode",
    "softwareSystemInstance", "containerInstance", "element",
)  # fmt: skip
_ELEMENT = re.compile(r"^(?:(?P<id>[\w.-]+)\s*=\s*)?(?P<kind>" + "|".join(ELEMENTS) + r")\b(?P<rest>.*)$")
_RELATIONSHIP = re.compile(
    r"^(?:(?P<id>[\w-]+)\s*=\s*)?(?P<source>[\w.-]+)?\s*->\s*(?P<destination>[\w.-]+)(?P<rest>.*)$"
)
_INCLUDE = re.compile(r"^!include\s+(\"[^\"]+\"|\S+)")
_IDENTIFIERS = re.compile(r"^!identifiers\s+(\w+)")
_BLOCK = re.compile(r"^(?P<word>[!\w.-]+)")
_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
MAX_FILES = 200  # an !include loop or a huge folder stops here


@dataclass(frozen=True)
class Definition:
    identifier: str  # as links and the model know it: parent.child under !identifiers hierarchical
    kind: str
    name: str
    file: Path
    line: int  # from 1


@dataclass(frozen=True)
class RelationshipDefinition:
    source: str
    destination: str
    description: str
    file: Path
    line: int
    identifier: str = ""


@dataclass
class Scan:
    """What a workspace defines, in the order its files define it."""

    elements: list[Definition] = field(default_factory=list)
    relationships: list[RelationshipDefinition] = field(default_factory=list)

    @property
    def identifiers(self) -> dict[str, Definition]:
        return {d.identifier: d for d in self.elements if d.identifier}

    def element(self, identifier: str | None = None, kind: str = "", name: str = "") -> Definition | None:
        """Where an element is defined: by its identifier, else by its kind and name."""
        if identifier:
            found = self.identifiers.get(identifier)
            if found:
                return found
        return next((d for d in self.elements if d.name == name and (not kind or d.kind == kind)), None)

    def relationship(self, source: str, destination: str, description: str = "") -> RelationshipDefinition | None:
        """Where a relationship between two identifiers is defined, its description deciding between several."""
        matches = [r for r in self.relationships if r.source == source and r.destination == destination]
        return next((r for r in matches if r.description == description), matches[0] if matches else None)


def _strip(line: str, in_comment: bool) -> tuple[str, bool]:
    """The line without comments, and whether a ``/* */`` comment is still open at its end."""
    out, at = [], 0
    while at < len(line):
        if in_comment:
            end = line.find("*/", at)
            if end < 0:
                return "".join(out), True
            at, in_comment = end + 2, False
            continue
        quote = line.find('"', at)
        starts = [i for i in (line.find("/*", at), line.find("//", at)) if i >= 0]
        start = min(starts) if starts else -1
        if start >= 0 and (quote < 0 or start < quote):
            out.append(line[at:start])
            if line.startswith("//", start):
                return "".join(out), False
            at, in_comment = start + 2, True
            continue
        if quote >= 0:
            close = quote + 1
            while close < len(line) and line[close] != '"':
                close += 2 if line[close] == "\\" else 1
            out.append(line[at : close + 1])
            at = close + 1
            continue
        out.append(line[at:])
        break
    text = "".join(out)
    return ("" if text.lstrip().startswith("#") else text), in_comment


class _Reader:
    def __init__(self) -> None:
        self.scan = Scan()
        self.hierarchical = False
        # Each open block: ("model" | "views" | "element" | "other", identifier of the element it belongs to or None)
        self.stack: list[tuple[str, str | None]] = []
        self.seen: set[Path] = set()

    def section(self) -> str:
        """``model``, ``views`` or ``other``: the outermost named block we are in below the workspace."""
        return next((kind for kind, _ in self.stack if kind in ("model", "views")), "other")

    def parent(self) -> str | None:
        return next((ident for kind, ident in reversed(self.stack) if kind == "element"), None)

    def read(self, path: Path) -> None:
        path = path.resolve()
        if path in self.seen or len(self.seen) >= MAX_FILES:
            return
        self.seen.add(path)
        try:
            lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        except OSError:
            return
        in_comment = False
        for number, raw in enumerate(lines, 1):
            text, in_comment = _strip(raw, in_comment)
            self.line(text.strip(), path, number)

    def line(self, text: str, path: Path, number: int) -> None:
        if not text:
            return
        include = _INCLUDE.match(text)
        if include:
            target = include.group(1).strip('"')
            if "://" not in target:
                full = (path.parent / target).resolve()
                for file in sorted(full.rglob("*.dsl")) if full.is_dir() else [full]:
                    self.read(file)
            return
        mode = _IDENTIFIERS.match(text)
        if mode:
            self.hierarchical = mode.group(1) == "hierarchical"
        opens, closes = text.count("{"), text.count("}")
        body = text.split("{", 1)[0].strip()
        kind, ident = "other", None
        if self.section() == "model" and body:
            element = _ELEMENT.match(body)
            relationship = None if element else _RELATIONSHIP.match(body)
            if element:
                ident = self.define(element, path, number)
                kind = "element"
            elif relationship:
                self.relate(relationship, path, number)
        elif body:
            word = _BLOCK.match(body)
            if word and word.group("word") in ("model", "views") and not self.stack[1:]:
                kind = word.group("word")
        for _ in range(max(0, closes - opens)):
            if self.stack:
                self.stack.pop()
        if opens > closes:
            self.stack.append((kind, ident))
            for _ in range(opens - closes - 1):
                self.stack.append(("other", None))

    def define(self, found: re.Match, path: Path, number: int) -> str | None:
        written = found.group("id")
        parent = self.parent()
        identifier = written or ""
        if written and self.hierarchical and parent and "." not in written:
            identifier = f"{parent}.{written}"
        strings = _STRING.findall(found.group("rest"))
        kind = found.group("kind")
        name = strings[0] if strings else ""
        if kind in ("containerInstance", "softwareSystemInstance"):
            name = found.group("rest").strip().split()[0] if found.group("rest").strip() else ""
        self.scan.elements.append(Definition(identifier, kind, name, path, number))
        return identifier or None

    def relate(self, found: re.Match, path: Path, number: int) -> None:
        source = found.group("source") or self.parent() or ""
        strings = _STRING.findall(found.group("rest"))
        self.scan.relationships.append(
            RelationshipDefinition(
                self.qualified(source), self.qualified(found.group("destination")), strings[0] if strings else "",
                path, number, found.group("id") or "",
            )
        )  # fmt: skip

    def qualified(self, name: str) -> str:
        """An identifier as written, made hierarchical when it names a sibling (``a -> b`` inside a system)."""
        if not self.hierarchical or "." in name or name == "this":
            return self.parent() or "" if name == "this" else name
        known = self.scan.identifiers
        parent = self.parent()
        while parent:
            if f"{parent}.{name}" in known:
                return f"{parent}.{name}"
            parent = parent.rpartition(".")[0] or None
        return name


def scan(workspace: Path) -> Scan:
    """The definitions of a ``.dsl`` workspace and the files it includes. A file that cannot be read adds nothing."""
    reader = _Reader()
    reader.read(Path(workspace))
    return reader.scan


_ERROR_AT = re.compile(r"(?P<message>.+?) at line (?P<line>\d+) of (?P<file>[^:]+?)(?::|$)")


@dataclass(frozen=True)
class SyntaxProblem:
    file: Path
    line: int
    message: str


def syntax_problem(output: str, workspace: Path, files: list[Path]) -> SyntaxProblem | None:
    """The first DSL error in structurizr-cli's output, at its file and line: the innermost file of an ``!include``.

    The CLI names files by their path in the tool container, so a file is matched to one of ``files`` (the
    workspace and what it includes) by the end of its path.
    """
    for line in output.splitlines():
        if "StructurizrDslParserException" not in line and " at line " not in line:
            continue
        found = _ERROR_AT.search(line.split("Exception: ", 1)[-1])
        if not found:
            continue
        named = Path(found.group("file").strip())
        best, score = Path(workspace), 0
        for candidate in files:
            parts = 0
            for mine, theirs in zip(reversed(candidate.parts), reversed(named.parts)):
                if mine != theirs:
                    break
                parts += 1
            if parts > score:
                best, score = candidate, parts
        return SyntaxProblem(best, int(found.group("line")), found.group("message").strip())
    return None
