"""What a cell lets one type: `Validation`, read and written."""

import dataclasses
import datetime as dt
import decimal

import pytest

from conftest import ods_with_sheet
from odsslicer import ODSReader, Validation
from odsslicer.xmltree import child, children, elements, new, qn


def rules(reader):
    container = child(reader._spreadsheet(), "table:content-validations")
    return children(container, "table:content-validation") if container is not None else []


def condition(reader, i=0):
    return rules(reader)[i].get(qn("table:condition"))


@pytest.fixture()
def reader():
    reader = ODSReader.new("Data")
    reader.add_sheet("My sheet")
    return reader


@pytest.fixture()
def sheet(reader):
    return reader.sheet("Data")


def reopened(reader, tmp_path, name="Data"):
    reader.save(tmp_path / "out.ods")
    return ODSReader(tmp_path / "out.ods").sheet(name)


WRITTEN = [
    (
        Validation("integer", "between", 0, 20),
        "cell-content-is-whole-number() and cell-content-is-between(0,20)",
    ),
    (
        Validation("integer", "not between", -1, 1),
        "cell-content-is-whole-number() and cell-content-is-not-between(-1,1)",
    ),
    (Validation("decimal", ">=", 1.5), "cell-content-is-decimal-number() and cell-content()>=1.5"),
    (Validation("decimal", "=", "=B5+1"), "cell-content-is-decimal-number() and cell-content()=[.B5]+1"),
    (
        Validation("date", ">", dt.date(2026, 9, 1)),
        "cell-content-is-date() and cell-content()>DATE(2026;9;1)",
    ),
    (
        Validation("date", "between", dt.date(2026, 9, 1), dt.datetime(2027, 7, 5, 18, 30)),
        "cell-content-is-date() and cell-content-is-between(DATE(2026;9;1),DATE(2027;7;5)+TIME(18;30;0))",
    ),
    (Validation("time", "<", dt.time(12, 30)), "cell-content-is-time() and cell-content()<TIME(12;30;0)"),
    (Validation("time", "<=", dt.timedelta(hours=36)), "cell-content-is-time() and cell-content()<=1.5"),
    (Validation("length", "<=", 40), "cell-content-text-length()<=40"),
    (Validation("length", "between", 2, 10), "cell-content-text-length-is-between(2,10)"),
    (
        Validation("list", choices=["yes", 'a "b"; c', 3, 2.5]),
        'cell-content-is-in-list("yes";"a ""b""; c";3;2.5)',
    ),
    (Validation("list", source="$Lists.$A$2:$A$9"), "cell-content-is-in-list([$Lists.$A$2:.$A$9])"),
    (Validation("list", source="'My sheet'.$A$2:$A$9"), "cell-content-is-in-list(['My sheet'.$A$2:.$A$9])"),
    (Validation("formula", formula="=AND(B2>0,B2<C2)"), "is-true-formula(AND([.B2]>0;[.B2]<[.C2]))"),
]


@pytest.mark.parametrize(("rule", "expected"), WRITTEN, ids=[w[1][:60] for w in WRITTEN])
def test_rule_written_reads_back_the_same(reader, sheet, tmp_path, rule, expected):
    sheet["B2"].validation = rule
    assert condition(reader) == f"of:{expected}"
    assert sheet["B2"].validation == rule
    sheet["B2"].value = 1
    assert reopened(reader, tmp_path)["B2"].validation == rule


READ = [
    ("of:cell-content-is-date() and cell-content()&gt;46000", ("date", ">", dt.date(2025, 12, 9), None)),
    (
        "of:cell-content-is-date() and cell-content()&gt;46000.5",
        ("date", ">", dt.datetime(2025, 12, 9, 12), None),
    ),
    ("of:cell-content-is-time() and cell-content()&lt;0.5", ("time", "<", dt.time(12), None)),
    ("cell-content-is-whole-number() and cell-content()!=3", ("integer", "!=", 3, None)),
    ("oooc:cell-content-text-length()=3", ("length", "=", 3, None)),
    (
        "of:cell-content-is-decimal-number() and "
        "cell-content-is-between(MIN({1,2};[.B1]),MAX([.B1:.B9];&quot;a,b&quot;))",
        ("decimal", "between", "=MIN({1,2},B1)", '=MAX(B1:B9,"a,b")'),
    ),
    (
        "of:cell-content-is-date() and cell-content()&gt;DATE(2026;13;45)",
        ("date", ">", "=DATE(2026,13,45)", None),
    ),
]


def with_rule(path, attributes="", content=""):
    # the rule goes before the sheets, where ODF has it
    ods_with_sheet(
        path,
        '<table:table-row><table:table-cell office:value-type="float" office:value="1"/>'
        '<table:table-cell table:content-validation-name="v"/></table:table-row>'
        '<table:table-row><table:table-cell/><table:table-cell table:content-validation-name="v"/>'
        "</table:table-row>"
        '<table:table-row table:number-rows-repeated="100000"><table:table-cell/>'
        '<table:table-cell table:number-columns-repeated="3" table:content-validation-name="v"/>'
        "</table:table-row>",
        spreadsheet_xml="<table:content-validations>"
        f'<table:content-validation table:name="v" {attributes}>{content}</table:content-validation>'
        "</table:content-validations>",
    )
    return ODSReader(path).sheets[0]


