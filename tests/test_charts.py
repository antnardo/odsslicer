"""`Sheet.create_chart`: the chart's own document, its place in the package
and in the sheet, and its ranges following the cells."""

import zipfile

import pytest

from conftest import convert_with_libreoffice, requires_soffice
from odsslicer import ODSReader
from odsslicer.xmltree import attributes, children, descendants, parse, qn, text

ROWS = [("month", "in", "out"), ("jan", 1, 4), ("feb", 3, 2), ("mar", 2, 5)]


@pytest.fixture()
def sheet():
    sheet = ODSReader.new("Data").sheet("Data")
    for r, row in enumerate(ROWS):
        for c, value in enumerate(row):
            sheet[r, c].value = value
    return sheet


def parts(path):
    with zipfile.ZipFile(path) as package:
        return {name: package.read(name) for name in package.namelist()}


def chart_of(sheet, tmp_path, number=1):
    """The root of the chart `number`, as saved."""
    sheet.reader.save(tmp_path / "saved.ods")
    return parse(parts(tmp_path / "saved.ods")[f"Object {number}/content.xml"]).getroot()


def series_of(chart):
    names = ("chart:label-cell-address", "chart:values-cell-range-address")
    return [tuple(s.get(qn(name)) for name in names) for s in descendants(chart, "chart:series")]


def ranges_in(chart, element):
    return [e.get(qn("table:cell-range-address")) for e in descendants(chart, element)]


def properties_of(chart, element):
    """The chart properties of the style of the first `element`."""
    name = next(descendants(chart, element)).get(qn("chart:style-name"))
    style = next(s for s in descendants(chart, "style:style") if s.get(qn("style:name")) == name)
    return attributes(children(style, "style:chart-properties")[0])


def frames(sheet):
    return list(descendants(sheet.table, "draw:frame"))


def test_header_names_the_series_and_first_column_the_categories(sheet, tmp_path):
    sheet.create_chart("A1:C4", "E1")
    chart = chart_of(sheet, tmp_path)
    assert series_of(chart) == [
        ("Data.B1:Data.B1", "Data.B2:Data.B4"),
        ("Data.C1:Data.C1", "Data.C2:Data.C4"),
    ]
    assert ranges_in(chart, "chart:categories") == ["Data.A2:Data.A4"]


def test_single_column_is_a_series_without_categories(sheet, tmp_path):
    sheet.create_chart("B1:B4", "E1")
    chart = chart_of(sheet, tmp_path)
    assert series_of(chart) == [("Data.B1:Data.B1", "Data.B2:Data.B4")]
    assert ranges_in(chart, "chart:categories") == []


def test_scatter_chart_takes_its_abscissas_from_the_first_column(sheet, tmp_path):
    sheet.create_chart("B1:C4", "E1", kind="scatter")
    chart = chart_of(sheet, tmp_path)
    assert ranges_in(chart, "chart:domain") == ["Data.B2:Data.B4"]
    assert ranges_in(chart, "chart:categories") == []


@pytest.mark.parametrize(
    ("kind", "chart_class", "lying"),
    [
        ("column", "chart:bar", None),
        ("bar", "chart:bar", "true"),
        ("line", "chart:line", None),
        ("area", "chart:area", None),
    ],
)
@pytest.mark.parametrize("stacked", [True, False])
def test_kind_and_stacking_are_written(sheet, tmp_path, kind, chart_class, lying, stacked):
    sheet.create_chart("A1:C4", "E1", kind=kind, stacked=stacked)
    chart = chart_of(sheet, tmp_path)
    assert next(descendants(chart, "chart:chart")).get(qn("chart:class")) == chart_class
    plot = properties_of(chart, "chart:plot-area")
    assert (plot.get("chart:vertical"), plot.get("chart:stacked")) == (lying, "true" if stacked else None)


