"""The ranges a document declares outside its cells, following an edit:
names, validations, conditional formats, database ranges with their filters
and sorts, pivot tables, print ranges, and the rarer ones LibreOffice also
writes - scenarios, label ranges, a consolidation, sparklines, form
controls bound to cells.

Until 1.1 a structural edit left them as they were: a row inserted above a
table moved its cells and not the filter on them, a sheet renamed lost its
print ranges. Each kind writes its ranges its own way, and what becomes of
one deleted whole differs too, so each has its method; what the edit does to
an address is `edits`'. Where a choice was open it is LibreOffice's, the same
edits made by both and compared, but where LibreOffice loses something: a
condition seen from a deleted cell (`_Edit.anchored`), the numbers of the
columns a sort or subtotals use, and the result of a pivot table, which moves
with its cells here and not there.

A name keeps `#REF!` where a filter goes with the cells it filtered: other
things of the document say the name, nothing says the filter.

Nothing here is public (`__all__` is empty): `ODSReader` holds `_Ranges`,
and `references` has it follow an edit.
"""

from collections.abc import Callable, Iterator

from lxml import etree

from odsslicer.edits import _REF_ERROR, _Edit
from odsslicer.formulas import _Address, _split_addresses
from odsslicer.package import _Package
from odsslicer.xmltree import child, children, descendants, elements, qn, remove, unset

__all__: list[str] = []

_BASE = qn("table:base-cell-address")
_CONDITION = qn("table:condition")
_RANGE = qn("table:cell-range-address")
_TARGET = qn("table:target-range-address")
_BUTTONS = qn("table:buttons")
_PRINT_RANGES = qn("table:print-ranges")
_NAME = qn("table:name")
_FIELD = qn("table:field-number")
_GROUP_FIELD = qn("table:group-by-field-number")
_VALIDATION_NAME = qn("table:content-validation-name")


def _sheets_named(ranges: str) -> "set[str | None]":
    """The sheets the ranges of a list name."""
    found = set()
    for item in _split_addresses(ranges):
        address = _Address.parse(item.split(":", 1)[0])
        found.add(address.sheet_name if address is not None else None)
    return found


def _remove_with_empty_parents(element: etree._Element, top: str) -> None:
    """Remove `element`, then each of its ancestors left without a child, up
    to and including the one named `top`: a filter with no condition left is
    no filter."""
    parent = element.getparent()
    remove(element)
    while parent is not None and not elements(parent):
        element, parent = parent, parent.getparent()
        remove(element)
        if element.tag == qn(top):
            return


