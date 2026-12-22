"""An edit as references see it: cells that moved, or a sheet that was
renamed, and what an address, a list of ranges or a formula becomes once it
is done.

Everything in a document that points at cells has to follow the same two
edits - formulas, charts, and what `ranges` lists: names, validations,
conditional formats, filters, pivot tables, print ranges. Until 1.1 only the
first two did, each through its own pair of functions, one for moved cells
and one for renamed sheets. An `_Edit` is that pair as one object:
`references` hands it to whatever holds addresses, which applies it without
knowing which edit it is.

What they all agree on is written once, here:

- a range keeps the rows or columns left of it, and is gone when none is;
  what "gone" means is the holder's business - `#REF!` in a formula, nothing
  for a filter, the address kept for a chart (`collapse`, `gone`);
- a range running to the sheet's last row or column stays there: there is no
  row 1,048,577 to point at, and LibreOffice drops an address past the end;
- a whole column (`.C:.C`, as LibreOffice writes one) has no row to move;
- a range over several sheets (`$Jan.A1:$Mar.B9`) is left alone. It is one
  rectangle for all of them, and an edit of one sheet moves the cells of
  that one: no rectangle says so. LibreOffice moves one of its ends,
  stretches it or leaves it, depending on where the edit falls.

Nothing here is public (`__all__` is empty): the structural edits and
`ODSReader.rename_sheet` make one.
"""

import bisect
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace

from odsslicer.formulas import (
    _Address,
    _quote_odf_sheet_name,
    _shift_odf_formula,
    _split_addresses,
    _sub_references,
)

__all__: list[str] = []

ROWS, COLUMNS = 0, 1

# the last index a sheet can have, by axis; and those older applications
# stopped at, which mean "to the end" only for a range starting at the first
_LAST = (1_048_575, 16_383)
_OLDER_LAST = (65_535, 1_023)

_REF_ERROR = "#REF!"


class _Edit(ABC):
    """What an edit of the document makes of the references to its cells."""

    @abstractmethod
    def reference(
        self,
        reference: str,
        containing: "str | None" = None,
        *,
        collapse: bool = False,
        absolute_only: bool = False,
    ) -> "str | None":
        """One reference - `.A1`, `Sheet2.$A$1`, `.A1:.B3` - after the edit,
        its `$` locks, dots and sheet names as they were; `None` if every
        cell it pointed at was deleted, or, with `collapse`, the cells that
        took the place of its first ones. `containing` is the sheet a
        reference naming none is on, `None` where it says nothing.
        Anything that is no plain cell address comes back as it is.

        `absolute_only` is for a name: its relative references are offsets
        from the cell using it, which no edit moves."""

    def position(self, address: str) -> str:
        """An address that stands for a place in a sheet rather than for the
        cell in it - what the relative references of a name count from -
        after the edit: where it was."""
        return address

    def base(self, address: str) -> "tuple[str, int, int]":
        """The cell a condition's relative references count from, after the
        edit, and the `(rows, columns)` to shift them by first: `(0, 0)`
        unless it was deleted. See `anchored`."""
        return self.reference(address) or address, 0, 0

    def field(self, area: str, index: int, *, along_columns: bool) -> "int | None":
        """What column `index` of the range `area` - or row, for a range
        laid out along rows - is numbered within it after the edit, `None`
        if it was deleted. `area` is the range before the edit."""
        return index

    def formula(self, formula: str, containing: "str | None", *, absolute_only: bool = False) -> str:
        """`formula`, or a condition, in ODF syntax, after the edit: every
        bracketed reference of it through `reference`, `[#REF!]` for what was
        deleted, as LibreOffice writes it."""

        def rewritten(inner: str) -> str:
            return self.reference(inner, containing, absolute_only=absolute_only) or _REF_ERROR

        return _sub_references(formula, rewritten)

    def anchored(self, formula: str, base: str) -> "tuple[str, str]":
        """The condition `formula` whose relative references count from the
        cell `base` - as a validation's and a conditional format's do, for
        all the cells they apply to - and that cell, after the edit.

        With `base` deleted, the condition is first written as seen from the
        next cell left: it says the same of every other cell. LibreOffice
        rewrites it as seen from the deleted cell, and deleting the first row
        of a table turns `[.B2]>3`, for A2:A10, into `[#REF!]>3` for all of
        them."""
        address = _Address.parse(base)
        containing = address.sheet_name if address is not None else None
        moved, rows, columns = self.base(base)
        if rows or columns:
            formula = _shift_odf_formula(formula, rows, columns)
        return self.formula(formula, containing), moved

    def addresses(self, ranges: str, *, keep_gone: bool = False, collapse: bool = False) -> str:
        """A list of ranges separated by spaces, each naming its sheet -
        `Report.A5:Report.A11 'My sheet'.B4` - after the edit. One deleted
        whole is left out, unless `keep_gone` leaves its address - a chart
        has no #REF! to show - or `collapse` keeps the cells taking its
        place."""
        followed = ((item, self.reference(item, collapse=collapse)) for item in _split_addresses(ranges))
        return " ".join(new or item for item, new in followed if new is not None or keep_gone)


