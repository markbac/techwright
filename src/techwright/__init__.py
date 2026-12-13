"""
techwright: Markdown technical documentation tools.

Provides Markdown to Word (.docx) and PowerPoint (.pptx) conversion and Markdown style linting.
"""

__version__ = "0.2.0"  # the next release's; release.yml refuses a tag v<X.Y.Z> that differs from it

from .errors import ConversionError
from .convert import DocxConverter, SlidesConverter

import os as _os

# Settings under the old name (PY_DOC_CACHE, PYDOC_WEB_PORT, ...) keep working as TECHWRIGHT_*.
for _name, _value in list(_os.environ.items()):
    for _old in ("PY_DOC_", "PYDOC_"):
        if _name.startswith(_old):
            _os.environ.setdefault("TECHWRIGHT_" + _name[len(_old) :], _value)

__all__ = ["ConversionError", "DocxConverter", "Picture", "SlidesConverter", "render_diagram"]


def __getattr__(name):
    """``render_diagram`` and ``Picture`` (techwright.diagram_api), imported when first asked for."""
    if name in ("render_diagram", "Picture"):
        from . import diagram_api

        return getattr(diagram_api, name)
    raise AttributeError(f"module 'techwright' has no attribute {name!r}")
