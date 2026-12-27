"""The Word reference document used when no template is set: pandoc's own, plus boxes for callouts."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Cm, Emu

from techwright.runtime import Mount, Runtime

logger = logging.getLogger(__name__)

# kind -> (background, edge), the colours of the HTML and PDF boxes
CALLOUTS = {
    "note": ("E7F1F8", "0072B2"),
    "tip": ("E8F5E9", "2E7D32"),
    "important": ("F1ECF9", "6A3FB5"),
    "warning": ("FFF4E0", "E08A00"),
    "caution": ("FCE8E8", "C62828"),
}
PREFIX = "Div."  # pandoc applies the custom-style of a callout Div by this name


DEFAULT_TEXT_WIDTH_CM = 14.82  # the widest pandoc makes a picture when the reference document sets no page


def text_width_cm(path: Path) -> float:
    """The width between the margins of a Word file's main section, in cm."""
    section = Document(str(path)).sections[-1]
    if None in (section.page_width, section.left_margin, section.right_margin):
        return DEFAULT_TEXT_WIDTH_CM
    return Emu(section.page_width - section.left_margin - section.right_margin).cm


def callout_style_names() -> list[str]:
    return [PREFIX + kind for kind in CALLOUTS]


def add_styles(document) -> None:
    """Add the callout paragraph styles and a ``Table Grid`` table style, where they are missing."""
    styles = document.styles
    existing = {style.name for style in styles}
    for kind, (fill, edge) in CALLOUTS.items():
        name = PREFIX + kind
        if name in existing:
            continue
        style = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = styles["Normal"]
        style.paragraph_format.left_indent = Cm(0.3)
        style.paragraph_format.right_indent = Cm(0.3)
        properties = style.element.get_or_add_pPr()
        properties.append(
            parse_xml(
                f"<w:pBdr {nsdecls('w')}>"
                f'<w:top w:val="single" w:sz="4" w:space="4" w:color="{fill}"/>'
                f'<w:left w:val="single" w:sz="36" w:space="6" w:color="{edge}"/>'
                f'<w:bottom w:val="single" w:sz="4" w:space="4" w:color="{fill}"/>'
                f'<w:right w:val="single" w:sz="4" w:space="6" w:color="{fill}"/>'
                "</w:pBdr>"
            )
        )
        properties.append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill}"/>'))
    if "Table Grid" not in existing:
        grid = styles.add_style("Table Grid", WD_STYLE_TYPE.TABLE)
        grid.element.append(
            parse_xml(
                f"<w:tblPr {nsdecls('w')}><w:tblBorders>"
                + "".join(
                    f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
                    for side in ("top", "left", "bottom", "right", "insideH", "insideV")
                )
                + "</w:tblBorders></w:tblPr>"
            )
        )


def default_reference(runtime: Runtime, work: Path) -> Path:
    """Write pandoc's reference.docx with callout styles into ``work`` and return its path.

    Pandoc's file shows each style in a sample paragraph. They are removed: text in a template comes before the
    document, so a project that uses this file as its template would have them in everything it builds.
    """
    path = work / "reference.docx"
    runtime.run(
        ["pandoc", "-o", path, "--print-default-data-file", "reference.docx"],
        mounts=[Mount(work, writable=True)],
        workdir=work,
    )
    document = Document(str(path))
    add_styles(document)
    for element in document.element.body.xpath("./*[not(self::w:sectPr)]"):
        element.getparent().remove(element)
    document.save(str(path))
    return path


_CALLOUT = re.compile(r"^\s*>+\s*(?:\[!(?P<github>[A-Za-z]+)\]|\*\*(?P<label>[A-Za-z]+):?\*\*)", re.MULTILINE)


def used_callouts(markdown: str) -> set[str]:
    """The callout kinds a Markdown text uses, in either spelling."""
    found = {(m["github"] or m["label"]).lower() for m in _CALLOUT.finditer(markdown)}
    return found & set(CALLOUTS)


def missing_callout_styles(template: Path, markdown: str) -> list[str]:
    """The callout styles ``markdown`` needs that a template does not define."""
    have = {style.name for style in Document(str(template)).styles}
    return [PREFIX + kind for kind in CALLOUTS if kind in used_callouts(markdown) and PREFIX + kind not in have]


def numbers_headings(template: Path) -> bool:
    """Whether a Word template numbers its headings itself: a ``Heading 1`` style (or one it is based on) has
    list numbering. Hand-written numbers would then show twice."""
    from techwright.template_check import _opened

    try:
        document = _opened(Path(template), "word")  # a .dotx too
    except Exception:  # noqa: BLE001 - a template that cannot be read is reported elsewhere
        return False
    for style in document.styles:
        if style.type != WD_STYLE_TYPE.PARAGRAPH or not re.fullmatch(r"[Hh]eading 1", style.name or ""):
            continue
        current, seen = style, set()
        while current is not None and current.style_id not in seen:
            seen.add(current.style_id)
            ppr = current.element.pPr
            if ppr is not None and ppr.numPr is not None:
                return True
            current = current.base_style
    return False
