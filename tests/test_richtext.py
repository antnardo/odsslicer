"""A cell's text in pieces of different looks."""

import pytest

from conftest import convert_with_libreoffice, ods_with_sheet, requires_soffice, table_row
from odsslicer import Cell, ODSReader, TextRun
from odsslicer.xmltree import child, children, descendants, new, qn

URL = "https://example.org"


@pytest.fixture()
def sheet():
    return ODSReader.new("Data").sheet("Data")


def reread(sheet, tmp_path):
    sheet.reader.save(tmp_path / "saved.ods")
    return ODSReader(tmp_path / "saved.ods").sheet("Data")


def text_styles(sheet):
    styles = children(sheet.reader._catalog.automatic_styles(), "style:style")
    return [style for style in styles if style.get(qn("style:family")) == "text"]


def cell_holding(tmp_path, paragraphs, styles=""):
    cell = f'<table:table-cell office:value-type="string">{paragraphs}</table:table-cell>'
    return ODSReader(ods_with_sheet(tmp_path / "rich.ods", table_row(cell), styles)).sheets[0]["A1"]


BOLD = (
    '<style:style style:name="T1" style:family="text">'
    '<style:text-properties fo:font-weight="bold"/></style:style>'
)


@pytest.mark.parametrize(
    "run",
    [
        TextRun("x", bold=True),
        TextRun("x", italic=False, underline=True),
        TextRun("x", underline=False, strikethrough=True),
        TextRun("x", strikethrough=False),
        TextRun("2", superscript=True),
        TextRun("i", subscript=True),
        TextRun("x", superscript=False, subscript=False),
        TextRun("x", font_family="Courier New", font_size="14pt", font_color="#ff0000"),
        TextRun("x", hyperlink=URL),
        TextRun("two\nlines  spaced", bold=True, hyperlink=URL),
        TextRun("  "),
    ],
)
def test_run_round_trips_between_plain_text(sheet, tmp_path, run):
    runs = [TextRun("a "), run, TextRun(" b")]
    sheet["A1"].runs = runs
    cell = reread(sheet, tmp_path)["A1"]
    expected = runs if run != TextRun("  ") else [TextRun("a    b")]
    assert cell.runs == expected
    assert cell.value == cell.text == f"a {run.text} b"


def test_plain_cell_is_one_run_and_an_empty_one_none(sheet):
    sheet["A1"].value = "plain\ntext"
    sheet["A2"].value = 1.5
    assert sheet["A1"].runs == [TextRun("plain\ntext")]
    assert [run.text for run in sheet["A2"].runs] == [sheet["A2"].text]
    assert sheet["A3"].runs == []


def test_strings_are_plain_runs_and_like_ones_read_as_one(sheet):
    sheet["A1"].runs = ["a", TextRun("b"), TextRun("", bold=True), TextRun("c", bold=True)]
    assert sheet["A1"].runs == [TextRun("ab"), TextRun("c", bold=True)]


def test_blank_lines_are_kept(sheet, tmp_path):
    sheet["A1"].runs = ["\n\n", TextRun("x", bold=True), "\n"]
    assert reread(sheet, tmp_path)["A1"].runs == [TextRun("\n\n"), TextRun("x\n", bold=True)]


@pytest.mark.parametrize("nothing", [[], [""], [TextRun("", bold=True)]])
def test_no_run_empties_the_cell(sheet, nothing):
    sheet["A1"].runs = ["x"]
    sheet["A1"].runs = nothing
    assert (sheet["A1"].value, sheet["A1"].is_empty) == (None, True)


def test_writing_runs_replaces_a_number_or_a_formula(sheet):
    sheet["A1"].formula = "1+1"
    sheet["A1"].runs = [TextRun("two", bold=True)]
    assert (sheet["A1"].is_formula, sheet["A1"].value, sheet["A1"].format) == (False, "two", "string")


def test_writing_the_value_drops_the_looks(sheet):
    sheet["A1"].runs = [TextRun("two", bold=True)]
    sheet["A1"].value = "two"
    assert sheet["A1"].runs == [TextRun("two")]


