"""Groups of rows and columns, and the titles printed on every page."""

import random

import pytest

from conftest import requires_soffice
from odsslicer import ODSReader, OutlineGroup
from odsslicer.xmltree import elements, local_name, new, parse, qn

VISIBILITY = qn("table:visibility")


@pytest.fixture()
def sheet():
    """Rows numbered in column A, columns in row 1, 1 to 9."""
    sheet = ODSReader.new("Data").sheet("Data")
    for i in range(9):
        sheet[i, 0].value = sheet[0, i].value = i + 1
    return sheet


def shape(holder, what="row"):
    """The rows of a sheet, or its columns, as a text: the number each holds
    - a dot for a blank row, a count for columns -, `h` if hidden, in `G[...]`
    for a group, `G-[...]` for a folded one, `T[...]` for titles."""
    found = []
    for element in elements(holder):
        name = local_name(element)
        if name == f"table-{what}":
            count = int(element.get(qn("table:number-columns-repeated"), "1"))
            texts = ["".join(element[0].itertext()).strip() or "."] if what == "row" else ["."] * count
            found += [text + ("h" if element.get(VISIBILITY) else "") for text in texts]
        elif name in (f"table-{what}-group", f"table-header-{what}s"):
            mark = "T" if "header" in name else "G-" if element.get(qn("table:display")) == "false" else "G"
            found.append(f"{mark}[{shape(element, what)}]")
    return " ".join(found)


def reread(sheet, tmp_path):
    sheet.reader.save(tmp_path / "saved.ods")
    return ODSReader(tmp_path / "saved.ods").sheet(sheet.name)


def test_groups_nest_and_round_trip(sheet, tmp_path):
    sheet.group_rows("3:5")
    sheet.group_rows("2:8")
    sheet.group_rows("7:7", collapsed=True)
    assert shape(sheet.table) == "1 G[2 G[3 4 5] 6 G-[7h] 8] 9"
    again = reread(sheet, tmp_path)
    expected = [OutlineGroup("2:8", 1, False), OutlineGroup("3:5", 2, False), OutlineGroup("7:7", 2, True)]
    assert again.row_groups == expected
    assert [row[0].value for row in again.rows] == list(range(1, 10))


def test_column_groups_nest_and_round_trip(sheet, tmp_path):
    sheet.group_columns("C:E", collapsed=True)
    sheet.group_columns("B:F")
    again = reread(sheet, tmp_path)
    assert again.column_groups == [OutlineGroup("B:F", 1, False), OutlineGroup("C:E", 2, True)]
    assert shape(again.table, "column") == ". G[. G-[.h .h .h] .]"
    assert [again.column_style(c).visible for c in range(6)] == [True, True, False, False, False, True]


@pytest.mark.parametrize("address", ["1:3", "5:7", "4:9"])
def test_group_cutting_through_another_is_refused(sheet, address):
    sheet.group_rows("3:5")
    with pytest.raises(ValueError, match="cuts through the group '3:5'"):
        sheet.group_rows(address)
    assert shape(sheet.table) == "1 2 G[3 4 5] 6 7 8 9"


def test_grouping_again_folds_and_shows(sheet):
    sheet.group_rows("3:5")
    sheet.group_rows("4", collapsed=True)
    sheet.group_rows("3:5", collapsed=True)
    assert shape(sheet.table) == "1 2 G-[3h G-[4h] 5h] 6 7 8 9"
    sheet.group_rows("3:5")
    assert shape(sheet.table) == "1 2 G[3 G-[4h] 5] 6 7 8 9"


def test_ungrouping_shows_the_rows_and_keeps_the_groups_inside(sheet):
    sheet.group_rows("4:5")
    sheet.group_rows("3:6", collapsed=True)
    sheet.ungroup_rows("3:6")
    assert shape(sheet.table) == "1 2 3 G[4 5] 6 7 8 9"
    with pytest.raises(ValueError, match="no group of rows is exactly '3:6'"):
        sheet.ungroup_rows("3:6")


def test_ungrouping_columns(sheet):
    sheet.group_columns("B:C")
    sheet.ungroup_columns("B:C")
    assert sheet.column_groups == []


@pytest.mark.parametrize(
    ("method", "address", "error"),
    [
        ("group_rows", "A:B", ValueError),
        ("group_rows", "A1:B3", ValueError),
        ("group_columns", "1:2", ValueError),
        ("group_columns", "A1", ValueError),
        ("group_rows", 3, TypeError),
    ],
)
def test_address_of_something_else_is_refused(sheet, method, address, error):
    with pytest.raises(error):
        getattr(sheet, method)(address)


def test_grouping_past_the_data_grows_the_sheet(sheet):
    sheet.group_rows("11:12")
    assert shape(sheet.table) == "1 2 3 4 5 6 7 8 9 . G[. .]"
    sheet["A13"].value = 13
    assert shape(sheet.table).endswith("G[. .] 13")


