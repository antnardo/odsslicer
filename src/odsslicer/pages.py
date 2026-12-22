"""How a sheet prints: `PageStyle`, its paper, margins, scale, header and
footer, and the ranges it prints.

ODF keeps them away from the sheet, in `styles.xml`: the sheet's style names a
master page - what a spreadsheet calls a page style -, which holds the header
and footer and names a page layout, which holds the rest. Two sheets share
them more often than not, "Default" serving every sheet nobody set up, so a
write goes the way of every other style here: the sheet gets a master page
and a layout of its own the first time, copies of those it had, and no other
sheet's printing changes. `styles.xml` is then written back from its tree;
until then its bytes are copied through (see `package`).

`PageStyle` is public. Page breaks are the row's or column's own style
(`RowStyle.page_break`)."""

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, ClassVar, cast

from lxml import etree

from odsslicer.addresses import string_address
from odsslicer.formulas import _Address, _quote_odf_sheet_name, _split_addresses, _split_range
from odsslicer.headers import HeaderFooter, _read, _write
from odsslicer.styles import _int_or_none, _int_to_raw, _StyleProperty, _text
from odsslicer.xmltree import child, clone, insert_before, new, qn, remove, unset
from odsslicer.xmlutils import _is_forked_style_name

if TYPE_CHECKING:
    from odsslicer.reader import ODSReader
    from odsslicer.sheet import Sheet

__all__ = ["PageStyle"]

_PAGE = "style:page-layout-properties"
_NAME = qn("style:name")
_MASTER_NAME = qn("style:master-page-name")
_LAYOUT_NAME = qn("style:page-layout-name")
_PRINT_RANGES = qn("table:print-ranges")
_MASTER_PREFIX = "opage"
_LAYOUT_PREFIX = "opl"
# what a sheet naming no master page prints with, in LibreOffice
_DEFAULT_MASTER = "Default"

# paper -> width and height upright, in centimetres
_PAPERS = {
    "A3": (29.7, 42.0),
    "A4": (21.0, 29.7),
    "A5": (14.8, 21.0),
    "Letter": (21.59, 27.94),
    "Legal": (21.59, 35.56),
}
_LETTER_COUNTRIES = ("US", "CA", "MX")
_CENTIMETRES = {"cm": 1.0, "mm": 0.1, "in": 2.54, "pt": 2.54 / 72, "pc": 2.54 / 6}
_LENGTH = re.compile(r"([0-9]*\.?[0-9]+)(cm|mm|in|pt|pc)")
# LibreOffice rounds a length to a tenth of a millimetre, or a point
_CLOSE = 0.06

# what prints with the cells unless `style:print` says otherwise
_PRINTED = "charts drawings objects zero-values"


def _centimetres(length: "str | None") -> "float | None":
    match = _LENGTH.fullmatch(length or "")
    return float(match[1]) * _CENTIMETRES[match[2]] if match else None


def _percent(raw: "str | None") -> int:
    match = re.fullmatch(r"([0-9]+)(?:\.[0-9]+)?%", raw or "")
    return int(match[1]) if match else 100


def _printed(what: str, doc: str) -> "property":
    """Whether `what` is in the list of what prints."""

    def read(page: "PageStyle") -> bool:
        return what in (page._resolve(_PAGE, "style:print") or _PRINTED).split()

    def write(page: "PageStyle", value: bool) -> None:  # noqa: FBT001 - the value, not a flag
        printed = set((page._resolve(_PAGE, "style:print") or _PRINTED).split()) - {what}
        page._write_attrs(_PAGE, {"style:print": " ".join(sorted(printed | ({what} if value else set())))})

    return property(read, write, doc=doc)


def _centered(axis: str, other: str) -> "property":
    """Whether the table is centred along `axis`, whatever it is along `other`."""

    def along(page: "PageStyle", which: str) -> bool:
        return page._resolve(_PAGE, "style:table-centering") in (which, "both")

    def read(page: "PageStyle") -> bool:
        return along(page, axis)

    def write(page: "PageStyle", value: bool) -> None:  # noqa: FBT001 - the value, not a flag
        kept = along(page, other)
        raw = "both" if value and kept else axis if value else other if kept else "none"
        page._write_attrs(_PAGE, {"style:table-centering": raw})

    return property(read, write, doc=f"The table is centred on the page, {axis}ly.")


