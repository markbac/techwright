"""Structure rules: project conventions that neither the style rules nor markdownlint can know.

The engine runs a handful of rule *types*. What to flag, how severely and what to say is configuration
(``lint.structure`` in ``techwright.yml``), so a project's conventions are data, not code.

Rule types
    ``manifest-file-exists``  a source listed under a document does not exist.
    ``regex-line``            flag every line matching ``pattern``. ``scope_prefix`` limits it to lines starting
                              with that text, ``exclude_pattern`` suppresses a match that is already right.
    ``blank-line-between``    flag a blank line between two lines that both match ``pattern`` (a loose list).
    ``path-exists``           ``pattern`` has one group, a path that must exist relative to the file.
    ``balanced-markers``      each ``open_pattern`` needs a later ``close_pattern``, and the other way round.
    ``requires-caption``      the line after a ``table``, ``image``, ``fence`` or ``line`` (``trigger_pattern``)
                              must match ``required_pattern``.
    ``cross-file-anchors``    every ``#anchor`` link must match a heading anchor of the whole document, with
                              pandoc's ``-1`` and ``-2`` suffixes for repeated headings.
    ``front-matter``          the front matter ``fields`` a page needs or may have: ``required``, the allowed
                              ``values`` or a ``pattern`` for each.
    ``required-headings``     the ``headings`` a page needs, in that ``order`` unless ``order: false``.
    ``content``               what the text of a page is like: ``steps: required`` (a numbered list) or
                              ``steps: forbidden``, ``max_paragraph_words`` (no paragraph longer), and
                              ``required_pattern`` (some line of the text must match it).
    ``unique``                the front matter ``field`` has a value no other page of the space (or the project)
                              has, such as the ID of a requirement.

``page_types`` limits a rule to pages whose front matter ``type`` is one of them. A blueprint's rules are also
limited to the folder of the space that uses it.

Fenced code is never searched, and neither are inline code spans, so a document can show the syntax.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import yaml

from techwright.directives import Fence

from .model import SEVERITIES, LintIssue

logger = logging.getLogger(__name__)

CATEGORY = "Structure"
TYPES = (
    "manifest-file-exists", "regex-line", "blank-line-between", "path-exists", "balanced-markers",
    "requires-caption", "cross-file-anchors", "front-matter", "required-headings", "content", "unique",
)  # fmt: skip
STEPS = ("required", "forbidden")
BLOCKS = ("table", "image", "fence", "line")
# Rules of the createdocs bundle that techwright replaces: both callout spellings are accepted.
SUPERSEDED = {"structure/admonition-legacy-format": "both callout spellings are accepted"}

_KEYS = {
    "id", "type", "enabled", "severity", "message", "pattern", "exclude_pattern", "scope_prefix", "open_pattern",
    "close_pattern", "unmatched_open_message", "unmatched_close_message", "block", "languages", "div_languages",
    "trigger_pattern", "required_pattern", "collision_severity", "collision_message", "fields", "headings", "order",
    "page_types", "steps", "max_paragraph_words", "field",
}  # fmt: skip
_PATTERN_KEYS = ("pattern", "exclude_pattern", "open_pattern", "close_pattern", "trigger_pattern", "required_pattern")
_REQUIRED = {
    "regex-line": ("pattern",),
    "blank-line-between": ("pattern",),
    "path-exists": ("pattern",),
    "balanced-markers": ("open_pattern", "close_pattern"),
    "requires-caption": ("block", "required_pattern"),
    "cross-file-anchors": ("message",),
    "manifest-file-exists": (),
    "front-matter": ("fields",),
    "required-headings": ("headings",),
    "content": (),
    "unique": ("field",),
}
_FIELD_KEYS = ("required", "values", "pattern")  # fmt: skip


class StructureRuleError(ValueError):
    """A rule in the configuration is not valid. The message names the rule."""


@dataclass(frozen=True)
class StructureRule:
    id: str
    type: str
    severity: str = "warning"
    message: str = ""
    enabled: bool = True
    pattern: re.Pattern | None = None
    exclude_pattern: re.Pattern | None = None
    scope_prefix: str | None = None
    open_pattern: re.Pattern | None = None
    close_pattern: re.Pattern | None = None
    unmatched_open_message: str | None = None
    unmatched_close_message: str | None = None
    block: str | None = None
    languages: tuple[str, ...] | None = None
    div_languages: tuple[str, ...] | None = None
    trigger_pattern: re.Pattern | None = None
    required_pattern: re.Pattern | None = None
    collision_severity: str | None = None
    collision_message: str | None = None
    fields: tuple[Field, ...] = ()
    headings: tuple[str, ...] = ()
    order: bool = True
    page_types: tuple[str, ...] | None = None
    folder: Path | None = None  # only pages below it: set for a blueprint's rules, to the folder of its space
    steps: str | None = None  # content: "required" or "forbidden"
    max_paragraph_words: int | None = None  # content
    field: str | None = None  # unique


@dataclass(frozen=True)
class Field:
    """A front matter field of a ``front-matter`` rule."""

    name: str
    required: bool = False
    values: tuple[str, ...] | None = None
    pattern: re.Pattern | None = None


def parse_rules(entries: Any, where: str = "lint.structure") -> list[StructureRule]:
    """Validate the rule entries. Raises :class:`StructureRuleError` naming the rule and the problem."""
    if not isinstance(entries, list):
        raise StructureRuleError(f"{where} must be a list of rules")
    rules: list[StructureRule] = []
    seen: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise StructureRuleError(f"{where}[{index}] must be a mapping")
        name = entry.get("id")
        if not isinstance(name, str) or not name:
            raise StructureRuleError(f"{where}[{index}] needs an 'id'")
        place = f"{where}: rule '{name}'"
        if name in seen:
            raise StructureRuleError(f"{place} is defined twice")
        seen.add(name)
        unknown = sorted(set(entry) - _KEYS)
        if unknown:
            raise StructureRuleError(f"{place} has unknown key '{unknown[0]}'. Keys: {', '.join(sorted(_KEYS))}")
        kind = entry.get("type")
        if kind not in TYPES:
            raise StructureRuleError(f"{place} has type {kind!r}. Types: {', '.join(TYPES)}")
        severity = entry.get("severity", "warning")
        if severity not in SEVERITIES:
            raise StructureRuleError(f"{place}: severity must be one of {', '.join(SEVERITIES)}")
        if entry.get("collision_severity", severity) not in SEVERITIES:
            raise StructureRuleError(f"{place}: collision_severity must be one of {', '.join(SEVERITIES)}")
        # createdocs wrote the pattern of a caption rule as `pattern`.
        if kind == "requires-caption" and "pattern" in entry and "required_pattern" not in entry:
            entry = {**entry, "required_pattern": entry["pattern"]}
            entry.pop("pattern")
        for key in _REQUIRED[kind]:
            if key not in entry:
                raise StructureRuleError(f"{place} (type {kind}) needs '{key}'")
        if kind == "requires-caption":
            if entry["block"] not in BLOCKS:
                raise StructureRuleError(f"{place}: block must be one of {', '.join(BLOCKS)}")
            if entry["block"] == "line" and "trigger_pattern" not in entry:
                raise StructureRuleError(f"{place} (block line) needs 'trigger_pattern'")
        compiled: dict[str, Any] = {}
        for key in _PATTERN_KEYS:
            if key in entry:
                try:
                    compiled[key] = re.compile(entry[key])
                except (re.error, TypeError) as exc:
                    raise StructureRuleError(f"{place}: {key} is not a valid regular expression: {exc}") from None
        if kind == "path-exists" and compiled["pattern"].groups < 1:
            raise StructureRuleError(f"{place}: pattern needs a group around the path")
        extra: dict[str, Any] = {}
        if kind == "front-matter":
            extra["fields"] = parse_fields(entry["fields"], f"{place}: fields")
        if kind == "required-headings":
            headings = entry["headings"]
            if not isinstance(headings, list) or not headings or not all(isinstance(h, str) and h for h in headings):
                raise StructureRuleError(f"{place}: headings must be a list of heading texts")
            extra["headings"] = tuple(headings)
            extra["order"] = bool(entry.get("order", True))
        if kind == "content":
            if "steps" in entry:
                if entry["steps"] not in STEPS:
                    raise StructureRuleError(f"{place}: steps must be required or forbidden")
                extra["steps"] = entry["steps"]
            if "max_paragraph_words" in entry:
                words = entry["max_paragraph_words"]
                if not isinstance(words, int) or isinstance(words, bool) or words < 1:
                    raise StructureRuleError(f"{place}: max_paragraph_words must be a whole number from 1")
                extra["max_paragraph_words"] = words
            if not ({"steps", "max_paragraph_words", "required_pattern"} & set(entry)):
                raise StructureRuleError(f"{place} (type content) needs steps, max_paragraph_words or required_pattern")
        if kind == "unique":
            if not isinstance(entry["field"], str) or not entry["field"]:
                raise StructureRuleError(f"{place}: field must name a front matter field")
            extra["field"] = entry["field"]
        if "page_types" in entry:
            types = entry["page_types"]
            if not isinstance(types, list) or not all(isinstance(t, str) for t in types):
                raise StructureRuleError(f"{place}: page_types must be a list of page types")
            extra["page_types"] = tuple(types)
        rules.append(
            StructureRule(
                id=name, type=kind, severity=severity, message=str(entry.get("message", "")),
                enabled=bool(entry.get("enabled", True)), scope_prefix=entry.get("scope_prefix"),
                unmatched_open_message=entry.get("unmatched_open_message"),
                unmatched_close_message=entry.get("unmatched_close_message"), block=entry.get("block"),
                languages=tuple(str(x).lower() for x in entry["languages"]) if "languages" in entry else None,
                div_languages=tuple(str(x).lower() for x in entry["div_languages"]) if "div_languages" in entry else None,
                collision_severity=entry.get("collision_severity"), collision_message=entry.get("collision_message"),
                **compiled, **extra,
            )
        )  # fmt: skip
    return rules


def parse_fields(raw: Any, where: str) -> tuple[Field, ...]:
    """``name: {required, values, pattern}`` for each front matter field; ``name: {}`` allows it with any value."""
    if not isinstance(raw, dict) or not raw:
        raise StructureRuleError(f"{where} must be a mapping of field names")
    fields = []
    for name, spec in raw.items():
        spec = spec or {}
        if not isinstance(spec, dict):
            raise StructureRuleError(f"{where}.{name} must be a mapping with required, values or pattern")
        unknown = sorted(set(spec) - set(_FIELD_KEYS))
        if unknown:
            raise StructureRuleError(f"{where}.{name} has unknown key '{unknown[0]}'. Keys: {', '.join(_FIELD_KEYS)}")
        values = spec.get("values")
        if values is not None and not isinstance(values, list):
            raise StructureRuleError(f"{where}.{name}.values must be a list")
        try:
            pattern = re.compile(str(spec["pattern"])) if "pattern" in spec else None
        except re.error as exc:
            raise StructureRuleError(f"{where}.{name}.pattern is not a valid regular expression: {exc}") from None
        fields.append(Field(str(name), bool(spec.get("required")),
                            tuple(str(v) for v in values) if values is not None else None, pattern))  # fmt: skip
    return tuple(fields)


def load_rules(path: Path) -> list[StructureRule]:
    """Rules from a YAML file: a list, or a mapping with ``rules`` (the createdocs ``structure-rules.yaml``).

    Rules that techwright replaces are left out, and the log says so.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise StructureRuleError(f"The structure rules file was not found: {path}") from None
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        raise StructureRuleError(f"{path}: cannot read the structure rules: {exc}") from None
    entries = data.get("rules") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        raise StructureRuleError(f"{path}: expected a list of rules, or a mapping with a 'rules' list")
    kept = []
    for entry in entries:
        reason = SUPERSEDED.get(entry.get("id")) if isinstance(entry, dict) else None
        if reason:
            logger.info(f"{path.name}: rule '{entry['id']}' is not needed: {reason}")
        else:
            kept.append(entry)
    return parse_rules(kept, str(path))


