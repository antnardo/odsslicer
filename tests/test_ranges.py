"""The ranges a document declares outside its cells follow an edit."""

import zipfile

import pytest

from conftest import every, first, number_cell, ods_with_sheet, requires_soffice, table_row
from odsslicer import ODSReader
from odsslicer.xmltree import qn

_VALIDATIONS = """
<table:content-validations>
  <table:content-validation table:name="list" table:base-cell-address="Sheet1.B5"
      table:condition="of:cell-content-is-in-list([$Sheet1.$F$5:.$F$8])"/>
  <table:content-validation table:name="between" table:base-cell-address="Sheet1.C5"
      table:condition="of:cell-content-is-between([.B5],[.B12])"/>
  <table:content-validation table:name="text" table:base-cell-address="Sheet1.D5"
      table:condition="of:cell-content-is-in-list(&quot;[.A5]&quot;)"/>
</table:content-validations>
"""
_LABELS = """
<table:label-ranges><table:label-range table:orientation="column"
    table:label-cell-range-address="Sheet1.A1:Sheet1.D1"
    table:data-cell-range-address="Sheet1.A2:Sheet1.D12"/>
</table:label-ranges>
"""
_NAMES = """
<table:named-expressions>
  <table:named-range table:name="block" table:base-cell-address="$Sheet1.$A$1"
      table:cell-range-address="$Sheet1.$A$5:.$D$10"/>
  <table:named-range table:name="cell" table:base-cell-address="$Sheet1.$A$1"
      table:cell-range-address="$Sheet1.$C$5"/>
  <table:named-expression table:name="total" table:base-cell-address="$Sheet1.$A$1"
      table:expression="SUM([$Sheet1.$A$5:.$A$10])"/>
  <table:named-expression table:name="left" table:base-cell-address="$Sheet1.$C$6"
      table:expression="[.B6]*2"/>
</table:named-expressions>
"""
_DATABASES = """
<table:database-ranges>
  <table:database-range table:name="filtered" table:target-range-address="Sheet1.A5:Sheet1.D10"
      table:display-filter-buttons="true"><table:filter><table:filter-and>
      <table:filter-condition table:field-number="1" table:operator="=" table:value="3"/>
      <table:filter-condition table:field-number="3" table:operator="=" table:value="1"/>
  </table:filter-and></table:filter></table:database-range>
  <table:database-range table:name="sorted" table:target-range-address="Sheet1.F5:Sheet1.H10">
      <table:sort><table:sort-by table:field-number="2"/></table:sort>
      <table:subtotal-rules><table:subtotal-rule table:group-by-field-number="0">
      <table:subtotal-field table:field-number="2" table:function="sum"/></table:subtotal-rule>
      </table:subtotal-rules></table:database-range>
</table:database-ranges>
"""
_PIVOTS = """
<table:data-pilot-tables>
  <table:data-pilot-table table:name="pivot" table:target-range-address="Sheet1.J5:Sheet1.K9"
      table:buttons="Sheet1.J5 Sheet1.K5"><table:source-cell-range
      table:cell-range-address="Sheet1.A1:Sheet1.D12"/></table:data-pilot-table>
</table:data-pilot-tables>
"""
_CONSOLIDATION = """
<table:consolidation table:function="sum" table:target-cell-address="Sheet1.J11"
    table:source-cell-range-addresses="Sheet1.A5:Sheet1.B6 Sheet1.C7:Sheet1.D8"/>
"""
_FORMS = """
<office:forms><form:form><form:checkbox form:linked-cell="Sheet1.J8"/>
<form:listbox form:source-cell-range="Sheet1.F5:Sheet1.F8"/></form:form></office:forms>
"""
_CONDITIONAL = """
<calcext:conditional-formats>
  <calcext:conditional-format calcext:target-range-address="Sheet1.A5:Sheet1.A10 Sheet1.C5:Sheet1.C10">
    <calcext:condition calcext:apply-style-name="Bad" calcext:base-cell-address="Sheet1.A5"
        calcext:value="formula-is([.B5]&gt;[.$F$7])"/></calcext:conditional-format>
  <calcext:conditional-format calcext:target-range-address="Sheet1.E5:Sheet1.E5"><calcext:color-scale>
    <calcext:color-scale-entry calcext:type="formula" calcext:value="=[.$F$9]"/>
  </calcext:color-scale></calcext:conditional-format>
</calcext:conditional-formats>
<calcext:sparkline-groups><calcext:sparkline-group><calcext:sparklines>
  <calcext:sparkline calcext:cell-address="Sheet1.I6" calcext:data-range="Sheet1.A6:Sheet1.D6"/>
</calcext:sparklines></calcext:sparkline-group></calcext:sparkline-groups>
"""
_LOCAL_NAME = """
<table:named-expressions><table:named-range table:name="local" table:base-cell-address="$Sheet1.$A$1"
    table:cell-range-address="$Sheet1.$B$5:.$B$10"/></table:named-expressions>
"""
_STYLE_MAP = """
<style:style style:name="mapped" style:family="table-cell"><style:map style:apply-style-name="Bad"
    style:base-cell-address="Sheet1.G5" style:condition="is-true-formula([.F5]&gt;1)"/></style:style>
"""


