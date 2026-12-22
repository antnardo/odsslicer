"""What an edit makes of an address, a list of ranges, a formula."""

import pytest

from odsslicer.edits import COLUMNS, ROWS, _CellsMoved, _SheetRenamed
from odsslicer.formulas import _Address, _shift_odf_formula, _split_addresses

DELETED = _CellsMoved("Data", ROWS, deleted=(4, 5))  # rows 5 and 6
INSERTED = _CellsMoved("Data", ROWS, at=4, inserted=2)  # above row 5
COLUMN_DELETED = _CellsMoved("Data", COLUMNS, deleted=(1,))  # B
COLUMN_INSERTED = _CellsMoved("Data", COLUMNS, at=1, inserted=1)  # before B


@pytest.mark.parametrize(
    ("edit", "reference", "expected"),
    [
        (DELETED, ".A8", ".A6"),
        (DELETED, ".A4", ".A4"),
        (DELETED, ".A5", None),
        (DELETED, "$Data.$A$5:.$C$9", "$Data.$A$5:.$C$7"),
        (DELETED, ".A2:.A5", ".A2:.A4"),
        (DELETED, ".A5:.A6", None),
        (DELETED, ".A9:.A5", ".A7:.A5"),  # written backwards, and stays so
        (DELETED, ".A6:.A5", None),
        (DELETED, "Other.A8", "Other.A8"),
        (INSERTED, ".A5", ".A7"),
        (INSERTED, ".A2:.A5", ".A2:.A7"),
        (INSERTED, ".A5:.A5", ".A7:.A7"),
        (COLUMN_DELETED, ".A1:.C1", ".A1:.B1"),
        (COLUMN_DELETED, ".B1:.B9", None),
        (COLUMN_INSERTED, ".$B$1", ".$C$1"),
        # whole columns and rows, as LibreOffice writes them
        (COLUMN_INSERTED, "$Data.C:.C", "$Data.D:.D"),
        (COLUMN_DELETED, ".$B:.$B", None),
        (DELETED, "$Data.C:.C", "$Data.C:.C"),
        (DELETED, ".8:.9", ".6:.7"),
        # to the last row or column of the sheet, which stays the last
        (INSERTED, ".C1:.C1048576", ".C1:.C1048576"),
        (_CellsMoved("Data", ROWS, at=0, inserted=1), ".C1:.C1048576", ".C1:.C1048576"),
        (DELETED, ".C1:.C1048576", ".C1:.C1048576"),
        (INSERTED, ".C5:.C1048576", ".C7:.C1048576"),
        (INSERTED, ".C1:.C1048575", ".C1:.C1048576"),
        (COLUMN_INSERTED, ".A1:.XFD1", ".A1:.XFD1"),
        (COLUMN_INSERTED, ".A1:.AMJ1", ".A1:.AMJ1"),
        # a range over several sheets, one rectangle for all of them
        (INSERTED, "$Data.A5:$Other.A9", "$Data.A5:$Other.A9"),
        # no address
        (INSERTED, "#REF!", "#REF!"),
        (INSERTED, "total", "total"),
        (INSERTED, "'file:///x.ods'#$Data.A9", "'file:///x.ods'#$Data.A9"),
        (COLUMN_INSERTED, ".C", ".C"),
    ],
)
def test_a_reference_follows_the_cells(edit, reference, expected):
    assert edit.reference(reference, "Data") == expected


def test_a_bare_reference_means_the_sheet_it_is_in():
    assert INSERTED.reference(".A9", "Other") == ".A9"
    assert INSERTED.reference(".A9", None) == ".A9"


@pytest.mark.parametrize(
    ("reference", "expected"), [("Data.A5:Data.B6", "Data.A5:Data.B5"), ("Data.A6", "Data.A5")]
)
def test_a_collapsed_range_keeps_the_cells_taking_its_place(reference, expected):
    assert DELETED.reference(reference, collapse=True) == expected


@pytest.mark.parametrize(
    ("reference", "expected"),
    [("$Data.$A$8", "$Data.$A$6"), ("$Data.A8", "$Data.A8"), ("$Data.$A5", "$Data.$A5")],
)
def test_only_the_locked_references_of_a_name_follow(reference, expected):
    assert DELETED.reference(reference, absolute_only=True) == expected


