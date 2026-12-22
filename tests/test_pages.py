"""How a sheet prints."""

import pytest

from conftest import document_in, requires_soffice
from odsslicer import HeaderFooter, ODSReader, Sheet
from odsslicer.xmltree import child, descendants, new, parse, qn


@pytest.fixture()
def reader():
    reader = ODSReader.new("Data")
    reader.add_sheet("Other")
    return reader


@pytest.fixture()
def page(reader):
    return reader.sheet("Data").page


def saved(reader, tmp_path):
    reader.save(tmp_path / "saved.ods")
    return ODSReader(tmp_path / "saved.ods")


def layouts(reader):
    return list(descendants(reader.styles_data.getroot(), "style:page-layout"))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("orientation", "landscape"),
        ("paper", "A3"),
        ("paper", "Letter"),
        ("width", "12cm"),
        ("margin_top", "2.5cm"),
        ("margin_left", "1in"),
        ("scale", 70),
        ("fit_width", 1),
        ("fit_height", 3),
        ("center_horizontally", True),
        ("center_vertically", True),
        ("grid", True),
        ("headings", True),
        ("first_page_number", 5),
        ("header", HeaderFooter("a", "{page}", "c")),
        ("footer", None),
    ],
)
def test_property_round_trips_and_leaves_the_other_sheet_alone(reader, page, tmp_path, name, value):
    before = getattr(reader.sheet("Other").page, name)
    assert getattr(page, name) != value
    setattr(page, name, value)
    again = saved(reader, tmp_path)
    assert getattr(again.sheet("Data").page, name) == value
    assert getattr(again.sheet("Other").page, name) == before


def test_reading_leaves_the_styles_untouched(reader, page):
    names = [name for name in dir(page) if not name.startswith("_")]
    assert all(getattr(page, name, None) is not page for name in names)
    assert repr(page) == "PageStyle(name='Default', paper='A4', orientation='portrait')"
    assert "styles.xml" not in reader._package.touched


def test_several_writes_make_one_page_style(reader, page):
    count = len(layouts(reader))
    page.grid = True
    page.header = "x"
    page.scale = 50
    assert len(layouts(reader)) == count + 1


def test_page_style_two_sheets_share_is_copied_before_a_write(reader, page):
    page.grid = True
    other = reader.sheet("Other")
    other._ensure_table_style().set(qn("style:master-page-name"), page.name)
    other.page.grid = False
    assert (page.grid, other.page.grid) == (True, False)


def test_sheet_style_of_its_own_keeps_its_page_style(reader, page):
    page.grid = True
    name = page.name
    reader.sheet("Data").table.set(qn("table:style-name"), "ta9")
    style = reader._catalog.new_style("table", "ta")
    style.set(qn("style:name"), "ta9")
    style.set(qn("style:master-page-name"), name)
    reader.sheet("Data").style.tab_color = "#ff0000"
    assert reader.sheet("Data").table.get(qn("table:style-name")) != "ta9"
    assert page.grid is True


def test_turning_the_paper_swaps_its_sides(page):
    page.paper = "A5"
    page.orientation = "landscape"
    assert (page.width, page.height, page.paper) == ("21cm", "14.8cm", "A5")
    page.width, page.height = "10cm", "50mm"
    page.orientation = "portrait"
    assert (page.width, page.height, page.paper) == ("50mm", "10cm", None)


def test_orientation_not_given_is_that_of_the_paper(page):
    page.width, page.height = "30cm", "10cm"
    page._write_attrs("style:page-layout-properties", {"style:print-orientation": None})
    assert page.orientation == "landscape"


@pytest.mark.parametrize(("country", "paper"), [("US", "Letter"), ("FR", "A4")])
def test_paper_not_given_is_that_of_the_country(country, paper):
    assert document_in("en", country).sheets[0].page.paper == paper


def test_scaling_and_fitting_replace_each_other(page):
    page.scale = 70
    page.fit_width = 1
    page.fit_height = 2
    assert (page.scale, page.fit_width, page.fit_height) == (None, 1, 2)
    page.scale = 100
    assert (page.scale, page.fit_width, page.fit_height) == (100, None, None)


def test_centering_along_one_axis_keeps_the_other(page):
    page.center_horizontally = page.center_vertically = True
    page.center_horizontally = False
    assert (page.center_horizontally, page.center_vertically) == (False, True)


def test_what_prints_keeps_the_rest_of_the_list(page):
    page.grid = True
    page.headings = True
    page.grid = False
    raw = page._resolve("style:page-layout-properties", "style:print")
    assert raw.split() == ["charts", "drawings", "headers", "objects", "zero-values"]


def test_header_written_replaces_that_of_the_left_and_first_pages(page):
    def special(what):
        master = page._master()
        return [
            f"{what}-{which}"
            for which in ("left", "first")
            if child(master, f"style:{what}-{which}") is not None
        ]

    assert special("header")
    footers = special("footer")
    page.header = "Title"
    assert (special("header"), special("footer")) == ([], footers)


