"""What changed between two versions of a Structurizr model: elements, relationships, views and properties.

Structurizr numbers elements afresh on every export, so its ids say nothing about which element is which. An
element is matched by its identifier in the DSL when both versions have one (so a renamed element is a change,
not one removed and another added), else by its kind and its place: the names of the elements it is inside. A
relationship is matched by its ends and description, then by its ends alone. Implied relationships, which
Structurizr adds itself, are left out. A view is matched by its key.

The result is used in a file's history in techwright web, by ``techwright c4 diff`` and, as Markdown, in PR
comments and the revision history of documents built from a model.
"""

from __future__ import annotations

import io
import json
import logging
import subprocess
import tarfile
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

from techwright.errors import ConversionError

from .model import Element, Relationship, View, Workspace, load_workspace, workspace_from_dict

logger = logging.getLogger(__name__)

KINDS = ("added", "removed", "changed")
_ELEMENT_FIELDS = ("name", "description", "technology", "url")


@dataclass
class Change:
    kind: str  # added, removed or changed
    what: str  # element, relationship, view or workspace
    name: str  # how a reader knows it: "container 'Uplink Client' in Sensor Node"
    details: list[str] = field(default_factory=list)  # for a change: what changed, old and new


@dataclass
class ModelDiff:
    changes: list[Change] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.changes)

    def count(self, kind: str) -> int:
        return sum(c.kind == kind for c in self.changes)

    @property
    def summary(self) -> str:
        if not self.changes:
            return "No changes to the model"
        return ", ".join(f"{self.count(k)} {k}" for k in KINDS if self.count(k))

    def to_dict(self) -> dict:
        return {"summary": self.summary, "changes": [asdict(c) for c in self.changes]}

    def markdown(self, heading: str = "Model changes", level: int = 3) -> str:
        """The changes as Markdown, grouped by what changed, for a PR comment or a revision history."""
        lines = [f"{'#' * level} {heading}", "", self.summary + ".", ""]
        titles = {"workspace": "Workspace", "element": "Elements", "relationship": "Relationships", "view": "Views"}
        for what, title in titles.items():
            mine = [c for c in self.changes if c.what == what]
            if not mine:
                continue
            lines += [f"{'#' * (level + 1)} {title}", ""]
            for change in mine:
                lines.append(f"- **{change.kind.capitalize()}** {change.name}")
                lines += [f"  - {detail}" for detail in change.details]
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"


def _text(value) -> str:
    if isinstance(value, (list, tuple)):
        return ", ".join(value) or "none"
    if isinstance(value, dict):
        return ", ".join(f"{k}={v}" for k, v in value.items()) or "none"
    return f"'{value}'" if value else "nothing"


def _compare(old, new, fields: tuple[str, ...]) -> list[str]:
    details = []
    for name in fields:
        before, after = getattr(old, name), getattr(new, name)
        if before != after:
            details.append(f"{name}: {_text(before)} → {_text(after)}")
    return details


def _properties(old: dict, new: dict) -> list[str]:
    details = []
    for key in sorted(set(old) | set(new)):
        if old.get(key) != new.get(key):
            if key not in old:
                details.append(f"property {key} added: '{new[key]}'")
            elif key not in new:
                details.append(f"property {key} removed (was '{old[key]}')")
            else:
                details.append(f"property {key}: '{old[key]}' → '{new[key]}'")
    return details