@pytest.fixture()
def document(tmp_path):
    """12 rows of 11 numbers, and one range of every kind on them."""
    rows = "".join(table_row(*(number_cell(r * 20 + c) for c in range(11))) for r in range(12))
    columns = '<table:table-column table:number-columns-repeated="11"/>'
    return ODSReader(
        ods_with_sheet(
            tmp_path / "ranges.ods",
            _FORMS + columns + rows + _LOCAL_NAME + _CONDITIONAL,
            _STYLE_MAP,
            _VALIDATIONS + _LABELS + _NAMES + _DATABASES + _PIVOTS + _CONSOLIDATION,
            table_print_ranges="Sheet1.A1:Sheet1.D12 Sheet1.F5:Sheet1.G8",
        )
    )


def _get(reader, element, attr, **attrs):
    found = first(reader.data, element, **attrs)
    return None if found is None else found.get(qn(attr))


def _named(reader, name):
    for element, attr in (
        ("table:named-range", "table:cell-range-address"),
        ("table:named-expression", "table:expression"),
    ):
        if (value := _get(reader, element, attr, table_name=name)) is not None:
            return value
    return None


def _validation(reader, name):
    element = first(reader.data, "table:content-validation", table_name=name)
    return element.get(qn("table:condition")), element.get(qn("table:base-cell-address"))


def _condition(reader):
    element = first(reader.data, "calcext:condition")
    return element.get(qn("calcext:value")), element.get(qn("calcext:base-cell-address"))


def _targets(reader):
    return [
        e.get(qn("calcext:target-range-address")) for e in every(reader.data, "calcext:conditional-format")
    ]


class TestNames:
    def test_they_move_and_stretch(self, document):
        document.sheet("Sheet1").insert_rows(6, 2)
        assert _named(document, "block") == "$Sheet1.$A$5:.$D$12"
        assert _named(document, "local") == "$Sheet1.$B$5:.$B$12"
        assert _named(document, "total") == "SUM([$Sheet1.$A$5:.$A$12])"

    def test_a_deleted_one_says_so(self, document):
        document.sheet("Sheet1").delete_row(4)
        assert _named(document, "cell") == "#REF!"
        assert _named(document, "block") == "$Sheet1.$A$5:.$D$9"

    def test_a_relative_one_is_an_offset_and_stays(self, document):
        document.sheet("Sheet1").insert_rows(0, 3)
        assert _named(document, "left") == "[.B6]*2"
        base = _get(document, "table:named-expression", "table:base-cell-address", table_name="left")
        assert base == "$Sheet1.$C$6"


class TestValidations:
    def test_the_condition_and_its_base_follow(self, document):
        document.sheet("Sheet1").insert_row(4)
        assert _validation(document, "list") == (
            "of:cell-content-is-in-list([$Sheet1.$F$6:.$F$9])",
            "Sheet1.B6",
        )
        assert _validation(document, "between")[0] == "of:cell-content-is-between([.B6],[.B13])"

    def test_deleting_the_first_cell_leaves_the_others_their_condition(self, document):
        document.sheet("Sheet1").delete_row(4)
        assert _validation(document, "between") == (
            "of:cell-content-is-between([.B5],[.B12])",
            "Sheet1.C5",
        )

    def test_a_text_that_looks_like_a_reference_is_left_alone(self, document):
        document.sheet("Sheet1").insert_row(0)
        assert _validation(document, "text") == ('of:cell-content-is-in-list("[.A5]")', "Sheet1.D6")