@pytest.mark.parametrize(("text", "expected"), READ, ids=[r[0][:50] for r in READ])
def test_condition_another_application_wrote_is_read(tmp_path, text, expected):
    rule = with_rule(tmp_path / "a.ods", f'table:condition="{text}"')["B1"].validation
    assert (rule.kind, rule.operator, rule.value, rule.value2) == expected


def test_date_counts_from_the_null_date_of_the_document(tmp_path):
    text = "of:cell-content-is-date() and cell-content()=366"
    sheet = with_rule(tmp_path / "a.ods", f'table:condition="{text}"')
    spreadsheet = sheet.reader._spreadsheet()
    settings = child(spreadsheet, "table:calculation-settings")
    if settings is None:
        settings = new("table:calculation-settings")
        spreadsheet.insert(0, settings)
    for tag in children(settings, "table:null-date"):
        settings.remove(tag)
    settings.append(new("table:null-date", {"table:date-value": "1904-01-01"}))
    assert sheet["B1"].validation.value == dt.date(1905, 1, 1)


def test_unknown_condition_reads_as_unknown_and_cannot_be_written(tmp_path):
    sheet = with_rule(tmp_path / "a.ods", 'table:condition="of:cell-content-is-odd()"')
    rule = sheet["B1"].validation
    assert (rule.kind, rule.formula) == ("unknown", "of:cell-content-is-odd()")
    with pytest.raises(ValueError, match="unknown kind"):
        sheet["A1"].validation = rule


def test_messages_and_flags_are_read(tmp_path):
    rule = with_rule(
        tmp_path / "a.ods",
        'table:allow-empty-cell="false" table:display-list="none"'
        ' table:condition="of:cell-content-is-in-list(&quot;a&quot;)"',
        '<table:help-message table:title="T" table:display="true"><text:p>one</text:p><text:p>two</text:p>'
        '</table:help-message><table:error-message table:message-type="warning" table:display="true"/>',
    )["B1"].validation
    assert rule == Validation(
        "list",
        choices=["a"],
        allow_empty=False,
        dropdown=False,
        input_title="T",
        input_message="one\ntwo",
        on_error="warning",
    )


def test_rule_with_no_error_message_refuses_nothing(tmp_path):
    # LibreOffice takes any entry in silence without the element
    assert with_rule(tmp_path / "a.ods")["B1"].validation == Validation(on_error=None)


@pytest.mark.parametrize(
    "rule",
    [
        Validation("list", choices=["b", "a"], sort_choices=True, allow_empty=False),
        Validation("list", choices=["b", "a"], dropdown=False),
        Validation("integer", ">", 0, on_error=None, error_title="Oops", error_message="Above 0\nplease"),
        Validation("integer", ">", 0, on_error="information", error_message=" two  spaces"),
        Validation(input_title="Help", input_message="Anything"),
    ],
)
def test_messages_and_flags_round_trip(reader, sheet, tmp_path, rule):
    sheet["A1"].value = 1
    sheet["A1"].validation = rule
    assert reopened(reader, tmp_path)["A1"].validation == rule


def test_hidden_list_is_written_as_libreoffice_reads_it(reader, sheet):
    # not ODF's "none", for which LibreOffice 26.8 shows the button
    sheet["A1"].validation = Validation("list", choices=["a"], dropdown=False)
    assert rules(reader)[0].get(qn("table:display-list")) == "no"


def test_help_message_turned_off_is_not_read(tmp_path):
    help_message = (
        '<table:help-message table:title="T" table:display="false"><text:p>x</text:p></table:help-message>'
    )
    rule = with_rule(tmp_path / "a.ods", content=help_message)["B1"].validation
    assert (rule.input_title, rule.input_message) == (None, None)


def test_rule_running_a_macro_is_not_taken_for_a_plain_one(tmp_path):
    error = '<table:error-message table:message-type="macro" table:display="true"/>'
    sheet = with_rule(tmp_path / "a.ods", content=f"{error}<office:event-listeners/>")
    assert sheet["B1"].validation == Validation()
    sheet["A1"].validation = Validation()
    assert len(rules(sheet.reader)) == 2


def test_selection_shares_one_rule_whose_references_move(reader, sheet):
    sheet["B2:C4"].validation = Validation("decimal", "<=", "A2+$A$1")
    assert len(rules(reader)) == 1
    assert rules(reader)[0].get(qn("table:base-cell-address")) == "Data.B2"
    assert sheet["B2"].validation.value == "=A2+$A$1"
    assert sheet["C4"].validation.value == "=B4+$A$1"


def test_same_rule_assigned_cell_by_cell_is_written_once(reader, sheet):
    for row in range(5):
        sheet[row, 0].validation = Validation("list", choices=["yes", "no"])
        sheet[row, 1].validation = Validation("decimal", "<=", f"A{row + 1}")
    assert len(rules(reader)) == 2


