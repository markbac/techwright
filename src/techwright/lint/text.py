"""Turn a parsed document into the prose that style rules should look at.

Code, inline code, HTML, link destinations and front matter never reach the rules. URLs, e-mail
addresses, file names and maths written as plain text are masked with spaces, so offsets stay valid.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass

from techwright.markdown import nodes as n

_URL = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*://|www\.)\S+")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Dotted or slashed names such as config.json, http.client and docs/api: identifiers, not prose.
_GAP = "\ufffc"  # stands in for inline code and inline HTML, which are not prose
_NAME = re.compile(r"(?<![\w])[\w-]+(?:[./\\][\w-]+)+")
# techwright directives ([[INCLUDE: a.md]], [[IF: x]]) and callout markers ([!NOTE]) are markup, not prose.
_MARKUP = re.compile(r"\[\[[A-Z-]+\b[^\]]*\]\]|\[![A-Za-z]+\]")
# A wiki link's page name ([[mqtt-over-tls|MQTT over TLS]], [[c4:node.uplink]]) is a name; its text is prose.
_WIKI = re.compile(r"\[\[[^\]|\n]+\|?")
# Maths ($E = mc^2$, $$...$$) is not prose either. A dollar before a space or a digit is money, not maths.
_MATH = re.compile(r"\$\$.+?\$\$|(?<![\\$\w])\$(?=[^\s\d$])[^$\n]*?(?<=[^\s\\$])\$(?![\w$])")


@dataclass
class Segment:
    """One run of prose (a heading, paragraph or table cell) with the source line of each part."""

    text: str
    starts: list[int]  # offsets where a new source line begins, ascending
    lines: list[int]  # the source line from each of those offsets

    def line_at(self, offset: int) -> int:
        return self.lines[max(bisect_right(self.starts, offset) - 1, 0)]


class _Builder:
    def __init__(self, first_line: int) -> None:
        self.parts: list[str] = []
        self.length = 0
        self.starts = [0]
        self.lines = [first_line]

    def add(self, text: str, line: int) -> None:
        if line != self.lines[-1]:
            if self.starts[-1] == self.length:
                self.lines[-1] = line
            else:
                self.starts.append(self.length)
                self.lines.append(line)
        self.parts.append(text)
        self.length += len(text)

    def inlines(self, nodes: list[n.Inline]) -> None:
        for node in nodes:
            if isinstance(node, n.Text):
                self.add(node.text, node.line)
            elif isinstance(node, (n.SoftBreak, n.HardBreak)):
                self.add(" ", node.line)
            elif isinstance(node, (n.CodeSpan, n.HtmlInline)):
                self.add(_GAP, node.line)  # not whitespace, so a phrase cannot run across it
            elif isinstance(node, (n.Emphasis, n.Strong, n.Link)):
                self.inlines(node.children)
            elif isinstance(node, n.Image):
                self.add(node.alt, node.line)

    def segment(self) -> Segment:
        return Segment(_mask("".join(self.parts)), self.starts, self.lines)


def _mask(text: str) -> str:
    for pattern in (_MATH, _URL, _EMAIL, _NAME, _MARKUP, _WIKI):
        text = pattern.sub(lambda m: " " * len(m.group(0)), text)
    return text


_LISTTABLE = re.compile(r"\[\[LISTTABLE\b")
_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
_CELL_STYLE = re.compile(r"^\s*\{[^}]*=[^}]*\}")


def _listtable_segments(paragraph: n.Paragraph) -> list[Segment]:
    """A ``[[LISTTABLE]]`` and its rows, read as one paragraph, as a segment per cell paragraph.

    A row is a line, a cell ends at a ``|``, and ``<br>`` starts a new paragraph in a cell. The parser has
    already turned an escaped ``\\|`` into ``|``, so a cell holding one is read as two: harmless for prose rules.
    """
    found: list[Segment] = []
    builder = _Builder(paragraph.line)

    def close(line: int) -> None:
        nonlocal builder
        segment = builder.segment()
        if segment.text.strip():
            found.append(segment)
        builder = _Builder(line)

    for node in paragraph.children:
        if isinstance(node, n.SoftBreak) or (isinstance(node, n.HtmlInline) and _BR.fullmatch(node.text.strip())):
            close(node.line)
        elif isinstance(node, n.Text):
            for index, text in enumerate(node.text.split("|")):
                if index:
                    close(node.line)
                    text = _CELL_STYLE.sub(lambda m: " " * len(m[0]), text)  # {bg=... valign=...} is not prose
                builder.add(text, node.line)
        else:
            builder.inlines([node])
    close(paragraph.line)
    return found


def segments(document: n.Document) -> list[Segment]:
    """The prose of ``document`` in source order."""
    found: list[Segment] = []
    for node in n.walk(document):
        first = node.children[0] if isinstance(node, n.Paragraph) and node.children else None
        if isinstance(first, n.Text) and _LISTTABLE.match(first.text):
            found += _listtable_segments(node)
        elif isinstance(node, (n.Heading, n.Paragraph, n.TableCell)):
            builder = _Builder(node.line)
            builder.inlines(node.children)
            segment = builder.segment()
            if segment.text.strip():
                found.append(segment)
    return found