class _Side:
    """One version of the model, with a stable key for each element."""

    def __init__(self, ws: Workspace) -> None:
        self.ws = ws
        self.keys: dict[str, str] = {}  # element id -> key
        self.by_key: dict[str, Element] = {}
        for element in ws.elements.values():
            key = self._key(element)
            self.keys[element.id] = key
            self.by_key.setdefault(key, element)

    def place(self, element: Element) -> list[str]:
        names, parent = [], element.parent_id
        while parent and parent in self.ws.elements:
            names.append(self.ws.elements[parent].name)
            parent = self.ws.elements[parent].parent_id
        environment = getattr(element, "environment", "") if element.kind == "deploymentNode" else ""
        return [*([environment] if environment else []), *reversed(names)]

    def _key(self, element: Element) -> str:
        if element.identifier:
            return "id:" + element.identifier
        return "at:" + "/".join([element.kind, *self.place(element), element.name])

    def label(self, element: Element) -> str:
        place = self.place(element)
        return f"{element.kind} '{element.name}'" + (f" in {' / '.join(place)}" if place else "")

    def end(self, element_id: str) -> str:
        return self.keys.get(element_id, element_id)

    def relationships(self) -> list[Relationship]:
        return [r for r in self.ws.relationships if r.linked_id is None]

    def rel_label(self, rel: Relationship) -> str:
        said = f" '{rel.description}'" if rel.description else ""
        return f"'{self.ws.name_of(rel.source_id)}' → '{self.ws.name_of(rel.destination_id)}'{said}"


def diff(old: Workspace, new: Workspace) -> ModelDiff:
    """The changes from ``old`` to ``new``."""
    a, b = _Side(old), _Side(new)
    changes: list[Change] = []

    workspace = _compare(old, new, ("name", "description")) + _properties(old.properties, new.properties)
    if workspace:
        changes.append(Change("changed", "workspace", f"'{new.name}'", workspace))

    # Elements, in the order the new model has them, then those removed in the old one's order
    for key, element in b.by_key.items():
        before = a.by_key.get(key)
        if before is None:
            changes.append(Change("added", "element", b.label(element)))
            continue
        details = _compare(before, element, _ELEMENT_FIELDS)
        if before.tags != element.tags:
            details.append(f"tags: {_text(before.tags)} → {_text(element.tags)}")
        details += _properties(before.properties, element.properties)
        if a.place(before) != b.place(element):
            details.append(
                f"moved: {' / '.join(a.place(before)) or 'top level'} → {' / '.join(b.place(element)) or 'top level'}"
            )
        if details:
            changes.append(Change("changed", "element", b.label(element), details))
    changes += [Change("removed", "element", a.label(e)) for k, e in a.by_key.items() if k not in b.by_key]

    # Relationships: the same ends and description, then the same ends (a changed description)
    def ends(side: _Side, rel: Relationship) -> tuple[str, str]:
        return side.end(rel.source_id), side.end(rel.destination_id)

    left = list(a.relationships())
    unmatched: list[Relationship] = []
    pairs: list[tuple[Relationship, Relationship]] = []
    for rel in b.relationships():
        same = next((r for r in left if ends(a, r) == ends(b, rel) and r.description == rel.description), None)
        if same is None:
            unmatched.append(rel)
            continue
        left.remove(same)
        pairs.append((same, rel))
    for rel in unmatched:
        same = next((r for r in left if ends(a, r) == ends(b, rel)), None)
        if same is None:
            changes.append(Change("added", "relationship", b.rel_label(rel)))
            continue
        left.remove(same)
        pairs.append((same, rel))
    for before, rel in pairs:
        details = _compare(before, rel, ("description", "technology"))
        if before.tags != rel.tags:
            details.append(f"tags: {_text(before.tags)} → {_text(rel.tags)}")
        details += _properties(before.properties, rel.properties)
        if details:
            changes.append(Change("changed", "relationship", b.rel_label(rel), details))
    changes += [Change("removed", "relationship", a.rel_label(r)) for r in left]

    # Views
    old_views = {v.key: v for v in old.views}
    for view in new.views:
        before = old_views.pop(view.key, None)
        if before is None:
            changes.append(Change("added", "view", _view_label(view)))
            continue
        details = _compare(before, view, ("title", "description", "kind"))
        scope_a = a.end(before.scope_id) if before.scope_id else None
        scope_b = b.end(view.scope_id) if view.scope_id else None
        if scope_a != scope_b:
            details.append(f"scope: {old.name_of(before.scope_id or '')} → {new.name_of(view.scope_id or '')}")
        shown_a = {a.end(e) for e in before.element_ids}
        shown_b = {b.end(e) for e in view.element_ids}
        for key in sorted(shown_b - shown_a):
            details.append(f"shows {b.label(b.by_key[key])}" if key in b.by_key else f"shows {key}")
        for key in sorted(shown_a - shown_b):
            details.append(f"no longer shows {a.label(a.by_key[key])}" if key in a.by_key else f"no longer shows {key}")
        if details:
            changes.append(Change("changed", "view", _view_label(view), details))
    changes += [Change("removed", "view", _view_label(v)) for v in old_views.values()]
    return ModelDiff(changes)


