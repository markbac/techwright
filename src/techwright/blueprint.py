"""Blueprints: the structure of a space, as a folder of plain files.

A blueprint is a folder with a ``blueprint.yml``, page templates and a skeleton. One is named in ``techwright.yml``
with ``blueprint:`` (for the project's folder) or under a space of ``spaces:``, by the name of a blueprint shipped
with techwright (``arc42``, ``diataxis``, ``johnny-decimal``, ``para``, ``requirements``) or by a path (``./blueprints/ours``). ``blueprint.yml`` holds:

``title``, ``description``, ``licence``
    What it is, and the licence of its files when that is not techwright's own.
``types``
    The page types: each with a ``title``, a ``description``, the ``folder`` its new pages go in, a ``template``,
    the front matter fields it needs (``schema``) and the ``headings`` it needs.
``schema``
    Front matter fields of every page of the space (as the ``fields`` of a ``front-matter`` lint rule).
``rules``
    More structure rules (``lint.structure``), for the pages of the space only.
``views``
    ``coverage``: a page the build writes, of what is written and what is missing (the ``coverage`` generator).
    ``generators``: more pages the build writes, as under ``content.generators``: each a ``type``, an ``output``
    (below the space) and its options. ``{space}`` in an option is the space's folder, from the project's.
``archive``
    A folder that "Archive" in the web editor moves a page or folder to, changing the links to it.
``numbering``
    ``johnny-decimal``: a new page is made in a category folder and given its next ID (see ``johnny``).

The ``skeleton`` folder beside it is copied into a new space by ``techwright init --blueprint``, and a template's
first lines, when they are an HTML comment, are notes about the template (its guidance and attribution), which are
not copied into the page. ``{{title}}``, ``{{date}}``, ``{{author}}``, ``{{type}}``, ``{{name}}`` and, when numbered, ``{{id}}`` are filled in.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

from .lint.structure import Field, StructureRule, StructureRuleError, parse_rules

SHIPPED = Path(__file__).with_name("blueprints")
FILE = "blueprint.yml"
_KEYS = ("title", "description", "licence", "types", "schema", "rules", "views", "archive", "numbering")
NUMBERINGS = ("johnny-decimal",)
_TYPE_KEYS = ("title", "description", "folder", "template", "schema", "headings")
_COVERAGE_KEYS = ("output", "by", "chapters", "topic", "stub_words", "title")
_NOTES = re.compile(r"\A\s*<!--.*?-->[ \t]*\n+", re.DOTALL)
_VARIABLE = re.compile(r"\{\{\s*(\w+)\s*\}\}")


class BlueprintError(ValueError):
    """A blueprint cannot be found or is not valid. The message names the file and the place."""


@dataclass(frozen=True)
class PageType:
    name: str
    title: str
    description: str = ""
    folder: str = "."  # below the space
    template: Path | None = None


@dataclass(frozen=True)
class Blueprint:
    name: str
    folder: Path
    title: str
    description: str = ""
    licence: str | None = None
    types: dict[str, PageType] = field(default_factory=dict)
    rules: tuple[StructureRule, ...] = ()
    coverage: dict[str, Any] | None = None
    archive: str | None = None
    generators: tuple[dict[str, Any], ...] = ()  # views.generators, as written
    numbering: str | None = None  # "johnny-decimal": new pages are numbered from doc-numbers.yml

    @property
    def skeleton(self) -> Path:
        return self.folder / "skeleton"

    def rules_for(self, space: Path, *, controlled: bool = False) -> list[StructureRule]:
        """The blueprint's lint rules, for the pages below ``space`` only; and a page in a type's folder is of that type.

        In a space under document control (``controlled``), the statuses of document control apply (Draft, In review,
        Approved, ...), checked by its own rule, so the blueprint's list of ``status`` values is left out."""
        space = Path(space).resolve()
        rules = [replace(rule, folder=space) for rule in self.rules]
        if controlled:
            rules = [_without_status_values(rule) for rule in rules]
        for kind, page_type in self.types.items():
            if page_type.folder not in (".", ""):
                fields = (Field("type", True, (kind,)),)
                rules.append(StructureRule(f"{self.name}/{kind}/folder", "front-matter", fields=fields,
                                           folder=space / page_type.folder))  # fmt: skip
        return rules

    def new_page(
        self, kind: str, title: str, author: str = "", today: datetime.date | None = None,
        *, space: Path | None = None, at: Path | None = None,
    ) -> tuple[str, str]:  # fmt: skip
        """The path below the space and the text of a new page of a type.

        With ``numbering: johnny-decimal`` the page goes in the category folder at ``at`` (a folder or page of the
        ``space``), named and given the category's next ID, which ``{{id}}`` in the template is. That ID is
        recorded in ``doc-numbers.yml`` at once."""
        page_type = self.types.get(kind)
        if page_type is None:
            raise BlueprintError(f"The blueprint {self.name} has no page type '{kind}'. Types: {', '.join(self.types)}")
        template = page_type.template.read_text(encoding="utf-8") if page_type.template else "# {{title}}\n\n"
        values = {"title": title, "type": kind, "author": author}
        if self.numbering == "johnny-decimal":
            from .johnny import NumberingError, assign

            if space is None:
                raise BlueprintError(f"The blueprint {self.name} numbers its pages: say which space they are in")
            try:
                path, ident = assign(space, at or space, title)
            except NumberingError as exc:
                raise BlueprintError(str(exc)) from None
            text = render(template, {**values, "id": ident}, today)
            return Path(path).resolve().relative_to(Path(space).resolve()).as_posix(), text
        text = render(template, values, today)
        folder = "" if page_type.folder in (".", "") else page_type.folder.strip("/") + "/"
        return f"{folder}{slug(title)}.md", text