@dataclass(frozen=True, slots=True)
class _CellsMoved(_Edit):
    """Rows (`axis` is `ROWS`) or columns of sheet `sheet` deleted - the
    sorted indexes `deleted` - or `inserted` of them put before index `at`."""

    sheet: str
    axis: int
    deleted: "tuple[int, ...]" = ()
    at: int = 0
    inserted: int = 0

    def reference(
        self,
        reference: str,
        containing: "str | None" = None,
        *,
        collapse: bool = False,
        absolute_only: bool = False,
    ) -> "str | None":
        ends = self._ends(reference, containing)
        if ends is None or (absolute_only and not all(end.locked(self.axis) for end in ends)):
            return reference
        indexes = [index for end in ends if (index := end.index(self.axis)) is not None]
        if not indexes:
            return reference  # a whole column has no row to move
        first, last = min(indexes), max(indexes)
        if len(ends) == 1:
            gone = first in self.deleted
            new_first = new_last = self._moved(first)
        else:
            new_first, new_last = self._moved_span(first, last)
            gone = new_last < new_first
        if gone:
            if not collapse:
                return None
            new_last = new_first
        # a range may be written backwards, `.A6:.A2`, and stays so
        moved = [new_first, new_last] if indexes[0] == first else [new_last, new_first]
        if moved[: len(ends)] == indexes:
            return reference
        return ":".join(end.at(self.axis, index).text for end, index in zip(ends, moved, strict=False))

    def base(self, address: str) -> "tuple[str, int, int]":
        ends = self._ends(address, None)
        index = ends[0].index(self.axis) if ends is not None else None
        if ends is None or index not in self.deleted:
            return self.reference(address) or address, 0, 0
        survivor = index
        while survivor in self.deleted:
            survivor += 1
        moved = ends[0].at(self.axis, self._moved(survivor)).text
        shift = survivor - index
        return (moved, shift, 0) if self.axis == ROWS else (moved, 0, shift)

    def field(self, area: str, index: int, *, along_columns: bool) -> "int | None":
        ends = self._ends(area, None)
        if ends is None or self.axis != (COLUMNS if along_columns else ROWS):
            return index
        first = ends[0].index(self.axis) or 0
        if first + index in self.deleted:
            return None
        return self._moved(first + index) - self._moved(first)

    def _ends(self, reference: str, containing: "str | None") -> "list[_Address] | None":
        """The one or two addresses of `reference` if it points at cells of
        the edited sheet, `None` if the edit does not touch it."""
        ends: list[_Address] = []
        for part in reference.split(":", 1):
            address = _Address.parse(part)
            if address is None:
                return None
            # a range's end with no sheet name is on its start's sheet, as
            # LibreOffice writes one on another sheet: `[$Data.A1:.A5]`
            if (address.sheet_name or containing) != self.sheet:
                return None
            containing = address.sheet_name or containing
            ends.append(address)
        whole = [end.column is None or end.row is None for end in ends]
        if any(whole) and (len(ends) == 1 or ends[0].shape != ends[1].shape):
            return None  # `.C` alone, `.A1:.C`: no address
        return ends

    def _moved(self, index: int) -> int:
        """Where the row or column `index` is now - for a deleted one, the
        next one left, which took its place."""
        if self.inserted:
            return index + self.inserted if index >= self.at else index
        return index - bisect.bisect_left(self.deleted, index)

    def _moved_span(self, first: int, last: int) -> "tuple[int, int]":
        """Where the first and last row or column of a range are now: for a
        deleted first one, the next one left, for a deleted last one, the
        previous one left - which comes before the first if the whole range
        was deleted. A range that runs to the end of the sheet still does."""
        end = _LAST[self.axis]
        if first == 0 and last in (end, _OLDER_LAST[self.axis]):
            return first, last  # the whole height or width of the sheet
        if self.inserted:
            return self._moved(first), min(self._moved(last), end)
        return self._moved(first), last if last == end else last - bisect.bisect_right(self.deleted, last)


@dataclass(frozen=True, slots=True)
class _SheetRenamed(_Edit):
    """Sheet `old` renamed `new`: only a reference naming it changes. A bare
    one (`.A1`) means the sheet it is in, whatever its name."""

    old: str
    new: str

    def reference(
        self,
        reference: str,
        containing: "str | None" = None,
        *,
        collapse: bool = False,
        absolute_only: bool = False,
    ) -> "str | None":
        def renamed(part: str) -> str:
            address = _Address.parse(part)
            if address is None or address.sheet_name != self.old:
                return part
            absolute = "$" if (address.sheet or "").startswith("$") else ""  # stays absolute
            return replace(address, sheet=absolute + _quote_odf_sheet_name(self.new)).text

        return ":".join(renamed(part) for part in reference.split(":", 1))

    def position(self, address: str) -> str:
        return self.reference(address) or address