class _Ranges:
    """The ranges the document of `package` declares, whose
    `<office:spreadsheet>` is what `spreadsheet` returns."""

    def __init__(self, package: _Package, spreadsheet: "Callable[[], etree._Element | None]") -> None:
        self._package = package
        self._spreadsheet = spreadsheet

    def follow(self, edit: _Edit) -> None:
        """Have every range of the document follow `edit`."""
        spreadsheet = self._spreadsheet()
        if spreadsheet is None:
            return
        tables = children(spreadsheet, "table:table")
        for holder in (spreadsheet, *tables):  # a name is the document's, or a sheet's own
            self._names(edit, holder)
        for table in tables:
            self._print_ranges(edit, table)
            self._conditional_formats(edit, table)
            self._sparklines(edit, table)
            self._form_controls(edit, table)
            for scenario in children(table, "table:scenario"):
                self._list(edit, scenario, qn("table:scenario-ranges"), collapse=True)
        self._style_maps(edit)
        self._validations(edit, spreadsheet)
        self._label_ranges(edit, spreadsheet)
        self._database_ranges(edit, spreadsheet)
        self._pivot_tables(edit, spreadsheet)
        self._consolidation(edit, spreadsheet)

    def drop_sheet(self, name: str) -> None:
        """After sheet `name` was deleted, remove what was laid on it: its
        filters and other database ranges, the pivot tables showing there,
        the validations only its cells had. LibreOffice keeps none of them.

        What reads the sheet from elsewhere - a formula, a name, a pivot
        table's source - is left as it is: it shows an error, and finds its
        cells again if a sheet of that name is added, which is how a sheet
        is replaced. LibreOffice, where no sheet comes back, writes #REF!."""
        spreadsheet = self._spreadsheet()
        if spreadsheet is None:
            return
        for container, item in (
            ("table:database-ranges", "table:database-range"),
            ("table:data-pilot-tables", "table:data-pilot-table"),
        ):
            for element in self._items(spreadsheet, container, item):
                if _sheets_named(element.get(_TARGET, "")) == {name}:
                    _remove_with_empty_parents(element, container)
        orphans = [
            validation
            for validation in self._items(
                spreadsheet, "table:content-validations", "table:content-validation"
            )
            if _sheets_named(validation.get(_BASE, "")) == {name}
        ]
        if orphans:
            used = {cell.get(_VALIDATION_NAME) for cell in spreadsheet.iter(etree.Element)}
            for validation in orphans:
                if validation.get(_NAME) not in used:
                    _remove_with_empty_parents(validation, "table:content-validations")

    # what they share

    def _set(self, element: etree._Element, attr: str, value: str) -> None:
        """Write `value`, if it is not what `element` says already: a style
        may be one of `styles.xml`, which is copied through untouched unless
        something in it changed."""
        if element.get(attr) != value:
            element.set(attr, value)
            self._package.touch_tag(element)

    def _list(self, edit: _Edit, element: etree._Element, attr: str, *, collapse: bool = False) -> bool:
        """Have the list of ranges in `attr` follow, the attribute removed
        with its last range. `False` if it was."""
        ranges = element.get(attr)
        if ranges is None:
            return True
        followed = edit.addresses(ranges, collapse=collapse)
        if ranges and not followed:
            unset(element, attr)
            return False
        self._set(element, attr, followed)
        return True

    def _anchored(
        self, edit: _Edit, element: etree._Element, attr: str, base: str, sheet: "str | None"
    ) -> None:
        """Have the condition in `attr` follow, and the cell in `base` its
        relative references count from; a condition with none is one of
        sheet `sheet`."""
        condition = element.get(attr)
        address = element.get(base)
        if address is None:
            if condition is not None:
                self._set(element, attr, edit.formula(condition, sheet))
            return
        condition, address = edit.anchored(condition or "", address)
        if attr in element.attrib:
            self._set(element, attr, condition)
        self._set(element, base, address)

    @staticmethod
    def _items(holder: etree._Element, container: str, item: str) -> "Iterator[etree._Element]":
        for found in children(holder, container):
            yield from children(found, item)

    # one method per kind

    def _names(self, edit: _Edit, holder: etree._Element) -> None:
        """Named ranges and expressions. Only their absolute references
        point at cells: a relative one is an offset from the cell using the
        name, counted from the name's base address, and both stay put."""
        for name in self._items(holder, "table:named-expressions", "table:named-range"):
            base, area = name.get(_BASE), name.get(_RANGE)
            if area is not None:
                sheet = _Address.parse(base) if base is not None else None
                followed = edit.reference(area, sheet.sheet_name if sheet else None, absolute_only=True)
                self._set(name, _RANGE, _REF_ERROR if followed is None else followed)
            if base is not None:
                self._set(name, _BASE, edit.position(base))
        for name in self._items(holder, "table:named-expressions", "table:named-expression"):
            base, expression = name.get(_BASE), name.get(qn("table:expression"))
            if expression is not None:
                sheet = _Address.parse(base) if base is not None else None
                self._set(
                    name,
                    qn("table:expression"),
                    edit.formula(expression, sheet.sheet_name if sheet else None, absolute_only=True),
                )
            if base is not None:
                self._set(name, _BASE, edit.position(base))

    def _print_ranges(self, edit: _Edit, table: etree._Element) -> None:
        """What a sheet prints. One deleted whole keeps a row or a column,
        as in LibreOffice: a sheet with no print range prints everything."""
        self._list(edit, table, _PRINT_RANGES, collapse=True)

    def _conditional_formats(self, edit: _Edit, table: etree._Element) -> None:
        """Conditional formats as LibreOffice writes them, gone with the last
        cell they applied to."""
        sheet = table.get(_NAME)
        for conditional in self._items(table, "calcext:conditional-formats", "calcext:conditional-format"):
            if not self._list(edit, conditional, qn("calcext:target-range-address")):
                _remove_with_empty_parents(conditional, "calcext:conditional-formats")
                continue
            for entry in descendants(
                conditional, "calcext:condition", "calcext:color-scale-entry", "calcext:formatting-entry"
            ):
                self._anchored(edit, entry, qn("calcext:value"), qn("calcext:base-cell-address"), sheet)

    def _style_maps(self, edit: _Edit) -> None:
        """Conditional formats as ODF itself writes them, on the cells'
        style: what every application but LibreOffice reads, and LibreOffice
        too in a file with no other."""
        automatic = child(self._package.content_root(), "office:automatic-styles")
        for holder in (automatic, self._package.styles_data.getroot()):
            if holder is None:
                continue
            for style_map in descendants(holder, "style:map"):
                if qn("style:base-cell-address") in style_map.attrib:
                    self._anchored(
                        edit, style_map, qn("style:condition"), qn("style:base-cell-address"), None
                    )

    def _validations(self, edit: _Edit, spreadsheet: etree._Element) -> None:
        """What cells accept. The cells name their validation, and so move
        with it; only its condition has references."""
        for validation in self._items(spreadsheet, "table:content-validations", "table:content-validation"):
            self._anchored(edit, validation, _CONDITION, _BASE, None)

    def _database_ranges(self, edit: _Edit, spreadsheet: etree._Element) -> None:
        """Filtered, sorted or subtotalled ranges, and what they say of
        their columns by number: a filter on the third column is on the
        fourth once one is inserted before it. A criterion on a deleted
        column goes with it."""
        for database in self._items(spreadsheet, "table:database-ranges", "table:database-range"):
            area = database.get(_TARGET)
            if area is None:
                continue
            along_columns = database.get(qn("table:orientation"), "row") != "column"
            self._fields(edit, database, area, along_columns=along_columns)
            for source in descendants(database, "table:filter", "table:sort"):
                self._list(edit, source, _TARGET)
                self._list(edit, source, qn("table:condition-source-range-address"))
            if not self._list(edit, database, _TARGET):
                _remove_with_empty_parents(database, "table:database-ranges")

    def _fields(self, edit: _Edit, holder: etree._Element, area: str, *, along_columns: bool) -> None:
        """Renumber the columns the filter, the sort and the subtotals under
        `holder` give by their number in `area`, the range before the edit."""
        for name, attr, top in (
            ("table:filter-condition", _FIELD, "table:filter"),
            ("table:sort-by", _FIELD, "table:sort"),
            ("table:subtotal-field", _FIELD, "table:subtotal-rules"),
            ("table:subtotal-rule", _GROUP_FIELD, "table:subtotal-rules"),
        ):
            for element in list(descendants(holder, name)):
                number = element.get(attr, "")
                if not number.isdecimal():
                    continue
                followed = edit.field(area, int(number), along_columns=along_columns)
                if followed is None:
                    _remove_with_empty_parents(element, top)
                else:
                    self._set(element, attr, str(followed))

    def _pivot_tables(self, edit: _Edit, spreadsheet: etree._Element) -> None:
        """Pivot tables: the range they read, the filter on it, and where
        their result is - it is made of cells, which move."""
        for pivot in self._items(spreadsheet, "table:data-pilot-tables", "table:data-pilot-table"):
            for source in children(pivot, "table:source-cell-range"):
                self._fields(edit, source, source.get(_RANGE, ""), along_columns=True)
                self._list(edit, source, _RANGE, collapse=True)
            self._list(edit, pivot, _TARGET, collapse=True)
            self._list(edit, pivot, _BUTTONS)

    def _label_ranges(self, edit: _Edit, spreadsheet: etree._Element) -> None:
        for labels in self._items(spreadsheet, "table:label-ranges", "table:label-range"):
            kept = [
                self._list(edit, labels, qn(attr))
                for attr in ("table:label-cell-range-address", "table:data-cell-range-address")
            ]
            if not all(kept):
                _remove_with_empty_parents(labels, "table:label-ranges")

    def _consolidation(self, edit: _Edit, spreadsheet: etree._Element) -> None:
        for consolidation in children(spreadsheet, "table:consolidation"):
            self._list(edit, consolidation, qn("table:target-cell-address"), collapse=True)
            if not self._list(edit, consolidation, qn("table:source-cell-range-addresses")):
                remove(consolidation)

    def _sparklines(self, edit: _Edit, table: etree._Element) -> None:
        for groups in children(table, "calcext:sparkline-groups"):
            for sparkline in list(descendants(groups, "calcext:sparkline")):
                self._list(edit, sparkline, qn("calcext:data-range"), collapse=True)
                if not self._list(edit, sparkline, qn("calcext:cell-address")):
                    _remove_with_empty_parents(sparkline, "calcext:sparkline-groups")

    def _form_controls(self, edit: _Edit, table: etree._Element) -> None:
        """A check box or a list box writing to a cell, a list box filled
        from a range: unbound from what was deleted."""
        for forms in children(table, "office:forms"):
            for control in forms.iter(etree.Element):
                self._list(edit, control, qn("form:linked-cell"))
                self._list(edit, control, qn("form:source-cell-range"))