# --- scanning ------------------------------------------------------------------------------------


_BACKTICKS = re.compile(r"`+[^`]*`+")
_URL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_LISTTABLE = re.compile(r"^\[\[LISTTABLE\b[^\]]*\]\]\s*$")
_CELL_BLOCK = re.compile(r"^\[\[BLOCK:[^\]]*\]\]\s*$")  # a block of a [[LISTTABLE]] cell, up to [[ENDBLOCK]]
_END_CELL_BLOCK = re.compile(r"^\[\[ENDBLOCK\]\]\s*$")
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_DIV = re.compile(r"^(:{3,})\s*\{?\.?([A-Za-z0-9_-]*)")
_CODE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*([^\s`{]*)")
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_ANCHOR_LINK = re.compile(r"!?\[[^\]]*\]\(#([^)\s]+)\)")
_FORMATTING = re.compile(r"[`*~]|(?<!\w)_|_(?!\w)")  # an underscore inside a word is part of it
_LINK_TEXT = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def _spans(line: str) -> list[tuple[int, int]]:
    return [match.span() for match in _BACKTICKS.finditer(line)]


def _inside(position: int, spans: list[tuple[int, int]]) -> bool:
    return any(start <= position < end for start, end in spans)


def live_lines(lines: list[str]) -> Iterator[tuple[int, str]]:
    """``(line number, line)`` for every line outside fenced code and the front matter."""
    fence = Fence()
    start = 1
    if lines and lines[0].strip() == "---":
        for number, line in enumerate(lines[1:], start=2):
            if line.strip() in ("---", "..."):
                start = number + 1
                break
    for number, line in enumerate(lines, start=1):
        if number < start:
            continue
        if not fence.inside(line):
            yield number, line


def _issue(rule: StructureRule, file: Path, line: int, message: str, severity: str | None = None) -> LintIssue:
    return LintIssue(file, line, rule.id, CATEGORY, message, severity or rule.severity)


def anchor(text: str) -> str:
    """The identifier pandoc gives a heading (``auto_identifiers``).

    Formatting is dropped, then anything but letters, digits, ``_``, ``-`` and ``.`` (spaces become hyphens),
    then lower case, then everything before the first letter. A heading with no letter is ``section``.
    """
    plain = _LINK_TEXT.sub(r"\1", _FORMATTING.sub("", text))
    kept = re.sub(r"[^\w\-. ]", "", plain, flags=re.UNICODE).strip().lower().replace(" ", "-")
    kept = re.sub(r"^[^a-zÀ-￿]+", "", kept)
    return kept or "section"


def front_matter(text: str) -> tuple[dict, dict[str, int]]:
    """The front matter's fields, and the line each top-level field is on. Empty when there is none or it is not YAML."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, {}
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() in ("---", "...")), None)
    if end is None:
        return {}, {}
    try:
        data = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError:
        return {}, {}
    places = {m.group(1): i + 1 for i, line in enumerate(lines[1:end], 1) if (m := re.match(r"([\w-]+)\s*:", line))}
    return (data if isinstance(data, dict) else {}), places


def _applies(rule: StructureRule, file: Path, page_type: Any) -> bool:
    if rule.folder is not None and rule.folder not in Path(file).resolve().parents:
        return False
    return rule.page_types is None or str(page_type) in rule.page_types


def check_file(
    file: Path, text: str, rules: list[StructureRule], generated: frozenset[Path] = frozenset()
) -> list[LintIssue]:
    """Findings of every enabled per-file rule for one file. A path in ``generated`` (a page a generator writes) is
    not missing."""
    meta, places = (
        front_matter(text) if any(r.folder or r.page_types or r.fields or r.field for r in rules) else ({}, {})
    )
    active = [r for r in rules if r.enabled and _applies(r, file, meta.get("type"))]
    lines = text.splitlines()
    issues: list[LintIssue] = []
    by_type = {kind: [r for r in active if r.type == kind] for kind in TYPES}

    for number, line in live_lines(lines):
        spans = _spans(line)
        for rule in by_type["regex-line"]:
            if rule.scope_prefix and not line.startswith(rule.scope_prefix):
                continue
            for match in rule.pattern.finditer(line):
                if _inside(match.start(), spans) or (rule.exclude_pattern and rule.exclude_pattern.search(line)):
                    continue
                issues.append(_issue(rule, file, number, rule.message))
                break  # one finding per rule per line
        if not line.strip() and number >= 2 and lines[number - 2].strip():
            for rule in by_type["blank-line-between"]:
                if not rule.pattern.match(lines[number - 2]):
                    continue
                following = number  # the index of the line after this blank
                while following < len(lines) and not lines[following].strip():
                    following += 1
                if following < len(lines) and rule.pattern.match(lines[following]):
                    issues.append(_issue(rule, file, number, rule.message))
        for rule in by_type["path-exists"]:
            for match in rule.pattern.finditer(line):
                if _inside(match.start(), spans):
                    continue
                target = match.group(1).strip().strip("<>")
                if _URL.match(target) or target.startswith("#"):
                    continue  # a web address, or an anchor, which cross-file-anchors checks
                path = unquote(target.split("#", 1)[0].split("?", 1)[0])
                if path and not (file.parent / path).exists() and (file.parent / path).resolve() not in generated:
                    issues.append(_issue(rule, file, number, rule.message.format(target=path)))

    for rule in by_type["balanced-markers"]:
        issues += _balanced(file, lines, rule)
    for rule in by_type["front-matter"]:
        issues += _front_matter(file, meta, places, rule)
    for rule in by_type["required-headings"]:
        issues += _headings(file, lines, rule)
    for rule in by_type["content"]:
        issues += _content(file, lines, rule)
    for rule in by_type["unique"]:
        issues += _unique(file, meta, places, rule)
    if by_type["requires-caption"]:
        issues += _captions(file, lines, by_type["requires-caption"])
    return sorted(issues, key=lambda i: (i.line, i.rule))


def _front_matter(file: Path, meta: dict, places: dict[str, int], rule: StructureRule) -> list[LintIssue]:
    issues = []
    for field in rule.fields:
        if field.name not in meta or meta[field.name] in (None, ""):
            if field.required:
                issues.append(_issue(rule, file, 1, f"the front matter needs '{field.name}'"
                                     + (f": one of {', '.join(field.values)}" if field.values else "")))  # fmt: skip
            continue
        value = meta[field.name]
        line = places.get(field.name, 1)
        for item in value if isinstance(value, list) else [value]:
            if field.values is not None and str(item).casefold() not in {v.casefold() for v in field.values}:
                issues.append(_issue(rule, file, line,
                                     f"{field.name} is '{item}': it may be {', '.join(field.values)}"))  # fmt: skip
            elif field.pattern is not None and not field.pattern.search(str(item)):
                issues.append(_issue(rule, file, line, f"{field.name} is '{item}', which does not match "
                                     f"{field.pattern.pattern}"))  # fmt: skip
    return issues


def _headings(file: Path, lines: list[str], rule: StructureRule) -> list[LintIssue]:
    """Each heading is found by its text (as its anchor, so case and formatting do not matter)."""
    found = [(number, anchor(m.group(2))) for number, line in live_lines(lines) if (m := _HEADING.match(line))]
    issues, last, last_name = [], 0, None
    for heading in rule.headings:
        place = next((number for number, name in found if name == anchor(heading)), None)
        if place is None:
            issues.append(_issue(rule, file, 1, rule.message or f"the page needs a heading '{heading}'"))
            continue
        if rule.order and place < last:
            issues.append(_issue(rule, file, place, f"'{heading}' should come after '{last_name}'"))
        else:
            last, last_name = place, heading
    return issues


_STEP = re.compile(r"^ {0,3}\d{1,3}[.)][ \t]+\S")
_NOT_PROSE = re.compile(r"^ {0,3}(#{1,6}\s|[-*+]\s|\d{1,3}[.)]\s|>|\||:::|\[\[|<!--|!\[|-{3,}\s*$|\*{3,}\s*$)")


def _content(file: Path, lines: list[str], rule: StructureRule) -> list[LintIssue]:
    """What a page's text is like: numbered steps, paragraph length, a phrase it must have."""
    live = list(live_lines(lines))
    issues = []
    steps = [number for number, line in live if _STEP.match(line)]
    if rule.steps == "required" and not steps:
        issues.append(_issue(rule, file, 1, rule.message or "the page needs numbered steps (1. 2. 3.)"))
    if rule.steps == "forbidden":
        issues += (
            [_issue(rule, file, steps[0], rule.message or "the page should not have numbered steps")] if steps else []
        )
    if rule.max_paragraph_words:
        start, words = None, 0
        for number, line in [*live, (len(lines) + 1, "")]:
            if line.strip() and not _NOT_PROSE.match(line):
                start = number if start is None else start
                words += len(re.findall(r"\w+", _BACKTICKS.sub("", line)))
                continue
            if start is not None and words > rule.max_paragraph_words:
                issues.append(_issue(rule, file, start, rule.message or f"a paragraph of {words} words: keep "
                                     f"paragraphs to {rule.max_paragraph_words} words or put the facts in a list or table"))  # fmt: skip
            start, words = None, 0
    if rule.required_pattern is not None and not _states(live, rule.required_pattern):
        issues.append(
            _issue(rule, file, 1, rule.message or f"the page needs text matching {rule.required_pattern.pattern}")
        )
    return issues


def _states(live: list[tuple[int, str]], pattern: re.Pattern) -> bool:
    """A line of text matches, or a heading matches and its section has text: an empty heading from a template
    states nothing."""
    for index, (_, line) in enumerate(live):
        if not pattern.search(line):
            continue
        if not _HEADING.match(line):
            return True
        for _, after in live[index + 1 :]:
            if _HEADING.match(after):
                break
            if after.strip():
                return True
    return False


_SEEN: dict[tuple[Path, str], tuple[tuple, dict[str, list[tuple[Path, int]]]]] = {}


def _values(meta: dict, name: str) -> list[str]:
    value = meta.get(name)
    if value in (None, ""):
        return []
    return [str(v).strip() for v in (value if isinstance(value, list) else [value]) if str(v).strip()]


def _owners(scope: Path, name: str) -> dict[str, list[tuple[Path, int]]]:
    """Each value of the field across the pages below ``scope``, with the pages and lines that have it."""
    from techwright.wiki import markdown_files

    files = list(markdown_files(scope))
    signature = tuple((p, p.stat().st_mtime_ns) for p in files)
    cached = _SEEN.get((scope, name))
    if cached and cached[0] == signature:
        return cached[1]
    owners: dict[str, list[tuple[Path, int]]] = {}
    for path in files:
        try:
            meta, places = front_matter(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError):
            continue
        for value in _values(meta, name):
            owners.setdefault(value.casefold(), []).append((path.resolve(), places.get(name, 1)))
    _SEEN[(scope, name)] = (signature, owners)
    return owners


def _unique(file: Path, meta: dict, places: dict[str, int], rule: StructureRule) -> list[LintIssue]:
    """The field's value is had by this page alone, in the rule's folder (a blueprint's space) or the project."""
    values = _values(meta, rule.field)
    if not values:
        return []
    if rule.folder is not None:
        scope = rule.folder
    else:
        from techwright.wiki import Resolver

        scope = Resolver.for_file(file).root
    owners = _owners(Path(scope).resolve(), rule.field)
    issues = []
    for value in values:
        others = [p for p, _ in owners.get(value.casefold(), []) if p != Path(file).resolve()]
        if others:
            names = ", ".join(os.path.relpath(p, Path(file).resolve().parent).replace("\\", "/") for p in others)
            issues.append(_issue(rule, file, places.get(rule.field, 1),
                                 rule.message or f"{rule.field} '{value}' is also given to {names}"))  # fmt: skip
    return issues


def _balanced(file: Path, lines: list[str], rule: StructureRule) -> list[LintIssue]:
    stack: list[tuple[int, str]] = []
    issues: list[LintIssue] = []
    for number, line in live_lines(lines):
        spans = _spans(line)
        events = [
            (m.start(), "open", m.group(0)) for m in rule.open_pattern.finditer(line) if not _inside(m.start(), spans)
        ]
        events += [
            (m.start(), "close", m.group(0)) for m in rule.close_pattern.finditer(line) if not _inside(m.start(), spans)
        ]
        for _, kind, marker in sorted(events):
            if kind == "open":
                stack.append((number, marker))
            elif stack:
                stack.pop()
            else:
                issues.append(
                    _issue(rule, file, number, (rule.unmatched_close_message or rule.message).format(marker=marker))
                )
    for number, marker in stack:
        issues.append(_issue(rule, file, number, (rule.unmatched_open_message or rule.message).format(marker=marker)))
    return issues


def _captions(file: Path, lines: list[str], rules: list[StructureRule]) -> list[LintIssue]:
    """Tables, pictures, code blocks, diagram divs and trigger lines each need a caption marker on the line before or after (the build accepts both, and the Word importer
    and the C4 pages put it before)."""
    table = next((r for r in rules if r.block == "table"), None)
    image = next((r for r in rules if r.block == "image"), None)
    fenced = next((r for r in rules if r.block == "fence"), None)
    line_rules = [r for r in rules if r.block == "line"]
    count = len(lines)
    issues: list[LintIssue] = []

    def captioned(after: int, rule: StructureRule, first: int | None = None) -> bool:
        """The marker is on the next non-blank line after the block, or on the one before its first line."""
        if first is not None:
            back = first - 1
            while back >= 0 and not lines[back].strip():
                back -= 1
            if back >= 0 and rule.required_pattern.search(lines[back]):
                return True
        index = after
        while index < count and not lines[index].strip():
            index += 1
        return index < count and bool(rule.required_pattern.search(lines[index]))

    i = 0
    while i < count:
        line = lines[i]
        if _CELL_BLOCK.match(line):  # what is in a table cell needs no caption of its own
            while i < count and not _END_CELL_BLOCK.match(lines[i]):
                i += 1
            continue
        if code := _CODE.match(line):
            marker, language = code.group(1), code.group(2).lower()
            end = i + 1
            while end < count and not (
                lines[end].lstrip().startswith(marker[0] * len(marker)) and not lines[end].strip(marker[0])
            ):
                end += 1
            wanted = fenced is not None and (not fenced.languages or language in fenced.languages)
            if wanted and language != "query" and not captioned(end + 1, fenced, i):  # a query becomes a table
                issues.append(_issue(fenced, file, min(end + 1, count), fenced.message))
            i = end + 1
            continue
        if div := _DIV.match(line):
            marker, language = div.group(1), div.group(2).lower()
            end = i + 1
            while end < count and not lines[end].startswith(marker):
                end += 1
            if fenced is not None and language in (fenced.div_languages or ()) and not captioned(end + 1, fenced, i):
                issues.append(_issue(fenced, file, min(end + 1, count), fenced.message))
            i = end + 1
            continue
        if table and _TABLE_ROW.match(line):
            first = i - 1 if i and _LISTTABLE.match(lines[i - 1]) else i  # a caption goes before the marker
            while i < count and _TABLE_ROW.match(lines[i]):
                i += 1
            if not captioned(i, table, first):
                issues.append(_issue(table, file, i, table.message))
            continue
        if image and _IMAGE.search(line) and not captioned(i + 1, image, i):
            issues.append(_issue(image, file, i + 1, image.message))
        for rule in line_rules:
            if rule.trigger_pattern.search(line) and not captioned(i + 1, rule, i):
                issues.append(_issue(rule, file, i + 1, rule.message))
        i += 1
    return issues


# --- across a document ------------------------------------------------------------------------------


def _with_includes(file: Path, seen: tuple[Path, ...] = ()) -> Iterator[tuple[Path, int, str]]:
    """The lines of ``file`` in document order, with the files it includes expanded in place."""
    from techwright.directives import _INCLUDE

    resolved = file.resolve()
    if resolved in seen or not file.is_file():
        return
    try:
        lines = file.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        return
    fence = Fence()
    for number, line in enumerate(lines, start=1):
        if not fence.inside(line) and (match := _INCLUDE.match(line)):
            yield from _with_includes(file.parent / match["path"], (*seen, resolved))
        else:
            yield file, number, line


def check_document(files: list[Path], rules: list[StructureRule]) -> list[LintIssue]:
    """The rules that look at a whole document: its files must exist, and its ``#anchor`` links must resolve."""
    issues: list[LintIssue] = []
    for rule in (r for r in rules if r.enabled and r.type == "manifest-file-exists"):
        issues += [_issue(rule, f, 1, rule.message) for f in files if not f.is_file()]
    anchors = [r for r in rules if r.enabled and r.type == "cross-file-anchors"]
    if not anchors:
        return issues

    headings: list[tuple[Path, int, str]] = []
    everything: dict[Path, list[tuple[int, str]]] = {}
    fences: dict[Path, Fence] = {}
    for file, number, line in (item for f in files for item in _with_includes(f)):
        if fences.setdefault(file, Fence()).inside(line):
            continue
        everything.setdefault(file, []).append((number, line))
        if match := _HEADING.match(line):
            headings.append((file, number, anchor(match.group(2))))

    taken: dict[str, int] = {}
    resolved: set[str] = set()
    first: dict[str, Path] = {}
    collisions: list[tuple[Path, int, str]] = []
    for file, number, base in headings:
        seen = taken.get(base, 0)
        resolved.add(base if seen == 0 else f"{base}-{seen}")
        taken[base] = seen + 1
        if seen == 0:
            first[base] = file
        else:
            collisions.append((file, number, base))

    for rule in anchors:
        if rule.collision_message:
            for file, number, base in collisions:
                text = rule.collision_message.format(target=base, other_file=first[base].name)
                issues.append(_issue(rule, file, number, text, rule.collision_severity or rule.severity))
        for file, entries in everything.items():
            for number, line in entries:
                spans = _spans(line)
                for match in _ANCHOR_LINK.finditer(line):
                    if not _inside(match.start(), spans) and unquote(match.group(1)).lower() not in resolved:
                        issues.append(_issue(rule, file, number, rule.message.format(target=match.group(1))))
    return sorted(issues, key=lambda i: (str(i.file), i.line, i.rule))
