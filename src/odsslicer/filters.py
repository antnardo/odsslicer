"""Autofilters: the buttons a table's header row shows to filter it.

ODF has no element for one. It is a flag on a database range,
`table:display-filter-buttons`, the range being named by the user or made for
the occasion, under a reserved name LibreOffice shows nowhere; the criteria
chosen are a `<table:filter>` inside it, and the rows they hide say so
themselves, `table:visibility="filter"`. So taking an autofilter off is three
edits, and a range half cleaned shows rows missing with no button to bring
them back.

odsslicer puts the buttons on and takes them off. It applies no criteria,
which would mean comparing values as LibreOffice does: those already in the
file stay, until the filter moves to another range.

Nothing here is public (`__all__` is empty): its API is `Sheet.autofilter`.
"""

import re
from collections.abc import Iterator
from typing import TYPE_CHECKING, cast

from lxml import etree

from odsslicer.addresses import string_address
from odsslicer.formulas import _Address, _quote_odf_sheet_name
from odsslicer.gridxml import _ROWS_REPEATED, _repeat, _sheet_rows
from odsslicer.xmltree import child, children, insert_before, new, qn, remove, unset

if TYPE_CHECKING:
    from odsslicer.reader import ODSReader
    from odsslicer.sheet import Sheet

__all__: list[str] = []

_NAME = qn("table:name")
_TARGET = qn("table:target-range-address")
_BUTTONS = qn("table:display-filter-buttons")
_VISIBILITY = qn("table:visibility")

# the name of a range LibreOffice makes itself, one per sheet: it shows it in
# no list, and reads the sheet off the range
_ANONYMOUS = "__Anonymous_"
_ANONYMOUS_OF_SHEET = "__Anonymous_Sheet_DB__"

# first row, last row, first column, last column: `Sheet._resolve_range`'s
_Bounds = tuple[int, int, int, int]


def _split_range(address: str) -> "list[str]":
    """The first cell of a range and its last, one and the same for a range
    of a single cell. A quoted sheet name may hold a colon."""
    return re.findall(r"(?:'(?:[^']|'')*'|[^':])+", address)


class _AutoFilter:
    """The autofilter of `sheet`."""

    def __init__(self, sheet: "Sheet") -> None:
        self._sheet = sheet

    def address(self) -> "str | None":
        """The range with the buttons, `"A1:C20"` - the first in the file if
        several have them, which a named range each allows."""
        for database, (row0, row1, col0, col1) in self._on_sheet():
            if database.get(_BUTTONS) == "true":
                return f"{string_address(row0, col0)}:{string_address(row1, col1)}"
        return None

    def put_on(self, bounds: _Bounds) -> None:
        """Put the buttons on the range `bounds`, taking them off any other."""
        filtered = [found for found in self._on_sheet() if found[0].get(_BUTTONS) == "true"]
        if [found[1] for found in filtered] == [bounds]:
            return  # there already, with its criteria
        self.take_off()
        for database, area in list(self._on_sheet()):
            if self._is_anonymous(database):  # a sheet has one at most
                self._clear(database, area)
            elif area == bounds:
                database.set(_BUTTONS, "true")
                return
        row0, row1, col0, col1 = bounds
        sheet_name = _quote_odf_sheet_name(self._sheet.name)
        container = self._container()
        names = {database.get(_NAME) for database in children(container, "table:database-range")}
        n = 0
        while f"{_ANONYMOUS_OF_SHEET}{n}" in names:
            n += 1
        attrs = {
            "table:name": f"{_ANONYMOUS_OF_SHEET}{n}",
            "table:target-range-address": f"{sheet_name}.{string_address(row0, col0)}:"
            f"{sheet_name}.{string_address(row1, col1)}",
            "table:display-filter-buttons": "true",
        }
        container.append(new("table:database-range", attrs))

    def take_off(self) -> None:
        """Take the buttons off, with their criteria, and show the rows these hid."""
        for database, area in list(self._on_sheet()):
            if database.get(_BUTTONS) == "true":
                self._clear(database, area)

    def _clear(self, database: etree._Element, area: _Bounds) -> None:
        """Leave no filter on `database`, laid on `area` - nor `database`
        itself, if it is there for the filter alone."""
        for criteria in children(database, "table:filter"):
            self._show_rows(area)
            remove(criteria)
        unset(database, _BUTTONS)
        if self._is_anonymous(database):
            container = cast(etree._Element, database.getparent())
            remove(database)
            if not children(container, "table:database-range"):
                remove(container)

    def _show_rows(self, area: _Bounds) -> None:
        position = 0
        for row in _sheet_rows(self._sheet.table):
            start, position = position, position + _repeat(row, _ROWS_REPEATED)
            if start <= area[1] and position > area[0] and row.get(_VISIBILITY) == "filter":
                unset(row, _VISIBILITY)

    @staticmethod
    def _is_anonymous(database: etree._Element) -> bool:
        return database.get(_NAME, "").startswith(_ANONYMOUS)

    def _on_sheet(self) -> "Iterator[tuple[etree._Element, _Bounds]]":
        """The database ranges laid on this sheet, with their bounds."""
        spreadsheet = cast("ODSReader", self._sheet.reader)._spreadsheet()
        container = child(spreadsheet, "table:database-ranges") if spreadsheet is not None else None
        for database in children(container, "table:database-range") if container is not None else ():
            ends = [_Address.parse(end) for end in _split_range(database.get(_TARGET, ""))]
            if any(end is None for end in ends) or cast(_Address, ends[0]).sheet_name != self._sheet.name:
                continue
            rows = [cast(_Address, end).index(0) for end in ends]
            cols = [cast(_Address, end).index(1) for end in ends]
            if None not in rows and None not in cols:
                yield database, cast(_Bounds, (rows[0], rows[-1], cols[0], cols[-1]))

    def _container(self) -> etree._Element:
        """The document's `<table:database-ranges>`, made if it has none,
        ahead of the pivot tables and what else ODF puts after it."""
        spreadsheet = cast(etree._Element, cast("ODSReader", self._sheet.reader)._spreadsheet())
        container = child(spreadsheet, "table:database-ranges")
        if container is None:
            container = new("table:database-ranges")
            later = ("table:data-pilot-tables", "table:consolidation", "table:dde-links")
            following = next(spreadsheet.iterchildren(*(qn(name) for name in later)), None)
            if following is not None:
                insert_before(following, container)
            else:
                spreadsheet.append(container)
        return container
