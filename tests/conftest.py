import csv
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

# Make the `odsslicer` package importable when running `pytest` straight from a
# checkout, without an editable install. This file lives at <repo>/tests/conftest.py
# -> parents[1] is the repo root, and the package lives at <repo>/src/odsslicer.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest
from bs4 import BeautifulSoup
from lxml import etree

from odsslicer import ODSReader, xmltree
from odsslicer.addresses import string_address
from odsslicer.xmltree import NAMESPACES, child, qn, remove, unset

FIXTURES_DIR = Path(__file__).resolve().parent

# A real, local LibreOffice install used for consistency checks (see
# test_libreoffice_consistency.py) - the strongest available signal that a
# file odsslicer wrote is genuinely valid ODF, not just something our own
# reader happens to parse back.
# Not installed in CI by default, so tests using it skip automatically.
SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")

requires_soffice = pytest.mark.skipif(
    SOFFICE is None, reason="LibreOffice CLI (soffice/libreoffice) not found on PATH"
)


@pytest.fixture(scope="session")
def test_ods_path():
    return FIXTURES_DIR / "TEST.ods"


@pytest.fixture(scope="session")
def reader(test_ods_path):
    return ODSReader(test_ods_path)


@pytest.fixture(scope="session")
def sheet1(reader):
    return reader.sheet("Sheet1")


@pytest.fixture(scope="session")
def sheet_repeat(reader):
    return reader.sheet("Sheet2Repeat")


@pytest.fixture(scope="session")
def sheet_empty(reader):
    return reader.sheet("SheetEmpty")


@pytest.fixture(scope="session")
def sheet_fusion(reader):
    return reader.sheet("SheetFusion")


@pytest.fixture()
def writable_reader(test_ods_path):
    # function-scoped: writes must never leak into the session-scoped
    # `reader`/`sheet1`/... fixtures used by the read-only tests.
    return ODSReader(test_ods_path)


@pytest.fixture()
def workbook(tmp_path, test_ods_path):
    """A copy of TEST.ods, alone in its folder."""
    path = tmp_path / "workbook.ods"
    shutil.copy(test_ods_path, path)
    return path