@pytest.mark.parametrize("runs", ["text", TextRun("x"), None, [3]])
def test_anything_but_a_list_of_runs_is_refused(sheet, runs):
    sheet["A1"].value = "kept"
    with pytest.raises(TypeError, match=r"cell\.runs"):
        sheet["A1"].runs = runs
    assert sheet["A1"].value == "kept"


def test_impossible_run_is_refused():
    with pytest.raises(ValueError, match="not both"):
        TextRun("x", superscript=True, subscript=True)
    with pytest.raises(TypeError, match=r"TextRun\.text"):
        TextRun(None)
    with pytest.raises(TypeError, match=r"TextRun\.font_size"):
        TextRun("x", font_size=12)


def test_repr_says_only_what_is_set():
    assert repr(TextRun("x", bold=False, hyperlink="u")) == "TextRun('x', bold=False, hyperlink='u')"


def test_runs_that_look_alike_share_a_style(sheet, tmp_path):
    for row in range(5):
        sheet[row, 0].runs = [TextRun("x", bold=True), "y", TextRun("z", bold=True)]
    assert len(text_styles(sheet)) == 1
    again = reread(sheet, tmp_path)
    again["B1"].runs = [TextRun("w", bold=True)]
    assert len(text_styles(again)) == 1


def test_font_is_declared_once(sheet):
    sheet["A1"].runs = [TextRun("x", font_family="My Font"), TextRun("y", font_family="My Font", bold=True)]
    fonts = child(sheet.reader._package.content_root(), "office:font-face-decls")
    families = [font.get(qn("svg:font-family")) for font in children(fonts, "style:font-face")]
    assert families.count("'My Font'") == 1


def test_nested_spans_and_inherited_styles_add_up(tmp_path):
    styles = BOLD + (
        '<style:style style:name="T2" style:family="text" style:parent-style-name="T1">'
        '<style:text-properties fo:color="#00ff00"/></style:style>'
        '<style:style style:name="T3" style:family="text">'
        '<style:text-properties fo:font-weight="normal"/></style:style>'
        '<style:style style:name="T4" style:family="text" style:parent-style-name="T1">'
        '<style:text-properties fo:font-weight="normal" fo:font-style="italic"/></style:style>'
    )
    inner = '<text:span text:style-name="T3">c</text:span>'
    text = f'<text:p>a<text:span text:style-name="T2">b{inner}d</text:span>'
    text += '<text:span text:style-name="T4">e</text:span></text:p>'
    assert cell_holding(tmp_path, text, styles).runs == [
        TextRun("a"),
        TextRun("b", bold=True, font_color="#00ff00"),
        TextRun("c", bold=False, font_color="#00ff00"),
        TextRun("d", bold=True, font_color="#00ff00"),
        TextRun("e", bold=False, italic=True),
    ]


def test_style_missing_or_its_own_ancestor_says_nothing(tmp_path):
    loop = '<style:style style:name="T9" style:family="text" style:parent-style-name="T9"/>'
    spans = [f'<text:span text:style-name="{name}">{name}</text:span>' for name in ("T9", "gone")]
    text = f"<text:p>{''.join(spans)}</text:p>"
    assert cell_holding(tmp_path, text, loop).runs == [TextRun("T9gone")]


def test_line_through_by_its_type_alone_is_read(tmp_path):
    # what LibreOffice writes
    style = (
        '<style:style style:name="T1" style:family="text">'
        '<style:text-properties style:text-line-through-type="single"/></style:style>'
    )
    text = '<text:p><text:span text:style-name="T1">a</text:span></text:p>'
    assert cell_holding(tmp_path, text, style).runs == [TextRun("a", strikethrough=True)]


def test_text_shown_from_elsewhere_is_one_run(tmp_path):
    cell = cell_holding(tmp_path, '<text:p>a<text:span text:style-name="T1">b</text:span></text:p>', BOLD)
    cell = Cell(cell.cell, sheet=cell.sheet)
    cell.cell.set(qn("office:string-value"), "other")
    assert Cell(cell.cell, sheet=cell.sheet).runs == [TextRun("other")]


