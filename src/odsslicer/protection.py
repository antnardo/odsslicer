"""Sheet protection: what a spreadsheet lets one do on a sheet, once it is
protected.

It is a courtesy, not a lock: the content stays in the file in the clear, and
odsslicer - as any program - reads it, writes to it and takes the protection
off without the password. The file holds a digest of that password, for a
spreadsheet to compare with the one typed. LibreOffice's, which nothing in ODF
spells out, is the SHA-1 of the password in UTF-16, low byte first: found by
trying encodings on what it writes, and checked by having it take off a
protection written here. SHA-1 is no longer fit for a secret; it is what
LibreOffice 26.8 writes itself.

What stays allowed is a `<loext:table-protection>`, LibreOffice's own
extension; `<table:table-protection>`, ODF's name for it since, is read too.
Which cells are protected is not here but in their style,
`cell.style.protection`: every cell, unless told otherwise.
"""

import base64
import hashlib
from collections.abc import Iterable
from dataclasses import dataclass

from lxml import etree

from odsslicer.xmltree import child, new, qn, remove

__all__ = ["SheetProtection"]

_PROTECTED = qn("table:protected")
_KEY = qn("table:protection-key")
_SHA1 = "http://www.w3.org/2000/09/xmldsig#sha1"
_PREFIXES = ("loext", "table")

# what can be left allowed, by the attribute saying so
_ACTIONS = {
    "select_protected": "select-protected-cells",
    "select_unprotected": "select-unprotected-cells",
    "insert_rows": "insert-rows",
    "insert_columns": "insert-columns",
    "delete_rows": "delete-rows",
    "delete_columns": "delete-columns",
    "autofilter": "use-autofilter",
    "pivot": "use-pivot",
}
# LibreOffice's own default, which a file saying nothing means too
_ALLOWED = ("select_protected", "select_unprotected")


@dataclass(frozen=True, slots=True)
class SheetProtection:
    """How a sheet is protected: whether a password is asked to take the
    protection off, and the actions still `allowed`, named as in
    `Sheet.protect`. Read from `Sheet.protection`."""

    has_password: bool
    allowed: "frozenset[str]"


def _read(table: etree._Element) -> "SheetProtection | None":
    """The protection of the sheet `table`, `None` if it has none."""
    if table.get(_PROTECTED) != "true":
        return None
    allowed = frozenset(_ALLOWED)
    for prefix in _PREFIXES:
        options = child(table, f"{prefix}:table-protection")
        if options is not None:
            allowed = frozenset(
                action for action, attr in _ACTIONS.items() if options.get(qn(f"{prefix}:{attr}")) == "true"
            )
            break
    return SheetProtection(has_password=bool(table.get(_KEY)), allowed=allowed)


def _protect(table: etree._Element, password: "str | None", allow: "Iterable[str]") -> None:
    """`Sheet.protect`, which says what it does."""
    if isinstance(allow, str):
        raise TypeError(f"allow must be a collection of actions, got the text {allow!r}")
    allowed = set(allow)
    unknown = allowed - _ACTIONS.keys()
    if unknown:
        raise ValueError(f"unknown actions {sorted(unknown)} - expected some of {sorted(_ACTIONS)}")
    _unprotect(table)
    table.set(_PROTECTED, "true")
    if password:
        digest = hashlib.sha1(password.encode("utf-16-le"), usedforsecurity=False).digest()
        table.set(_KEY, base64.b64encode(digest).decode("ascii"))
        table.set(qn("table:protection-key-digest-algorithm"), _SHA1)
    attrs = {f"loext:{attr}": "true" for action, attr in _ACTIONS.items() if action in allowed}
    table.insert(0, new("loext:table-protection", attrs))  # the first child, where LibreOffice has it


def _unprotect(table: etree._Element) -> None:
    """Leave nothing of a protection on the sheet `table` - a digest of any
    algorithm, LibreOffice writing a second one for some files."""
    for attr in list(table.attrib):
        name = etree.QName(attr)
        if name.localname == "protected" or name.localname.startswith("protection-key"):
            del table.attrib[attr]
    for prefix in _PREFIXES:
        options = child(table, f"{prefix}:table-protection")
        if options is not None:
            remove(options)
