"""Frozen panes, and what `settings.xml` says of a sheet."""

import zipfile

import pytest

from odsslicer import ODSReader
from odsslicer.xmltree import clone, qn

MANIFEST = "META-INF/manifest.xml"


@pytest.fixture()
def reader():
    reader = ODSReader.new("Data")
    reader.add_sheet("Other")
    return reader


@pytest.fixture()
def bare(tmp_path, reader):
    """A document with no `settings.xml`, as Excel writes them."""
    reader.save(tmp_path / "full.ods")
    with zipfile.ZipFile(tmp_path / "full.ods") as src, zipfile.ZipFile(tmp_path / "bare.ods", "w") as dst:
        for item in src.infolist():
            data = src.read(item)
            if item.filename == MANIFEST:
                data = b"\n".join(line for line in data.split(b"\n") if b'"settings.xml"' not in line)
            if item.filename != "settings.xml":
                dst.writestr(item, data)
    return tmp_path / "bare.ods"


def items(reader, sheet):
    entry = next(
        e for e in reader.settings_data.iter(qn("config:config-item-map-entry")) if named(e) == sheet
    )
    return {named(item): item.text for item in entry}


def named(element):
    return element.get(qn("config:name"))


@pytest.mark.parametrize("address", ["B2", "A3", "D1", "AA100"])
def test_frozen_panes_round_trip(reader, tmp_path, address):
    reader.sheet("Data").freeze_panes = address
    reader.save(tmp_path / "a.ods")
    saved = ODSReader(tmp_path / "a.ods")
    assert (saved.sheet("Data").freeze_panes, saved.sheet("Other").freeze_panes) == (address, None)


@pytest.mark.parametrize("address", [None, "A1"])
def test_nothing_frozen_undoes_it(reader, address):
    sheet = reader.sheet("Data")
    sheet.freeze_panes = "B2"
    sheet.freeze_panes = address
    assert sheet.freeze_panes is None
    assert items(reader, "Data")["HorizontalSplitMode"] == "0"


@pytest.mark.parametrize(
    ("address", "expected"), [("C2", ("2", "2", "3", "2", "1")), ("A4", ("0", "2", "2", "0", "3"))]
)
def test_panes_are_written_as_libreoffice_does(reader, address, expected):
    reader.sheet("Data").freeze_panes = address
    names = (
        "HorizontalSplitMode",
        "VerticalSplitMode",
        "ActiveSplitRange",
        "PositionRight",
        "PositionBottom",
    )
    assert tuple(items(reader, "Data")[name] for name in names) == expected


def test_window_merely_split_is_not_frozen(reader):
    sheet = reader.sheet("Data")
    sheet.freeze_panes = "B2"
    for item in reader.settings_data.iter(qn("config:config-item")):
        if named(item).endswith("SplitMode"):
            item.text = "1"
    assert sheet.freeze_panes is None


def test_reading_or_setting_what_is_there_leaves_the_settings_as_they_were(reader, tmp_path):
    reader.sheet("Data").freeze_panes = "B2"
    reader.save(tmp_path / "a.ods")
    again = ODSReader(tmp_path / "a.ods")
    again.sheet("Data").freeze_panes = again.sheet("Data").freeze_panes
    again.rename_sheet("Other", "Third")  # nothing is said of it
    assert "settings.xml" not in again._package.touched


def test_document_without_settings_gets_them_and_lists_them(bare, tmp_path):
    reader = ODSReader(bare)
    assert reader.sheet("Data").freeze_panes is None
    reader.sheet("Data").freeze_panes = "B2"
    reader.save(tmp_path / "a.ods")
    assert ODSReader(tmp_path / "a.ods").sheet("Data").freeze_panes == "B2"
    with zipfile.ZipFile(tmp_path / "a.ods") as package:
        assert package.read(MANIFEST).count(b'full-path="settings.xml"') == 1
        assert b'xmlns:ooo="http://openoffice.org/2004/office"' in package.read("settings.xml")


def test_document_without_settings_keeps_doing_without(bare, tmp_path):
    reader = ODSReader(bare)
    reader.rename_sheet("Data", "Marks")
    reader.save(tmp_path / "a.ods")
    with zipfile.ZipFile(tmp_path / "a.ods") as package:
        assert "settings.xml" not in package.namelist()


def test_panes_follow_a_renamed_sheet(reader):
    reader.sheet("Data").freeze_panes = "B2"
    reader.rename_sheet("Data", "Marks")
    assert reader.sheet("Marks").freeze_panes == "B2"


def test_sheet_the_document_opens_on_is_renamed_and_forgotten(reader):
    reader.sheet("Data").freeze_panes = "B2"
    active = next(i for i in reader.settings_data.iter(qn("config:config-item")) if named(i) == "ActiveTable")
    active.text = "Data"
    reader.rename_sheet("Data", "Marks")
    assert active.text == "Marks"
    reader.delete_sheet("Marks")
    assert active.getparent() is None


def test_panes_of_a_deleted_sheet_are_not_the_next_ones(reader):
    reader.sheet("Data").freeze_panes = "B2"
    reader.delete_sheet("Data")
    reader.add_sheet("Data")
    assert reader.sheet("Data").freeze_panes is None


def test_every_view_is_frozen(reader):
    reader.sheet("Data").freeze_panes = "B2"
    views = next(
        v for v in reader.settings_data.iter(qn("config:config-item-map-indexed")) if named(v) == "Views"
    )
    views.append(clone(views[0]))
    reader.sheet("Data").freeze_panes = "A5"
    positions = [
        i.text
        for e in views.iter(qn("config:config-item-map-entry"))
        if named(e) == "Data"
        for i in e
        if named(i) == "VerticalSplitPosition"
    ]
    assert positions == ["4", "4"]


@pytest.mark.parametrize(("value", "error"), [(3, TypeError), ("A1:B2", ValueError)])
def test_anything_but_one_cell_is_refused(reader, value, error):
    with pytest.raises(error, match="freeze_panes"):
        reader.sheet("Data").freeze_panes = value


@pytest.mark.parametrize("edit", ["rename", "delete"])
@pytest.mark.parametrize("said", ["Tables", "ActiveTable"])
def test_sheet_named_once_in_the_settings_is_followed_there(reader, tmp_path, edit, said):
    reader.sheet("Other").freeze_panes = "B2"
    settings = reader.settings_data.getroot()
    for element in list(settings.iter(qn("config:config-item"), qn("config:config-item-map-named"))):
        if named(element) in ("Tables", "ScriptConfiguration", "ActiveTable") and named(element) != said:
            element.getparent().remove(element)
    for item in settings.iter(qn("config:config-item")):
        if named(item) == "ActiveTable":
            item.text = "Other"
    reader.save(tmp_path / "a.ods")
    again = ODSReader(tmp_path / "a.ods")
    if edit == "rename":
        again.rename_sheet("Other", "New")
    else:
        again.delete_sheet("Other")
    again.save(tmp_path / "b.ods")
    with zipfile.ZipFile(tmp_path / "b.ods") as package:
        settings = package.read("settings.xml").decode()
    assert ">Other<" not in settings and '"Other"' not in settings
    assert (">New<" in settings or '"New"' in settings) is (edit == "rename")