def _view_label(view: View) -> str:
    return f"{view.kind} view '{view.heading}'" + (f" ({view.key})" if view.title and view.title != view.key else "")


# --- a workspace as it was at a commit ----------------------------------------------------------------------


def _git(repo: Path, *args: str, binary: bool = False):
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=120, check=False)
    if done.returncode != 0:
        raise ConversionError(f"git {args[0]} failed: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout if binary else done.stdout.decode("utf-8", "replace")


def workspace_at(
    file: Path, commit: str, cache: Path, runtime: Callable | None = None, cli: str | None = None
) -> Workspace | None:
    """The model of ``file`` (a ``.dsl`` or ``workspace.json`` in a Git repository) as it was at ``commit``, or None
    when the file was not there then. The DSL is read with everything beside it, as ``!include`` needs, and its
    model is kept in ``cache`` by commit, so a history is read once."""
    from .structurizr import workspace_json

    file = Path(file).resolve()
    top = Path(_git(file.parent, "rev-parse", "--show-toplevel").strip()).resolve()
    below = PurePosixPath(file.relative_to(top).as_posix())
    full = _git(top, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}").strip()
    if file.suffix == ".json":
        try:
            return workspace_from_dict(json.loads(_git(top, "show", f"{full}:{below}")))
        except ConversionError:
            return None
    kept = cache / "history" / f"{full[:16]}-{'_'.join(below.parts)}.json"
    if kept.is_file():
        return load_workspace(kept)
    listed = _git(top, "ls-tree", "--name-only", full, "--", str(below)).strip()
    if not listed:
        return None
    folder = str(below.parent) if str(below.parent) != "." else "."
    archive = _git(top, "archive", "--format=tar", full, "--", folder, binary=True)
    with tempfile.TemporaryDirectory(prefix="techwright-c4-at-") as tmp:
        _extract(archive, Path(tmp))
        made = workspace_json(Path(tmp) / below, Path(tmp) / ".json", runtime, cli)
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(made.read_text(encoding="utf-8"), encoding="utf-8")
    return load_workspace(kept)


def _extract(archive: bytes, target: Path) -> None:
    """Unpack a ``git archive``: plain files and folders only, all inside ``target``."""
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar.getmembers():
            path = (target / member.name).resolve()
            if not (member.isfile() or member.isdir()) or target.resolve() not in (path, *path.parents):
                continue  # links and anything that would land outside are left out
            if member.isdir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            source = tar.extractfile(member)
            path.write_bytes(source.read() if source else b"")


def previous_commit(file: Path, commit: str) -> str | None:
    """The last commit before ``commit`` that changed the folder of ``file`` (the workspace and what it includes),
    or None when there is none."""
    file = Path(file).resolve()
    parent = subprocess.run(["git", "-C", str(file.parent), "rev-parse", "--verify", "--quiet", f"{commit}^"],
                            capture_output=True, timeout=60, check=False)  # fmt: skip
    if parent.returncode != 0:
        return None
    return _git(file.parent, "log", "--format=%H", "-n", "1", f"{commit}^", "--", ".").strip() or None
