# Changelog

All notable changes to `odsslicer` are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/), and the project follows
[Semantic Versioning](https://semver.org/): from 1.0 on, a breaking change waits for a new major
version (until 1.0, the API could change between minor versions).

## [Unreleased]

## [1.1.1] — 2026-12-31

### Fixed

- `delete_sheet` and `move_sheet` take a time proportional to the size of the sheet, where they took
  the square of it: 0.1 s instead of 4 s for 8,000 rows of 7 cells, and the file written is the same.
  The cause is in lxml, up to 6.2 at least, whose cache of namespaces misses every time when a large
  element is taken out of its document; emptying a sheet with `delete_rows` before deleting it is no
  longer worth it.

## [1.1.0] — 2026-12-22

### Added

- **Everything that names cells follows a structural edit**, where only formulas and charts did:
  inserting or deleting rows and columns, and renaming a sheet, now rewrite named ranges and
  expressions, conditional formats, validations, database ranges with their filters, sorts and
  subtotals - column numbers included -, pivot tables, print ranges, and scenarios, label ranges,
  consolidations, sparklines and form controls. The same edits were made by LibreOffice and
  compared; DOCS.md, "References follow structural edits", says what becomes of a range deleted
  whole.
- **Data validation and drop-down lists**: `Cell.validation` reads what a cell lets one type, and
  `sheet["B2:B40"].validation = Validation("list", choices=["yes", "no"])` writes it - lists, bounds
  on numbers, dates, times and lengths, formulas, with their help and error messages. `Validation` is
  exported from `odsslicer`.
- **Autofilters**: `sheet.autofilter` reads the range whose header row shows filter buttons, puts them
  on another, or takes them off, showing the rows the filter hid.
- **Sheet protection**: `sheet.protect(password, allow=...)`, `sheet.unprotect()`, and
  `sheet.protection`, a `SheetProtection`. The password is digested as LibreOffice does.
- **Frozen rows and columns**: `sheet.freeze_panes` is the first cell that scrolls, `"B2"` freezing
  the first row and the first column; `None` freezes nothing.
- **Charts**: `sheet.create_chart("A1:C13", "E1", kind="line", title=...)` draws a range as columns,
  bars, lines, areas, a pie or a scatter chart, whose ranges then follow the cells.
- **Rich text**: `cell.runs` reads and writes a cell's text in pieces, `TextRun`s - a word in bold, in
  color, raised, a link on part of the text. `.value` and `.text` stay the plain text.
- **Groups of rows and columns**: `sheet.group_rows("3:8", collapsed=True)`, `ungroup_rows`,
  `row_groups` - a list of `OutlineGroup` - and the same for columns; `sheet.title_rows` and
  `sheet.title_columns`, printed again on every page.
- **Page layout and printing**: `sheet.page`, a `PageStyle` - paper, orientation, margins, scale or
  number of pages to fit, centering, grid, headings, first page number, `header` and `footer` with
  `{page}`-like fields (`HeaderFooter`); `sheet.print_ranges`; `page_break` on a row's or a column's
  style. A sheet gets a page style of its own on the first write.

### Changed

- A value written to `visible` of a row or a column now takes effect: see "Fixed".
- **A number's displayed text has the separators of its locale**: the one its format names, else the
  document's, as dates already did. `.text` of a number just written with a format, and no other cell
  to take example from, reads `1 234,50 €` in a French document, with no-break spaces, where it read
  `1,234.50 €`. `.value` is what it was.
- **`Sheet.copy` and `Sheet.sort` take rich text and links along**, where they kept the plain text.
- **`Sheet.copy` takes a cell's validation along**, as a spreadsheet's copy-paste does, and leaves
  none where the source has none: a row copied down keeps its drop-down lists.
- **`delete_sheet` removes what was laid on the sheet**: its filters and other database ranges,
  the pivot tables showing there, the validations no other sheet uses. They stayed in the file,
  pointing at a sheet that was gone. What reads the sheet from elsewhere is still left as it is.
- A range over several sheets (`$Jan.A1:$Mar.B9`) is left alone by a structural edit: one of its
  ends used to move without the other.

### Fixed

- **`row_style(r).visible` and `column_style(c).visible` hide the row or the column**: they were read
  and written in its style, where no spreadsheet looks, so that a "hidden" row showed, and one
  hidden in LibreOffice, by hand or by a filter, read as visible.
- **A row or column inserted next to a group or to the print titles lands on the side LibreOffice puts
  it**: in a group when right after it, out of it when before, never in the titles from either end.
  Data written below a group no longer joins it, and a group deleted whole leaves no empty element.
- **`cell.style.strikethrough` reads what LibreOffice writes**: a line through given by its type alone
  read `False`.
- **A link on a formatted text shows in LibreOffice**: `cell.hyperlink = url` put the formatting inside
  the link, of which LibreOffice Calc shows nothing; and a link inside a formatted text is now read.
- **A sheet keeps its page layout when its style is written to**: setting `sheet.style.tab_color` or
  `.visible` lost the page style the sheet printed with.
- **A renamed sheet keeps its view**: its frozen panes, its zoom, and whether the document opens on
  it. `settings.xml` went on naming the old one. A deleted sheet's are forgotten.
- **A part the package did not have is listed in its manifest** once written: `styles.xml` or
  `meta.xml`, missing from a document and edited, was in the file but not declared there.
- **References to whole columns and rows follow**: `$Data.C:.C`, as LibreOffice writes `Data.C:C`,
  kept its letter when a column was inserted before it, and `fill_formula` did not shift it.
- **A chart of a sheet whose name holds a space follows**: its ranges were cut at the space, and
  stayed as they were.
- **A range to the last row stays within the sheet**: inserting a row turned `C1:C1048576` into
  `C1:C1048577`, which no spreadsheet reads.
- **Text in brackets inside a string is no reference**: an edit rewrote the `[.A5]` of
  `="[.A5]"`.

## [1.0.2] — 2026-11-14

### Fixed

- **Every column of a sheet's grid has a style to write to** (#28): `column_style(j)` returned
  `None` for every column but the first of a sheet made by `ODSReader.new()` or `add_sheet()`, even
  once written to, since a new sheet declares a single `<table:table-column>` and writing a cell
  grows the rows alone - a report written from scratch could not size its columns. A column of the
  grid with no definition now reads the default style, and writing to it declares it, with the
  columns before it left unstyled; the new definition stays out of the print titles' group.

## [1.0.1] — 2026-10-18

### Fixed

- **A sheet is indexed by any integer, as numpy is**: `sheet[np.int64(2), 0]`, `sheet[0, Column.B]`
  for an `IntEnum`, anything `operator.index` takes, where only a plain `int` was accepted and the
  rest raised `ValueError` - a loop over `np.arange(n)` could not read a sheet. `True` and `False`
  are still refused: they are not positions. Reading one cell by plain ints is also a little
  faster, decided first.
- **A selection of several cells read as one says what to do instead**: `.value` and `.cell` on
  it raise `TypeError` naming `.to_list()` and `.to_numpy()`, and `to_vector()` on more than one
  column raises `ValueError`, where both failed on a bare `assert`.

## [1.0.0] — 2026-10-18

odsslicer 1.0 reads and writes every part of the package with lxml alone: BeautifulSoup is gone.
It also settles the public API before freezing it: one place to import it from, `odsslicer`;
no duplicate accessors on `Sheet`; flags and a pivot table's fields passed by name; a new number
format described by one `NumberFormatSpec`; `Sheet.name` read from the document, renamed through
`rename_sheet` alone. What indexing a sheet, `Cell`,
`CellStyle`, values, styles and formulas do is unchanged. What breaks is the access to the XML
underneath and those few names; DOCS.md, section 15, gives the 1.0 equivalent of each 0.x line
("Upgrading from 0.x"). From 1.0 on, a breaking change waits for the next major version.

### Added

- **`find_libreoffice()`, `libreoffice_command(profile)` and `libreoffice_environment()`**: how
  `recalculate()` starts LibreOffice, for code that runs it for something else - the executable,
  the headless command on a profile of its own, and the environment without the caller's Python
  in it. Code outside odsslicer called the private `_find_libreoffice` and
  `_path_without_foreign_pythons` for that. `recalculate()` uses them itself (DOCS.md, "Running
  LibreOffice yourself").

### Removed

- **BeautifulSoup is no longer a dependency**; `lxml` 5.0 or later is. Code that imports `bs4`
  itself has to depend on it.
- **`Sheet`'s duplicate accessors**: `get_row`, `get_rows`, `get_cell`, `get_cells`,
  `get_row_slice`, `get_col`, `get_cols`, `empty_row` and `empty_col` - `sheet[i, j]`,
  `sheet[i]`, `sheet[0:3, 1:4]`, `sheet[:, j]` return the same cells - and `Sheet.address`,
  `Sheet.string_address` and `Sheet.string_to_col`: index the sheet with the address, and use the
  functions `odsslicer.string_address` and `odsslicer.string_to_col`.
- **`Cell.attrs` and `Sheet.attrs`**, deprecated in 0.16.0: `cell.style_name`, `cell.style`,
  `cell.formula`, `sheet.name` and `sheet.style` say what they were used for.
- **`odsslicer.classes` is removed**, the compatibility module left from the time the package was
  one file: everything public is imported from `odsslicer`, which now exports `Sheet`, `Cell`,
  `ArrayValues`, `string_address` and `string_to_col` too. The internals it re-exported are no
  longer public: `EMPTY_CELL_BS` (the element a position past the sheet reads from), `TAG_CELL`,
  `RE_STRING_CELL`, `MAX_REPEAT_ROWS` and `MAX_REPEAT_COLS`.
- **`MAX_ROWS_PER_SHEET`, `MAX_COLS_PER_SHEET`, `MAX_CELLS_PER_SHEET`, `MAX_CHARS_PER_CELL` and
  `MAX_SHEETS`**, which `odsslicer.classes` re-exported and nothing used: LibreOffice's limits,
  which odsslicer never checked.

### Changed

- **Flags are keyword-only**, and so is every parameter after one: `ODSReader(path, *, verbose)`,
  `ODSReader.new(sheet_name, *, verbose)`, `save(path, *, recalculate, timeout, update_links)`,
  `export_content_xml(*, pretty)`, `Sheet.sort(source, by, *, ascending)`,
  `NumberFormatSpec(family, decimal_places, *, grouping, ...)`,
  `recalculate(path, timeout, *, update_links)` and `Sheet(table, *, verbose, reader)`. A `True`
  passed by position now raises `TypeError`; ruff's `FBT` rules keep it that way.
- **`NumberFormat.create(reader, spec)` takes a `NumberFormatSpec`** in place of its nine
  parameters: `NumberFormatSpec`, new and exported, is the format's description - `family`,
  `decimal_places`, then by name `grouping`, `min_integer_digits`, `currency_symbol`,
  `components`, `font_color`, `elapsed` - immutable, checked when it is made (`ValueError` for a
  currency without its symbol, a date without components), and reusable. `components` may be
  given as a list and is kept as a tuple. The 0.x call raises `TypeError`, and
  `NumberFormat.create(reader, "number")` says what to write instead:
  `NumberFormat.create(reader, NumberFormatSpec("number"))`.
- **`Sheet.create_pivot_table(source, target, *, rows, columns, values, name)`**: the fields
  and the name are keyword-only. `create_pivot_table("A1:C5", "E1", ["Category"], None,
  {"Amount": "sum"})` raises `TypeError`; write `rows=["Category"], values={"Amount": "sum"}`.
- **`Sheet.name` is a read-only property** reading the sheet's `table:name`, where it was an
  attribute copied on loading that `ODSReader.rename_sheet` updated. `sheet.name = "New"`, which
  renamed the object and not the file, raises `AttributeError` saying to call
  `reader.rename_sheet(old, new)`.
- **The escape hatches to the XML are lxml trees and elements**: `reader.data`,
  `reader.styles_data`, `reader.meta_data` and `reader.settings_data` are
  `lxml.etree._ElementTree`s, `reader.tables` a list of elements, `sheet.table` and `cell.cell`
  elements. Search them with lxml (`iter`, `iterchildren`, `find`, `xpath`), names spelled by
  namespace URI: `cell.cell.get(xmltree.qn("table:formula"))`,
  `settings_data.getroot().iter(xmltree.qn("config:config-item"))`. An element taken out of the
  document - a cell of a deleted sheet - stays readable, where bs4 emptied it. `settings_data`
  is still parsed only when asked for, and `save()` still copies `settings.xml` and
  `styles.xml` byte for byte unless odsslicer wrote to them.
- **A malformed part raises `MalformedDocumentError`** (new, a `ValueError`, exported next to
  `EncryptedDocumentError`), naming the part, rather than reading a repaired guess that `save()`
  would write back - a truncated `content.xml` read with cells missing. `content.xml`,
  `styles.xml` and `meta.xml` raise when the document is opened, `settings.xml` when
  `settings_data` is first read, a chart's part at the first structural edit (rows or columns
  inserted or deleted, a sheet renamed), before the edit changes anything. None of 500 real files
  needs the repair.
- **An element is known by its namespace and local name, not its local name alone.** An element
  of another namespace sharing its local name with a row, a group of rows or columns, a column or
  a covered cell was taken for one: a `<x:table-row>` a file holds among its rows read as a row of
  the sheet. LibreOffice skips such an element, and odsslicer now does too. None of 2,112 real
  files and 611 of LibreOffice's test files holds one. The parts of a number format are read by
  namespace too: `<number:text>` and LibreOffice's `<loext:text>`, which it writes next to a fill
  character and shows as text, are its text, and the displayed text inferred on write keeps both;
  an element of another namespace is no part of the format.
- **A formula is written with the prefix the document binds to OpenFormula** (`of:=` in every
  file LibreOffice writes), and a document that binds it to none gets `of` declared on the root
  of `content.xml`: `of:=...` went in with no declaration, which only LibreOffice's leniency
  made work.
- **`content.xml`, and a chart's part a structural edit rewrites, are written in other bytes, in
  the same canonical form** (C14N): under the XML declaration they were read with, `&apos;` and
  `&quot;` written out as characters, an empty element as `<x/>`, and without the namespace
  declaration bs4 repeated on an element it created where the document had no element of that
  name yet. `export_content_xml(pretty=True)` indents with lxml.
- **`CellStyle.cell_properties` and `text_properties` keep their keys** as the specification
  prefixes them (`"fo:background-color"`) whatever prefix the file binds; an attribute of a
  namespace the specification does not name, LibreOffice's `officeooo:rsid`, keeps the file's
  prefix, as it did.

### Fixed

- **A string cell's `office:string-value` is read, and dropped when the cell is written.** ODF
  lets a string cell carry its value in that attribute rather than in its paragraphs - a formula's
  cached result, mostly - and LibreOffice shows the attribute over the paragraphs whenever it
  does not recalculate. odsslicer read the paragraphs only, and writing a value or a formula left
  the attribute in place: LibreOffice went on showing the old value over the new one. Found on a
  pseudonymized gradebook whose cells read the pseudonym in odsslicer and the real name in
  LibreOffice; a class list holds 18 formulas whose cached string disagrees with their paragraph.
  `cell.value` and `cell.text` now give the attribute, and writing a value or a formula removes
  it. A formula's error keeps reading as its paragraph (`Err:540`): ODF has no error type, and
  LibreOffice writes one as an empty string value marked `calcext:value-type="error"`.
- **Two views of one style no longer disagree.** `CellStyle` resolved every property when it was
  made and kept a copy, which each setter updated after writing the XML: `a = cell.style;
  b = cell.style; b.bold = True` left `a.bold` at `False`, and `a` kept naming the style the
  cell had before `b` forked it its own. Each property is now read from the XML when asked for,
  declared once - its element, its attribute, how it reads and how it writes - so a view reads
  what any other wrote, the style the cell shows with now, and a conditional number format
  against the cell's value now. `RowStyle`, `ColumnStyle` and `TableStyle` copied theirs the
  same way, and read their row's, column's or sheet's current style too.
- **`Sheet.stylename` names the sheet's style as it is now**: it was a copy taken on loading,
  which a write through `sheet.style` (`.tab_color`, `.visible`) left naming the style the sheet
  had before. It reads the sheet's element, as `Sheet.size` reads the grid's extent; neither can
  be assigned any more.
- **A value no cell can hold raises before the cell changes**: `cell.value = [1, 2]` raised
  `TypeError` once the cell had lost its value attributes, and a cell past the sheet had grown
  it.
- **A malformed address raises `ValueError` saying what is wrong**: `sheet["A0"]` read the cell in
  column A of the last row, `sheet["0"]` the last row, `sheet["A:B1"]` columns A and B, `sheet["1:B2"]` rows 1 and 2, and `sheet["A1:B"]` raised
  `TypeError`; an address that was none of the accepted forms raised `ValueError` without a
  message.
- **A document binding the ODF namespaces to other prefixes reads like any other** - a `table`
  namespace written `tab:` read as a document with no sheet - and what odsslicer writes into it
  takes its prefixes. A chart part binding the chart, table or office namespace to other prefixes
  follows structural edits, where it was left as it was. No file among 492 sampled does it;
  LibreOffice reads such a file as it reads the original.
- **A line break in an attribute survives a save.** LibreOffice writes one as `&#x0a;` - in a
  formula written over several lines, in the text a formula computed (`office:string-value`) -
  and BeautifulSoup wrote it back as a raw line break, which every XML parser reads as a space:
  each save turned `of:=1&#xA;+&#xA;2` into `of:=1 + 2`. A carriage return written `&#x0d;`, in
  an attribute or in a cell's text, went the same way. Found on 5 of the author's files and 4 of
  LibreOffice's own test files (`tdf76310.ods` among them, the bug report about formulas with
  line breaks), by comparing the saved `content.xml` with the original's in canonical form.
