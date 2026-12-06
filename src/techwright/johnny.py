"""Johnny.Decimal numbering for the pages of a space: areas, categories and IDs.

A space is ten areas at most, each a folder named for its range of categories (``10-19 Finance``), and each
category a folder of its own inside its area, named for its two digits (``11 Contracts``). A page of a category
has an ID, the category's number and its own two digits (``11.04``), first in its file name
(``11.04 Office lease.md``) and in its front matter (``id: "11.04"``).

The next ID of a category is one more than the highest it has given out, in ``doc-numbers.yml`` (the register
``techwright new`` keeps, under ``ids``, apart from its document numbers) or in the names of the category's
files. Committing the register with the page makes two people taking the same ID a merge conflict.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

AREA = re.compile(r"^(?P<first>\d)0-(?P=first)9(?:\s|$)")
CATEGORY = re.compile(r"^(?P<number>\d{2})(?:\s+\S|$)")
ID = re.compile(r"^(?P<category>\d{2})\.(?P<item>\d{2,3})(?!\d)")
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


class NumberingError(ValueError):
    """No ID can be given. The message says why and what to do."""


def category_of(at: Path, space: Path) -> tuple[Path, str]:
    """The category folder that holds ``at`` (a folder or file of the space), and its number."""
    at, space = Path(at).resolve(), Path(space).resolve()
    folder = at if at.is_dir() else at.parent
    while folder == space or space in folder.parents:
        found = CATEGORY.match(folder.name)
        if found and not AREA.match(folder.name):
            area = folder.parent
            first = AREA.match(area.name)
            if first and first["first"] != found["number"][0]:
                raise NumberingError(f"The category '{folder.name}' is in the area '{area.name}', whose categories "
                                     f"are {first['first']}0 to {first['first']}9")  # fmt: skip
            return folder, found["number"]
        if folder == space:
            break
        folder = folder.parent
    raise NumberingError("Choose a category to add the page to: a folder such as '11 Contracts', inside an area "
                         "such as '10-19 Finance'")  # fmt: skip


def next_id(category: Path, number: str, taken: list[str]) -> str:
    """One more than the highest ID of the category, among those ``taken`` and the names of its files."""
    used = [int(m["item"]) for m in (ID.match(t) for t in taken) if m and m["category"] == number]
    used += [int(m["item"]) for m in (ID.match(p.name) for p in category.iterdir()) if m and m["category"] == number]
    item = max(used, default=0) + 1
    if item > 99:
        raise NumberingError(f"The category {number} has used all its IDs, {number}.01 to {number}.99")
    return f"{number}.{item:02d}"


def file_name(ident: str, title: str) -> str:
    """``11.04 Office lease.md``: the ID first, then the title, without what a file name may not have."""
    clean = " ".join(_UNSAFE.sub(" ", title).split()).strip(". ")
    return f"{ident} {clean}.md" if clean else f"{ident}.md"


def assign(space: Path, at: Path, title: str) -> tuple[Path, str]:
    """The path of a new page with the next ID of the category at ``at``, and that ID, recorded in the register."""
    from .new import REGISTER, Entry, NewError, Register, find_root, load_register

    folder, number = category_of(at, space)
    root = find_root(Path(space))
    try:
        register = load_register(root) if (root / REGISTER).is_file() else Register(root / REGISTER, "", [])
    except NewError as exc:
        raise NumberingError(str(exc)) from None
    space = Path(space).resolve()
    mine = [e.number for e in register.ids or [] if space in (root / e.file).resolve().parents]  # this space's
    ident = next_id(folder, number, mine)
    path = folder / file_name(ident, title)
    register.ids = [*(register.ids or []), Entry(ident, title, Path(os.path.relpath(path, root)).as_posix())]
    register.save()
    return path, ident