def test_group_ends_within_repeated_rows(sheet, tmp_path):
    sheet.rows[8][0].cell.getparent().set(qn("table:number-rows-repeated"), "5")
    sheet = reread(sheet, tmp_path)
    sheet.group_rows("8:10")
    assert shape(sheet.table).startswith("1 2 3 4 5 6 7 G[8 9 9] 9 9")
    sheet["A10"].value = "x"
    assert [sheet[row, 0].value for row in range(8, 13)] == [9, "x", 9, 9, 9]


# What LibreOffice makes of the same edits: rows 3 to 5 grouped, or 3 and
# 4 the titles, and a row inserted before the one given, or rows deleted
@pytest.mark.parametrize(
    ("held", "edit", "expected"),
    [
        ("group", lambda s: s.insert_rows(2), "1 2 . G[3 4 5] 6 7 8 9"),
        ("group", lambda s: s.insert_rows(3), "1 2 G[3 . 4 5] 6 7 8 9"),
        ("group", lambda s: s.insert_rows(5), "1 2 G[3 4 5 .] 6 7 8 9"),
        ("folded", lambda s: s.insert_rows(3), "1 2 G-[3h .h 4h 5h] 6 7 8 9"),
        ("folded", lambda s: s.insert_rows(5), "1 2 G-[3h 4h 5h] . 6 7 8 9"),
        ("titles", lambda s: s.insert_rows(2), "1 2 . T[3 4] 5 6 7 8 9"),
        ("titles", lambda s: s.insert_rows(3), "1 2 T[3 . 4] 5 6 7 8 9"),
        ("titles", lambda s: s.insert_rows(4), "1 2 T[3 4] . 5 6 7 8 9"),
        ("group", lambda s: s.delete_rows([2, 3, 4]), "1 2 6 7 8 9"),
        ("group", lambda s: s.delete_row(2), "1 2 G[4 5] 6 7 8 9"),
        ("titles", lambda s: s.delete_row(2), "1 2 T[4] 5 6 7 8 9"),
        ("titles", lambda s: s.delete_rows([2, 3]), "1 2 5 6 7 8 9"),
    ],
)
def test_edit_keeps_rows_on_the_right_side(sheet, held, edit, expected):
    if held == "titles":
        sheet.title_rows = "3:4"
    else:
        sheet.group_rows("3:5", collapsed=held == "folded")
    edit(sheet)
    assert shape(sheet.table) == expected


@pytest.mark.parametrize(
    ("held", "col", "expected"),
    [
        ("group", 2, ". . . G[. . .] . . . ."),
        ("group", 3, ". . G[. . . .] . . . ."),
        ("group", 5, ". . G[. . . .] . . . ."),
        ("titles", 4, ". . T[. .] . . . . . ."),
        ("titles", 3, ". . T[. . .] . . . . ."),
    ],
)
def test_inserted_column_lands_on_the_right_side(sheet, held, col, expected):
    sheet.column_style(8).width = "2cm"  # every column has a definition
    if held == "titles":
        sheet.title_columns = "C:D"
    else:
        sheet.group_columns("C:E")
    sheet.insert_columns(col)
    assert shape(sheet.table, "column") == expected


def test_deleting_grouped_columns_leaves_no_empty_group(sheet):
    sheet.group_columns("C:D")
    sheet.group_columns("B:D")
    sheet.delete_column(3)
    sheet.delete_column(2)
    assert sheet.column_groups == [OutlineGroup("B:B", 1, False)]
    sheet.delete_column(1)
    assert sheet.column_groups == []


def test_row_inserted_first_is_in_no_group(sheet):
    sheet.group_rows("1:2")
    sheet.group_rows("1:4")
    sheet.insert_rows(0)
    assert shape(sheet.table) == ". G[G[1 2] 3 4] 5 6 7 8 9"


def test_titles_round_trip_and_move(sheet, tmp_path):
    sheet.title_rows = "1:2"
    sheet.title_columns = "A"
    again = reread(sheet, tmp_path)
    assert (again.title_rows, again.title_columns) == ("1:2", "A:A")
    again.title_rows = "2:3"
    assert shape(again.table) == "1 T[2 3] 4 5 6 7 8 9"
    again.title_rows = again.title_columns = None
    assert (again.title_rows, again.title_columns) == (None, None)


@pytest.mark.parametrize("titles_first", [True, False])
def test_group_through_titles_cuts_them_in_two(sheet, titles_first):
    if titles_first:
        sheet.title_rows = "3:4"
        sheet.group_rows("4:6")
    else:
        sheet.group_rows("4:6")
        sheet.title_rows = "3:4"
    assert shape(sheet.table) == "1 2 T[3] G[T[4] 5 6] 7 8 9"
    assert sheet.title_rows == "3:4"