- **A part past libxml2's size limit is read**: LibreOffice's `tdf136551.ods`, well formed, holds
  an attribute of 10.9 MB.

### Performance

No operation is slower than with 0.16.1, and most are several times faster (DOCS.md, section
12, measured on the same machine, interleaved). At 100,000 rows × 5 columns:

- **opening** takes 0.21 s instead of 8.0 s: parsing is lxml's, in C, where BeautifulSoup built
  a Python object for every element;
- **loading the sheet** 1.06 s instead of 1.72 s, and opening then loading, in a fresh process,
  1.27 s instead of 7.6 s, with a peak memory of 0.85 GB instead of 1.38 GB. Loading builds one
  `Cell` per position, and decides what the grid leaves out on the elements, without one; the
  positions a repeated cell stands for are copies of its first reading;
- **saving** 0.33 s instead of 3.4 s, a full read (`to_numpy`) 72 ms instead of 0.35 s, writing
  1,000 cells 33 ms instead of 0.34 s, sorting 1,000 rows 58 ms instead of 0.41 s, copying a
  1,000 × 2 block 1.2 s instead of 3.5 s, generating and saving the workbook 8.9 s instead of
  22 s. Deleting rows is 5 to 10 % faster: its cost is the pass over every formula.

`NotesReference.ods`, a real gradebook, opens and loads its three sheets in 9 ms instead of 46.
Every edit that places many elements at once (writing past the data, inserting rows or columns,
writing into a run of repeated rows) places them next to a known element, never by index, which
lxml walks to: more than twice as fast as 0.16.1 at 20,000 rows.