class TestConditionalFormats:
    def test_ranges_and_conditions_follow(self, document):
        document.sheet("Sheet1").insert_rows(6, 1)
        assert _targets(document) == ["Sheet1.A5:Sheet1.A11 Sheet1.C5:Sheet1.C11", "Sheet1.E5:Sheet1.E5"]
        assert _condition(document) == ("formula-is([.B5]>[.$F$8])", "Sheet1.A5")
        assert _get(document, "calcext:color-scale-entry", "calcext:value") == "=[.$F$10]"

    def test_one_with_no_cell_left_goes(self, document):
        document.sheet("Sheet1").delete_row(4)
        assert _targets(document) == ["Sheet1.A5:Sheet1.A9 Sheet1.C5:Sheet1.C9"]

    def test_deleting_its_first_column_keeps_the_rest(self, document):
        document.sheet("Sheet1").delete_column(0)
        assert _targets(document)[0] == "Sheet1.B5:Sheet1.B10"
        # C read D as A read B
        assert _condition(document) == ("formula-is([.B5]>[.$E$7])", "Sheet1.A5")

    def test_the_last_one_takes_its_container_along(self, document):
        document.sheet("Sheet1").delete_rows(range(4, 10))
        assert first(document.data, "calcext:conditional-formats") is None

    def test_a_style_map_follows(self, document):
        document.sheet("Sheet1").insert_row(0)
        element = first(document.data, "style:map")
        assert element.get(qn("style:condition")) == "is-true-formula([.F6]>1)"
        assert element.get(qn("style:base-cell-address")) == "Sheet1.G6"


class TestDatabaseRanges:
    def _fields(self, reader, element, attr="table:field-number"):
        return [e.get(qn(attr)) for e in every(reader.data, element)]

    def _range(self, reader, name):
        return _get(reader, "table:database-range", "table:target-range-address", table_name=name)

    def test_the_range_follows(self, document):
        document.sheet("Sheet1").insert_rows(0, 2)
        assert self._range(document, "filtered") == "Sheet1.A7:Sheet1.D12"

    def test_a_filter_stays_on_its_columns(self, document):
        document.sheet("Sheet1").insert_column(1)
        assert self._range(document, "filtered") == "Sheet1.A5:Sheet1.E10"
        assert self._fields(document, "table:filter-condition") == ["2", "4"]

    def test_the_criterion_on_a_deleted_column_goes(self, document):
        document.sheet("Sheet1").delete_column(1)
        assert self._fields(document, "table:filter-condition") == ["2"]

    def test_a_filter_with_no_criterion_left_goes(self, document):
        s = document.sheet("Sheet1")
        s.delete_column(3)
        s.delete_column(1)
        assert first(document.data, "table:filter") is None
        assert self._range(document, "filtered") == "Sheet1.A5:Sheet1.B10"

    def test_sort_and_subtotals_stay_on_their_columns(self, document):
        document.sheet("Sheet1").delete_column(6)
        assert self._fields(document, "table:sort-by") == ["1"]
        assert self._fields(document, "table:subtotal-field") == ["1"]
        assert self._fields(document, "table:subtotal-rule", "table:group-by-field-number") == ["0"]

    def test_subtotals_by_a_deleted_column_go(self, document):
        document.sheet("Sheet1").delete_column(5)
        assert first(document.data, "table:subtotal-rules") is None

    def test_one_deleted_whole_goes(self, document):
        document.sheet("Sheet1").delete_rows(range(4, 10))
        assert first(document.data, "table:database-ranges") is None


class TestPivotTables:
    def test_source_and_result_follow(self, document):
        document.sheet("Sheet1").insert_rows(2, 1)
        assert _get(document, "table:source-cell-range", "table:cell-range-address") == (
            "Sheet1.A1:Sheet1.D13"
        )
        assert _get(document, "table:data-pilot-table", "table:target-range-address") == (
            "Sheet1.J6:Sheet1.K10"
        )
        assert _get(document, "table:data-pilot-table", "table:buttons") == "Sheet1.J6 Sheet1.K6"

    def test_one_odsslicer_wrote_follows(self):
        r = ODSReader.new()
        s = r.sheet("Sheet1")
        s["A1:B3"].value = [["k", "v"], ["a", 1], ["b", 2]]
        s.create_pivot_table("A1:B3", "D1", rows=["k"], values={"v": "sum"})
        s.insert_rows(0, 2)
        r.rename_sheet("Sheet1", "My data")
        source = _get(r, "table:source-cell-range", "table:cell-range-address")
        assert source == "'My data'.A3:B5"
        assert _get(r, "table:data-pilot-table", "table:target-range-address") == "'My data'.D3"