def convert_with_libreoffice(src_path, fmt, outdir):
    """Convert `src_path` to `fmt` via `soffice --headless --convert-to` -
    a real LibreOffice actually opening and re-exporting the file, not
    just odsslicer reading its own output back. Raises if the conversion
    fails or produces nothing (a strong "this file is invalid ODF"
    signal); returns the produced file's path otherwise.

    `fmt="fods"` (Flat ODF, plain readable XML) is the most useful target
    for inspecting *what* survived - values, formulas (LibreOffice
    recomputes them on export), styles, merges - since it's a single
    human-diffable file rather than another zip. Note LibreOffice quietly
    rounds some measurements to its own internal precision on export
    (e.g. `0.5pt` -> `0.51pt`, `5cm` -> `5.001cm`) - assert on presence/
    prefix rather than exact numeric strings.
    """
    result = subprocess.run(
        [SOFFICE, "--headless", "--convert-to", fmt, "--outdir", str(outdir), str(src_path)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError(f"soffice --convert-to {fmt} failed:\n{result.stdout}\n{result.stderr}")
    extension = fmt.split(":", 1)[0]  # "csv:<filter>:<options>" writes a .csv
    out_path = Path(outdir) / f"{Path(src_path).stem}.{extension}"
    if not out_path.exists():
        raise RuntimeError(f"soffice did not produce {out_path}:\n{result.stdout}\n{result.stderr}")
    return out_path


@pytest.fixture()
def libreoffice_export(tmp_path):
    def _export(ods_path, fmt="fods"):
        return convert_with_libreoffice(ods_path, fmt, tmp_path)

    return _export


# CSV export options: comma, double quote, UTF-8, from line 1, and token 9,
# "save cell contents as shown" - what LibreOffice displays, not the value
_CSV_AS_SHOWN = "csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,true,true,false,false"


def libreoffice_shows(ods_path, outdir):
    """The first sheet of `ods_path` as LibreOffice displays it: the text of
    each cell, row by row, as far as its last used row and column."""
    csv_path = convert_with_libreoffice(ods_path, _CSV_AS_SHOWN, outdir)
    with csv_path.open(newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


# the namespaces `_fragment` declares: odsslicer's own, those of what a cell
# may hold anchored to it among them, which the blank document declares too
_FRAGMENT_DECLARATIONS = " ".join(f'xmlns:{prefix}="{uri}"' for prefix, uri in NAMESPACES.items())


def _fragment(xml):
    """The top-level elements of an ODF XML fragment, detached, as lxml
    elements: appended to a document, each takes the document's prefixes."""
    root = etree.fromstring(f"<fragment {_FRAGMENT_DECLARATIONS}>{xml}</fragment>")
    return [remove(element) for element in list(root.iterchildren(etree.Element))]


def first(where, name, **attrs):
    """The first element named `name` ("table:table-cell") in `where` - an
    lxml element or tree, the element itself included, or XML markup -
    whose attributes match `attrs`, spelled with an underscore for the
    colon (`style_name="ce1"`); `None` if there is none. How a test looks
    into the library's tree, or into a fragment it builds a `Cell` from."""
    return next(iter(every(where, name, **attrs)), None)


def every(where, name, **attrs):
    """Every element `first` would consider, in document order."""
    if isinstance(where, (str, bytes)):
        where = etree.fromstring(where)
    wanted = {qn(key.replace("_", ":", 1).replace("_", "-")): value for key, value in attrs.items()}
    return [
        element
        for element in where.iter(qn(name))
        if all(element.get(key) == value for key, value in wanted.items())
    ]


# what stands before the sheets in `<office:spreadsheet>`; the rest comes after them
_BEFORE_THE_SHEETS = {
    qn("table:calculation-settings"),
    qn("table:content-validations"),
    qn("table:label-ranges"),
}


def ods_with_sheet(path, table_xml, styles_xml="", spreadsheet_xml="", **table_attrs):
    """Save at `path` a document whose only sheet, Sheet1, is made of
    `table_xml` - `<table:table-column>` and `<table:table-row>` elements
    written as another application would write them, since odsslicer's own
    writer never produces most of what a sheet can hold - with
    `styles_xml` added to its automatic styles, `spreadsheet_xml` around the
    sheet, where ODF wants each element, and the attributes `table_attrs` on
    the sheet, spelled as for `first`. Returns `path`."""
    reader = ODSReader.new()
    table = reader.tables[0]
    for element in list(table):
        table.remove(element)
    table.text = None
    for element in _fragment(table_xml):
        table.append(element)
    for element in _fragment(styles_xml):
        reader._catalog.automatic_styles().append(element)
    for element in _fragment(spreadsheet_xml):
        if element.tag in _BEFORE_THE_SHEETS:
            table.addprevious(element)
        else:
            table.getparent().append(element)
    for key, value in table_attrs.items():
        table.set(qn(key.replace("_", ":", 1).replace("_", "-")), value)
    reader.save(path)
    return path


def document_in(language, country):
    """A blank document whose default language is `language`-`country`,
    either one absent for `None` - as `ODSReader` reads it: `save()` copies
    `styles.xml`, where it lies, from the template."""
    reader = ODSReader.new()
    default = next(
        element
        for element in reader.styles_data.iter(qn("style:default-style"))
        if element.get(qn("style:family")) == "table-cell"
    )
    props = child(default, "style:text-properties")
    for attr, value in (("fo:language", language), ("fo:country", country)):
        if value is None:
            unset(props, qn(attr))
        else:
            props.set(qn(attr), value)
    return reader


def text_cell(text):
    """A string cell, as `table_xml` for `ods_with_sheet`."""
    return f'<table:table-cell office:value-type="string"><text:p>{text}</text:p></table:table-cell>'


def formula_cell(formula):
    """A cell holding `formula`, ODF syntax and prefix included, with no
    cached result, as `table_xml` for `ods_with_sheet`: written as
    LibreOffice writes it, where the `formula` setter would expand its
    braces."""
    return f"<table:table-cell table:formula={quoteattr(formula)}/>"


def number_cell(number):
    """A float cell, as `table_xml` for `ods_with_sheet`."""
    return f'<table:table-cell office:value-type="float" office:value="{number}"/>'


def note_cell(text):
    """An empty cell with a note, as `table_xml` for `ods_with_sheet`."""
    return (
        "<table:table-cell><office:annotation><dc:creator>me</dc:creator>"
        f"<text:p>{text}</text:p></office:annotation></table:table-cell>"
    )


def shape_cell(name):
    """An empty cell with a rectangle anchored to it, as LibreOffice writes a
    shape or a chart anchored "to cell"."""
    return (
        f'<table:table-cell><draw:rect draw:name="{name}" svg:width="3cm"'
        ' svg:height="1cm" svg:x="0cm" svg:y="0cm"><text:p/></draw:rect>'
        "</table:table-cell>"
    )


_CHART_XML = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:chart="urn:oasis:names:tc:opendocument:xmlns:chart:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" office:version="1.3">
 <office:body><office:chart>
  <chart:chart svg:width="8cm" svg:height="4cm" chart:class="chart:bar">
   <chart:plot-area table:cell-range-address="{plot}">
    <chart:axis chart:dimension="x" chart:name="primary-x">
     <chart:categories table:cell-range-address="{categories}"/>
    </chart:axis>
    <chart:axis chart:dimension="y" chart:name="primary-y"/>
    <chart:series chart:values-cell-range-address="{values}" chart:label-cell-address="{label}"
     chart:class="chart:bar"/>
   </chart:plot-area>
  </chart:chart>
 </office:chart></office:body>
</office:document-content>
"""


def chart_frame(ranges, end):
    """A chart anchored to a cell, as the content of that cell - LibreOffice
    writes its frame there, with the cell it ends in - its ranges listed on
    its object, as LibreOffice lists them."""
    return (
        f'<draw:frame table:end-cell-address="{end}" table:end-x="0cm" table:end-y="0cm"'
        ' draw:name="Chart" svg:width="8cm" svg:height="4cm" svg:x="0cm" svg:y="0cm">'
        f'<draw:object draw:notify-on-update-of-ranges="{ranges}" xlink:href="./Object 1"'
        ' xlink:type="simple" xlink:show="embed" xlink:actuate="onLoad"/></draw:frame>'
    )


def with_chart(path, **ranges):
    """Add to the workbook at `path` the chart part a `chart_frame` points
    at, `Object 1/content.xml`, with `ranges` (`plot`, `categories`,
    `values`, `label`) and the manifest's entries for it."""
    with zipfile.ZipFile(path) as package:
        members = [(item, package.read(item.filename)) for item in package.infolist()]
    entries = (
        ' <manifest:file-entry manifest:full-path="Object 1/"'
        ' manifest:media-type="application/vnd.oasis.opendocument.chart"/>\n'
        ' <manifest:file-entry manifest:full-path="Object 1/content.xml"'
        ' manifest:media-type="text/xml"/>\n</manifest:manifest>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        for item, data in members:
            if item.filename == "META-INF/manifest.xml":
                data = data.decode("utf-8").replace("</manifest:manifest>", entries).encode("utf-8")
            package.writestr(item, data)
        package.writestr("Object 1/content.xml", _CHART_XML.format(**ranges))
    return path


def chart_ranges(path):
    """The ranges of the chart part of `path`, `Object 1/content.xml`, by
    attribute, and those its object lists, as saved."""
    with zipfile.ZipFile(path) as package:
        chart = BeautifulSoup(package.read("Object 1/content.xml"), "xml")
    ranges = {
        attr: chart.find(attrs={attr: True})[attr]
        for attr in (
            "table:cell-range-address",
            "chart:values-cell-range-address",
            "chart:label-cell-address",
        )
    }
    ranges["categories"] = chart.find("chart:categories")["table:cell-range-address"]
    table = saved_table(path)
    ranges["notify"] = table.find("draw:object")["draw:notify-on-update-of-ranges"]
    ranges["end"] = table.find("draw:frame")["table:end-cell-address"]
    return ranges


def saved_table(path, index=0):
    """The `<table:table>` element number `index` of the file at `path`, as
    saved: parsed from its content.xml, where `ODSReader` would first clamp
    the rows of the grid to its width."""
    with zipfile.ZipFile(path) as package:
        content = BeautifulSoup(package.read("content.xml"), "xml")
    return content.find_all("table:table")[index]


def addresses_holding(table, test):
    """The addresses of the cells of `table`, a `<table:table>` element, whose
    element passes `test`, where the file lays them out: a repeated element
    counts once for every row and column it stands for."""
    found = []
    row = 0
    for row_tag in table.find_all("table:table-row"):
        rows = int(row_tag.get("table:number-rows-repeated", "1"))
        col = 0
        for cell in row_tag.find_all(["table:table-cell", "table:covered-table-cell"], recursive=False):
            cols = int(cell.get("table:number-columns-repeated", "1"))
            if test(cell):
                found += [
                    string_address(r, c) for r in range(row, row + rows) for c in range(col, col + cols)
                ]
            col += cols
        row += rows
    return found


def empty_cells(repeat=1, style=None):
    """`repeat` empty cells written as one element, as applications do."""
    attrs = f' table:style-name="{style}"' if style else ""
    if repeat > 1:
        attrs += f' table:number-columns-repeated="{repeat}"'
    return f"<table:table-cell{attrs}/>"


# Paragraphs encoding whitespace as ODF elements, and the text LibreOffice
# shows for them - checked with `libreoffice_shows` (issue #27). LibreOffice
# writes the first four forms itself; the literal runs come from other producers.
ENCODED_WHITESPACE = [
    ('<text:p>a<text:s text:c="3"/>b</text:p>', "a   b"),
    ("<text:p>a<text:s/>b</text:p>", "a b"),
    ('<text:p><text:s text:c="2"/>lead</text:p>', "  lead"),
    ("<text:p>a<text:tab/>b</text:p>", "a\tb"),
    ("<text:p>a<text:line-break/>b</text:p>", "a\nb"),
    ('<text:p>a<text:span>x<text:s text:c="2"/>y</text:span>b</text:p>', "ax  yb"),
    ('<text:p>a <text:s text:c="2"/>b</text:p><text:p>c</text:p>', "a   b\nc"),
    ("<text:p>a   b</text:p>", "a   b"),
    ("<text:p>  </text:p>", "  "),
]


def encoded_whitespace_ods(path):
    """A document whose column A holds `ENCODED_WHITESPACE`, one per row."""
    rows = "".join(
        table_row(f'<table:table-cell office:value-type="string">{xml}</table:table-cell>')
        for xml, _ in ENCODED_WHITESPACE
    )
    return ods_with_sheet(path, rows)


# A cell whose frame holds a table of its own, as a text box can: that table
# is no sheet, and its cells are not the row's (step 3 of the lxml migration).
FRAMED_TABLE_CELL = (
    '<table:table-cell office:value-type="string"><text:p>v</text:p>'
    '<draw:frame><draw:text-box><table:table table:name="inner">'
    "<table:table-row><table:table-cell/><table:table-cell/></table:table-row>"
    "</table:table></draw:text-box></draw:frame></table:table-cell>"
)


def list_note_cell(*items, author=None):
    """An empty cell with a note set as a bulleted list, as `table_xml`."""
    creator = f"<dc:creator>{author}</dc:creator>" if author else ""
    entries = "".join(f"<text:list-item><text:p>{item}</text:p></text:list-item>" for item in items)
    note = f"<office:annotation>{creator}<text:list>{entries}</text:list></office:annotation>"
    return f"<table:table-cell>{note}</table:table-cell>"


def table_row(*cells, repeat=1):
    """A `<table:table-row>` of `cells`, repeated `repeat` times."""
    attrs = f' table:number-rows-repeated="{repeat}"' if repeat > 1 else ""
    return f"<table:table-row{attrs}>{''.join(cells)}</table:table-row>"


def cells_with_content(sheet):
    """`{address: value}` for every cell of `sheet` holding something."""
    return {cell.address: cell.value for cells in sheet.rows for cell in cells if not cell.is_empty}


# A, B and C 1, 2 and 3 cm wide, A a print title - "Columns to repeat" - as
# LibreOffice writes them: its definition in a group of its own
PRINT_TITLE_XML = (
    '<table:table-header-columns><table:table-column table:style-name="w1"/>'
    "</table:table-header-columns>"
    '<table:table-column table:style-name="w2"/><table:table-column table:style-name="w3"/>'
    + table_row(text_cell("a"), text_cell("b"), text_cell("c"))
)
PRINT_TITLE_WIDTHS_XML = "".join(
    f'<style:style style:name="w{n}" style:family="table-column">'
    f'<style:table-column-properties style:column-width="{n}cm"/></style:style>'
    for n in (1, 2, 3)
)


# A1:B1 filled, rows 2 to 6 one repeated row element - as LibreOffice writes
# a run of identical rows - and A7 filled. Something has to follow the run:
# LibreOffice drops trailing empty rows, which is what hid issue #5.
REPEATED_RUN_XML = (
    '<table:table-column table:number-columns-repeated="2"/>'
    + table_row(text_cell("a"), text_cell("b"))
    + table_row(empty_cells(2), repeat=5)
    + table_row(text_cell("end"), empty_cells())
)


@pytest.fixture()
def repeated_run_ods(tmp_path):
    return ods_with_sheet(tmp_path / "run.ods", REPEATED_RUN_XML)


def rebind_prefix(markup, uri, prefix):
    """`markup`, an XML part, with namespace `uri` bound to `prefix` instead
    of whatever prefix it had - the same document to any namespace-aware
    reader, LibreOffice included, as `tests/test_xmltree.py` checks. The
    root is rebuilt with the new declaration and its children moved under
    it: lxml then names every element and attribute of `uri` with the
    prefix in scope, the new one."""
    from lxml import etree

    root = etree.fromstring(markup)
    nsmap = {(prefix if bound == uri else old): bound for old, bound in root.nsmap.items()}
    rebuilt = etree.Element(root.tag, nsmap=nsmap)
    for key, value in root.attrib.items():
        rebuilt.set(key, value)
    rebuilt.text = root.text
    for element in list(root):
        rebuilt.append(element)
    return etree.tostring(rebuilt, xml_declaration=True, encoding="UTF-8")


def ods_with_prefixes(src, dst, rebinding):
    """Copy the package `src` to `dst`, its XML parts rebound by
    `rebinding`, `{uri: new prefix}` (see `rebind_prefix`). Returns `dst`."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in ("content.xml", "styles.xml", "meta.xml"):
                for uri, prefix in rebinding.items():
                    data = rebind_prefix(data, uri, prefix)
            stored = item.filename == "mimetype"
            zout.writestr(item, data, compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
    return dst


def _repeat(tag, attr):
    """A `table:number-*-repeated` attribute of `tag`: 1 when absent - of
    an element of the library's tree (lxml), or of a saved file's, as
    `saved_table` parses it (bs4)."""
    return int(tag.get(qn(attr) if isinstance(tag, etree._Element) else attr, "1"))


# Every shape of cell element `load` decides on, as another application may
# write it: `_holds_content` reads the element where `load` built a `Cell`
CELL_ELEMENTS = [
    "<table:table-cell/>",
    '<table:table-cell table:style-name="ce1" table:number-columns-repeated="3"/>',
    '<table:table-cell office:value-type="string"><text:p>a</text:p></table:table-cell>',
    '<table:table-cell office:value-type="string"/>',
    '<table:table-cell office:value-type=""/>',
    '<table:table-cell office:value-type="float" office:value="1"/>',
    '<table:table-cell office:value-type="date" office:date-value="2026-10-18"/>',
    '<table:table-cell office:value-type="float"><text:p>1</text:p></table:table-cell>',
    '<table:table-cell office:value="1"/>',
    '<table:table-cell office:date-value="2026-10-18"/>',
    '<table:table-cell office:boolean-value="true"/>',
    '<table:table-cell table:formula="of:=1+1"/>',
    "<table:table-cell><text:p/></table:table-cell>",
    "<table:table-cell><text:p>a</text:p><text:p>b</text:p></table:table-cell>",
    "<table:table-cell><!-- a comment --></table:table-cell>",
    "<table:table-cell><!-- a comment --><text:p>a</text:p></table:table-cell>",
    "<table:table-cell><text:span>a</text:span></table:table-cell>",
    '<table:table-cell><text:p>a<text:s text:c="2"/>b</text:p></table:table-cell>',
    "<table:table-cell><text:p>a</text:p><!-- a comment --></table:table-cell>",
    "<table:table-cell><office:annotation><text:p>note</text:p></office:annotation></table:table-cell>",
    '<table:table-cell><draw:rect draw:name="r"><text:p>in a shape</text:p></draw:rect></table:table-cell>',
    '<table:covered-table-cell office:value-type="string"><text:p>a</text:p></table:covered-table-cell>',
    "<table:covered-table-cell/>",
]


_GAP_COLUMNS_XML = '<table:table-column table:number-columns-repeated="26"/>' + table_row(
    text_cell("a"), empty_cells(24), text_cell("z")
)


# 15 empty columns formatted past the data, as LibreOffice writes them: left
# out of the grid, but not out of the file - D1 used to land in S1
_FORMATTED_PAST_DATA_XML = '<table:table-column table:number-columns-repeated="18"/>'
_FORMATTED_PAST_DATA_XML += "".join(
    table_row(text_cell(text), text_cell(text), text_cell(text), empty_cells(15, "yellow"))
    for text in ("x", "y")
)
_YELLOW_XML = (
    '<style:style style:name="yellow" style:family="table-cell">'
    '<style:table-cell-properties fo:background-color="#fff2cc"/></style:style>'
)


def _data_then_row_5(*cells):
    """1, 2, 3 in A1:A3, row 4 empty and `cells` in row 5, as LibreOffice
    writes a sheet whose last row holds no content: no filler after it."""
    return (
        '<table:table-column table:number-columns-repeated="3"/>'
        + "".join(table_row(text_cell(str(v)), empty_cells(2)) for v in (1, 2, 3))
        + table_row(empty_cells(3))
        + table_row(*cells)
    )


def _is_shape(cell):
    return cell.find("draw:rect", recursive=False) is not None


def _is_yellow(cell):
    return cell.get("table:style-name") == "yellow"


def _is_note(cell):
    return cell.find("office:annotation", recursive=False) is not None


@pytest.fixture()
def positional(monkeypatch):
    """The elements of the documents opened from now on that something
    looks up or inserts by position among their siblings - `index()` and
    `insert()`, which walk the parent's children up to that position in
    lxml, as bs4's `insert_after` did: a loop of them down a long sheet is
    quadratic. Elements are recorded by local name; clear the list before
    the edit to watch. lxml's own methods cannot be patched: the documents
    are parsed, and new elements made, as a subclass of its element that
    records the calls."""
    recorded = []

    class Recording(etree.ElementBase):
        def index(self, child, start=None, stop=None):
            recorded.append(etree.QName(child).localname)
            return super().index(child, start, stop)

        def insert(self, index, element):
            recorded.append(etree.QName(element).localname)
            return super().insert(index, element)

    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    parser.set_element_class_lookup(etree.ElementDefaultClassLookup(element=Recording))
    monkeypatch.setattr(
        "odsslicer.package.parse", lambda markup: etree.ElementTree(etree.fromstring(markup, parser))
    )
    etree.set_default_parser(parser)  # what `etree.Element`, and so `xmltree.new`, makes
    yield recorded
    etree.set_default_parser(None)


def _blank_document():
    # a document freshly created with ODSReader.new() has exactly one
    # cell, blank - genuinely nothing anywhere for _infer_*_display to
    # learn from, unlike any sheet within TEST.ods (find_previous/
    # find_next search the *whole* document, so even an unrelated
    # sheet's plain numbers can accidentally supply a matching template)
    return ODSReader.new()


_RAW_VALUE_ATTRS = {"date": "office:date-value", "time": "office:time-value"}


def _saved_with_raw_values(tmp_path, cells):
    """Save a document with a plain label in A1, then from A2 down one cell
    per `(value type, raw value, displayed text)`, written as another
    application would have - odsslicer's own writer produces few of these."""
    r = ODSReader.new()
    s = r.sheet("Sheet1")
    s["A1"].value = "label"
    for row, (value_type, raw, text) in enumerate(cells, start=1):
        cell = s[row, 0]
        cell.value = text
        cell.cell.set(qn("office:value-type"), value_type)
        cell.cell.set(qn(_RAW_VALUE_ATTRS.get(value_type, "office:value")), raw)
    path = tmp_path / "raw.ods"
    r.save(path)
    return path


# Columns formatted as a whole, as LibreOffice writes them: the format is the
# column's default cell style, and its cells have no style of their own
_COLUMN_STYLES_XML = (
    '<number:date-style style:name="Ndmy">'
    '<number:day number:style="long"/><number:text>/</number:text>'
    '<number:month number:style="long"/><number:text>/</number:text>'
    '<number:year number:style="long"/></number:date-style>'
    '<style:style style:name="money" style:family="table-cell">'
    '<style:table-cell-properties fo:background-color="#fff2cc"/></style:style>'
    '<style:style style:name="day" style:family="table-cell"'
    ' style:data-style-name="Ndmy">'
    '<style:table-cell-properties fo:background-color="#e2efda"/></style:style>'
)
_FORMATTED_COLUMNS_XML = (
    '<table:table-column table:default-cell-style-name="money"/>'
    '<table:table-column table:default-cell-style-name="day"/>'
    + table_row(text_cell("Rate"), text_cell("Date"))
    + table_row(empty_cells(2), repeat=3)
    + table_row(text_cell("end"), empty_cells())
)


@pytest.fixture()
def formatted_columns(tmp_path):
    path = ods_with_sheet(tmp_path / "columns.ods", _FORMATTED_COLUMNS_XML, _COLUMN_STYLES_XML)
    return ODSReader(path)


def _defined_extent(sheet):
    """(rows, columns) declared by the sheet's XML, repeats included - what
    a spreadsheet application counts against its maximum grid size."""
    rows = sum(_repeat(t, "table:number-rows-repeated") for t in every(sheet.table, "table:table-row"))
    definitions = xmltree.children(sheet.table, "table:table-column")
    cols = sum(_repeat(t, "table:number-columns-repeated") for t in definitions)
    return rows, cols