## [0.16.1] — 2026-10-17

### Fixed

- **Deleting a row no longer deletes a chart or a shape anchored in it past the grid's columns.**
  LibreOffice writes a chart there when the data stops short of it, in the cells a row element
  keeps beyond the grid. The rescue of [#24](https://github.com/antnardo/odsslicer/issues/24),
  which moves a drawing into the cell taking its place, only walked the grid's columns, so such a
  chart went with its row. It now stays at its address in the row that takes the deleted one's
  place, as LibreOffice reads it. Found on LibreOffice's own test file `ser_labels.ods`.
- **Two structural edits in a row no longer raise `TypeError` when the second deletes a
  drawing.** The first one cached the elements recording the cells a drawing ends in; the second
  deleted one with its row, and remapping what was left of it failed. Present since 0.14.

## [0.16.0] — 2026-10-17

### Added

- **`Cell.style_name`**: the name of a cell's own style (`"ce9"`), or `None` for a cell that has
  none and shows with its column's default. It is what `cell.attrs.get("table:style-name")`
  read, the one common use of `attrs`.

### Deprecated

- **`Cell.attrs` and `Sheet.attrs` go in 1.0**, with BeautifulSoup: use `cell.style_name`,
  `cell.style` and the sheet's properties instead. They still work until then. DOCS.md, section
  15, lists everything 1.0 changes: the XML escape hatches (`reader.data`, `cell.cell`...)
  become lxml elements, a malformed document raises `MalformedDocumentError`, a document with
  other prefixes reads, and lxml 5.0 is required.

### Fixed

- **A table held in a cell's frame is no longer read as a sheet, nor its cells as the row's.** A
  text box anchored in a cell can hold a table of its own: odsslicer found it among the sheets,
  and counted its cells as columns of the row it stands in, where LibreOffice shows neither. The
  sheets are now the tables directly under `office:spreadsheet`, the rows those of the sheet and
  its row groups, the cells the children of their row. None of 500 real files holds such a table:
  nothing changes in reading them.
- **Rewriting the text of a note set as a bulleted list no longer leaves the list behind**, empty
  items and all, and giving such a note an author puts it before the list rather than inside it.
  Its text still reads as its items, as LibreOffice shows them.

## [0.15.1] — 2026-10-12

### Changed

- **Loading a sheet formatted far past its data no longer builds the cells it leaves out.**
  LibreOffice writes empty cells as far as the last formatted column, and the trailing columns
  empty in every row were left out of the grid only once a `Cell` had been built for each of
  their positions: a sheet holding 58 columns of data but formatted to its 1,021st, like the
  `Notes` sheet of a gradebook, built 150,000 cells to keep 8,500. Which columns are left out is
  now decided on the row elements, before any cell is built; the grid and the file are the same
  as before. Opening and loading the three sheets of such a workbook drops from 1.67 s to 0.12 s.
- **A cell's paragraphs and note are found without a BeautifulSoup search.** `find_all` builds a
  filter object on every call, and on the paths that run once per cell that construction cost
  more than the walk: a plain loop over the cell's children replaces it. A long, narrow sheet
  loads about 8 % faster (10,000 rows × 5 columns: 1.75 s to 1.60 s).

## [0.15.0] — 2026-10-04

### Fixed

- **A password-protected document is refused when opened, rather than read as empty and
  destroyed on save.** Its parts are stored encrypted, and the parser recovers from ciphertext as
  from any broken markup: `ODSReader` opened LibreOffice's own `passwordOld.ods` without an error
  and with no sheets, and `save()` — over the source file, by default — wrote a `content.xml`
  holding the XML declaration alone (39 bytes) in place of the 941 encrypted ones. Every released
  version was affected. `META-INF/manifest.xml` is now read before any part is parsed, and a
  package whose `content.xml` it declares encrypted (`manifest:encryption-data`) raises
  `EncryptedDocumentError`; the file is left as it was. Manifests in the OpenOffice.org 1.x
  namespace are recognised too. Checked on LibreOffice's three encrypted test files, Blowfish and
  AES alike. odsslicer does not decrypt: open the file in LibreOffice and save it without a
  password to read it here.
- **Writing past the data is linear in the rows written again.** Since 0.14.0, each row a write
  grows the sheet by was placed after the sheet's last row with BeautifulSoup's
  `insert_after`, which looks that row up by scanning the table from its first row; writing a
  column grows the sheet one row per cell, so a column of N rows past the data cost N²/2
  comparisons. `benchmarks/bench.py`'s bulk writes at 100,000 rows took 246 s instead of 32 s.
  The new rows now go in at an index counted from the end of the table, where only what
  follows its last row (named ranges, conditional formats) has to be counted.
- **`insert_rows` and `insert_columns` are linear in the rows and cells inserted.** Since
  0.12.0, each new row was placed with BeautifulSoup's `insert_before` or `insert_after`, which
  looks the neighbouring row up by scanning the table from its first row, so inserting N rows
  cost N times the insertion point's position: `insert_rows(n, n)` on an n-row sheet took
  8.2 s at 20,000 rows instead of 0.25 s (0.55 s instead of 0.07 s at 5,000), and inserting
  them halfway down 5.5 s instead of 0.30 s. The insertion index is now found once per call.
  `insert_columns` placed its new cells the same way within each row and now looks the index up
  once per row instead of once per new cell, which matters for wide rows:
  `insert_columns(1000, 1000)` on 200 rows of 1,000 columns took 6.7 s instead of 2.9 s
  (Apple M4, Python 3.14, median of 3 interleaved fresh-process runs on the same machine).
- **Splitting a repeated row, cell or column definition is linear in its repetitions.** A
  row LibreOffice wrote once with `table:number-rows-repeated`, a cell with
  `table:number-columns-repeated`, or a column definition likewise, becomes one element per
  repetition when written to or styled, and each copy was placed after the previous one with
  BeautifulSoup's `insert_after`, which looks it up by scanning from the first row (or cell, or
  definition): a run of n repetitions p elements down cost n × (p + n/2) comparisons. Writing one
  cell in a run of 20,000 repeated rows below 50,000 took 23 s instead of 0.36 s (2.8 s instead
  of 0.31 s at the top of the sheet), `insert_columns` on such a run 2.9 s instead of 0.50 s,
  writing into a cell repeated 16,384 times 1.7 s instead of 0.14 s, and setting the width of a
  column defined by one `<table:table-column>` repeated 16,384 times — how LibreOffice pads a
  sheet — 1.6 s instead of 0.04 s (same machine and method). The element is now looked up
  once and replaced by all its copies at once.