def test_group_of_exactly_the_titles_is_around_them(sheet):
    sheet.title_rows = "2:3"
    sheet.group_rows("2:3")
    assert shape(sheet.table) == "1 G[T[2 3]] 4 5 6 7 8 9"


def test_group_inside_the_titles_cuts_them_in_three(sheet):
    sheet.title_rows = "2:6"
    sheet.group_rows("3:4")
    assert shape(sheet.table) == "1 T[2] G[T[3 4]] T[5 6] 7 8 9"


@pytest.mark.parametrize("seed", range(20))
def test_random_groups_and_edits_keep_every_row_in_order(sheet, tmp_path, seed):
    """Whatever the groups, the grid and the file hold the same rows, and the
    groups are where a list of intervals moved the same way has them."""
    draw = random.Random(seed)
    for _ in range(6):
        first = draw.randint(1, 9)
        try:
            sheet.group_rows(f"{first}:{draw.randint(first, 9)}", collapsed=draw.random() < 0.3)
        except ValueError:
            continue
    if draw.random() < 0.5:
        sheet.title_rows = "2:3"
    rows = [row[0].value for row in sheet.rows]
    for _ in range(6):
        at = draw.randrange(sheet.n_rows)
        if draw.random() < 0.5:
            sheet.insert_rows(at)
            rows.insert(at, None)
        else:
            sheet.delete_row(at)
            del rows[at]
        assert [row[0].value for row in sheet.rows] == rows
    again = reread(sheet, tmp_path)
    grown = [again[row, 0].value for row in range(len(rows))]
    assert grown == rows
    assert again.row_groups == sheet.row_groups
    assert "[]" not in shape(again.table)
    sheet.group_rows("1:20")
    for group in sheet.row_groups:
        sheet.ungroup_rows(group.address)
    assert (sheet.row_groups, all(sheet.row_style(row).visible for row in range(20))) == ([], True)


@pytest.mark.parametrize("of", ["row_style", "column_style"])
def test_hidden_row_or_column_is_hidden_alone(sheet, tmp_path, of):
    getattr(sheet, of)(3).visible = False
    again = reread(sheet, tmp_path)
    assert [getattr(again, of)(i).visible for i in range(6)] == [True, True, True, False, True, True]
    getattr(again, of)(3).visible = True
    assert getattr(again, of)(3).visible is True


def test_row_hidden_by_a_filter_is_not_visible(sheet):
    sheet.rows[2][0].cell.getparent().set(VISIBILITY, "filter")
    assert sheet.row_style(2).visible is False


@requires_soffice
def test_libreoffice_reads_groups_titles_and_hidden_rows(sheet, tmp_path, libreoffice_export):
    sheet.title_rows = "1:2"
    sheet.group_rows("3:5", collapsed=True)
    sheet.group_rows("7:8")
    sheet.group_columns("B:C")
    sheet.row_style(8).visible = False
    sheet.reader.save(tmp_path / "a.ods")
    tree = parse(libreoffice_export(tmp_path / "a.ods").read_bytes()).getroot()
    table = next(tree.iter(qn("table:table")))
    assert shape(table).startswith("T[1 2] G-[3h 4h 5h] 6 G[7 8] 9h")
    assert shape(table, "column").startswith(". G[. .] .")


def test_group_in_a_group_of_the_same_rows_goes_first(sheet):
    """LibreOffice nests a second group in one of the same rows."""
    sheet.group_rows("3:5")
    outer = next(sheet.table.iter(qn("table:table-row-group")))
    inner = new("table:table-row-group")
    for row in list(outer):
        inner.append(row)
    outer.append(inner)
    sheet.group_rows("3:5", collapsed=True)
    assert shape(sheet.table) == "1 2 G[G-[3h 4h 5h]] 6 7 8 9"
    sheet.ungroup_rows("3:5")
    assert shape(sheet.table) == "1 2 G[3 4 5] 6 7 8 9"
    assert sheet.row_groups[0].collapsed is False


def test_unfolding_leaves_the_rows_a_filter_hides(sheet):
    sheet.group_rows("2:4", collapsed=True)
    sheet.rows[2][0].cell.getparent().set(VISIBILITY, "filter")
    sheet.group_rows("2:4")
    assert [sheet.row_style(row).visible for row in range(1, 4)] == [True, False, True]


def test_group_takes_its_columns_out_of_a_definition_of_many(sheet):
    definitions = list(sheet.table.iter(qn("table:table-column")))
    for definition in definitions[1:]:
        sheet.table.remove(definition)
    definitions[0].set(qn("table:number-columns-repeated"), "9")
    sheet.group_columns("C:D")
    assert shape(sheet.table, "column") == ". . G[. .] . . . . ."