def test_run_kept_as_it_was_keeps_what_no_run_says(tmp_path):
    style = BOLD.replace('fo:font-weight="bold"', 'fo:font-weight="bold" fo:text-shadow="1pt 1pt"')
    text = '<text:p>a<text:span text:style-name="T1">b</text:span></text:p>'
    cell = cell_holding(tmp_path, text, style)
    cell.runs = ["new ", *cell.runs[1:], TextRun("c", italic=True)]
    spans = list(descendants(cell.cell, "text:span"))
    assert spans[0].get(qn("text:style-name")) == "T1"
    assert spans[1].get(qn("text:style-name")) != "T1"


def test_cell_of_no_document_holds_plain_runs_only():
    cell = Cell(new("table:table-cell"))
    assert cell.runs == []


def test_copy_and_sort_take_the_looks_along(sheet, tmp_path):
    sheet["A1"].runs = ["b", TextRun("old", bold=True)]
    sheet["A2"].runs = ["a", TextRun("link", hyperlink=URL)]
    rich, linked = sheet["A1"].runs, sheet["A2"].runs
    sheet.copy("A1:A2", "C1")
    sheet.sort("A1:A2", by=0)
    again = reread(sheet, tmp_path)
    assert [again[a].runs for a in ("A1", "A2", "C1", "C2")] == [linked, rich, rich, linked]


def test_hyperlink_on_a_rich_text_links_every_piece(sheet):
    sheet["A1"].runs = ["a ", TextRun("b", bold=True)]
    sheet["A1"].hyperlink = URL
    assert sheet["A1"].runs == [TextRun("a ", hyperlink=URL), TextRun("b", bold=True, hyperlink=URL)]
    assert sheet["A1"].hyperlink == URL
    # of a span within a link, LibreOffice shows nothing
    links = descendants(sheet["A1"].cell, "text:a")
    assert not [span for link in links for span in descendants(link, "text:span")]
    sheet["A1"].hyperlink = None
    assert sheet["A1"].runs == [TextRun("a "), TextRun("b", bold=True)]


@requires_soffice
def test_libreoffice_keeps_the_runs(sheet, tmp_path):
    runs = [
        TextRun("Total  "),
        TextRun("net", bold=True, font_color="#ff0000"),
        TextRun(" x\ny"),
        TextRun("2", superscript=True),
        TextRun("old", strikethrough=True, underline=True, italic=True),
        TextRun(" "),  # or the link would look like the run before it, in LibreOffice
        TextRun("site", bold=True, hyperlink="https://example.org/"),
    ]
    sheet["A1"].runs = runs
    sheet.reader.save(tmp_path / "a.ods")
    out = tmp_path / "out"
    out.mkdir()
    assert (
        ODSReader(convert_with_libreoffice(tmp_path / "a.ods", "ods", out)).sheet("Data")["A1"].runs == runs
    )


@pytest.mark.parametrize(
    ("position", "look"),
    [
        ("33% 58%", {"superscript": True}),
        ("-33% 58%", {"subscript": True}),
        ("super", {"superscript": True}),
        ("0% 100%", {"superscript": False, "subscript": False}),
    ],
)
def test_text_position_is_read_as_a_height_too(tmp_path, position, look):
    style = BOLD.replace('fo:font-weight="bold"', f'style:text-position="{position}"')
    text = '<text:p><text:span text:style-name="T1">a</text:span></text:p>'
    assert cell_holding(tmp_path, text, style).runs == [TextRun("a", **look)]


def test_look_of_nested_spans_is_not_taken_for_that_of_one(tmp_path):
    styles = BOLD + BOLD.replace("T1", "T2").replace('fo:font-weight="bold"', 'fo:font-style="italic"')
    inner = '<text:span text:style-name="T2">a</text:span>'
    cell = cell_holding(
        tmp_path, f'<text:p><text:span text:style-name="T1">{inner}</text:span></text:p>', styles
    )
    runs = cell.runs
    cell.runs = runs
    assert cell.runs == runs == [TextRun("a", bold=True, italic=True)]