def test_pie_colors_its_slices(sheet, tmp_path):
    sheet.create_chart("A1:B4", "E1", kind="pie")
    points = list(descendants(chart_of(sheet, tmp_path), "chart:data-point"))
    assert len({point.get(qn("chart:style-name")) for point in points}) == 3


def test_titles_are_written(sheet, tmp_path):
    sheet.create_chart("A1:C4", "E1", title="In & out", x_title="Month", y_title="€")
    titles = [text(t) for t in descendants(chart_of(sheet, tmp_path), "chart:title")]
    assert titles == ["In & out", "Month", "€"]


@pytest.mark.parametrize(
    ("source", "options", "shown"),
    [
        ("A1:C4", {}, True),
        ("A1:B4", {}, False),
        ("A1:B4", {"kind": "pie"}, True),
        ("A1:C4", {"legend": False}, False),
        ("A1:B4", {"legend": True}, True),
    ],
)
def test_legend_shows_when_there_is_something_to_tell_apart(sheet, tmp_path, source, options, shown):
    sheet.create_chart(source, "E1", **options)
    assert bool(list(descendants(chart_of(sheet, tmp_path), "chart:legend"))) is shown


@pytest.mark.parametrize(
    ("source", "options", "message"),
    [
        ("A1:C1", {}, "no values below"),
        ("A1:C4", {"kind": "donut"}, "unknown kind of chart 'donut'"),
        ("A1:C4", {"kind": "pie"}, "a single series"),
        ("A1:B4", {"kind": "pie", "stacked": True}, "cannot be stacked"),
        ("A1:B4", {"kind": "pie", "x_title": "x"}, "no axes"),
        ("B1:B4", {"kind": "scatter"}, "a column of abscissas"),
        ("A1:C4", {"width": "12"}, "a chart's width is a length"),
        ("A1:C4", {"height": 9}, "a chart's height is a length"),
        ("Gone.A1:C4", {}, "Gone"),
    ],
)
def test_impossible_chart_is_refused_and_leaves_nothing(sheet, tmp_path, source, options, message):
    with pytest.raises((ValueError, KeyError), match=message):
        sheet.create_chart(source, "E1", **options)
    sheet.reader.save(tmp_path / "saved.ods")
    assert frames(sheet) == []
    assert not [name for name in parts(tmp_path / "saved.ods") if name.startswith("Object")]


def test_package_lists_the_chart(sheet, tmp_path):
    sheet.create_chart("A1:C4", "E1")
    sheet.create_chart("A1:C4", "E20")
    sheet.reader.save(tmp_path / "saved.ods")
    manifest = parse(parts(tmp_path / "saved.ods")["META-INF/manifest.xml"]).getroot()
    entries = {e.get(qn("manifest:full-path")): e.get(qn("manifest:media-type")) for e in manifest}
    chart = "application/vnd.oasis.opendocument.chart"
    assert {name: kind for name, kind in entries.items() if name.startswith("Object")} == {
        "Object 1/": chart,
        "Object 1/content.xml": "text/xml",
        "Object 2/": chart,
        "Object 2/content.xml": "text/xml",
    }


def test_chart_added_to_a_file_that_has_one_takes_the_next_number(sheet, tmp_path):
    sheet.create_chart("A1:C4", "E1", title="first")
    sheet.reader.save(tmp_path / "one.ods")
    again = ODSReader(tmp_path / "one.ods").sheet("Data")
    again.create_chart("A1:C4", "E20", title="second")
    second = chart_of(again, tmp_path, 2)
    assert [text(t) for t in descendants(second, "chart:title")] == ["second"]
    before, after = parts(tmp_path / "one.ods"), parts(tmp_path / "saved.ods")
    assert before["Object 1/content.xml"] == after["Object 1/content.xml"]
    # both frames in one style
    assert len({frame.get(qn("draw:style-name")) for frame in frames(again)}) == 1


