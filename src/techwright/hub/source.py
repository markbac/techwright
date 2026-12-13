"""Spaces in a source repository: docs in folders beside the code, sharing the repository with it.

A project is a source repository when its ``techwright.yml`` names ``spaces:`` and none of them is the whole
project. Then:

- document tags (``<number>/v1.2.0``) sit beside the code's tags (``v1.2.0``), and the code version a document
  applies to is the latest code tag (:func:`techwright.approval.code_version`);
- a document's GitHub Release is not marked as the repository's latest, so the code's release stays the latest;
- where the default branch requires reviews, the GitHub App is a bypass actor of the ruleset, and merges a pull
  request only when it touches nothing but the spaces' folders (and the files of document control:
  ``doc-numbers.yml``, ``.reviews/`` and ``releases/``) and techwright's Approve has been given. Any other pull
  request follows the repository's own rules.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

DOCS_FILES = ("doc-numbers.yml", "techwright.yml", "techwright.yaml")  # at the root: document control's own
DOCS_FOLDERS = (".reviews", "releases")


def _config(main: Path):
    from ..config import CONFIG_NAMES, ConfigError, load_config

    for name in CONFIG_NAMES:
        path = Path(main) / name
        if path.is_file():
            try:
                return load_config(path)
            except (ConfigError, OSError, ValueError):
                return None
    return None


def space_folders(main: Path) -> list[str]:
    """The folders of the project's spaces, below the project, with / separators. Empty for none."""
    config = _config(main)
    if config is None:
        return []
    root = Path(main).resolve()
    found = []
    for space in config.spaces.values():
        path = space.path.resolve()
        found.append("" if path == root else path.relative_to(root).as_posix())
    return found


def is_source_repository(main: Path) -> bool:
    """Whether the project is code with docs in some of its folders, rather than a docs repository."""
    folders = space_folders(main)
    return bool(folders) and "" not in folders


def outside_docs(main: Path, files: list[str]) -> list[str]:
    """The files of a list that are not in a space's folder nor document control's own files."""
    folders = [f for f in space_folders(main) if f]
    if not folders and not is_source_repository(main):
        return []  # a docs repository: everything in it is docs

    def inside(name: str) -> bool:
        path = PurePosixPath(name)
        if name in DOCS_FILES or (path.parts and path.parts[0] in DOCS_FOLDERS):
            return True
        return any(name == folder or name.startswith(folder + "/") for folder in folders)

    return [name for name in files if not inside(name)]
