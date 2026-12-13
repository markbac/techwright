"""Built-in lint policy. Projects override it by building their own :class:`LintConfig`."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from techwright.files import DEFAULT_EXCLUDE_DIRS

from .vale_config import ValeSettings

DEFAULT_GLOSSARY: dict[str, list[str]] = {
    "LwM2M": ["lwm2m", "LWM2M", "Lw2m"],
    "DTLS": ["dtls", "Dtls"],
    "UART": ["uart", "Uart"],
    "MQTT": ["mqtt", "Mqtt"],
    "IPv6": ["ipv6", "Ipv6"],
    "API": ["api", "Api"],
    "JSON": ["json", "Json"],
    "YAML": ["yaml", "Yaml"],
    "HTTP": ["http", "Http"],
    "HTTPS": ["https", "Https"],
}

# Redundant phrase and the shorter wording to use instead (empty: just delete it).
DEFAULT_PHRASES: dict[str, str] = {
    "in order to": "to",
    "at this point in time": "now",
    "due to the fact that": "because",
    "for the purpose of": "for",
    "has the ability to": "can",
    "it is important to note that": "",
}

# All-capitals words that are common enough not to need a definition.
DEFAULT_ALLOWED_ACRONYMS = frozenset(
    {"TOC", "URL", "CLI", "HTML", "CSS", "SVG", "PNG", "CPU", "RAM", "ROM", "OK"}
    | {"NOTE", "TODO", "FIXME", "WARNING", "IMPORTANT", "TIP", "README", "LICENSE", "FAQ", "PDF", "USB"}
)

RULE_GLOSSARY = "DOC001"
RULE_REDUNDANT = "DOC002"
RULE_ACRONYM = "DOC003"
RULE_DIRECTIVE = "DOC004"
RULE_HEADING_JUMP = "DOC005"
RULE_BROKEN_LINK = "DOC006"
RULE_IMAGE_ALT = "DOC007"
RULE_SENTENCE_LENGTH = "DOC008"
RULE_HEADING_LENGTH = "DOC009"
RULE_DUPLICATE_HEADING = "DOC010"
RULE_UNCLOSED_FENCE = "DOC011"
RULE_REQUIRED_SECTION = "DOC012"
RULE_TERMINOLOGY = "DOC013"
RULE_WIKI = "DOC014"  # a wiki link that could mean more than one page, or a misspelt directive
RULE_CONTROL = "DOC015"  # document control: a field a controlled page needs is missing or not valid
RULE_REVIEW_DUE = "DOC016"  # document control: the page's review_due date has passed
RULE_REGISTER = "DOC017"  # document control: a document number not in doc-numbers.yml, or on two pages
ACRONYM_SCOPES = ("file", "document")
DEFAULT_ACRONYM_SUGGESTION = "Define it on first use, for example 'Full Name ({acronym})'."
# See techwright.c4.check. C4005 is a [[c4:Identifier]] link to an element no workspace of the project defines.
C4_RULES = {"C4000": "error", "C4001": "warning", "C4002": "warning", "C4003": "warning", "C4004": "info",
            "C4005": "warning"}  # fmt: skip
RULE_C4_LINK = "C4005"


@dataclass
class MarkdownlintSettings:
    """markdownlint, run in the container: a config file or an inline mapping, and how serious a finding is."""

    config: Path | None = None
    inline: dict[str, Any] | None = None
    severity: str = "warning"


@dataclass
class LintConfig:
    glossary: dict[str, list[str]] = field(default_factory=lambda: {k: list(v) for k, v in DEFAULT_GLOSSARY.items()})
    redundant_phrases: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_PHRASES))
    acronym_min_length: int = 3
    allowed_acronyms: frozenset[str] = DEFAULT_ALLOWED_ACRONYMS
    acronym_require_definition: bool = True  # False: report only a use before a later definition
    acronym_scope: str = "file"  # document: a definition in an earlier file of the same document counts
    acronym_suggestion: str = DEFAULT_ACRONYM_SUGGESTION  # {acronym} is replaced
    sentence_words: int = 40  # DOC008: a sentence with more words than this
    heading_length: int = 80  # DOC009: a heading with more characters than this
    required_sections: dict[str, list[str]] = field(default_factory=dict)  # DOC012: document id (or *) -> headings
    exclude_dirs: frozenset[str] = DEFAULT_EXCLUDE_DIRS
    disabled_rules: frozenset[str] = frozenset()
    severities: dict[str, str] = field(
        default_factory=lambda: {
            RULE_GLOSSARY: "warning",
            RULE_REDUNDANT: "warning",
            RULE_ACRONYM: "info",
            RULE_DIRECTIVE: "error",
            RULE_HEADING_JUMP: "warning",
            RULE_BROKEN_LINK: "warning",
            RULE_IMAGE_ALT: "warning",
            RULE_SENTENCE_LENGTH: "info",
            RULE_HEADING_LENGTH: "info",
            RULE_DUPLICATE_HEADING: "info",
            RULE_UNCLOSED_FENCE: "error",
            RULE_REQUIRED_SECTION: "warning",
            RULE_TERMINOLOGY: "info",
            RULE_CONTROL: "warning",
            RULE_REVIEW_DUE: "warning",
            RULE_REGISTER: "warning",
            **C4_RULES,
        }  # fmt: skip
    )
    structure: list = field(default_factory=list)  # StructureRule entries, see lint.structure
    markdownlint: MarkdownlintSettings | None = None
    vale: ValeSettings = field(default_factory=ValeSettings)
    root: Path = field(default_factory=Path.cwd)  # the project folder: where the managed Vale folder lives
    documents: dict[str, list[Path]] = field(default_factory=dict)  # document id -> its source files, in order
    generated: frozenset[Path] = frozenset()  # files content generators write: not missing before they run
    control: dict[Path, str] = field(default_factory=dict)  # folder -> none, light or controlled; the deepest wins
    posters: frozenset[Path] = (
        frozenset()
    )  # poster sources: their prose is linted, but not by the document structure rules
