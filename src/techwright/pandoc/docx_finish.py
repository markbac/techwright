"""Finish a Word file written by pandoc: merge it into the template, fill placeholders, tidy the layout."""

from __future__ import annotations

import logging
import warnings
from pathlib import Path
from typing import Any

from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

from techwright.markdown import Metadata

from . import docx_post as post

logger = logging.getLogger(__name__)


def _composer():
    # docxcompose before 2.2 imported pkg_resources, which warned on every import. 2.2 and later do not.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from docxcompose.composer import Composer
        from docxcompose.utils import xpath

    class OneListAtATime(Composer):
        """docxcompose gives every list of one body element the same new number, so the lists in the cells
        of a table (a [[LISTTABLE]]) would all share the first one's bullets or numbers. Each list is
        added on its own first, so each gets a number of its own; then the element's references follow."""

        def add_numberings(self, doc, element):
            for num_id in sorted({int(n) for n in xpath(element, ".//w:numId/@w:val")}):
                one = f'<w:p {nsdecls("w")}><w:pPr><w:numPr><w:numId w:val="{num_id}"/></w:numPr></w:pPr></w:p>'
                super().add_numberings(doc, parse_xml(one))
            super().add_numberings(doc, element)

    return OneListAtATime


DEFAULT_PREFIX = "Replace-with-"
DEFAULT_MARKER = "[[INSERTCONTENT]]"
_FIELDS = (  # placeholder name, and how the metadata is read
    ("Title", lambda m: m.title),
    ("Author", lambda m: m.author),
    ("Version", lambda m: m.version),
    ("Document-Number", lambda m: m.document_number),
    ("Date", lambda m: m.date),
    ("Description", lambda m: m.extra.get("description")),
    ("Classification", lambda m: m.extra.get("classification")),
)  # fmt: skip


_TITLE_BLOCK = {"Title", "Subtitle", "Author", "Date"}


def _drop_title_block(body) -> None:
    """Remove pandoc's title, subtitle, author and date lines: the template's title page shows them already."""
    for paragraph in list(body.paragraphs):
        if paragraph.style is None or paragraph.style.name not in _TITLE_BLOCK:
            break
        paragraph._element.getparent().remove(paragraph._element)


def finish_docx(body_path: Path, template: Path | None, metadata: Metadata, options: dict[str, Any]) -> None:
    """Rewrite ``body_path`` in place. Without a template pandoc's own output is only tidied.

    A template gets its ``Replace-with-*`` placeholders filled (the prefix is the ``placeholder_prefix``
    option) and the body inserted at the marker paragraph (``marker``), or at the end without one.
    """
    extra = metadata.extra
    text = lambda value: str(value) if value else ""  # noqa: E731
    prefix = options.get("placeholder_prefix", DEFAULT_PREFIX)
    if template is not None:
        base = Document(str(template))
        composer = _composer()(base)
        present = post.find_placeholders(base, prefix)
        replacements = {}
        for name, read in _FIELDS:
            value = text(read(metadata))
            replacements[prefix + name] = value
            if not value and prefix + name in present:
                logger.warning(
                    f"The template has {prefix + name}, but the document has no {name.lower().replace('-', ' ')}"
                )
        post.replace_placeholders(base, replacements)
        index = post.find_and_remove_marker(base, options.get("marker", DEFAULT_MARKER))
        body = Document(str(body_path))
        post.mark_tables(body)  # so the template's own tables keep their look
        if present:
            _drop_title_block(body)
        if index is not None:
            composer.insert(index, body)
        else:
            marker = options.get("marker", DEFAULT_MARKER)
            kept = [p.text.strip() for p in base.paragraphs if p.text.strip()]
            if kept or base.tables:  # template text in a deliverable must never pass unnoticed (#60)
                shown = (
                    f"'{kept[0][:60]}'" + (f" and {len(kept) - 1} more paragraph(s)" if len(kept) > 1 else "")
                    if kept
                    else "a table"
                )
                logger.warning(
                    f"The template {template.name} has text in its body ({shown}) and no {marker} line, so that text "
                    f"comes before the document. Put {marker} where the document goes, or remove the text"
                )
            else:
                logger.info(f"The template has no {marker} line, so the document goes at the end")
            composer.append(body)
        post.mark_for_toc_update(base)
        composer.save(str(body_path))

    document = Document(str(body_path))
    left = post.find_placeholders(document, prefix) if template is not None else set()
    if left:
        logger.warning(f"The document still contains {', '.join(sorted(left))}. No metadata fills them")
    post.clean_trailing_pagebreak(document)
    post.apply_orientation_markers(document)
    post.apply_layout_fixes(document)
    post.rescale_landscape_images(document)
    post.apply_explicit_styles(document)
    post.apply_cell_marks(document)
    own = post.take_rich_table_marks(document, post.OWN_TABLE_MARK) if template is not None else None
    rich = post.take_rich_table_marks(document)
    post.format_all_tables(document, rich=rich, own=own)
    post.keep_captions_with_tables(document, rich)  # after the [[CAPTION:]] lines are captions
    post.update_core_properties(
        document,
        title=text(metadata.title),
        author=text(metadata.author),
        description=text(extra.get("description")),
        version=text(metadata.version),
        document_number=text(metadata.document_number),
        subject=text(extra.get("subject")),
        keywords=text(metadata.keywords),
        category=text(extra.get("category")),
    )
    post.mark_for_toc_update(document)
    document.save(str(body_path))