def shipped() -> list[str]:
    """The names of the blueprints that come with techwright."""
    return sorted(p.parent.name for p in SHIPPED.glob(f"*/{FILE}"))


def find(name: str, root: Path) -> Path:
    """The folder of a blueprint: a shipped one by name, or a path relative to ``root``."""
    if "/" in name or "\\" in name or name.startswith("."):
        folder = (Path(root) / name).resolve()
    else:
        folder = SHIPPED / name
    if not (folder / FILE).is_file():
        known = ", ".join(shipped())
        raise BlueprintError(f"There is no blueprint '{name}': name one of {known}, or a folder with a {FILE}")
    return folder


def load(name: str, root: Path) -> Blueprint:
    folder = find(name, root)
    path = folder / FILE
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        raise BlueprintError(f"{path}: cannot read it: {exc}") from None
    return parse(data, folder, folder.name if folder.parent == SHIPPED else name)


def parse(data: Any, folder: Path, name: str) -> Blueprint:
    where = str(folder / FILE)
    if not isinstance(data, dict):
        raise BlueprintError(f"{where} must be a mapping")
    _only(data, _KEYS, where)
    types: dict[str, PageType] = {}
    rules: list[dict] = []
    if "schema" in data:
        rules.append({"id": f"{name}/schema", "type": "front-matter", "fields": data["schema"]})
    raw_types = data.get("types") or {}
    if not isinstance(raw_types, dict):
        raise BlueprintError(f"{where}: types must be a mapping of page types")
    for kind, raw in raw_types.items():
        kind, place = str(kind), f"{where}: types.{kind}"
        raw = raw or {}
        if not isinstance(raw, dict):
            raise BlueprintError(f"{place} must be a mapping")
        _only(raw, _TYPE_KEYS, place)
        template = None
        if raw.get("template"):
            template = (folder / str(raw["template"])).resolve()
            if not template.is_file():
                raise BlueprintError(f"{place}.template: {raw['template']} is not there")
        types[kind] = PageType(kind, str(raw.get("title") or kind), str(raw.get("description") or "").strip(),
                               str(raw.get("folder") or "."), template)  # fmt: skip
        if "schema" in raw:
            rules.append({"id": f"{name}/{kind}/schema", "type": "front-matter", "fields": raw["schema"],
                          "page_types": [kind]})  # fmt: skip
        if "headings" in raw:
            rules.append({"id": f"{name}/{kind}/headings", "type": "required-headings", "headings": raw["headings"],
                          "page_types": [kind]})  # fmt: skip
    extra = data.get("rules") or []
    if not isinstance(extra, list):
        raise BlueprintError(f"{where}: rules must be a list of structure rules")
    try:
        parsed = parse_rules(rules + extra, where)
    except StructureRuleError as exc:
        raise BlueprintError(str(exc)) from None
    views = data.get("views") or {}
    if not isinstance(views, dict):
        raise BlueprintError(f"{where}: views must be a mapping")
    _only(views, ("coverage", "generators"), f"{where}: views")
    generators = views.get("generators") or []
    if not isinstance(generators, list) or not all(
        isinstance(g, dict) and g.get("type") and g.get("output") for g in generators
    ):
        raise BlueprintError(f"{where}: views.generators must be a list of generators, each with a type and an output")
    numbering = data.get("numbering")
    if numbering is not None and numbering not in NUMBERINGS:
        raise BlueprintError(f"{where}: numbering must be one of {', '.join(NUMBERINGS)}")
    coverage = views.get("coverage")
    if coverage is not None:
        if not isinstance(coverage, dict):
            raise BlueprintError(f"{where}: views.coverage must be a mapping")
        _only(coverage, _COVERAGE_KEYS, f"{where}: views.coverage")
        coverage = {"output": "coverage.md", **coverage}
    return Blueprint(
        name=name, folder=folder, title=str(data.get("title") or name),
        description=str(data.get("description") or "").strip(),
        licence=str(data["licence"]).strip() if data.get("licence") else None,
        types=types, rules=tuple(parsed), coverage=coverage,
        archive=str(data["archive"]).strip("/") if data.get("archive") else None,
        generators=tuple(dict(g) for g in generators), numbering=numbering,
    )  # fmt: skip