class TestFormula:
    def test_what_was_deleted_becomes_an_error(self):
        assert DELETED.formula("of:=[.A5]+[.A9]", "Data") == "of:=[#REF!]+[.A7]"

    def test_a_string_literal_is_left_alone(self):
        # regression: a bracket in a string was taken for a reference
        assert INSERTED.formula('of:=[.A9]&"[.A9] ""[.A9]"', "Data") == 'of:=[.A11]&"[.A9] ""[.A9]"'

    def test_a_quote_in_a_sheet_name_starts_no_string(self):
        edit = _CellsMoved('12" pipes', ROWS, at=0, inserted=1)
        assert edit.formula('of:=[\'12" pipes\'.A1]&"[.A1]"', None) == 'of:=[\'12" pipes\'.A2]&"[.A1]"'


class TestAnchored:
    """A condition, whose relative references count from a base cell."""

    def test_the_condition_and_its_base_move_together(self):
        assert INSERTED.anchored("[.B5]>[.$F$1]", "Data.A5") == ("[.B7]>[.$F$1]", "Data.A7")

    def test_a_deleted_base_leaves_the_condition_to_the_next_cell(self):
        # A7 asked for [.B7]; it is A5 now, and asks for [.B5]
        assert DELETED.anchored("[.B5]>[.$F$1]", "Data.A5") == ("[.B5]>[.$F$1]", "Data.A5")

    def test_a_deleted_base_column_does_too(self):
        assert COLUMN_DELETED.anchored("[.C5]>1", "Data.B5") == ("[.C5]>1", "Data.B5")

    def test_a_deleted_cell_every_other_cell_reads_is_an_error(self):
        assert DELETED.anchored("[.$F$5]>1", "Data.A5") == ("[#REF!]>1", "Data.A5")

    def test_a_renamed_sheet_changes_the_base(self):
        edit = _SheetRenamed("Data", "New data")
        assert edit.anchored("[.B5]>[$Data.F1]", "Data.A5") == (
            "[.B5]>[$'New data'.F1]",
            "'New data'.A5",
        )


class TestField:
    """A column given by its number within a range."""

    @pytest.mark.parametrize(
        ("edit", "index", "expected"),
        [
            (COLUMN_INSERTED, 0, 0),
            (COLUMN_INSERTED, 1, 2),
            (COLUMN_DELETED, 1, None),
            (COLUMN_DELETED, 3, 2),
            (_CellsMoved("Data", COLUMNS, at=0, inserted=1), 1, 1),  # the range moves whole
            (_CellsMoved("Data", COLUMNS, deleted=(0,)), 1, 0),
            (DELETED, 1, 1),
            (_CellsMoved("Other", COLUMNS, deleted=(1,)), 1, 1),
            (_SheetRenamed("Data", "New"), 1, 1),
        ],
    )
    def test_it_is_renumbered(self, edit, index, expected):
        assert edit.field("Data.A5:Data.D10", index, along_columns=True) == expected

    def test_a_range_laid_out_along_rows_counts_rows(self):
        assert DELETED.field("Data.A5:Data.D10", 3, along_columns=False) == 1
        assert COLUMN_DELETED.field("Data.A5:Data.D10", 3, along_columns=False) == 3


class TestAddresses:
    def test_a_quoted_sheet_name_holds_spaces(self):
        # regression: the list was split on every space, and nothing followed
        edit = _CellsMoved("My  sheet", ROWS, at=0, inserted=1)
        ranges = "'My  sheet'.A1:'My  sheet'.B2 Data.A1"
        assert _split_addresses(ranges) == ["'My  sheet'.A1:'My  sheet'.B2", "Data.A1"]
        assert edit.addresses(ranges) == "'My  sheet'.A2:'My  sheet'.B3 Data.A1"

    def test_a_deleted_range_is_left_out_or_kept(self):
        ranges = "Data.A5:Data.A6 Data.A8:Data.A9"
        assert DELETED.addresses(ranges) == "Data.A6:Data.A7"
        assert DELETED.addresses(ranges, keep_gone=True) == "Data.A5:Data.A6 Data.A6:Data.A7"
        assert DELETED.addresses(ranges, collapse=True) == "Data.A5:Data.A5 Data.A6:Data.A7"


def test_a_renamed_sheet_is_renamed_in_every_end_of_a_range():
    edit = _SheetRenamed("Data", "L'an 1")
    assert edit.reference("$Data.$A$1:Data.B2") == "$'L''an 1'.$A$1:'L''an 1'.B2"
    assert edit.reference("Database.A1", "Data") == "Database.A1"


@pytest.mark.parametrize("text", [".A1", "A1", "$Data.$A$1", "'My sheet'.B$2", ".C", ".$5", "$'L''an'.C3"])
def test_an_address_is_written_as_it_was_read(text):
    assert _Address.parse(text).text == text


def test_a_filled_whole_column_reference_shifts():
    assert _shift_odf_formula('of:=SUM([.C:.C])&"[.A1]"', 0, 1) == 'of:=SUM([.D:.D])&"[.A1]"'