def _fit(attribute: str, doc: str) -> "property":
    def read(page: "PageStyle") -> "int | None":
        return _int_or_none(page._resolve(_PAGE, attribute))

    def write(page: "PageStyle", value: "int | None") -> None:
        if value is not None and value < 1:
            raise ValueError(f"a number of pages is 1 or more, or None, got {value!r}")
        # one way to scale at a time: LibreOffice reads the first it finds
        others = {"style:scale-to": None, "style:scale-to-pages": None}
        page._write_attrs(_PAGE, {**others, attribute: _int_to_raw(value)})

    return property(read, write, doc=doc)


class PageStyle:
    """How a sheet prints, `Sheet.page`. Writable: the first write gives the
    sheet a page style of its own, a copy of the one it had, so that no other
    sheet prints differently."""

    _HEADERS: ClassVar[dict[str, "tuple[str, ...]"]] = {
        "header": ("style:header-left", "style:header-first"),
        "footer": ("style:footer-left", "style:footer-first"),
    }

    def __init__(self, sheet: "Sheet") -> None:
        self._sheet = sheet
        reader = cast("ODSReader", sheet.reader)
        self._package = reader._package
        self._catalog = reader._catalog

    # where it is

    def _master_name(self) -> str:
        style = self._sheet._table_style_tag()
        name = style.get(_MASTER_NAME) if style is not None else None
        return name or _DEFAULT_MASTER

    def _named(self, element: str, name: "str | None") -> "etree._Element | None":
        found = self._package.styles_data.getroot().iter(qn(element))
        return next((tag for tag in found if tag.get(_NAME) == name), None)

    def _master(self) -> "etree._Element | None":
        return self._named("style:master-page", self._master_name())

    def _layout(self) -> "etree._Element | None":
        master = self._master()
        return self._named("style:page-layout", master.get(_LAYOUT_NAME)) if master is not None else None

    def _own_master(self) -> etree._Element:
        """The sheet's own master page, copied with its layout from those it
        prints with unless they are its own already."""
        self._package.touch("styles.xml")
        master, layout = self._master(), self._layout()
        if (
            master is not None
            and layout is not None
            and _is_forked_style_name(master.get(_NAME), _MASTER_PREFIX)
            and not self._is_shared(master.attrib[_NAME])
        ):
            return master
        new_layout = clone(layout) if layout is not None else new("style:page-layout")
        new_layout.set(_NAME, self._catalog.new_style_name(_LAYOUT_PREFIX))
        self._container("office:automatic-styles").append(new_layout)
        new_master = clone(master) if master is not None else new("style:master-page")
        unset(new_master, qn("style:display-name"))
        new_master.set(_NAME, self._catalog.new_style_name(_MASTER_PREFIX))
        new_master.set(_LAYOUT_NAME, new_layout.attrib[_NAME])
        self._container("office:master-styles").append(new_master)
        self._sheet._ensure_table_style().set(_MASTER_NAME, new_master.attrib[_NAME])
        return new_master

    def _is_shared(self, master: object) -> bool:
        """Whether another sheet prints with the page style `master` too, as
        one can be made to in a spreadsheet, whoever made it."""
        for table in cast("ODSReader", self._sheet.reader).tables:
            style = self._catalog.find_style(table.get(qn("table:style-name")), family="table")
            if table is not self._sheet.table and style is not None and style.get(_MASTER_NAME) == master:
                return True
        return False

    def _container(self, name: str) -> etree._Element:
        root = self._package.styles_data.getroot()
        found = child(root, name)
        if found is None:
            found = new(name)
            masters = child(root, "office:master-styles")
            if masters is not None:  # the last of them, by the schema
                insert_before(masters, found)
            else:
                root.append(found)
        return found

    # reading and writing its properties, as `_StyleProperty` asks

    @property
    def name(self) -> str:
        """The name of the page style."""
        return self._master_name()

    def _resolve(self, element: str, attribute: str) -> "str | None":
        layout = self._layout()
        props = child(layout, element) if layout is not None else None
        return props.get(qn(attribute)) if props is not None else None

    def _write_attrs(self, element: str, attributes: "dict[str, str | None]") -> None:
        layout = cast(etree._Element, self._named("style:page-layout", self._own_master().get(_LAYOUT_NAME)))
        props = child(layout, element)
        if props is None:
            props = new(element)
            layout.insert(0, props)  # ahead of the header's and the footer's
        for attribute, raw in attributes.items():
            if raw is None:
                unset(props, qn(attribute))
            else:
                props.set(qn(attribute), raw)

    # the paper

    width = _text(_PAGE, "fo:page-width", 'The width of the paper, with its unit: `"21cm"`.')
    height = _text(_PAGE, "fo:page-height", 'The height of the paper, with its unit: `"29.7cm"`.')
    margin_top = _text(_PAGE, "fo:margin-top", 'The top margin, with its unit: `"1.5cm"`.')
    margin_bottom = _text(_PAGE, "fo:margin-bottom", "The bottom margin, with its unit.")
    margin_left = _text(_PAGE, "fo:margin-left", "The left margin, with its unit.")
    margin_right = _text(_PAGE, "fo:margin-right", "The right margin, with its unit.")

    def _size(self) -> "tuple[float | None, float | None]":
        return _centimetres(self.width), _centimetres(self.height)

    @property
    def orientation(self) -> str:
        """`"portrait"` or `"landscape"`. Writing it turns the paper, whose
        width and height ODF gives as they are once turned."""
        raw = self._resolve(_PAGE, "style:print-orientation")
        width, height = self._size()
        if raw is None and width is not None and height is not None:
            return "landscape" if width > height else "portrait"
        return raw or "portrait"

    @orientation.setter
    def orientation(self, value: str) -> None:
        self._set_paper(self.paper, value)

    @property
    def paper(self) -> "str | None":
        """`"A3"`, `"A4"`, `"A5"`, `"Letter"` or `"Legal"`, whichever way it
        is turned; `None` for another size. A document that gives none prints
        on its country's, A4 or Letter."""
        width, height = self._size()
        if width is None or height is None:
            country = self._catalog.document_locale()[1]
            return "Letter" if country in _LETTER_COUNTRIES else "A4"
        for name, (short, long) in _PAPERS.items():
            if abs(min(width, height) - short) < _CLOSE and abs(max(width, height) - long) < _CLOSE:
                return name
        return None

    @paper.setter
    def paper(self, value: str) -> None:
        if value not in _PAPERS:
            raise ValueError(f"unknown paper {value!r}: {', '.join(_PAPERS)}, or set width and height")
        self._set_paper(value, self.orientation)

    def _set_paper(self, paper: "str | None", orientation: str) -> None:
        if orientation not in ("portrait", "landscape"):
            raise ValueError(f'an orientation is "portrait" or "landscape", got {orientation!r}')
        if paper is not None:
            sides = [f"{side:g}cm" for side in _PAPERS[paper]]
        else:  # a size of its own, turned
            sides = sorted(
                (cast(str, self.width), cast(str, self.height)), key=lambda side: _centimetres(side) or 0.0
            )
        width, height = sides if orientation == "portrait" else reversed(sides)
        attributes: dict[str, str | None] = {
            "fo:page-width": width,
            "fo:page-height": height,
            "style:print-orientation": orientation,
        }
        self._write_attrs(_PAGE, attributes)

    # how the table is laid on it

    @property
    def scale(self) -> "int | None":
        """The size things print at, in percent, 100 as they are; `None` when
        the table is made to fit a number of pages instead (`fit_width`)."""
        fitted = ("style:scale-to-X", "style:scale-to-Y", "style:scale-to-pages")
        if any(self._resolve(_PAGE, attribute) for attribute in fitted):
            return None
        return _percent(self._resolve(_PAGE, "style:scale-to"))

    @scale.setter
    def scale(self, value: int) -> None:
        if not 10 <= value <= 400:
            raise ValueError(f"a scale is a percentage from 10 to 400, got {value!r}")
        attributes = {"style:scale-to-X": None, "style:scale-to-Y": None, "style:scale-to-pages": None}
        self._write_attrs(_PAGE, {**attributes, "style:scale-to": f"{int(value)}%"})

    fit_width = _fit(
        "style:scale-to-X",
        "The number of pages the table is shrunk to in width; `None` for as many as it takes.",
    )
    fit_height = _fit(
        "style:scale-to-Y",
        "The number of pages the table is shrunk to in height; `None` for as many as it takes.",
    )
    center_horizontally = _centered("horizontal", "vertical")
    center_vertically = _centered("vertical", "horizontal")
    grid = _printed("grid", "The lines between the cells print.")
    headings = _printed("headers", "The column letters and row numbers print.")
    first_page_number: "_StyleProperty[int | None, int | None]" = _StyleProperty(
        _PAGE,
        "style:first-page-number",
        lambda raw: None if raw in (None, "continue") else _int_or_none(raw),
        lambda value: "continue" if value is None else _int_to_raw(value),
        "The number of the first page; `None` goes on from the sheet before.",
    )

    # what is around it

    @property
    def header(self) -> "HeaderFooter | None":
        """What is printed at the top of every page, `None` for nothing.
        Written, a text goes in the middle, and a `HeaderFooter` says what is
        on each side. A header of its own for the left pages, or for the
        first, is not read, and does not outlive the writing of this one."""
        return self._around("header")

    @header.setter
    def header(self, value: "HeaderFooter | str | None") -> None:
        self._set_around("header", value)

    @property
    def footer(self) -> "HeaderFooter | None":
        """What is printed at the bottom of every page - see `header`."""
        return self._around("footer")

    @footer.setter
    def footer(self, value: "HeaderFooter | str | None") -> None:
        self._set_around("footer", value)

    def _around(self, what: str) -> "HeaderFooter | None":
        master = self._master()
        return _read(child(master, f"style:{what}")) if master is not None else None

    def _set_around(self, what: str, value: "HeaderFooter | str | None") -> None:
        if value is not None and not isinstance(value, HeaderFooter | str):
            raise TypeError(f"page.{what} must be a string, a HeaderFooter or None, got {type(value)!r}")
        content = HeaderFooter(center=value) if isinstance(value, str) else value
        master = self._own_master()
        element = child(master, f"style:{what}")
        if element is None:
            element = new(f"style:{what}")
            footer = child(master, "style:footer")
            if footer is not None:  # a header comes before it
                insert_before(footer, element)
            else:
                master.insert(0, element) if what == "header" else master.append(element)
        _write(element, content or HeaderFooter())
        if content is None or content == HeaderFooter():
            element.set(qn("style:display"), "false")
        for special in self._HEADERS[what]:
            other = child(master, special)
            if other is not None:
                remove(other)

    def __repr__(self) -> str:
        return f"PageStyle(name={self.name!r}, paper={self.paper!r}, orientation={self.orientation!r})"


def _print_ranges(sheet: "Sheet") -> "list[str]":
    """The ranges `sheet` prints, as `Sheet.print_ranges` gives them."""
    found = []
    for item in _split_addresses(sheet.table.get(_PRINT_RANGES, "")):
        ends = [_Address.parse(end) for end in _split_range(item)]
        cells = [(end.index(0), end.index(1)) for end in ends if end is not None]
        texts = [string_address(row, col) for row, col in cells if row is not None and col is not None]
        if len(texts) == len(ends):
            found.append(":".join(texts))
    return found


def _set_print_ranges(sheet: "Sheet", addresses: "str | Iterable[str] | None") -> None:
    ranges = [addresses] if isinstance(addresses, str) else list(addresses or ())
    name = _quote_odf_sheet_name(sheet.name)
    written = []
    for address in ranges:
        row0, row1, col0, col1 = sheet._resolve_range(address)
        written.append(f"{name}.{string_address(row0, col0)}:{name}.{string_address(row1, col1)}")
    if written:
        sheet.table.set(_PRINT_RANGES, " ".join(written))
    else:
        unset(sheet.table, _PRINT_RANGES)
    unset(sheet.table, qn("table:print"))  # which would say that nothing prints
