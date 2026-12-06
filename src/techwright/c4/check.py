"""Rules for the model itself: elements, containers and relationships that lack the text a document needs.

Each finding names the element or relationship it is about, so :func:`locate` can put it at the line of the
``.dsl`` file that defines it, where the editor shows it. A workspace that does not read at all is one finding,
C4000, at the line structurizr-cli names.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from techwright.lint.config import LintConfig

from .dsl import Scan, SyntaxProblem
from .model import Container, Element, Person, Relationship, SoftwareSystem, Workspace

RULES = {
    "C4000": ("error", "The workspace cannot be read"),
    "C4001": ("warning", "Element without a description"),
    "C4002": ("warning", "Container without a technology"),
    "C4003": ("warning", "Relationship without a description"),
    "C4004": ("info", "Element with no relationships"),
}  # fmt: skip


@dataclass(frozen=True)
class ModelIssue:
    file: Path
    rule: str
    severity: str
    message: str
    line: int = 1
    element: str | None = None  # the id of the element it is about, in the workspace JSON
    relationship: str | None = None  # or of the relationship

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.severity} {self.rule} {self.message}"


def check_model(ws: Workspace, file: Path, config: LintConfig | None = None) -> list[ModelIssue]:
    """Issues in the model, with the severities of ``lint.rules`` (a rule set to ``off`` is skipped)."""
    config = config or LintConfig()

    def issue(rule: str, message: str, element: Element | None = None, rel: Relationship | None = None):
        if rule in config.disabled_rules:
            return None
        return ModelIssue(file, rule, config.severities.get(rule, RULES[rule][0]), message,
                          element=element.id if element else None, relationship=rel.id if rel else None)  # fmt: skip

    found: list[ModelIssue | None] = []
    used = {r.source_id for r in ws.relationships} | {r.destination_id for r in ws.relationships}
    for element in ws.elements.values():
        if element.kind.endswith("Instance") or element.kind in ("deploymentNode", "infrastructureNode"):
            continue
        if not element.description:
            found.append(issue("C4001", f"{element.kind} '{element.name}' has no description", element))
        if isinstance(element, Container) and not element.technology:
            found.append(issue("C4002", f"container '{element.name}' has no technology", element))
        top_level = isinstance(element, (Person, SoftwareSystem))
        if top_level and element.id not in used and not any(c.id in used for c in element.children):
            found.append(issue("C4004", f"{element.kind} '{element.name}' has no relationships", element))
    for rel in ws.relationships:
        if rel.linked_id is None and not rel.description:
            found.append(
                issue(
                    "C4003",
                    f"the relationship from '{ws.name_of(rel.source_id)}' to '{ws.name_of(rel.destination_id)}' has no description",
                    rel=rel,
                )
            )
    return sorted((i for i in found if i), key=lambda i: (i.rule, i.message))


def locate(issues: list[ModelIssue], ws: Workspace, scan: Scan) -> list[ModelIssue]:
    """The issues at the file and line that define what each is about. One that cannot be placed stays where it is."""
    placed = []
    for issue in issues:
        where = None
        if issue.element:
            element = ws.element(issue.element)
            if element:
                where = scan.element(element.identifier, element.kind, element.name)
        elif issue.relationship:
            rel = next((r for r in ws.relationships if r.id == issue.relationship), None)
            if rel:
                source, destination = ws.element(rel.source_id), ws.element(rel.destination_id)
                if source and destination and source.identifier and destination.identifier:
                    where = scan.relationship(source.identifier, destination.identifier, rel.description)
        placed.append(replace(issue, file=where.file, line=where.line) if where else issue)
    return sorted(placed, key=lambda i: (str(i.file), i.line, i.rule))


def check_workspace(
    file: Path, cache: Path, runtime=None, cli: str | None = None, config: LintConfig | None = None
) -> tuple[Workspace | None, list[ModelIssue]]:
    """Read a workspace with structurizr-cli and check it: the model (None when it does not read) and its issues,
    each at its line. A workspace the CLI refuses is one C4000 issue. Raises EnvironmentProblem when there is no
    tool container to read it with."""
    from techwright.errors import ToolFailed

    from .dsl import scan, syntax_problem
    from .model import load_workspace
    from .structurizr import includes, workspace_json

    file = Path(file)
    try:
        ws = load_workspace(workspace_json(file, cache, runtime, cli))
    except ToolFailed as exc:
        files = includes(file) if file.suffix == ".dsl" else [file.resolve()]
        return None, [unreadable(syntax_problem(str(exc), file.resolve(), files), file, str(exc), config)]
    issues = check_model(ws, file, config)
    return ws, locate(issues, ws, scan(file)) if file.suffix == ".dsl" else issues


def unreadable(problem: SyntaxProblem | None, file: Path, message: str, config: LintConfig | None = None) -> ModelIssue:
    """C4000: the workspace does not read, at the line that fails when structurizr-cli says which."""
    config = config or LintConfig()
    severity = config.severities.get("C4000", RULES["C4000"][0])
    if problem:
        return ModelIssue(problem.file, "C4000", severity, problem.message, problem.line)
    lines = [line.strip() for line in message.splitlines() if line.strip()]
    said = next((line.split("Exception: ", 1)[1] for line in lines if "Exception: " in line and "UnknownHost" not in line),
                lines[0] if lines else "the workspace cannot be read")  # fmt: skip
    return ModelIssue(file, "C4000", severity, said)
