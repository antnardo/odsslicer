"""Creating a chart: `Sheet.create_chart`, and the XML of one.

A chart is a document of its own within the package, `Object 1/content.xml`,
which a `<draw:object>` in a cell of the sheet shows. It holds no value of
the cells: its series name the ranges they are drawn from, and the
spreadsheet draws them on opening - no recalculation to ask for, unlike a
pivot table's. `drawings` puts the part in the package and has its ranges
follow the cells, a chart made here like any other.

What LibreOffice writes was the model, less what it writes for itself: the
positions it worked out, the copy of the data for a chart taken out of its
sheet (`local-table`), the picture for whoever cannot draw it. Three things
have to be said, though they look like defaults: that an axis shows its
labels, that a line has no symbols and that a scatter chart has some, or
LibreOffice draws them the other way. The colors are its own, and said too,
so that another application draws the same.

Nothing here is public (`__all__` is empty)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from lxml import etree

from odsslicer.addresses import string_address
from odsslicer.formulas import _quote_odf_sheet_name
from odsslicer.pages import _LENGTH
from odsslicer.xmltree import new, set_paragraph_text

if TYPE_CHECKING:
    from odsslicer.reader import ODSReader
    from odsslicer.sheet import Sheet

__all__: list[str] = []

# the class of each kind of chart. "column" and "bar" are one to ODF, the bars
# of the second lying down
_CLASSES = {
    "column": "chart:bar",
    "bar": "chart:bar",
    "line": "chart:line",
    "area": "chart:area",
    "pie": "chart:circle",
    "scatter": "chart:scatter",
}
_STACKABLE = ("column", "bar", "line", "area")
# LibreOffice's, in its order
_COLORS = (
    "#004586",
    "#ff420e",
    "#ffd320",
    "#579d1c",
    "#7e0021",
    "#83caff",
    "#314004",
    "#aecf00",
    "#4b1f6f",
    "#ff950e",
    "#c5000b",
    "#0084d1",
)
_GREY = "#b3b3b3"
_SYMBOL = {
    "chart:symbol-type": "named-symbol",
    "chart:symbol-name": "square",
    "chart:symbol-width": "0.2cm",
    "chart:symbol-height": "0.2cm",
}


@dataclass(frozen=True, slots=True)
class _ChartLook:
    """What a chart is asked to look like, checked."""

    kind: str
    title: "str | None"
    x_title: "str | None"
    y_title: "str | None"
    stacked: bool
    legend: "bool | None"
    width: str
    height: str

    def __post_init__(self) -> None:
        if self.kind not in _CLASSES:
            raise ValueError(f"unknown kind of chart {self.kind!r}: {', '.join(_CLASSES)}")
        if self.stacked and self.kind not in _STACKABLE:
            raise ValueError(f"a {self.kind} chart cannot be stacked, only {', '.join(_STACKABLE)}")
        if self.kind == "pie" and (self.x_title or self.y_title):
            raise ValueError("a pie chart has no axes to give a title to")
        for what in ("width", "height"):
            length = getattr(self, what)
            if not isinstance(length, str) or not _LENGTH.fullmatch(length):
                raise ValueError(f'a chart\'s {what} is a length with its unit, "12cm", got {length!r}')


@dataclass(frozen=True, slots=True)
class _ChartRange:
    """The cells a chart draws: a header row, naming the series, over the
    values, and before them a column of categories if there are two or more."""

    sheet: str
    row0: int
    row1: int
    col0: int
    col1: int

    def __str__(self) -> str:
        return self._cells(self.row0, self.row1, self.col0, self.col1)

    def _cells(self, row0: int, row1: int, col0: int, col1: int) -> str:
        first, last = (f"{self.sheet}.{string_address(*cell)}" for cell in ((row0, col0), (row1, col1)))
        return f"{first}:{last}"

    def _values(self, col: int) -> str:
        return self._cells(self.row0 + 1, self.row1, col, col)

    @property
    def categories(self) -> "str | None":
        return self._values(self.col0) if self.col1 > self.col0 else None

    @property
    def series(self) -> "list[tuple[str, str]]":
        """Each series: the cell naming it, and its values."""
        first = self.col0 if self.categories is None else self.col0 + 1
        return [
            (self._cells(self.row0, self.row0, c, c), self._values(c)) for c in range(first, self.col1 + 1)
        ]

    @property
    def points(self) -> int:
        return self.row1 - self.row0


class _ChartPart:
    """The `content.xml` of one chart."""

    def __init__(self, look: _ChartLook, cells: _ChartRange) -> None:
        self._look = look
        self._cells = cells
        self._styles = new("office:automatic-styles")

    def document(self) -> etree._Element:
        document = new("office:document-content", {"office:version": "1.3"})
        body = new("office:body")
        holder = new("office:chart")
        document.append(self._styles)
        document.append(body)
        body.append(holder)
        holder.append(self._chart())
        return document

    def _style(self, *properties: "tuple[str, dict[str, str]]") -> "dict[str, str]":
        """A new style of these properties, as the attribute naming it."""
        name = f"ch{len(self._styles) + 1}"
        style = new("style:style", {"style:name": name, "style:family": "chart"})
        for element, attrs in properties:
            style.append(new(element, attrs))
        self._styles.append(style)
        return {"chart:style-name": name}

    def _bare(self) -> "dict[str, str]":
        """The style of what has neither line nor background."""
        return self._style(("style:graphic-properties", {"draw:stroke": "none", "draw:fill": "none"}))

    def _chart(self) -> etree._Element:
        look = self._look
        chart = new(
            "chart:chart",
            {
                "svg:width": look.width,
                "svg:height": look.height,
                "chart:class": _CLASSES[look.kind],
                **self._bare(),
            },
        )
        if look.title:
            chart.append(self._title(look.title, "13pt"))
        # the slices of a pie are told apart by the legend alone, a single
        # series by the title
        legend = look.legend
        if legend is None:
            legend = look.kind == "pie" or len(self._cells.series) > 1
        if legend:
            chart.append(new("chart:legend", {"chart:legend-position": "end", **self._bare()}))
        chart.append(self._plot_area())
        return chart

    def _title(self, text: str, size: str, rotation: str = "0") -> etree._Element:
        style = self._style(
            ("style:chart-properties", {"chart:auto-position": "true", "style:rotation-angle": rotation}),
            ("style:text-properties", {"fo:font-size": size}),
        )
        title = new("chart:title", style)
        paragraph = new("text:p")
        set_paragraph_text(paragraph, text)
        title.append(paragraph)
        return title

    def _plot_area(self) -> etree._Element:
        look = self._look
        properties = {"chart:auto-position": "true", "chart:auto-size": "true"}
        if look.kind == "bar":
            properties["chart:vertical"] = "true"
        if look.stacked:
            properties["chart:stacked"] = "true"
        if look.kind == "scatter":
            properties["chart:symbol-type"] = "automatic"
        area = new("chart:plot-area", self._style(("style:chart-properties", properties)))
        x_axis = self._axis("x", look.x_title)
        if self._cells.categories is not None and look.kind != "scatter":
            x_axis.append(new("chart:categories", {"table:cell-range-address": self._cells.categories}))
        y_axis = self._axis("y", look.y_title)
        if look.kind != "pie":
            grid = self._style(("style:graphic-properties", {"svg:stroke-color": _GREY}))
            y_axis.append(new("chart:grid", {**grid, "chart:class": "major"}))
        area.append(x_axis)
        area.append(y_axis)
        for n, (label, values) in enumerate(self._cells.series):
            area.append(self._series(n, label, values))
        area.append(new("chart:wall", self._bare()))  # grey if nothing is said of it
        return area

    def _axis(self, dimension: str, title: "str | None") -> etree._Element:
        properties = {"chart:display-label": "true", "chart:link-data-style-to-source": "true"}
        if self._look.kind == "pie" and dimension == "y":
            properties["chart:reverse-direction"] = "true"  # clockwise
        style = self._style(
            ("style:chart-properties", properties),
            ("style:graphic-properties", {"svg:stroke-color": _GREY}),
        )
        names = {"chart:dimension": dimension, "chart:name": f"primary-{dimension}"}
        axis = new("chart:axis", {**names, **style})
        if title:
            # the title of what goes up the page reads upwards
            upright = dimension == ("x" if self._look.kind == "bar" else "y")
            axis.append(self._title(title, "10pt", "90" if upright else "0"))
        return axis

    def _series(self, n: int, label: str, values: str) -> etree._Element:
        kind = self._look.kind
        series = new(
            "chart:series",
            {
                "chart:values-cell-range-address": values,
                "chart:label-cell-address": label,
                "chart:class": _CLASSES[kind],
                **self._drawn_in(_COLORS[n % len(_COLORS)]),
            },
        )
        if kind == "scatter":
            series.append(
                new("chart:domain", {"table:cell-range-address": cast(str, self._cells.categories)})
            )
        if kind == "pie":
            slices = [self._drawn_in(color) for color in _COLORS[: self._cells.points]]
            for point in range(self._cells.points):
                series.append(new("chart:data-point", slices[point % len(slices)]))
        return series

    def _drawn_in(self, color: str) -> "dict[str, str]":
        kind = self._look.kind
        if kind == "line":
            chart, graphic = {"chart:symbol-type": "none"}, {"svg:stroke-width": "0.08cm"}
        elif kind == "scatter":
            chart, graphic = _SYMBOL, {"draw:stroke": "none"}
        else:
            chart, graphic = {}, {"draw:stroke": "none"}
        if kind == "line":
            graphic["svg:stroke-color"] = color
        graphic["draw:fill-color"] = color
        return self._style(("style:chart-properties", chart), ("style:graphic-properties", graphic))


class _Charts:
    """The charts `sheet` shows."""

    def __init__(self, sheet: "Sheet") -> None:
        self._sheet = sheet

    def create(self, source: str, target: str, look: _ChartLook) -> None:
        """`Sheet.create_chart`, which says what it does."""
        sheet = self._sheet
        reader = cast("ODSReader", sheet.reader)
        cells = self._read(source, look)
        row, _, col, _ = sheet._resolve_range(target)
        cell = sheet._cell(row, col)
        # the cell apart from those it is repeated with, or they would all
        # show the chart; merged, it stays merged
        if cell.is_covered:
            raise ValueError(f"{target} is covered by a merged cell: anchor the chart to its first cell")
        cell._prepare_for_write()
        style = reader._catalog.frame_style()
        frame = {"draw:style-name": style, "svg:width": look.width, "svg:height": look.height}
        reader._drawings.add_chart(cell.cell, _ChartPart(look, cells).document(), frame, str(cells))

    def _read(self, source: str, look: _ChartLook) -> _ChartRange:
        """The range `source`, checked."""
        holder, (row0, row1, col0, col1) = self._sheet._resolve_source(source)
        if row1 == row0:
            raise ValueError(f"{source} has a header row and no values below it to draw")
        cells = _ChartRange(_quote_odf_sheet_name(holder.name), row0, row1, col0, col1)
        if look.kind == "scatter" and cells.categories is None:
            raise ValueError(
                f"a scatter chart takes a column of abscissas and one of ordinates, got {source}"
            )
        if look.kind == "pie" and len(cells.series) > 1:
            raise ValueError(f"a pie chart shows a single series, {source} holds {len(cells.series)}")
        return cells
