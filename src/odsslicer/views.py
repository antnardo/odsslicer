"""How a sheet is shown when the document opens: its frozen rows and columns.

It is not in the sheet but in `settings.xml`, where ODF leaves applications
free to keep what they like. LibreOffice keeps a list of views - the windows
the document was open in, one nearly always - each with an entry per sheet,
named after it, of some fifteen typed items: a frozen pane is four of them.
Excel, writing an `.ods`, has them too, in the same words.

An entry naming its sheet, renaming one has to rename it: until 1.1 a sheet
renamed by odsslicer opened with its panes loose. `settings.xml` is otherwise
copied through untouched (see `package`), and only written back once
something here changed it.

Nothing here is public (`__all__` is empty): its API is `Sheet.freeze_panes`.
"""

from collections.abc import Iterator
from typing import cast

from lxml import etree

from odsslicer.package import _Package
from odsslicer.xmltree import child, children, new, qn, remove

__all__: list[str] = []

_NAME = qn("config:name")
_TYPE = qn("config:type")
_ITEM = "config:config-item"
_ENTRY = "config:config-item-map-entry"
_FROZEN = "2"  # 0 is no split, 1 one that scrolls on both sides

# what LibreOffice writes for a sheet nothing was done to
_BLANK_ENTRY = (
    ("CursorPositionX", "int", "0"),
    ("CursorPositionY", "int", "0"),
    ("HorizontalSplitMode", "short", "0"),
    ("VerticalSplitMode", "short", "0"),
    ("HorizontalSplitPosition", "int", "0"),
    ("VerticalSplitPosition", "int", "0"),
    ("ActiveSplitRange", "short", "2"),
    ("PositionLeft", "int", "0"),
    ("PositionRight", "int", "0"),
    ("PositionTop", "int", "0"),
    ("PositionBottom", "int", "0"),
    ("ZoomType", "short", "0"),
    ("ZoomValue", "int", "100"),
    ("PageViewZoomValue", "int", "60"),
    ("ShowGrid", "boolean", "true"),
)
# the lists with an entry per sheet: its view, and the name Basic knows it by
_BY_SHEET = ("Tables", "ScriptConfiguration")


def _named(holder: etree._Element, name: str, wanted: str) -> "etree._Element | None":
    """The child `name` of `holder` whose `config:name` is `wanted`."""
    return next((found for found in children(holder, name) if found.get(_NAME) == wanted), None)


def _ensure(holder: etree._Element, name: str, wanted: str) -> etree._Element:
    found = _named(holder, name, wanted)
    if found is None:
        found = new(name, {"config:name": wanted})
        holder.append(found)
    return found


def _set_item(entry: etree._Element, name: str, kind: str, value: str) -> None:
    item = _ensure(entry, _ITEM, name)
    item.set(_TYPE, kind)
    item.text = value


class _Views:
    """What the `settings.xml` of `package` says of the document's sheets."""

    def __init__(self, package: _Package) -> None:
        self._package = package

    def _settings(self) -> etree._Element:
        return self._package.settings_data.getroot()

    def frozen(self, sheet: str) -> "tuple[int, int]":
        """The number of rows and of columns frozen on `sheet`, in the first
        view that knows it."""
        for tables in self._maps("Tables"):
            entry = _named(tables, _ENTRY, sheet)
            if entry is not None:
                return self._count(entry, "Vertical"), self._count(entry, "Horizontal")
        return 0, 0

    @staticmethod
    def _count(entry: etree._Element, axis: str) -> int:
        items = {item.get(_NAME): item.text or "" for item in children(entry, _ITEM)}
        position = items.get(f"{axis}SplitPosition", "")
        frozen = items.get(f"{axis}SplitMode") == _FROZEN
        return int(position) if frozen and position.isdecimal() else 0

    def freeze(self, sheet: str, rows: int, cols: int) -> None:
        """Freeze the first `rows` rows and `cols` columns of `sheet`, in
        every view - none of either undoing it. The panes start unscrolled,
        right after what is frozen."""
        if self.frozen(sheet) == (rows, cols):
            return
        for tables in list(self._maps("Tables")) or [self._make_view()]:
            entry = _named(tables, _ENTRY, sheet)
            if entry is None:
                entry = new(_ENTRY, {"config:name": sheet})
                for name, kind, value in _BLANK_ENTRY:
                    _set_item(entry, name, kind, value)
                tables.append(entry)
            for axis, count, first, second in (
                ("Horizontal", cols, "PositionLeft", "PositionRight"),
                ("Vertical", rows, "PositionTop", "PositionBottom"),
            ):
                _set_item(entry, f"{axis}SplitMode", "short", _FROZEN if count else "0")
                _set_item(entry, f"{axis}SplitPosition", "int", str(count))
                _set_item(entry, first, "int", "0")
                _set_item(entry, second, "int", str(count))
            # the pane the cursor is in: bottom right, or bottom left - which
            # is the whole window with no column frozen
            _set_item(entry, "ActiveSplitRange", "short", "3" if cols else "2")
        self._package.touch("settings.xml")

    def rename_sheet(self, old: str, new_name: str) -> None:
        """What is said of sheet `old` is said of `new_name`."""
        for holder in _BY_SHEET:
            for by_sheet in self._maps(holder):
                entry = _named(by_sheet, _ENTRY, old)
                if entry is not None:
                    entry.set(_NAME, new_name)
                    self._package.touch("settings.xml")
        for item in self._active(old):
            item.text = new_name
            self._package.touch("settings.xml")

    def drop_sheet(self, name: str) -> None:
        """Forget sheet `name`: another one added under it is a new sheet.
        The document opens on its first one if it did on that one."""
        for holder in _BY_SHEET:
            for by_sheet in self._maps(holder):
                entry = _named(by_sheet, _ENTRY, name)
                if entry is not None:
                    remove(entry)
                    self._package.touch("settings.xml")
        for item in self._active(name):
            remove(item)
            self._package.touch("settings.xml")

    def _active(self, sheet: str) -> "list[etree._Element]":
        """The items saying the document opens on `sheet`."""
        items = self._settings().iter(qn(_ITEM))
        return [item for item in items if item.get(_NAME) == "ActiveTable" and item.text == sheet]

    def _maps(self, name: str) -> "Iterator[etree._Element]":
        for found in self._settings().iter(qn("config:config-item-map-named")):
            if found.get(_NAME) == name:
                yield found

    def _make_view(self) -> etree._Element:
        """A view with no sheet yet, in a document that has none; its list of
        sheets. The name of the set of items holding it is qualified, a
        prefix in a value, which has to be bound where it stands."""
        settings = self._settings()
        office = child(settings, "office:settings")
        if office is None:
            office = new("office:settings")
            settings.append(office)
        view_settings = next(
            (
                found
                for found in children(office, "config:config-item-set")
                if cast(str, found.get(_NAME, "")).split(":")[-1] == "view-settings"
            ),
            None,
        )
        if view_settings is None:
            nsmap = {"ooo": "http://openoffice.org/2004/office"}
            view_settings = etree.SubElement(office, qn("config:config-item-set"), nsmap=nsmap)
            view_settings.set(_NAME, "ooo:view-settings")
            office.insert(0, view_settings)
        views = _ensure(view_settings, "config:config-item-map-indexed", "Views")
        entry = child(views, _ENTRY)
        if entry is None:
            entry = new(_ENTRY)
            _set_item(entry, "ViewId", "string", "view1")
            views.append(entry)
        return _ensure(entry, "config:config-item-map-named", "Tables")