def test_document_with_no_page_style_gets_one(reader, tmp_path):
    bare = b'<office:document-styles xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"/>'
    reader._package.styles_data._setroot(parse(bare).getroot())
    page = reader.sheet("Data").page
    assert (page.header, page.scale, page.width) == (None, 100, None)
    page.footer = "f"
    page.header = "h"
    page.orientation = "landscape"
    again = saved(reader, tmp_path)
    assert (again.sheet("Data").page.header.center, again.sheet("Data").page.width) == ("h", "29.7cm")
    order = [element.tag for element in again.styles_data.getroot()]
    assert order == [qn("office:automatic-styles"), qn("office:master-styles")]
    master = next(descendants(again.styles_data.getroot(), "style:master-page"))
    assert [element.tag for element in master] == [qn("style:header"), qn("style:footer")]


@pytest.mark.parametrize(
    ("name", "value", "error"),
    [
        ("orientation", "sideways", ValueError),
        ("paper", "B52", ValueError),
        ("scale", 5, ValueError),
        ("fit_width", 0, ValueError),
        ("header", 3, TypeError),
    ],
)
def test_impossible_value_is_refused_and_changes_nothing(reader, page, name, value, error):
    with pytest.raises(error):
        setattr(page, name, value)
    assert "styles.xml" not in reader._package.touched


def test_sheet_of_no_document_has_no_page(page):
    assert Sheet(new("table:table", {"table:name": "Lone"})).page is None


def test_print_ranges_round_trip_and_follow_an_insertion(reader, tmp_path):
    reader.add_sheet("My sheet")
    sheet = reader.sheet("My sheet")
    sheet[20, 5].value = 1
    sheet.print_ranges = ["A1:C3", "B10"]
    sheet.insert_rows(1, 2)
    assert saved(reader, tmp_path).sheet("My sheet").print_ranges == ["A1:C5", "B12:B12"]


def test_print_ranges_taken_off_print_everything(reader):
    sheet = reader.sheet("Data")
    sheet.table.set(qn("table:print"), "false")
    sheet.print_ranges = "A1:B2"
    assert (sheet.print_ranges, sheet.table.get(qn("table:print"))) == (["A1:B2"], None)
    sheet.print_ranges = None
    assert sheet.print_ranges == []


@pytest.mark.parametrize("of", ["row_style", "column_style"])
def test_page_break_round_trips(reader, tmp_path, of):
    reader.sheet("Data")["D4"].value = 1
    assert getattr(reader.sheet("Data"), of)(2).page_break is False
    getattr(reader.sheet("Data"), of)(2).page_break = True
    sheet = saved(reader, tmp_path).sheet("Data")
    assert [getattr(sheet, of)(i).page_break for i in range(4)] == [False, False, True, False]


@requires_soffice
def test_libreoffice_prints_the_pages_asked_for(reader, tmp_path, libreoffice_export):
    sheet = reader.sheet("Data")
    for row in range(200):
        sheet[row, 0].value = row
    sheet.page.fit_height = 1
    sheet.page.header = "Page {page}"
    reader.save(tmp_path / "a.ods")
    tree = parse(libreoffice_export(tmp_path / "a.ods").read_bytes()).getroot()
    layout = next(
        element
        for element in descendants(tree, "style:page-layout-properties")
        if element.get(qn("style:scale-to-Y"))
    )
    assert layout.get(qn("style:scale-to-Y")) == "1"
    assert any(e.get(qn("style:name")) == sheet.page.name for e in descendants(tree, "style:master-page"))


def test_fitting_the_other_way_undoes_the_scale_to_a_number_of_pages(page):
    page._write_attrs("style:page-layout-properties", {"style:scale-to-pages": "3"})
    page.fit_height = 1
    assert page._resolve("style:page-layout-properties", "style:scale-to-pages") is None
    assert (page.fit_height, page.scale) == (1, None)


def test_own_page_style_does_not_keep_the_name_shown_for_the_other(page):
    page._master().set(qn("style:display-name"), "Default")
    page.grid = True
    assert page._master().get(qn("style:display-name")) is None


def test_elements_the_styles_lack_are_put_in_their_order(reader, page):
    root = reader.styles_data.getroot()
    root.remove(child(root, "office:automatic-styles"))
    page.grid = True
    tags = [element.tag for element in root]
    assert tags.index(qn("office:automatic-styles")) < tags.index(qn("office:master-styles"))
    layout = page._layout()
    layout.remove(child(layout, "style:page-layout-properties"))
    layout.append(new("style:header-style"))
    page.grid = True
    assert layout[0].tag == qn("style:page-layout-properties")


def test_header_taken_off_is_not_displayed(page):
    page.header = "Title"
    page.header = None
    assert page.header is None
    # else LibreOffice keeps an empty line for it
    assert child(page._master(), "style:header").get(qn("style:display")) == "false"