def _without_status_values(rule: StructureRule) -> StructureRule:
    if rule.type != "front-matter" or not rule.fields:
        return rule
    fields = tuple(replace(f, values=None) if f.name == "status" else f for f in rule.fields)
    return replace(rule, fields=fields)


def render(template: str, values: dict[str, str], today: datetime.date | None = None) -> str:
    """A template's text with its notes left out and its ``{{variables}}`` filled in; unknown ones are kept."""
    known = {"date": (today or datetime.date.today()).isoformat(), **values}
    return _VARIABLE.sub(lambda m: str(known.get(m.group(1), m.group(0))), _NOTES.sub("", template, count=1))


def slug(title: str) -> str:
    return re.sub(r"[^\w]+", "-", title.strip().lower()).strip("-") or "page"


def _only(data: dict, allowed, where: str) -> None:
    for key in data:
        if key not in allowed:
            raise BlueprintError(f"unknown key '{key}' in {where}. Allowed: {', '.join(sorted(allowed))}")


# --- the blueprint of a page -----------------------------------------------------------------------


def space_of(path: Path, top: Path) -> tuple[Path, Blueprint] | None:
    """The deepest space with a blueprint that holds ``path``, looking no higher than ``top``: its folder and blueprint.

    A folder's ``techwright.yml`` names one with ``blueprint:`` for the folder, or under a space of ``spaces:``.
    """
    from .config import CONFIG_NAMES

    path, top = Path(path).resolve(), Path(top).resolve()
    folder = path if path.is_dir() else path.parent
    while True:
        config = next((folder / n for n in CONFIG_NAMES if (folder / n).is_file()), None)
        if config:
            try:
                data = yaml.safe_load(config.read_text(encoding="utf-8-sig")) or {}
            except (yaml.YAMLError, OSError, UnicodeDecodeError):
                data = {}
            data = data if isinstance(data, dict) else {}
            named = []
            for raw in (data.get("spaces") or {}).values() if isinstance(data.get("spaces"), dict) else ():
                if isinstance(raw, dict) and raw.get("blueprint") and raw.get("path"):
                    space = (folder / str(raw["path"])).resolve()
                    if space == path or space in path.parents:
                        named.append((space, str(raw["blueprint"])))
            if data.get("blueprint"):
                named.append((folder, str(data["blueprint"])))
            if named:
                space, name = max(named, key=lambda item: len(item[0].parts))
                return space, load(name, folder)
        if folder == top or top not in folder.parents:
            return None
        folder = folder.parent