### Added

- **`EncryptedDocumentError`**, raised by `ODSReader` for a password-protected document. It is a
  `ValueError`, so code already catching that for a file it cannot read keeps working.

### Changed

- **Requires `beautifulsoup4` 4.13 or later**, up from 4.9: inserting columns and splitting
  repeated elements now hand BeautifulSoup several elements in one `insert` or `replace_with`
  call, which 4.13 is the first to accept.

## [0.14.3] — 2026-10-03

### Fixed

- **Spaces, tabs and line breaks written as elements are read**
  ([#27](https://github.com/antnardo/odsslicer/issues/27)). ODF lets a consumer collapse the
  whitespace a paragraph holds literally, so LibreOffice writes every run of two spaces or more,
  every leading space, every tab and every Shift+Enter as an element — `<text:s text:c="N"/>`,
  `<text:tab/>`, `<text:line-break/>` — and `cell.text`, `cell.value` and a comment's `.text`
  read only the text nodes around them: `a<text:s text:c="2"/>b` read `ab` where LibreOffice
  shows `a   b`, so any cell typed with a double space read one space short, and a tab or a
  manual line break glued two words together. Every released version was affected. They now
  read as LibreOffice shows them, checked against it on each form; a line break reads as `\n`.
- **Writing encodes runs of whitespace the way LibreOffice does**: `"a   b"` is written
  `a <text:s text:c="2"/>b`, a leading space as `<text:s/>`, a tab as `<text:tab/>`, where they
  were written literally — which LibreOffice shows as written, but which ODF lets any other
  consumer collapse. A value without such a run is written as before.
- **Setting a hyperlink keeps the paragraph it wraps as it is** — spans and encoded spaces
  included — where it flattened it to its text first.

## [0.14.2] — 2026-10-03

### Fixed

- **A number format padded with spaces keeps its padding through a save.** BeautifulSoup
  squeezes a text node made of whitespace only to a single character while parsing, so
  `<number:text>   </number:text>` — the padding of an accounting format, by which the amounts
  of a column line up — came back as one space from any part written out of its tree:
  `content.xml` on every save of every version so far, for a format applied to a cell directly
  rather than through a named style (none of the test fixtures holds one there, which is why it
  went unseen; LibreOffice writes a number style where the cell style using it lives). Every
  part is now parsed with its document element named as whitespace-preserving, which keeps
  every text node under it as written, whatever element holds it — nothing in ODF has to be
  named for that, and nothing can be forgotten. On the eight fixtures, a part written out of
  its tree now comes back identical in canonical form (C14N) to what it was, `styles.xml`
  included, where it lost 34 such nodes over three files before. Opening a document costs a few
  per cent more for it, and no memory. One visible consequence on reading, which is a fix too:
  a run of spaces standing alone in a text node — a paragraph of spaces only, the spaces before
  a `<text:span>`, a span holding nothing else — now reads as written, where it read as one
  space. LibreOffice shows such runs as written: checked by converting a file holding each case,
  and two of 250 real files swept carry them.
- **A condition added to a number format of `styles.xml` is written back.** `add_condition` on
  the format of a named cell style — the one behind most formatted cells of a LibreOffice
  document — wrote into a tree that `save()` copied through unchanged, so the condition was
  silently dropped. Such a write now tells `save()` to serialise the part (`_touched_tag`).
  The same loss was possible, in theory, for a row, column or sheet style of `styles.xml`
  bearing a name odsslicer reserves for the styles it forks (`ors1`, `ocos1`, `ots1`...): such a
  style is now forked into `content.xml` like any other instead of being written into. No real
  producer names a style that way.

### Added

- **`settings.xml` is parsed on demand** (`ODSReader.settings_data`): the part holding what the
  application remembers of the window — frozen panes, the active sheet, the cursor — was read as
  bytes and never looked at. Nothing a cell needs lives there, so a document that never asks for
  it is never parsed; a file shipping none, as Excel does, gives a blank skeleton to write into.
  Nothing in the library writes there yet: this is the groundwork for frozen panes and page
  layout, which both need a part other than `content.xml` written back.

### Changed

- **`save()` regenerates a part only once something wrote to its tree**, and copies every other
  zip member byte for byte. `content.xml` and `meta.xml` are regenerated as before; `styles.xml`,
  `settings.xml`, the manifest, the thumbnail and a chart's own content are now written back only
  when the library touched them — a chart's content was rewritten as soon as a structural edit had
  parsed it, even when no range of it moved.

  This keeps "values change, styling does not" a property of the code. Measured on the eight test
  fixtures: parsing and serialising back reorders the attributes of a third to a half of the start
  tags, writes `&apos;` out as `'`, rewrites the XML declaration — and, until the fix above,
  squeezed a whitespace-only text node to a single space. A part nothing touched never goes
  through any of it. The invariant is under test on all eight fixtures, and asserted by
  `benchmarks/sweep_real_files.py` on real files. A file shipping no `settings.xml` now reads a
  blank skeleton into `reader.settings` rather than `b""`, as `reader.styles` and `reader.meta`
  already did for a missing part.

## [0.14.1] — 2026-09-27

### Fixed

- **Deleting the row or the column a chart, a shape or an image is anchored in no longer
  deletes it** ([#24](https://github.com/antnardo/odsslicer/issues/24)): it moves into the cell
  taking its place, at the same address, as LibreOffice keeps it. A frame anchored in a table's
  own rows went with the cell it hung from — `delete_rows` left its object in the file with
  nothing pointing at it.
- **A row formatted as a whole keeps its formatting through a save**
  ([#23](https://github.com/antnardo/odsslicer/issues/23)), with no edit needed to lose it
  before: reading the sheet was enough. LibreOffice writes such a row as its cells followed by
  one repeated to the last column, and loading clamped each row to the sheet's width, deleting
  what followed — a cell carrying a style holds no content. It now stays in the file, out of
  the grid, and widening the sheet takes it back with its formatting. Checked against
  LibreOffice on its own file: 5 yellow cells left in a whole-yellow row before, 16,383 now.
- **Inserted columns take the width of the column they push right**
  ([#25](https://github.com/antnardo/odsslicer/issues/25)) — its visibility and the default
  cell style of a column formatted as a whole too — where they took the default width.
  LibreOffice gives an inserted column the format of the one it pushes.
- **A `{...}` placeholder that is not a row or column number is refused**
  ([#26](https://github.com/antnardo/odsslicer/issues/26)) instead of being dropped with its
  braces: `'"{"&A1&"}"'` parses as a Python string, so it was substituted for its content and
  stored as `of:="&A1&"`, a different formula, silently. The message points at the doubling
  that writes a literal brace, `'"{{"&A1&"}}"'`.

## [0.14.0] — 2026-09-27

### Fixed

- **What the rows below the data hold is no longer deleted when the sheet grows or rows are
  inserted** ([#10](https://github.com/antnardo/odsslicer/issues/10)). A last row where no
  cell holds a value — one with a chart or a shape anchored to a cell, a formatted cell — was
  left out of the grid, then deleted from the file as soon as the sheet grew or a row was
  inserted, anywhere; so was whatever lay below more than 1,000 empty rows. A report template
  lost the chart anchored below its table as soon as a day was added. Writing past the data
  now takes those rows back with what they hold, and inserting rows moves them down; inserting
  or deleting columns moves what they hold sideways, where it stayed put. Everything lands
  where LibreOffice puts it for the same edit.
- **A note counts as content, as in LibreOffice**: the grid reaches a note on an empty cell
  below or right of the data, and `cell.comment` reads it, where it gave `None` — `sheet.size`
  grows accordingly. A note more than 1,000 empty columns right of the data was deleted from
  the file by a plain save.
- Inserting columns into a sheet far from its maximum width no longer takes them off the
  column definitions past the data, whose columns lost their widths. A sheet padded to its
  application's full size, 1,048,576 rows by 16,384 columns (1,024 before LibreOffice 7.4),
  still gives back what an insertion adds, so as not to exceed it.
- **`cell.value` takes the values numpy and pandas hand out**
  ([#11](https://github.com/antnardo/odsslicer/issues/11)): numpy's integers, booleans,
  `datetime64` and `timedelta64` raised `TypeError`, and so did writing `df.to_numpy()` for a
  DataFrame of integers, a numpy scalar to a range, or a `decimal.Decimal`, as database
  drivers return them. They are written as the value they stand for, and `cell.value` gives
  back the Python type — a numpy `float64` used to stay one.
- **A NaN leaves the cell empty**, as pandas writes a missing value to a spreadsheet: it was
  written as `office:value="nan"`, which LibreOffice shows as 0 and counts in sums and
  averages. numpy's `NaT` does the same, and an infinite number raises `ValueError` instead
  of showing as 0.
- **Deleting the last row of a range no longer takes in the row after it**
  ([#12](https://github.com/antnardo/odsslicer/issues/12)). `delete_rows` and
  `delete_column` kept the address of a reference to a deleted cell, which then read the cell
  taking its place: a total's `SUM(A1:A6)` with row 6 deleted went on reading A6, the total
  itself, a circular reference. As in LibreOffice, a range whose first or last row is deleted
  now keeps the rows left of it, and a reference to a deleted cell, or a range deleted whole,
  becomes `#REF!`.
- **`delete_column` no longer raises `AssertionError` past the columns a sheet declares**
  ([#13](https://github.com/antnardo/odsslicer/issues/13)). LibreOffice declares only the
  columns it uses, and `ODSReader.new()` a single one: a column written past them could not
  be deleted.
- **The print titles' columns no longer shift every column's width.** LibreOffice declares
  the columns repeated on every printed page apart, in a group, which odsslicer skipped: each
  column read the width and visibility of the one after it, and inserting or deleting columns
  moved the wrong definitions. They now count where they stand.
- **References to other sheets written as LibreOffice writes them now follow insertions,
  deletions and renames** ([#14](https://github.com/antnardo/odsslicer/issues/14)): an
  absolute sheet, `$Data.A5` — what clicking a cell of another sheet gives — a name starting
  with an accented letter, `Élèves.A5`, and a range whose end is on its start's sheet,
  `$Data.A1:.A5`. None of them moved, and a renamed sheet left them pointing at a sheet that
  no longer existed, `#REF!` or `#NAME?` in LibreOffice; the end of such a range moved with
  the rows of the formula's own sheet instead. `cell.formula` takes both forms too, where
  `"$Data.A5"` was written untranslated.
- **Charts follow inserted and deleted rows and columns, and a renamed sheet**
  ([#15](https://github.com/antnardo/odsslicer/issues/15)), as LibreOffice has them follow.
  A chart's ranges stayed as they were: a day inserted in a report's table was left out of
  its chart, and a renamed sheet left the chart with no range at all in LibreOffice. The cell
  a chart's frame ends in, from which LibreOffice sizes it on open, stayed too, so that a row
  inserted above a chart made it a row shorter.
- **The text of a date or a time follows its cell's format**
  ([#16](https://github.com/antnardo/odsslicer/issues/16)), as `cell.text` reads it and as
  readers that do not recompute it show it. A format naming days or months — `NNNN, MMMM D,
  YYYY` — could not be rendered, and the text took another cell's layout: `09/27/26` for
  "Sunday, September 27, 2026". The names now come in the format's language, the document's
  if it gives none, from LibreOffice's for 67 locales; an example is taken only from a cell
  of the same format. Fractions of a second were dropped, `01:24` for `01:24.75`: they come
  as the format asks, rounded as LibreOffice rounds them.
- **A duration under a day shows as a duration.** Written into a cell with no format, it got
  the format of a time of day, `07:30:00 AM` in an en-US document; it gets `[HH]:MM:SS`, as a
  longer one does.
- **A percentage's sign goes where the document's locale puts it**
  ([#17](https://github.com/antnardo/odsslicer/issues/17)): `NumberFormat.create` wrote a
  space before it in every document, `50 %` in en-US, where LibreOffice writes `50%`. And the
  text written from any percentage or currency format follows the format's own text, where a
  space before the sign or the symbol was taken for granted.
- **An edit no longer rewrites a formula holding braces into another**
  ([#22](https://github.com/antnardo/odsslicer/issues/22)). Inserting or deleting rows or
  columns, `copy`, `sort`, `fill_formula` and `rename_sheet` took the braces of the formulas
  they rewrote for the `{r}`/`{c}` placeholders of `cell.formula`: once a row was inserted
  above them, `="{"&A6&"}"` became the text `&[.A7]&`, a formula writing LaTeX lost its
  braces, and an inline array raised `SyntaxError`, leaving the formulas after it unadjusted.
  They now change the references alone.

### Added

- **`NumberFormat.create(..., elapsed=True)`** makes an elapsed-time format, LibreOffice's
  `[HH]:MM`, where 26 hours show as 26:00 rather than 02:00, and `NumberFormat.elapsed`
  reads it ([#17](https://github.com/antnardo/odsslicer/issues/17)).

### Changed

- **A duration in a format counting time in full reads as a `timedelta`, whatever its
  length** ([#20](https://github.com/antnardo/odsslicer/issues/20)): 7 h 30 in a `[HH]:MM`
  cell read as `time(7, 30)`, as any value within a day did, so that a timesheet's column of
  durations mixed `time` and `timedelta`. A `timedelta` written into a cell with no format,
  which gets `[HH]:MM:SS`, now reads back as a `timedelta`, and giving a cell another format
  reads its value again. A value within a day in any other format still reads as a `time`. `Sheet.copy` and `Sheet.sort` give a cell its format before
  its value, which reads back through it.
- **Writing into a merge's master cell keeps the merge**
  ([#19](https://github.com/antnardo/odsslicer/issues/19)), as typing into it does in
  LibreOffice. A value, a formula or a style written there undid it: a long date written into
  a title merged across three columns showed as `###`. Writing into a hidden cell of the merge
  still undoes it, so that the value written shows. `Sheet.merge` leaves a range already
  merged the same way as it is, where it raised `ValueError`, so that code merging the title
  again after the write, as 0.13 required, still runs.
- **DOCS.md states the shapes of selections as they are**
  ([#21](https://github.com/antnardo/odsslicer/issues/21)), where it said they followed numpy:
  a column keeps its axis, `(n, 1)`, where numpy drops it, and an address spanning one row is
  one-dimensional, `sheet["A12:C12"]` giving `(3,)` where `sheet[11:12, 0:3]` gives `(1, 3)`.
- **DOCS.md no longer says that LibreOffice recomputes every formula on open**
  ([#18](https://github.com/antnardo/odsslicer/issues/18)). At its default setting, it
  recomputes the formulas with no cached result, the volatile ones, and those in a cell with
  no style at all: a total in bold whose inputs `odsslicer` changed shows its old result
  without `save(recalculate=True)`.
- The PyPI page lists the same keywords as the repository's GitHub topics, so a search for
  what the package does finds it.

- **The three deviations from LibreOffice left open are documented** in DOCS.md's known
  limitations: deleting the row or column a chart is anchored in deletes it
  ([#24](https://github.com/antnardo/odsslicer/issues/24)), a plain save drops the formatting
  of a whole formatted row ([#23](https://github.com/antnardo/odsslicer/issues/23)), and
  inserted columns take the default width
  ([#25](https://github.com/antnardo/odsslicer/issues/25)).

- **`odsslicer.__all__` and `odsslicer.classes.__all__` name the public API**, so
  `from odsslicer import *` brings in the documented names rather than everything the package
  imports. The code is now in line with the ruff rules the project selected (line length set
  to 110, the length it was written to), and CI checks them — the configuration had drifted to
  506 findings without one.

## [0.13.2] — 2026-09-27

### Fixed

- **`recalculate()` no longer has LibreOffice copy its result over the workbook in place**
  ([#9](https://github.com/antnardo/odsslicer/issues/9)), and neither does
  `save(recalculate=True)`. LibreOffice saved the recalculated workbook to a temporary file of
  its own, then copied it over the workbook: a program reading the workbook meanwhile could get
  a partial zip (`BadZipFile`), and a copy stopped midway could leave it unreadable, as `save()`
  could until 0.13.0. LibreOffice now saves its result to a temporary file in the workbook's
  folder, which is renamed over the workbook once LibreOffice reports the save complete: a
  reader gets the old version or the new one, and a failed run leaves the workbook as it was,
  with no temporary file behind. LibreOffice still loads the workbook where it is, so that its
  links resolve and its folder is trusted as before, and saves it in its own format. The
  workbook keeps its permissions; a read-only one now raises `PermissionError` before
  LibreOffice starts, where it gave `RuntimeError`.
- **A timeout or Ctrl-C now stops LibreOffice itself**, on macOS and Linux. `recalculate()`
  killed the process it had started, which is often a wrapper — Homebrew's `soffice` is a shell
  script that runs the real one — and LibreOffice carried on: it rewrote the workbook seconds
  after `recalculate()` had raised `RuntimeError`. LibreOffice now runs in a process group of
  its own, killed as a whole, and the lock files it leaves next to the workbook are deleted.
- When the recalculation script fails inside LibreOffice, `RuntimeError` gives its traceback,
  where it said that the script apparently didn't execute.

## [0.13.1] — 2026-09-26

### Fixed

- **Writing past the columns of a run of repeated rows no longer corrupts the run**
  ([#5](https://github.com/antnardo/odsslicer/issues/5)). LibreOffice stores a run of
  identical rows, empty ones included, as one repeated element. Writing a range past the
  sheet's width inside such a run saved its first value onto every row of the run and the
  next ones further right, one column in two — `D2:D4 = [[1], [2], [3]]` gave D = 1 and F = 2
  on all of rows 2 to 6 — while the sheet read back as expected until the save. Growing the
  sheet now widens the run's element once, and writing unrolls it first, as it already did
  within the sheet's width.
- `delete_column` no longer raises `ValueError` on a run of repeated rows whose cells are
  repeated too, which is how LibreOffice writes empty ones.
- On a sheet ending in a run of repeated empty rows, writing inside the run no longer raises
  `IndexError`, and writing below it no longer lands one row too low.
- **Empty rows and columns between data no longer shift the cells after them**
  ([#6](https://github.com/antnardo/odsslicer/issues/6)). Loading left out of the grid any
  run of more than 10 empty columns, and any repeated element of more than 1,000 empty rows,
  wherever they stood: with data in A1 and Z1 alone, `sheet["B1"]` read Z1's value and
  `sheet["Z1"]` read `None`, and writing to Z1 landed in AX1. Only padding after the data is
  left out now, so `sheet.size` grows for sheets with such gaps. It shrinks for sheets with
  empty rows past the padding, a million rows down, which the grid showed just below the
  data: writing there landed at the bottom of the sheet.
- **Writing past the data no longer lands beyond the formatted columns that follow it.**
  LibreOffice writes empty cells as far as the last formatted column. Past 10 of them, the
  grid left them out but the file kept them, and new cells went after them: with 15,
  `sheet["D1"]` landed in S1. The sheet now grows into those cells, keeping their formatting.
- Writing into a merged cell whose range runs into columns left out of the grid — Excel
  merges notes across empty columns past the data — no longer raises `IndexError`; nor does
  undoing such a merge, or deleting or inserting rows or columns through it.
- **A date or time written into a cell with no number format no longer shows as a number**
  ([#7](https://github.com/antnardo/odsslicer/issues/7)). It was stored with its type but
  no format: past the sheet's declared columns, where it grows, LibreOffice showed 2022-03-07
  as 44627, and within them a duration of 128:45 as 08:45:00. Such a cell now gets the format
  LibreOffice would give the value if typed there, the standard one of the document's
  locale: `07/03/22`, `07/03/22 13:45` and `09:30:00` in a fr-FR document, `03/07/22`,
  `03/07/22 01:45 PM` and `09:30:00 AM` in en-US, `[HH]:MM:SS` for a duration everywhere. The
  formats of 67 locales are built in, taken from LibreOffice 25.8; any other locale, or a
  document with no language, gets ISO 8601. A cell that has a number format keeps it, as in
  LibreOffice, and the displayed text of a date or time now follows the cell's own format
  first, before an example taken from another cell.
- **A cell with no style of its own resolves to its column's default cell style**, where
  LibreOffice keeps the formatting of a column formatted as a whole: `cell.style` reads it,
  setting a style property on such a cell carries the column's formatting over instead of
  dropping it, background and number format included, and `Sheet.copy` and `Sheet.sort`
  carry it along.
- A time format with AM/PM showed 13:45 as `13:45 PM` in the displayed text odsslicer
  writes: it now counts the hours on a 12-hour clock, `01:45 PM`.
- The displayed text of a date in a format LibreOffice takes from the system
  (`number:format-source="language"`, as it saves a column in the system's short date) is no
  longer rendered from that format's placeholder elements — `7/3/22` where LibreOffice shows
  `07/03/2022` on a French macOS — but taken from another cell's, else written in ISO 8601.

## [0.13.0] — 2026-09-26

### Added

- **`recalculate(path, update_links=True)`**, and `save(..., recalculate=True,
  update_links=True)`, have LibreOffice update the workbook's links before recalculating: a
  formula reading another workbook, written out or built by `INDIRECT()`, computes instead of
  coming back as `Err:540`, and from that file as it is now rather than from values
  LibreOffice saved from it earlier. Opt-in, for workbooks you trust: it lets a workbook read
  any file and fetch any URL its formulas name, which is what LibreOffice's own check guards
  against. For the run, the throwaway profile trusts the workbook's folder, and the workbook's
  macros stay disabled. `save()` raises `ValueError` for `update_links=True` without
  `recalculate=True`; without `update_links`, nothing changes.

### Fixed

- **`save()` no longer truncates the workbook before rewriting it**
  ([#8](https://github.com/antnardo/odsslicer/issues/8)). It wrote the new zip straight into
  its target, the source file by default: a program reading the file meanwhile got a partial
  zip (`BadZipFile`), and a save stopped midway — an exception, Ctrl-C, a crash — left the
  workbook unreadable, its previous version gone. The new file is now written under a
  temporary name in the same folder, flushed to disk, then renamed over the target with
  `os.replace()`: a reader gets the old version or the new one, and an interrupted save
  leaves the old one as it was, with no temporary file behind. The saved file keeps the
  permissions of the one it replaces, a symbolic link is followed, and a read-only file still
  raises `PermissionError`. Saving now needs write access to the folder, and another hard link
  to the old file keeps the old content. With `recalculate=True`, LibreOffice's own save,
  which follows, still copies its result over the file in place.

### Documentation

- **Recalculating from LibreOffice's command line** (DOCS.md, section 7):
  `soffice --headless --convert-to ods`, how to force a full recalculation on load (the
  profile's *Recalculation on File Load* setting, `ODFRecalcMode`, set through a throwaway
  `-env:UserInstallation` profile), why the result has to be written elsewhere and moved back
  (converting onto the input fails, yet `soffice` exits with status 0), and when to prefer
  `recalculate()`, which also refreshes pivot tables.
- **References to other workbooks come back as `Err:540`** after a headless recalculation
  that does not update links — and `INDIRECT()` ones even after a plain conversion, since
  volatile formulas are recomputed on every load. No command-line option or configuration
  setting lifts it: `--convert-to` never allows link updates. What does, and is now
  documented: loading the workbook with `UpdateDocMode=FULL_UPDATE` from a folder the profile
  trusts, spelled as LibreOffice spells URLs, and dispatching `.uno:UpdateTableLinks` before
  recalculating — what `update_links=True` does.

## [0.12.3] — 2026-09-26

### Fixed

- **A date-time cell, or a duration of 24 hours or more, no longer makes its whole sheet
  unreadable** ([#4](https://github.com/antnardo/odsslicer/issues/4)). Dates and times were
  parsed with fixed patterns that took nothing but a bare date and a whole-second duration
  under a day, so loading a sheet holding `30/11/2023 13:00`, `128:45:00`, a negative
  duration or a fraction of a second raised `ValueError` — even for `sheet["A1"]`. A
  date-time now reads as a `datetime.datetime`, and a duration as a `datetime.time` when it
  fits in a day, fractional seconds included, or as a `datetime.timedelta` otherwise.
  Everything that read before reads the same.
- **Date-times and durations can be written**: `cell.value` accepts `datetime.datetime` and
  `datetime.timedelta`, which raised `TypeError` — so neither could `Sheet.copy` or
  `Sheet.sort` move such a cell — and stores them as LibreOffice does. A `datetime.time`
  keeps its microseconds, which were dropped. `Sheet.sort` orders a column mixing dates and
  date-times, or times and durations.
- **A value that cannot be read as its declared type falls back to its displayed text**
  instead of failing the sheet (a malformed date, a duration counted in months, an unknown
  value type): one `UserWarning` per sheet names such cells, and `cell.raw_value` keeps the
  value as written.
- Writing a date into a cell whose format shows a time no longer raises `AttributeError`
  when no other cell shows how to display it: it shows as its midnight.
- **The source distribution no longer ships the `rsc/` folder** (the wheels were never
  affected). `setuptools-scm` packs every tracked file, and that folder held development
  references: the OASIS OpenDocument 1.2 specification (two PDFs, under OASIS copyright
  rather than the package's MIT license), a blank LibreOffice document and raw XML notes —
  enough to take the 0.12.2 sdist to 4.3 MB instead of about 300 KB. The folder is no longer
  tracked; neither the package nor the tests used it.

## [0.12.2] — 2026-09-20

### Fixed

- **Reading every cell of an empty sheet no longer crashes.** A selection holding no cells at
  all (`sheet[:, :]` on a sheet with no rows) was mistaken for a single cell, so `.to_list()`
  raised `AttributeError: 'list' object has no attribute 'value'` — hit by any plain scan over
  a workbook that happens to contain one empty sheet. Such a selection is now a zero-length
  row: `.to_list()` returns `[]`, `.size` is `(0,)`, and writing to it does nothing.

## [0.12.1] — 2026-09-20

### Fixed

- **A cell holding several lines no longer reads back as its first line only.** ODF stores a
  multi-line cell (Ctrl+Enter in a spreadsheet) as one `<text:p>` per line; `cell.text` — and
  a string `cell.value` — only looked at the first one, silently dropping the rest of what the
  spreadsheet displays. All the paragraphs are now joined with `\n`, a comment's own
  paragraphs still excluded.
- Writing a value containing `\n` now writes one paragraph per line, the way applications do:
  a literal newline inside a single paragraph is plain whitespace to ODF and would not
  survive a round trip through a stricter reader. Rewriting a cell with fewer lines drops the
  paragraphs left over.

## [0.12.0] — 2026-09-14

### Added

- **`Sheet.insert_rows(row, count=1)` / `insert_row(row)` and `Sheet.insert_columns(col,
  count=1)` / `insert_column(col)`** — insert blank rows or columns, like a spreadsheet's
  "insert rows above": formula references anywhere in the document follow the cells they
  point at (a range straddling the insertion point stretches), a merge straddling it grows,
  and column widths stay with their columns. On files that declare the full application grid
  through filler rows/columns (LibreOffice, Excel), the filler is given back so the document
  never exceeds the maximum grid size.

### Changed

- The formula-reference rewriting behind `delete_rows`/`delete_column` now shares one
  implementation with insertion (no behaviour change).

## [0.11.1] — 2026-09-10

### Fixed

- **Styling a cell twice no longer loses the first properties in the spreadsheet**
  ([#1](https://github.com/antnardo/odsslicer/issues/1)). Forking a cell its own private
  style linked back to the previous one through `style:parent-style-name` — but only a
  *named* style (from `styles.xml`) is an addressable ancestor: LibreOffice ignores an
  automatic parent and falls back to `Default`, so borders, bold, alignment and the rest
  silently disappeared on screen, while `odsslicer` — resolving the chain itself — still read
  them back. Forks now carry the resolved properties (and the number format) in their own
  XML, and only link to a genuinely named ancestor. Files written by 0.9–0.11 are repaired
  cell by cell as soon as a style is written to them again.

### Added

- `benchmarks/compare_readers.py` and a "How it compares to other readers" table in DOCS.md:
  measured read-speed/memory comparison against `odfdo` and `python-calamine` on a purely
  numeric matrix — quantifying the README's advice that pure bulk reading is
  `python-calamine`'s territory, not ours.

## [0.11.0] — 2026-08-26

### Added

- **"Wild" fixture suite** (`tests/wild/` + `tests/test_wild_files.py`): six real-world
  `.ods` files written by other generators — Excel 16 (two builds), LibreOffice 3.5
  from 2012, LibreOffice 26.2 on Linux and Windows (open data), plus a Google Sheets export
  (which turns out to be converted server-side by a headless LibreOfficeDev 6.0) —
  exercised end to end: open, exact sheet
  sizes, full read, write, save round-trip, and (opt-in) reopening by a real LibreOffice.
  Person names present in the published originals were redacted before inclusion; sources and
  licenses in `tests/wild/README.md`.

### Fixed

- **Files without `settings.xml` no longer fail to open.** Excel omits it (it is optional in
  ODF, as are `styles.xml` and `meta.xml`, both now optional too with minimal stand-ins), and
  `save()` now writes the regenerated parts even when the source package lacked them.
- **Grid fillers no longer blow up `Sheet.load`**: Excel and LibreOffice declare the sheet's
  full extent with an empty cell repeated 16,384 times at the end of each row (and an
  all-empty row block repeated ~1,048,000 times), which used to materialize millions of
  `Cell` objects — opening a 50 KB file took minutes. Rows are now normalized to the sheet's
  real width at load time (only trailing *empty* runs are clamped; no data moves), bringing
  those opens down to milliseconds.
- **Ragged rows (Excel files) crashed range reads** with `IndexError`: the same
  normalization pads short rows, so every sheet is rectangular as the rest of the API
  assumes.

## [0.10.0] — 2026-08-24

### Changed

- **`ODSReader.sheet(name)`, `delete_sheet`, `rename_sheet` and `move_sheet` now raise
  `KeyError`** (instead of `IndexError`) for an unknown sheet name — the natural exception for
  a lookup by name. Out-of-range row/column indexes (`delete_row`/`delete_column`) still raise
  `IndexError`.
- **All console output goes through the standard `logging` module** (logger name
  `"odsslicer"`) instead of `print`: load-time details at `DEBUG` (`INFO` when created with
  `verbose=True`), anomalies — such as rows of inconsistent lengths — at `WARNING`. Configure
  logging to see them; nothing is printed directly anymore.

### Added

- **`Sheet.delete_rows([...])`** — remove many rows in one operation: the document-wide
  formula-reference adjustment runs once instead of once per row (10-15× faster for 100 rows,
  more on big documents). `delete_row` is now a thin wrapper over it.
- **Complete type annotations** across the whole API, checked by mypy in CI
  (`disallow_untyped_defs`), and a **`py.typed` marker** so downstream type checkers can
  verify code using the package.
- A benchmark harness (`benchmarks/bench.py`) and a measured **Performance** section in
  DOCS.md (timings and memory at 1k/10k/100k rows, practical limits, usage advice).
- This changelog.

### Performance

- Writing values of a format with no example anywhere in the document used to scan the whole
  document per cell (~33 ms each on a 10k-row sheet): the display-inference candidate lookup
  is now lazy — ×32 on the measured case, and the always-running forward scan is gone from
  every write path (range writes and `sort` got ~40-50% faster too).

### Fixed

- `export_content_xml()` crashed when the reader had been opened with a `str` path rather
  than a `Path` (`self.file` is now always normalized to a `Path`).

## [0.9.1] — 2026-08-24

### Fixed

- The source distribution no longer ships two private test fixture files inadvertently
  included in the 0.1.0 and 0.9.0 sdists (the wheels were never affected). The files were
  also purged from the repository's entire git history, and the old sdists were removed from
  PyPI.

### Changed

- The former single 3,850-line `classes.py` is split into focused modules (`addresses`,
  `constants`, `xmlutils`, `formulas`, `styles`, `cell`, `sheet`, `properties`,
  `libreoffice`, `reader`); `odsslicer.classes` remains as a compatibility shim, so every
  existing import keeps working.
- `recalculate()` hardening: the host Python's environment (`PYTHONPATH`, `PYTHONHOME`,
  `LD_LIBRARY_PATH`, and any foreign interpreter on `PATH` — e.g. an active venv) no longer
  leaks into the LibreOffice subprocess, whose embedded Python would otherwise crash on some
  builds.
- The tests and example directories are stripped down to what the suite actually needs.
- CI now also runs the LibreOffice consistency suite (real `soffice` round-trips) on Ubuntu.

## [0.9.0] — 2026-08-23

Feature-complete pre-1.0 release. 0.1.0 was a reader with basic value writing; 0.9.0 is a
full read/write toolkit, with every write verified against a real LibreOffice.

### Added

- **Structure**: `ODSReader.new()` (create a file from scratch), `add_sheet`, `rename_sheet`
  (fixes cross-sheet formula references), `move_sheet`, `delete_sheet`, `Sheet.delete_row`/
  `delete_column` (formula references throughout the document follow), `Sheet.copy`
  (value + formula + style, overlap-safe), `Sheet.sort` (stable, `None` last, formulas follow
  their row), `Sheet.merge`/`unmerge` plus `Cell.is_merged`/`merge_master`/`merge_span`/
  `merge_range`, whole-range writes, automatic sheet growth, automatic unrolling of
  repeated/merged cells on write.
- **Formulas**: `Cell.formula` written in ordinary spreadsheet syntax (translated to ODF),
  `Cell.formula_friendly` (reverse translation), `Cell.fill_formula` (fill-handle semantics),
  `{r}`/`{c}` per-cell templates on range writes, `Sheet.create_pivot_table` (pivot
  definitions), and `recalculate()` / `save(recalculate=True)` — delegate computing formulas
  and refreshing pivots to a headless local LibreOffice (throwaway profile, no `python-uno`,
  command configurable via `LIBREOFFICE_COMMAND`).
- **Styles**: `Cell.style` read *and* write (font, colors, alignment, borders, diagonals,
  rotation, wrap, shrink, protection…), private style forked on first write, style copy
  (`b.style = a.style`), `NumberFormat` read/assign/`create(...)` from scratch, conditional
  formats via `add_condition`, `Sheet.row_style`/`column_style`/`style` (height, width,
  visibility, tab color) read/write, displayed text inferred from the document's own formats.
- **Annotations & metadata**: `Cell.comment` (text, author, date, visibility),
  `Cell.hyperlink`, `ODSReader.properties` (title, subject, author, keywords, typed custom
  properties).
- Opt-in test suite round-tripping every write through a real LibreOffice; README rewritten
  as a concise overview with the full API reference moved to DOCS.md.

### Fixed

- Boolean cells always read back as `False` (`office:boolean-value` was never consulted).
- `Cell.text` returned the literal string `"None"` for empty or multi-node `text:p`.
- Growing an empty sheet (or one with a trailing empty row) could corrupt it on reload.
- A formula-only cell was wrongly `is_empty` and could be silently trimmed.
- Style-fork ownership was keyed off the style *name*, breaking once two cells legitimately
  shared a forked style.
- A cell's value `text:p` lookup wasn't scoped to direct children, so a comment's own
  paragraph could be mistaken for the cell's value.

## [0.1.0] — 2026-08-22

Initial release: `.ods` reader with numpy-style indexing (`sheet["A1"]`, slices, blocks),
typed cell values (text, number, percentage, currency, date, time, boolean), formulas read,
repeated and merged cells handled, plus basic value writing (`cell.value = ...`,
`ODSReader.save()`).

[Unreleased]: https://github.com/antnardo/odsslicer/compare/v1.1.1...HEAD
[1.1.1]: https://github.com/antnardo/odsslicer/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/antnardo/odsslicer/compare/v1.0.2...v1.1.0
[1.0.2]: https://github.com/antnardo/odsslicer/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/antnardo/odsslicer/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/antnardo/odsslicer/compare/v0.16.1...v1.0.0
[0.16.1]: https://github.com/antnardo/odsslicer/compare/v0.16.0...v0.16.1
[0.16.0]: https://github.com/antnardo/odsslicer/compare/v0.15.1...v0.16.0
[0.15.1]: https://github.com/antnardo/odsslicer/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/antnardo/odsslicer/compare/v0.14.3...v0.15.0
[0.14.3]: https://github.com/antnardo/odsslicer/compare/v0.14.2...v0.14.3
[0.14.2]: https://github.com/antnardo/odsslicer/compare/v0.14.1...v0.14.2
[0.14.1]: https://github.com/antnardo/odsslicer/compare/v0.14.0...v0.14.1
[0.14.0]: https://github.com/antnardo/odsslicer/compare/v0.13.2...v0.14.0
[0.13.2]: https://github.com/antnardo/odsslicer/compare/v0.13.1...v0.13.2
[0.13.1]: https://github.com/antnardo/odsslicer/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/antnardo/odsslicer/compare/v0.12.3...v0.13.0
[0.12.3]: https://github.com/antnardo/odsslicer/compare/v0.12.2...v0.12.3
[0.12.2]: https://github.com/antnardo/odsslicer/compare/v0.12.1...v0.12.2
[0.12.1]: https://github.com/antnardo/odsslicer/compare/v0.12.0...v0.12.1
[0.12.0]: https://github.com/antnardo/odsslicer/compare/v0.11.1...v0.12.0
[0.11.1]: https://github.com/antnardo/odsslicer/compare/v0.11.0...v0.11.1
[0.11.0]: https://github.com/antnardo/odsslicer/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/antnardo/odsslicer/compare/v0.9.1...v0.10.0
[0.9.1]: https://github.com/antnardo/odsslicer/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/antnardo/odsslicer/compare/v0.1.0...v0.9.0
[0.1.0]: https://github.com/antnardo/odsslicer/releases/tag/v0.1.0