def test_saving_twice_over_the_same_file_keeps_one_chart(sheet, tmp_path):
    path = tmp_path / "saved.ods"
    sheet.create_chart("A1:C4", "E1")
    sheet.reader.save(path)
    reader = ODSReader(path)
    reader.sheet("Data").create_chart("A1:C4", "E20")
    reader.save(path)
    reader.save(path)
    with zipfile.ZipFile(path) as package:
        names = package.namelist()
    assert len(names) == len(set(names))
    assert parts(path)["META-INF/manifest.xml"].count(b'"Object 2/"') == 1


def test_chart_is_anchored_to_its_cell_alone(sheet):
    sheet.create_chart("A1:C4", "H9")
    [frame] = frames(sheet)
    assert frame.getparent() is sheet["H9"].cell
    assert sheet["H9"].value is None


def test_covered_target_is_refused(sheet):
    sheet.merge("E1:F3")
    with pytest.raises(ValueError, match="covered by a merged cell"):
        sheet.create_chart("A1:C4", "F2")
    sheet.create_chart("A1:C4", "E1")
    assert len(frames(sheet)) == 1


def test_value_written_to_the_anchor_keeps_the_chart(sheet):
    sheet.create_chart("A1:C4", "E1")
    sheet["E1"].value = "note"
    sheet["E1"].value = None
    assert len(frames(sheet)) == 1


@pytest.mark.parametrize("looked_for_before", [True, False])
def test_ranges_follow_a_structural_edit_and_a_renamed_sheet(sheet, tmp_path, looked_for_before):
    if looked_for_before:
        sheet.insert_rows(sheet.n_rows)
    sheet.create_chart("A1:C4", "E1")
    sheet.insert_rows(2)
    sheet.reader.rename_sheet("Data", "My data")
    chart = chart_of(sheet, tmp_path)
    assert series_of(chart)[0] == ("'My data'.B1:'My data'.B1", "'My data'.B2:'My data'.B5")
    [drawn] = descendants(sheet.table, "draw:object")
    assert drawn.get(qn("draw:notify-on-update-of-ranges")) == "'My data'.A1:'My data'.C5"


def test_chart_of_another_sheet(sheet, tmp_path):
    other = sheet.reader.add_sheet("It's here")
    other.create_chart("Data.A1:C4", "B2")
    sheet.create_chart("'It''s here'.A1:B2", "E1")
    assert series_of(chart_of(sheet, tmp_path))[0][1] == "Data.B2:Data.B4"
    assert series_of(chart_of(sheet, tmp_path, 2))[0][1] == "'It''s here'.B2:'It''s here'.B2"
    assert len(frames(other)) == 1


@requires_soffice
@pytest.mark.parametrize("kind", ["column", "bar", "line", "area", "pie", "scatter"])
def test_libreoffice_reads_the_chart(sheet, tmp_path, kind):
    source = "A1:B4" if kind == "pie" else "A1:C4"
    sheet.create_chart(source, "E1", kind=kind, title="In and out")
    sheet.reader.save(tmp_path / "a.ods")
    out = tmp_path / "out"
    out.mkdir()
    converted = parts(convert_with_libreoffice(tmp_path / "a.ods", "ods", out))
    chart = parse(converted["Object 1/content.xml"]).getroot()
    ours = chart_of(sheet, tmp_path)
    assert series_of(chart) == series_of(ours)
    assert ranges_in(chart, "chart:domain")[:1] == ranges_in(ours, "chart:domain")[:1]
    kinds = [next(descendants(root, "chart:chart")).get(qn("chart:class")) for root in (chart, ours)]
    assert kinds[0] == kinds[1]
    lying = [properties_of(root, "chart:plot-area").get("chart:vertical", "false") for root in (chart, ours)]
    assert lying[0] == lying[1]
    assert [text(t) for t in descendants(chart, "chart:title")] == ["In and out"]
    # the data LibreOffice drew it from
    values = [c.get(qn("office:value")) for c in descendants(chart, "table:table-cell")]
    assert {"1", "2", "3"} <= set(values)