def test_rules_relative_to_different_cells_stay_apart(reader, sheet):
    sheet["B1"].validation = Validation("decimal", "<=", "A1")
    sheet["B2"].validation = Validation("decimal", "<=", "A1")
    assert [sheet[a].validation.value for a in ("B1", "B2")] == ["=A1", "=A1"]
    assert len({r.get(qn("table:name")) for r in rules(reader)}) == 2


def test_none_takes_the_rule_off_and_leaves_the_others(reader, sheet):
    sheet["A1:A3"].validation = Validation("integer", ">", 0)
    sheet["A2"].validation = None
    assert [sheet[r, 0].validation is None for r in range(3)] == [False, True, False]


def test_new_rule_takes_a_free_name(tmp_path):
    sheet = with_rule(tmp_path / "a.ods")
    rules(sheet.reader)[0].set(qn("table:name"), "val2")
    sheet["A1"].validation = Validation("integer", ">", 0)
    assert [r.get(qn("table:name")) for r in rules(sheet.reader)] == ["val2", "val3"]


def test_rules_are_written_before_the_sheets(reader, sheet):
    sheet["A1"].validation = Validation("integer", ">", 0)
    names = [e.tag for e in elements(reader._spreadsheet())]
    assert names.index(qn("table:content-validations")) < names.index(qn("table:table"))


def test_rule_of_a_blank_cell_past_the_data_is_read(tmp_path):
    sheet = with_rule(tmp_path / "a.ods", 'table:condition="of:cell-content-text-length()=[.A1]"')
    assert sheet.n_rows < 500
    assert sheet["D500"].validation.kind == "length"
    assert sheet["A500"].validation is None
    assert sheet["B500000"].validation is None
    assert sheet["Z500"].validation is None


def test_value_written_keeps_the_rule_and_is_not_checked(sheet):
    sheet["A1"].validation = Validation("integer", ">", 0)
    sheet["A1"].value = -5
    assert sheet["A1"].validation == Validation("integer", ">", 0)


def test_copy_takes_the_rule_along_and_clears_the_targets_own(sheet):
    sheet["B1"].validation = Validation("decimal", "<=", "A1")
    sheet["B1"].value = 1
    sheet["C5:C6"].validation = Validation("integer", ">", 0)
    sheet.copy("B1:B2", "C5")
    assert sheet["C5"].validation == Validation("decimal", "<=", "=B5")
    assert sheet["C6"].validation is None


def test_rule_follows_inserted_rows(sheet):
    sheet["B2"].validation = Validation("list", source="$A$5:$A$9")
    sheet.insert_rows(0, 2)
    assert sheet["B4"].validation.source == "$A$7:$A$11"


def test_rule_read_can_be_changed_and_given_elsewhere(sheet):
    sheet["A1"].validation = Validation("list", choices=["a"])
    sheet["B1"].validation = dataclasses.replace(sheet["A1"].validation, choices=["a", "b"])
    assert sheet["B1"].validation.choices == ("a", "b")
    assert sheet["A1"].validation.choices == ("a",)


def test_decimal_number_is_written_as_it_is(reader, sheet):
    sheet["A1"].validation = Validation("decimal", "=", decimal.Decimal("0.10"))
    assert condition(reader).endswith("cell-content()=0.10")


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ((("whole",), {}), "unknown kind"),
        ((("integer",), {}), "unknown operator"),
        ((("integer", "between", 1), {}), "two values"),
        ((("integer", ">", 1, 2), {}), "one value"),
        ((("integer", ">"), {}), "one value"),
        ((("list",), {}), "either choices or source"),
        ((("list",), {"choices": ["a"], "source": "$A$1:$A$3"}), "either choices or source"),
        ((("any",), {"choices": ["a"]}), "for a list"),
        ((("list", ">", 1), {"choices": ["a"]}), "operator and values"),
        ((("formula",), {}), "formula goes with"),
        ((("any",), {"on_error": "shout"}), "unknown on_error"),
    ],
)
def test_rule_that_means_nothing_is_refused(arguments, message):
    args, kwargs = arguments
    with pytest.raises(ValueError, match=message):
        Validation(*args, **kwargs)


def test_choices_given_as_one_text_are_refused():
    with pytest.raises(TypeError, match="sequence of entries"):
        Validation("list", choices="yes;no")


@pytest.mark.parametrize(
    ("value", "error"), [(True, TypeError), (object(), TypeError), (float("nan"), ValueError)]
)
def test_value_nothing_compares_with_is_refused_and_leaves_the_cell(reader, sheet, value, error):
    with pytest.raises(error, match="cannot compare"):
        sheet["A1"].validation = Validation("integer", ">", value)
    assert sheet["A1"].validation is None
    assert rules(reader) == []


def test_assigning_anything_else_is_refused(sheet):
    with pytest.raises(TypeError, match="must be a Validation"):
        sheet["A1"].validation = ["yes", "no"]