class TestPrintRanges:
    def _print_ranges(self, reader):
        return _get(reader, "table:table", "table:print-ranges")

    def test_each_follows(self, document):
        document.sheet("Sheet1").insert_rows(4, 1)
        assert self._print_ranges(document) == "Sheet1.A1:Sheet1.D13 Sheet1.F6:Sheet1.G9"

    def test_one_deleted_whole_keeps_a_row(self, document):
        # with none left, the sheet would print everything
        document.sheet("Sheet1").delete_rows(range(4, 8))
        assert self._print_ranges(document) == "Sheet1.A1:Sheet1.D8 Sheet1.F5:Sheet1.G5"


class TestTheRarerOnes:
    def test_they_follow(self, document):
        document.sheet("Sheet1").insert_rows(4, 1)
        get = document, "table:label-range", "table:data-cell-range-address"
        assert _get(*get) == "Sheet1.A2:Sheet1.D13"
        assert _get(document, "form:checkbox", "form:linked-cell") == "Sheet1.J9"
        assert _get(document, "form:listbox", "form:source-cell-range") == "Sheet1.F6:Sheet1.F9"
        assert _get(document, "calcext:sparkline", "calcext:cell-address") == "Sheet1.I7"
        assert _get(document, "calcext:sparkline", "calcext:data-range") == "Sheet1.A7:Sheet1.D7"
        assert _get(document, "table:consolidation", "table:target-cell-address") == "Sheet1.J12"

    def test_deleted_they_go_or_are_unbound(self, document):
        s = document.sheet("Sheet1")
        s.delete_rows([0, 5, 7])
        assert first(document.data, "table:label-ranges") is None
        assert first(document.data, "calcext:sparkline-groups") is None
        assert _get(document, "form:checkbox", "form:linked-cell") is None

    def test_a_consolidation_keeps_the_sources_left(self, document):
        s = document.sheet("Sheet1")
        s.delete_rows([4, 5])
        attr = "table:source-cell-range-addresses"
        assert _get(document, "table:consolidation", attr) == "Sheet1.C5:Sheet1.D6"
        s.delete_rows([4, 5])
        assert first(document.data, "table:consolidation") is None


class TestRenameSheet:
    def test_no_range_names_the_old_sheet(self, document, tmp_path):
        document.rename_sheet("Sheet1", "My data")
        document.save(tmp_path / "renamed.ods")
        with zipfile.ZipFile(tmp_path / "renamed.ods") as package:
            content = package.read("content.xml").decode()
        assert "Sheet1" not in content
        assert _named(document, "block") == "$'My data'.$A$5:.$D$10"
        assert _get(document, "table:named-range", "table:base-cell-address") == "$'My data'.$A$1"


class TestDeleteSheet:
    def test_what_was_laid_on_it_goes(self, document):
        document.add_sheet("Other")
        document.delete_sheet("Sheet1")
        for name in ("database-ranges", "data-pilot-tables", "content-validations"):
            assert first(document.data, f"table:{name}") is None

    def test_what_reads_it_waits_for_a_sheet_of_that_name(self, document):
        other = document.add_sheet("Other")
        other["A1"].formula = "Sheet1.A5"
        document.delete_sheet("Sheet1")
        assert _named(document, "block") == "$Sheet1.$A$5:.$D$10"
        document.add_sheet("Sheet1").insert_row(0)
        assert other["A1"].formula_friendly == "=Sheet1.A6"
        assert _named(document, "block") == "$Sheet1.$A$6:.$D$11"

    def test_a_validation_another_sheet_uses_stays(self, document):
        other = document.add_sheet("Other")
        other["A1"].value = 1
        other["A1"].cell.set(qn("table:content-validation-name"), "list")
        document.delete_sheet("Sheet1")
        names = [e.get(qn("table:name")) for e in every(document.data, "table:content-validation")]
        assert names == ["list"]

    def test_the_ranges_of_the_other_sheets_stay(self, document):
        document.add_sheet("Other")
        document.delete_sheet("Other")
        assert len(every(document.data, "table:database-range")) == 2


