"""What holds several rows or columns of a sheet together: the groups one
folds away with a click, and the titles printed again on every page.

Both are elements around the rows they concern, `<table:table-row-group>` and
`<table:table-header-rows>`, and the same for the column definitions, so
grouping rows moves them inside a new element and nothing else changes: the
grid points at the same rows. Groups nest; titles do not, and a group cutting
through them has LibreOffice write two halves, which read as one.

A new row has to land on the right side of these. LibreOffice, asked, puts one
inserted right after a group inside it, one inserted before it outside, and
keeps out of the titles one inserted at either end; a folded group takes in
only what is inserted between its rows, folded too. `gridxml._place` is that rule, for
rows and columns alike. Until 1.1 a row went where the row it pushed down was.

`OutlineGroup` is public; the rest is `Sheet.group_rows` and its siblings."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from lxml import etree

from odsslicer.addresses import _parse_address, string_address
from odsslicer.columns import _column_definitions, _define_columns_to, _split_column_definition
from odsslicer.edits import ROWS
from odsslicer.gridxml import _COLUMNS_REPEATED, _DISPLAY, _ROWS_REPEATED, _VISIBILITY, _repeat, _sheet_rows
from odsslicer.unrolling import _run_in, _Unroller
from odsslicer.xmltree import insert_after, insert_before, new, qn, unset, unwrap

if TYPE_CHECKING:
    from odsslicer.sheet import Sheet

__all__ = ["OutlineGroup"]


@dataclass(frozen=True, slots=True)
class OutlineGroup:
    """Rows or columns grouped to be folded away together: which ones, as in
    `"3:8"` or `"B:D"`; how deep the group is in others, 1 for one in none; and
    whether it is folded."""

    address: str
    level: int
    collapsed: bool


@dataclass(frozen=True, slots=True)
class _Extent:
    """The element of a group, and the first and last row or column in it."""

    element: etree._Element
    first: int
    last: int
    level: int

    @property
    def collapsed(self) -> bool:
        return self.element.get(_DISPLAY) == "false"


class _Outline:
    """The groups and the titles of `sheet`, along `axis` (`edits`)."""

    def __init__(self, sheet: "Sheet", axis: int) -> None:
        self._sheet = sheet
        self._by_rows = axis == ROWS
        what = "row" if self._by_rows else "column"
        self._what = f"{what}s"
        self._group = f"table:table-{what}-group"
        self._titles = f"table:table-header-{what}s"
        self._repeated = _ROWS_REPEATED if self._by_rows else _COLUMNS_REPEATED

    # addresses

    def _lines(self, address: str) -> "tuple[int, int]":
        """The first and last row, or column, `address` spans: `"3:8"`, `"3"`,
        or `"B:D"`, `"B"`."""
        if not isinstance(address, str):
            raise TypeError(f"{self._what} are given by an address, got {type(address)!r}")
        index = _parse_address(address, 0)
        # a row alone is an int, rows a slice; a column comes with all the rows
        by_rows = not isinstance(index, tuple)
        if by_rows != self._by_rows or (not by_rows and index[0] != slice(0)):
            example = '"3:8"' if self._by_rows else '"B:D"'
            raise ValueError(f"{address!r} is not an address of {self._what}, as in {example}")
        lines = index if by_rows else index[1]
        return (lines, lines) if isinstance(lines, int) else (lines.start, lines.stop - 1)

    def _address(self, first: int, last: int) -> str:
        if self._by_rows:
            return f"{first + 1}:{last + 1}"
        return ":".join(string_address(0, col)[:-1] for col in (first, last))

    # reading

    def _elements(self, holder: etree._Element) -> "list[etree._Element]":
        """The rows, or column definitions, of `holder` - the sheet or a group."""
        return _sheet_rows(holder) if self._by_rows else list(_column_definitions(holder))

    def _leaves(self) -> "list[tuple[etree._Element, int, int]]":
        """The elements of the rows, or columns, in order, each with the first
        and last one it stands for."""
        found, start = [], 0
        for leaf in self._elements(self._sheet.table):
            stop = start + _repeat(leaf, self._repeated)
            found.append((leaf, start, stop - 1))
            start = stop
        return found

    def _extents(self) -> "list[_Extent]":
        """The groups, an outer one before those in it."""
        name, table = qn(self._group), self._sheet.table
        spans: dict[etree._Element, tuple[int, int]] = {}
        for leaf, first, last in self._leaves():
            node = leaf.getparent()
            while node is not None and node is not table:
                if node.tag == name:
                    spans[node] = (spans.get(node, (first, last))[0], last)
                node = node.getparent()
        extents = [
            _Extent(group, *span, 1 + sum(outer.tag == name for outer in group.iterancestors(name)))
            for group, span in spans.items()
        ]
        return sorted(extents, key=lambda group: (group.first, group.level))

    def groups(self) -> "list[OutlineGroup]":
        """`Sheet.row_groups` or `Sheet.column_groups`."""
        return [
            OutlineGroup(self._address(group.first, group.last), group.level, group.collapsed)
            for group in self._extents()
        ]

    def titles(self) -> "str | None":
        """`Sheet.title_rows` or `Sheet.title_columns`."""
        name = qn(self._titles)
        held = [
            (first, last)
            for leaf, first, last in self._leaves()
            if cast(etree._Element, leaf.getparent()).tag == name
        ]
        return self._address(held[0][0], held[-1][1]) if held else None

    # writing

    def group(self, address: str, *, collapsed: bool) -> None:
        first, last = self._lines(address)
        extents = self._extents()
        for other in extents:
            if other.first < first <= other.last < last or first < other.first <= last < other.last:
                raise ValueError(
                    f"{address!r} cuts through the group {self._address(other.first, other.last)!r}:"
                    " a group is within another, around it or apart from it"
                )
        same = [other.element for other in extents if (other.first, other.last) == (first, last)]
        if same:
            group = same[-1]  # the innermost, if the file has several
        else:
            leaves = self._cut_out(first, last)
            group = new(self._group)
            self._wrap(leaves[0], leaves[-1], group)
        self._fold(group, collapsed=collapsed)

    def ungroup(self, address: str) -> None:
        bounds = self._lines(address)
        for extent in reversed(self._extents()):
            if (extent.first, extent.last) == bounds:
                if extent.collapsed:
                    self._fold(extent.element, collapsed=False)
                unwrap(extent.element)
                return
        raise ValueError(f"no group of {self._what} is exactly {address!r}")

    def _fold(self, group: etree._Element, *, collapsed: bool) -> None:
        """Fold `group`, or show its rows but for those of a folded group in it."""
        if collapsed:
            group.set(_DISPLAY, "false")
        else:
            unset(group, _DISPLAY)
        name = qn(self._group)
        for leaf in self._elements(group):
            around = leaf.iterancestors(name)
            if any(outer.get(_DISPLAY) == "false" for outer in around):
                leaf.set(_VISIBILITY, "collapse")
            elif leaf.get(_VISIBILITY) == "collapse":
                unset(leaf, _VISIBILITY)

    def set_titles(self, address: "str | None") -> None:
        bounds = self._lines(address) if address is not None else None
        name = qn(self._titles)
        for leaf in self._elements(self._sheet.table):
            titles = cast(etree._Element, leaf.getparent())
            if titles.tag == name:
                unwrap(titles)
        if bounds is None:
            return
        # a stretch of titles in each group they go through
        stretch: list[etree._Element] = []
        ends: list[etree._Element | None] = [*self._cut_out(*bounds), None]
        for row in ends:
            if stretch and (row is None or stretch[-1].getnext() is not row):
                self._wrap(stretch[0], stretch[-1], new(self._titles))
                stretch = []
            if row is not None:
                stretch.append(row)

    def _cut_out(self, first: int, last: int) -> "list[etree._Element]":
        """The elements standing for `first` to `last` and no other, the sheet
        grown to hold them, a repeated one split at either end."""
        sheet = self._sheet
        if self._by_rows:
            sheet.grow_to(last, 0)
            for row in (first, last):
                run = _run_in(sheet.rows, row)
                if run.start < first or run.stop - 1 > last:
                    _Unroller(sheet).row(row)
        else:
            _define_columns_to(sheet.table, last)
            _split_column_definition(sheet.table, first)
            _split_column_definition(sheet.table, last + 1)
        return [leaf for leaf, start, _ in self._leaves() if first <= start <= last]

    def _wrap(self, first: etree._Element, last: etree._Element, wrapper: etree._Element) -> None:
        """Move what goes from `first` to `last` into `wrapper`, put in their
        place - in the innermost group, or the sheet, holding both. Titles that
        `wrapper` cuts through are cut in two."""
        name, table = qn(self._group), self._sheet.table

        def around(node: etree._Element) -> "list[etree._Element]":
            holders = [outer for outer in node.iterancestors() if outer.tag == name or outer is table]
            return holders[: holders.index(table) + 1]

        after = around(last)
        holder = next(outer for outer in around(first) if outer in after)
        start = self._raise_to(holder, first, forward=True)
        end = self._raise_to(holder, last, forward=False)
        insert_before(start, wrapper)
        node: etree._Element | None = start
        while node is not None:
            following = node.getnext() if node is not end else None
            wrapper.append(node)
            node = following

    @staticmethod
    def _raise_to(holder: etree._Element, node: etree._Element, *, forward: bool) -> etree._Element:
        """The child of `holder` that `node` starts (`forward`) or ends, what
        stands between them split where it holds more."""
        while (parent := node.getparent()) is not None and parent is not holder:
            before = list(node.itersiblings(preceding=True))
            beyond = before if forward else list(node.itersiblings())
            if not beyond:
                node = parent
                continue
            half = parent.makeelement(parent.tag)
            half.attrib.update(parent.attrib)
            insert_after(parent, half)
            moved = [node, *node.itersiblings()] if forward else beyond
            for element in moved:
                half.append(element)
            node = half if forward else parent
        return node
