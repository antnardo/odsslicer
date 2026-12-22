"""Sheet protection: `Sheet.protect`, `unprotect`, `protection`."""

import pytest

from conftest import ods_with_sheet
from odsslicer import ODSReader, SheetProtection
from odsslicer.xmltree import attributes, child, qn

SELECT = {"select_protected", "select_unprotected"}
CELL = "<table:table-row><table:table-cell/></table:table-row>"


@pytest.fixture()
def sheet():
    return ODSReader.new("Data").sheet("Data")


def test_sheet_is_not_protected_unless_it_says_so(sheet):
    assert sheet.protection is None


# what LibreOffice 26.8 writes for these passwords
@pytest.mark.parametrize(
    ("password", "key"),
    [("secret", "mt4HJVdyhJJ1JjJu9CQfZkGsOU8="), ("é", "KctEtvumlo5YpwiKEm/txEX3ZkU=")],
)
def test_password_is_digested_as_libreoffice_does(sheet, password, key):
    sheet.protect(password)
    assert sheet.table.get(qn("table:protection-key")) == key
    assert sheet.protection == SheetProtection(has_password=True, allowed=frozenset(SELECT))


@pytest.mark.parametrize("password", [None, ""])
def test_protection_without_password_writes_no_digest(sheet, password):
    sheet.protect(password)
    assert sheet.table.get(qn("table:protection-key")) is None
    assert not sheet.protection.has_password


@pytest.mark.parametrize("allow", [(), {"insert_rows", "autofilter"}, SELECT | {"pivot", "delete_columns"}])
def test_what_is_allowed_round_trips(sheet, tmp_path, allow):
    sheet.protect(allow=allow)
    sheet.reader.save(tmp_path / "a.ods")
    saved = ODSReader(tmp_path / "a.ods").sheet("Data")
    assert saved.protection == SheetProtection(has_password=False, allowed=frozenset(allow))


def test_protecting_again_replaces_password_and_actions(sheet):
    sheet.protect("secret", allow=["insert_rows"])
    sheet.protect()
    assert sheet.protection == SheetProtection(has_password=False, allowed=frozenset(SELECT))


def test_unprotecting_leaves_the_sheet_as_it_was(sheet):
    before = attributes(sheet.table), len(sheet.table)
    sheet.protect("secret")
    sheet.unprotect()
    assert (attributes(sheet.table), len(sheet.table)) == before
    assert sheet.protection is None


def test_protection_with_no_detail_allows_selecting(tmp_path):
    ods_with_sheet(tmp_path / "a.ods", CELL, table_protected="true")
    assert ODSReader(tmp_path / "a.ods").sheets[0].protection.allowed == SELECT


def test_detail_in_odfs_own_namespace_is_read_and_removed(tmp_path):
    ods_with_sheet(
        tmp_path / "a.ods",
        f'<table:table-protection table:insert-rows="true" table:select-protected-cells="false"/>{CELL}',
        table_protected="true",
    )
    sheet = ODSReader(tmp_path / "a.ods").sheets[0]
    assert sheet.protection.allowed == {"insert_rows"}
    sheet.unprotect()
    assert child(sheet.table, "table:table-protection") is None


def test_protected_sheet_is_still_written_to(sheet):
    sheet.protect("secret")
    sheet["A1"].value = 3
    sheet.insert_rows(0, 1)
    assert sheet["A2"].value == 3
    assert sheet.protection.has_password


def test_unknown_action_is_refused_and_changes_nothing(sheet):
    with pytest.raises(ValueError, match="format_cells"):
        sheet.protect(allow=["format_cells"])
    assert sheet.protection is None


def test_actions_given_as_one_text_are_refused(sheet):
    with pytest.raises(TypeError, match="collection of actions"):
        sheet.protect(allow="insert_rows")
