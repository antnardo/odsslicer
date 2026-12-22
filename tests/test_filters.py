"""Autofilters: `Sheet.autofilter`."""

import pytest

from conftest import ods_with_sheet
from odsslicer import ODSReader
from odsslicer.xmltree import child, children, descendants, elements, qn

HIDDEN = 'table:visibility="filter"'


def row(text, attrs=""):
    cell = f'<table:table-cell office:value-type="string"><text:p>{text}</text:p></table:table-cell>'
    return f"<table:table-row {attrs}>{cell}</table:table-row>"


def filtered(path, database):
    """A sheet of 8 rows, the second and the fourth and fifth - one element -
    hidden by the filter of the range `database`, a sixth hidden by hand."""
    rows = [row("h"), row("a", HIDDEN), row("b"), row("c", f'{HIDDEN} table:number-rows-repeated="2"')]
    rows += [row("d", 'table:visibility="collapse"'), row("e"), row("f")]
    ods_with_sheet(
        path,
        "".join(rows),
        spreadsheet_xml=f"<table:database-ranges>{database}</table:database-ranges>",
    )
    return ODSReader(path).sheets[0]


CRITERIA = (
    '<table:filter><table:filter-and><table:filter-condition table:field-number="0" table:value="b" '
    'table:operator="="/></table:filter-and></table:filter>'
)


def database(name="notes", area="Sheet1.A1:Sheet1.A8", *, buttons=True, inside=CRITERIA):
    shown = 'table:display-filter-buttons="true"' if buttons else ""
    return (
        f'<table:database-range table:name="{name}" table:target-range-address="{area}" {shown}>'
        f"{inside}</table:database-range>"
    )


def ranges(reader):
    container = child(reader._spreadsheet(), "table:database-ranges")
    return children(container, "table:database-range") if container is not None else []


def hidden(sheet):
    return [r.get(qn("table:visibility")) for r in descendants(sheet.table, "table:table-row")]


@pytest.fixture()
def reader():
    reader = ODSReader.new("Data")
    reader.add_sheet("L'été 2026")
    return reader


def test_no_filter_reads_none(reader):
    assert reader.sheet("Data").autofilter is None


@pytest.mark.parametrize("name", ["Data", "L'été 2026"])
def test_filter_written_reads_back(reader, tmp_path, name):
    reader.sheet(name).autofilter = "B2:D9"
    assert reader.sheet(name).autofilter == "B2:D9"
    reader.save(tmp_path / "a.ods")
    saved = ODSReader(tmp_path / "a.ods")
    assert [saved.sheet(n).autofilter for n in saved.sheets_names] == [
        "B2:D9" if n == name else None for n in saved.sheets_names
    ]


def test_filters_of_two_sheets_have_names_apart(reader):
    for sheet in reader.sheets:
        sheet.autofilter = "A1:B9"
    assert len({r.get(qn("table:name")) for r in ranges(reader)}) == 2


def test_new_range_replaces_the_first(reader):
    sheet = reader.sheet("Data")
    sheet.autofilter = "A1:B9"
    sheet.autofilter = "A1:C20"
    assert sheet.autofilter == "A1:C20"
    assert len(ranges(reader)) == 1


def test_none_leaves_nothing_behind(reader):
    before = [e.tag for e in elements(reader._spreadsheet())]
    reader.sheet("Data").autofilter = "A1:B9"
    reader.sheet("Data").autofilter = None
    assert [e.tag for e in elements(reader._spreadsheet())] == before


def test_ranges_are_written_before_the_pivot_tables(reader):
    sheet = reader.sheet("Data")
    sheet["A1:B1"].value = ["a", "b"]
    sheet.create_pivot_table("A1:B2", "E1", rows=["a"], values={"b": "sum"})
    sheet.autofilter = "A1:B2"
    names = [e.tag for e in elements(reader._spreadsheet())]
    assert names.index(qn("table:database-ranges")) < names.index(qn("table:data-pilot-tables"))


def test_same_range_keeps_the_criteria(tmp_path):
    sheet = filtered(tmp_path / "a.ods", database())
    before = hidden(sheet)
    sheet.autofilter = sheet.autofilter
    assert hidden(sheet) == before
    assert child(ranges(sheet.reader)[0], "table:filter") is not None


def test_taking_the_filter_off_shows_the_rows_it_hid_and_no_other(tmp_path):
    sheet = filtered(tmp_path / "a.ods", database())
    assert sheet.autofilter == "A1:A8"
    sheet.autofilter = None
    assert sheet.autofilter is None
    assert [v for v in hidden(sheet) if v] == ["collapse"]


def test_named_range_loses_its_buttons_and_stays(tmp_path):
    sheet = filtered(tmp_path / "a.ods", database(inside=CRITERIA + "<table:sort/>"))
    sheet.autofilter = None
    (left,) = ranges(sheet.reader)
    assert left.get(qn("table:name")) == "notes"
    assert [e.tag for e in elements(left)] == [qn("table:sort")]


def test_named_range_of_that_address_gets_the_buttons(tmp_path):
    sheet = filtered(tmp_path / "a.ods", database(buttons=False, inside=""))
    sheet.autofilter = "A1:A8"
    assert [r.get(qn("table:name")) for r in ranges(sheet.reader)] == ["notes"]
    assert sheet.autofilter == "A1:A8"


def test_sheet_keeps_a_single_unnamed_range(tmp_path):
    # LibreOffice holds one per sheet: here that of a filter with no button
    sheet = filtered(tmp_path / "a.ods", database("__Anonymous_Sheet_DB__0", buttons=False))
    assert sheet.autofilter is None
    sheet.autofilter = "A1:A5"
    assert len(ranges(sheet.reader)) == 1
    assert "filter" not in hidden(sheet)


def test_filter_follows_the_rows(reader):
    sheet = reader.sheet("Data")
    sheet["C12"].value = 1
    sheet.autofilter = "A3:C12"
    sheet.insert_rows(0, 2)
    sheet.delete_row(8)
    assert sheet.autofilter == "A5:C13"


def test_filter_of_a_single_cell_range_is_read(tmp_path):
    sheet = filtered(tmp_path / "a.ods", database(area="Sheet1.B2", inside=""))
    assert sheet.autofilter == "B2:B2"


def test_anything_but_an_address_is_refused(reader):
    with pytest.raises(TypeError, match="range address or None"):
        reader.sheet("Data").autofilter = True