def test_an_edit_of_another_sheet_moves_nothing(document):
    def ranges():
        return [
            value
            for element in document.data.getroot().iter()
            for key, value in element.attrib.items()
            if "address" in key or "range" in key
        ]

    before = ranges()
    document.add_sheet("Other")["C9"].value = 1
    document.sheet("Other").insert_rows(0, 3)
    document.sheet("Other").delete_column(0)
    assert ranges() == before


def test_sorting_moves_no_range(document):
    before = _named(document, "cell"), _targets(document)
    document.sheet("Sheet1").sort("A5:K10", by=0, ascending=False)
    assert (_named(document, "cell"), _targets(document)) == before


def test_a_named_style_with_a_condition_is_written_back(document, tmp_path):
    # a style map in styles.xml, which save() copies through unless told
    automatic = first(document.data, "style:map").getparent()
    first(document.styles_data, "office:styles").append(automatic)
    document._package.touch("styles.xml")
    document.save(tmp_path / "named.ods")
    r = ODSReader(tmp_path / "named.ods")
    r.sheet("Sheet1").insert_row(r.sheet("Sheet1").n_rows)
    assert "styles.xml" not in r._package.touched
    r.sheet("Sheet1").insert_row(0)
    r.save(tmp_path / "out.ods")
    saved = every(ODSReader(tmp_path / "out.ods").styles_data, "style:map")
    assert "Sheet1.G6" in [e.get(qn("style:base-cell-address")) for e in saved]


def test_the_grid_is_untouched_by_it_all(document, tmp_path):
    s = document.sheet("Sheet1")
    s.insert_row(4)
    document.save(tmp_path / "out.ods")
    assert ODSReader(tmp_path / "out.ods").sheet("Sheet1")["A6"].value == 80.0


@requires_soffice
def test_libreoffice_reads_what_an_edit_wrote(document, tmp_path, libreoffice_export):
    # names, filter, print ranges, conditional format and validation: every
    # one of them as LibreOffice says it after opening the file
    s = document.sheet("Sheet1")
    for row in range(4, 10):
        s[row, 1].cell.set(qn("table:content-validation-name"), "list")
    s.insert_rows(6, 2)
    s.delete_row(0)
    s.insert_column(0)
    document.rename_sheet("Sheet1", "My data")
    document.save(tmp_path / "edited.ods")
    read = libreoffice_export(tmp_path / "edited.ods").read_bytes()

    def get(element, attr, **attrs):
        return first(read, element, **attrs).get(qn(attr))

    area = "table:cell-range-address"
    assert get("table:named-range", area, table_name="block") == "$'My data'.$B$4:.$E$11"
    assert get("table:named-range", area, table_name="local") == "$'My data'.$C$4:.$C$11"
    target = "table:target-range-address"
    assert get("table:database-range", target, table_name="filtered") == "'My data'.B4:'My data'.E11"
    assert get("table:table", "table:print-ranges") == (
        "'My data'.B1:'My data'.E13 'My data'.G4:'My data'.H9"
    )
    assert get("calcext:conditional-format", "calcext:target-range-address") == (
        "'My data'.B4:'My data'.B11 'My data'.D4:'My data'.D11"
    )
    condition = get("table:content-validation", "table:condition")
    assert condition == "of:cell-content-is-in-list([$'My data'.$G$4:.$G$9])"


@requires_soffice
def test_a_pivot_table_refreshes_where_its_result_moved(tmp_path):
    r = ODSReader.new()
    s = r.sheet("Sheet1")
    s["A1:B4"].value = [["k", "v"], ["a", 1], ["b", 2], ["a", 5]]
    s.create_pivot_table("A1:B4", "D1", rows=["k"], values={"v": "sum"})
    s.insert_rows(0, 2)
    s.insert_row(4)  # inside the source
    s["A5:B5"].value = ["b", 10]
    r.save(tmp_path / "pivot.ods", recalculate=True)
    s = ODSReader(tmp_path / "pivot.ods").sheet("Sheet1")
    assert s["D1"].value is None
    assert s["D3"].value is not None  # its filter button, in LibreOffice's language
    result = {s[row, 3].value: s[row, 4].value for row in range(2, s.n_rows)}
    assert (result["a"], result["b"]) == (6.0, 12.0)
