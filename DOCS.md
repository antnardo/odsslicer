# odsslicer — complete API reference

This is the full, feature-by-feature reference for `odsslicer`, with a usage example for every
feature. For a short overview, installation, and the comparison with other packages, see the
[README](README.md).

Everything below assumes:

```python
from odsslicer import ODSReader, NumberFormat
from datetime import date, time, datetime, timedelta

table = ODSReader("workbook.ods")
sheet = table.sheet("Sheet1")
```

---

## Table of contents

1. [Reading](#1-reading)
   - [Opening a file, sheets](#opening-a-file-sheets)
   - [Indexing and slicing](#indexing-and-slicing)
   - [Cells (`Cell`)](#cells-cell)
   - [Dates, times and durations](#dates-times-and-durations)
   - [Arrays (`ArrayValues`)](#arrays-arrayvalues)
   - [Iteration](#iteration)
   - [Address conversion helpers](#address-conversion-helpers)
2. [Writing values](#2-writing-values)
   - [`Cell.value` and `save()`](#cellvalue-and-save)
   - [Writing a range at once](#writing-a-range-at-once)
   - [Automatic unrolling of repeated and merged cells](#automatic-unrolling-of-repeated-and-merged-cells)
   - [Automatic sheet growth](#automatic-sheet-growth)
   - [Displayed text: how `.text` is produced on write](#displayed-text-how-text-is-produced-on-write)
   - [Data validation and drop-down lists](#data-validation-and-drop-down-lists)
3. [Files and sheets](#3-files-and-sheets)
   - [Creating a new file from scratch](#creating-a-new-file-from-scratch)
   - [Adding, renaming, reordering, deleting sheets](#adding-renaming-reordering-deleting-sheets)
   - [Protecting a sheet](#protecting-a-sheet)
   - [Frozen rows and columns](#frozen-rows-and-columns)
   - [Page layout and printing](#page-layout-and-printing)
4. [Rows, columns and ranges](#4-rows-columns-and-ranges)
   - [Inserting rows and columns](#inserting-rows-and-columns)
   - [Deleting rows and columns](#deleting-rows-and-columns)
   - [Copying cells and ranges](#copying-cells-and-ranges)
   - [Sorting a range](#sorting-a-range)
   - [Merged cells](#merged-cells)
   - [Autofilters](#autofilters)
   - [Grouping and hiding rows and columns](#grouping-and-hiding-rows-and-columns)
5. [Formulas](#5-formulas)
   - [Writing a formula](#writing-a-formula)
   - [Reading a formula back in ordinary syntax](#reading-a-formula-back-in-ordinary-syntax)
   - [Filling a formula across a range](#filling-a-formula-across-a-range)
   - [Formula templates with `{r}`/`{c}`](#formula-templates-with-rc)
   - [References follow structural edits](#references-follow-structural-edits)
6. [Pivot tables](#6-pivot-tables)
   - [Charts](#charts)
7. [Recalculating with LibreOffice](#7-recalculating-with-libreoffice)
   - [Running LibreOffice yourself](#running-libreoffice-yourself)
   - [From the command line](#from-the-command-line)
   - [Which one to use](#which-one-to-use)
   - [References to other workbooks](#references-to-other-workbooks)
8. [Styles](#8-styles)
   - [Reading a cell's style](#reading-a-cells-style)
   - [Writing cell styles](#writing-cell-styles)
   - [Copying a style from one cell to another](#copying-a-style-from-one-cell-to-another)
   - [Borders](#borders)
   - [Number formats](#number-formats)
   - [Conditional number formats](#conditional-number-formats)
   - [Row, column and sheet styles](#row-column-and-sheet-styles)
9. [Cell comments](#9-cell-comments)
10. [Cell hyperlinks](#10-cell-hyperlinks)
    - [Rich text: parts of a cell's text](#rich-text-parts-of-a-cells-text)
11. [Document properties](#11-document-properties)
12. [Performance](#12-performance)
    - [How it compares to other readers](#how-it-compares-to-other-readers)
13. [Known limitations](#13-known-limitations)
14. [Appendix: notable bug fixes](#14-appendix-notable-bug-fixes)
15. [What changes in 1.0](#15-what-changes-in-10)
    - [Upgrading from 0.x](#upgrading-from-0x)

---

## 1. Reading

### Opening a file, sheets

```python
from odsslicer import ODSReader
from pathlib import Path

table = ODSReader(Path("workbook.ods"))   # a str path works too
table.sheets_names        # ["Sheet1", "Sheet2", ...]
table.sheets               # list of Sheet (cached, reusable)
sheet = table.sheet("Sheet1")
sheet.size                  # (n_rows, n_cols)
sheet.name                  # "Sheet1"
```

`ODSReader` parses `content.xml`, `styles.xml` and `meta.xml` with lxml into in-memory trees
(`reader.data`, `reader.styles_data`, `reader.meta_data`). `settings.xml` — what the application
remembers of the window rather than of the document — is parsed only if something asks for it
(`reader.settings_data`), since reading a cell never needs it; so is a chart's own content, for
its ranges to follow a structural edit. Elements are found by namespace, whatever prefixes the
file binds: a document that writes the table namespace `tab:` reads like any other. A part that
is not well-formed XML raises `MalformedDocumentError` (see section 15). `ODSReader.sheet(name)`
raises `KeyError` for an unknown name.

`sheet.size` covers the data, empty rows and columns between it included. A note counts as
data, as in LibreOffice: the grid reaches a note on an empty cell, however far. What
applications write after the data, to declare the sheet's full size or to format rows and
columns past it, is left out: a last row holding no data, more than 1,000 repeated empty rows
at the bottom, more than 10 empty columns at the right. It stays in the file, with the charts
and shapes anchored there, whatever the edit: writing past the data reuses it (see [Automatic
sheet growth](#automatic-sheet-growth)), and inserting or deleting rows and columns moves it
as LibreOffice would.

Progress and warnings go through the standard `logging` module (logger name `"odsslicer"`):
load-time details are logged at `DEBUG` (`INFO` when a reader/sheet is created with
`verbose=True`), and anomalies — like rows of inconsistent lengths — at `WARNING`. Configure
logging (`logging.basicConfig(level=logging.INFO)`) to see them; nothing is ever printed
directly. The package also ships a `py.typed` marker: the whole public API is type-annotated
and mypy-checked, so your own type checker can verify code that uses it.

### Indexing and slicing

The API is numpy-inspired — **row first, column second**, 0-indexed — and also accepts
spreadsheet-style addresses:

```python
sheet["A1"]                # cell A1 (a Cell)
sheet[0, 0]                 # equivalent: (row, col), 0-indexed
sheet[0]                    # entire row 1 (same as sheet["1"])
sheet[:, 0]                  # entire column A (same as sheet["A"])
sheet["A1:B3"]               # block, equivalent to sheet[0:3, 0:2]
sheet["A:B"]                 # columns A and B, all rows
sheet["1:2"]                 # rows 1 and 2, all columns

sheet["ZZZ100000"]          # outside the data: an empty cell (value=None), no error
```

An address or slice outside the data always returns empty cells (`value=None`) of the correct
shape, rather than an error. Shapes follow numpy's but for columns:

| Selection | Shape | numpy's |
| --- | --- | --- |
| `sheet[0]`, `sheet[0, 0:3]`, `sheet["A1:C1"]`, `sheet["1"]` — one row | `(3,)` | `(3,)` |
| `sheet[0:3, 0]`, `sheet[:, 0]`, `sheet["A1:A3"]`, `sheet["A"]` — one column | `(3, 1)` | `(3,)` |
| `sheet[0:3, 0:2]`, `sheet["A1:B3"]`, `sheet[0:3]`, `sheet["A:B"]` | `(3, 2)` | `(3, 2)` |
| `sheet[0:1, 0:3]` — a slice of one row | `(1, 3)` | `(1, 3)` |

An integer row index drops the row axis, as numpy does, and so does an address spanning one
row: `sheet["A12:C12"]` is `(3,)` where `sheet[11:12, 0:3]` is `(1, 3)`. An integer column
index keeps its axis, `(n, 1)`, where numpy drops it, and so does an address spanning one
column; `to_vector()` (below) flattens it to `(n,)`.

### Cells (`Cell`)

```python
cell = sheet["A1"]
cell.value          # typed value: str / float / bool / date / datetime / time / timedelta / None
cell.text           # the text as displayed in the spreadsheet (str, or None)
str(cell)            # == cell.text (or "None"); a multi-line cell reads back
                     # as "line 1\nline 2…", one ODF paragraph per line
cell.format          # "string" / "float" / "percentage" / "currency" / "date" / "time" / "boolean" / None
cell.row, cell.col   # 0-indexed position
cell.address         # spreadsheet-style address, e.g. "A1", "AZ12"
cell.is_formula      # True if the cell holds an ODF formula
cell.is_empty        # True if no value/text/format/formula is set
cell.style_name      # its own style's name ("ce9"), None if it has none - see Styles
```

`Cell` supports the usual numeric conversions (`int()`, `float()`, `round()`, `abs()`, `-`,
`+`, `math.trunc/ceil/floor`) and comparisons (`==`, `<`, `>`, `<=`, `>=`), all operating on
`cell.value`. Comparing an empty cell (`value=None`) to a numeric cell raises `TypeError`, just
like plain Python (`None < 3.4`).

A cell holding several lines (Ctrl+Enter in a spreadsheet) is one `<text:p>` paragraph per
line in ODF — `cell.text` and a string `cell.value` join them with `\n`, and writing a value
containing `\n` writes one paragraph per line in return (a literal newline *inside* a
paragraph is plain whitespace to ODF, so it would not survive).

Whitespace reads as the spreadsheet shows it. ODF writes what has to survive a consumer that
collapses whitespace as elements — `<text:s text:c="3"/>` for three spaces, `<text:tab/>`,
`<text:line-break/>` (Shift+Enter, read as `\n`) — and `cell.text` turns them back into
characters; spaces written literally by some other producer read as written, as LibreOffice
shows them. Writing encodes runs the way LibreOffice does: `"a   b"` becomes
`a <text:s text:c="2"/>b`, a leading space `<text:s/>`, a tab `<text:tab/>`.

Available formats are listed in `odsslicer.FORMATS` (ODF format -> conversion callable).

### Dates, times and durations

ODF stores a date cell as a date or a date-time, and a time cell as a *duration*, which only
reads as a time of day when it is shorter than one and its format shows a time of day.
`cell.value` follows the value and the cell's format:

| Stored in the file | `cell.value` |
| --- | --- |
| `office:date-value="2023-11-30"` | `date(2023, 11, 30)` |
| `office:date-value="2023-11-30T13:00:00"` | `datetime(2023, 11, 30, 13, 0)` |
| `office:time-value="PT09H30M00S"` | `time(9, 30)` |
| `office:time-value="PT07H30M00S"`, shown `07:30` in `[HH]:MM` | `timedelta(hours=7, minutes=30)` |
| `office:time-value="PT12H30M15.5S"` | `time(12, 30, 15, 500000)` |
| `office:time-value="PT128H45M00S"`, shown `128:45:00` | `timedelta(hours=128, minutes=45)` |
| `office:time-value="-PT01H30M00S"`, shown `-01:30:00` | `timedelta(hours=-1, minutes=-30)` |

- A duration reads as a `timedelta` in a format counting time in full — `[HH]:MM:SS`, as
  LibreOffice writes an elapsed time, and as odsslicer formats a `timedelta` written into a
  cell with no format — and whenever it is 24 hours or more, or negative; as a `time` when it
  lies within a day, in any other format. A `timedelta` written reads back as one, and a
  new format — `cell.style.number_format`, `cell.style` — reads the value again.
- One column can therefore mix `time` and `timedelta`, and a column of date-times can mix
  `datetime` and `date`: LibreOffice saves a date-time falling on midnight as a bare date.
  `Sheet.sort` orders either mix.
- LibreOffice saves a date-time displayed with a time-only format as the duration since
  30 December 1899 (`PT1086253H00M00S`): it reads as a large `timedelta`, and
  `value % timedelta(days=1)` gives back the time of day.
- A UTC offset, which spreadsheet files rarely carry, is applied and dropped: the value
  reads in UTC, as LibreOffice reads it.
- A value that cannot be read as its declared type (a malformed date, a duration counted in
  years or months) does not make the sheet unreadable: the cell reads as its displayed text,
  `cell.raw_value` keeps the value as written, and loading the sheet emits one `UserWarning`
  naming such cells.

pandas still fails here: as of pandas 3.0.5, `read_excel(..., engine="odf")` raises
`hour must be in 0..23` on a sheet holding a duration of 24 hours or more
([Stack Overflow question 71646358](https://stackoverflow.com/questions/71646358)).

### Arrays (`ArrayValues`)

Any multi-cell selection (`sheet[0]`, `sheet[:, 0]`, `sheet["A1:B3"]`, iterating over a
`Sheet`...) returns an `ArrayValues`, a wrapper around a list of `Cell` (1D) or a list of
lists of `Cell` (2D):

```python
arr = sheet["A1:B3"]
arr.dimension     # 0 (a single cell), 1 (row/column), or 2 (block)
arr.size           # numpy-style shape, e.g. (3, 2)
arr.to_list()       # raw values (list or list of list), without the Cell objects
arr.to_numpy()      # np.array of the values
arr.to_vector()     # for a (n, 1) shape: a 1D ArrayValues of size (n,)
arr[0]              # indexing into the underlying list(s) of Cell
```

Equality (`==`) between two `ArrayValues` compares the values (`to_list()`), not the identity
of the `Cell` objects. `.value` and `.formula` are also writable on a selection — see
[Writing a range at once](#writing-a-range-at-once).

### Iteration

```python
for row in sheet:              # equivalent to sheet[:]
    for cell in row:
        print(cell.address, cell.value)
```

### Address conversion helpers

`sheet[...]` reads a text address as an index or a slice, row first:

| Notation      | Indexes as                                 |
|---------------|------------------------------------------|
| `"A1"`        | `sheet[0, 0]` — one cell                    |
| `"1"`         | `sheet[0]` — one row                        |
| `"A"`         | `sheet[:, 0]` — one column                  |
| `"A1:B3"`     | `sheet[0:3, 0:2]`                          |
| `"A1:C1"`     | `sheet[0, 0:3]` — one row, so `(3,)`        |
| `"A:B"`       | `sheet[:, 0:2]`                            |
| `"1:2"`       | `sheet[0:2]`                               |

An address that is none of these raises `ValueError`, saying what is wrong: `"1A"` or `"a1"`
(not an address), `"A0"` (rows are numbered from 1), `"A:2"` or `"A1:B"` (a range joins two
cells, two columns or two rows), `"B:A"` (a range runs from its first row and column to its
last).

`string_address(row, col)` turns a 0-indexed position into an address (`"A1"`, `"AZ12"`...), and
`string_to_col("AZ")` column letters into a 0-indexed column; both use the usual spreadsheet
bijective base-26 numbering (`Z` = 25, `AA` = 26, `AZ` = 51, `BA` = 52...). A cell knows its own
address: `cell.address`.

```python
from odsslicer import string_address, string_to_col

string_address(0, 27)   # "AB1"
string_to_col("AZ")     # 51
```

---

## 2. Writing values

### `Cell.value` and `save()`

```python
sheet["A1"].value = "new text"
sheet["A2"].value = 42.5
sheet["A3"].value = True
sheet["A4"].value = date(2026, 12, 31)
sheet["A5"].value = time(9, 30)
sheet["A6"].value = datetime(2026, 12, 31, 18, 30)
sheet["A7"].value = timedelta(hours=128, minutes=45)   # stored as PT128H45M00S
sheet["A8"].value = None              # clears the cell

table.save("modified_workbook.ods")    # or table.save() to overwrite the source file
```

Accepted types: `str`, `int`/`float`, `bool`, `datetime.date`, `datetime.datetime`,
`datetime.time`, `datetime.timedelta`, and `None` (clears). Writing a number over a cell
already formatted as `percentage` or `currency` keeps that format. Writing over a cell that
held a formula erases the formula (`is_formula` becomes `False`).

What stands for one of those types goes too, and reads back as it: numpy's scalars — its
integers, floats, booleans, `datetime64` and `timedelta64`, what pandas hands out, and a numpy
array for a range (`sheet["A2:C9"].value = df.to_numpy()`) — a `decimal.Decimal`, as database
drivers return `NUMERIC` columns, or any other number. NaN, and numpy's `NaT`, are missing
values: they leave the cell empty, as pandas writes them to a spreadsheet — LibreOffice would
show a NaN as 0, and count it in sums and averages. An infinite number raises `ValueError`,
as does a `datetime64` past the year 9999.

A date or time value reads back at once the way a reload would read it (see
[Dates, times and durations](#dates-times-and-durations)): a `timedelta` within a day comes
back as a `time`, and an aware `datetime` is written in UTC and comes back without its offset.

A date or time written into a cell with no number format gets the one LibreOffice would give
it if typed there: the standard format of the document's locale, its default language in
`styles.xml`. Without one, LibreOffice shows a date past the declared columns as a serial
number (44627), and wraps a duration of 128 hours around the clock (08:45:00).

| Written | fr-FR document | en-US document | no language |
| --- | --- | --- | --- |
| `date(2022, 3, 7)` | `07/03/22` | `03/07/22` | `2022-03-07` |
| `datetime(2022, 3, 7, 13, 45, 30)` | `07/03/22 13:45` | `03/07/22 01:45 PM` | `2022-03-07 13:45:30` |
| `time(9, 30)` | `09:30:00` | `09:30:00 AM` | `09:30:00` |
| `timedelta(hours=128, minutes=45)` | `128:45:00` | `128:45:00` | `128:45:00` |
| `timedelta(hours=7, minutes=30)` | `07:30:00` | `07:30:00` | `07:30:00` |

The formats of 67 locales are built in, as LibreOffice 25.8 defines them; any other locale
gets ISO 8601, as does a document with no language. A cell that already has a number format
keeps it, whatever its kind, as in LibreOffice — a date format of its own, its column's, or
even a currency one. Every cell given a format shares one number format and one cell style,
rather than getting a style of its own; `ODSReader.new()` documents are in French (fr-FR).

`ODSReader.save(path=None)` rewrites the `.ods`: `content.xml` and `meta.xml` are regenerated
from the in-memory trees; every other zip member (`styles.xml`, `settings.xml`,
`manifest.xml`, a chart's own content, thumbnail...) is copied through byte for byte from the
source file, unless the library wrote to its tree, and the ODF convention (`mimetype` first,
uncompressed) is respected. With no argument, `save()` overwrites the source file — except for
a document created with `ODSReader.new()`, which has no source file and requires an explicit
path.

Copying by default is what makes “values change, styling does not” a property of the code
rather than a hope. Parsing XML and serialising it back is faithful in meaning but not to the
byte, and the difference is measurable: on the eight test fixtures a round trip keeps the order
of the attributes and the XML declaration as written, but writes `&apos;` and `&quot;` out as
characters (up to 123 per part) and collapses an empty element to `<x/>` — only the parts Excel
wrote come back byte for byte. It is faithful in meaning, though: the canonical form (C14N) of
every part written out of its tree is identical to the original's, on all eight fixtures —
including every run of whitespace, which lxml keeps as written, for any element:
`<number:text>   </number:text>` is a number format whose padding a parser squeezing whitespace
would lose (34 such nodes across three of those fixtures; BeautifulSoup did, before 0.14.2). A
part nothing touched never goes through any of it, so none of it can reach a file where only
values were edited.

A write into a part that is copied through has to say so: the library records it
(`_Package.touch`, or `_Package.touch_tag` for a write into a tag found rather than made), and
`save()` serialises that part — `add_condition` on a number format of `styles.xml`, the one
behind a named cell style, is such a write. An edit nothing recorded would be dropped by the
copy, silently: every such path is under test.

`save()` never writes into the workbook itself: it writes the new file under a temporary name
in the same folder (`.name.ods.<random>.tmp`), has it reach the disk, then renames it over the
target in one step. A program reading the workbook meanwhile gets the old version or the new
one, never a partial file, and a save that fails or is interrupted (an exception, Ctrl-C)
leaves the old version as it was, with no temporary file behind — a crash or a power cut can
leave one, to delete. As the saved file is a new file:

- it keeps the permissions of the one it replaces, and a file saved to a new path gets the
  default permissions of any new file;
- a symbolic link is followed and stays as it was, but another hard link to the old file
  keeps the old content;
- saving needs write access to the folder, not just to the file, and a read-only file raises
  `PermissionError`;
- on Windows, a file another program keeps open cannot be replaced: `save()` raises
  `PermissionError` and leaves the file as it was.

With `recalculate=True`, LibreOffice's result replaces the workbook the same way, through a
temporary file and a rename — see
[Recalculating with LibreOffice](#7-recalculating-with-libreoffice).

### Writing a range at once

`sheet[...]` (a slice, not a single cell) is writable, for both `.value` and `.formula`:

```python
sheet["A1:A3"].value = 0                # broadcasts 0 to every cell in the range
sheet["A1:C1"].value = [1, 2, 3]        # element-wise, must match the selection's shape
sheet["A1:B2"].value = [[1, 2], [3, 4]] # 2D, same idea
sheet["A1:C1"].formula = "SUM(B1:B10)"  # broadcasts the same formula to every cell
```

See [Formula templates with `{r}`/`{c}`](#formula-templates-with-rc) for per-cell varying
formulas across a range.

### Automatic unrolling of repeated and merged cells

ODS compresses identical rows/columns into a single XML element shared between several
`Cell`s, and represents a merge via a top-left "master" cell plus hidden
`table:covered-table-cell` cells. Writing to one of these cells automatically "unrolls" the
structure involved — the compressed row/column is split into individual elements, and/or, for
a hidden cell, the merge is undone — before the new value is applied:

```python
sheet["C5"].value = 42   # C5 was part of a block of 6 compressed rows: the block is split
                          # into 6 independent rows, only C5's value changes, the other
                          # cells in the block keep their original value
```

Writing to a merge's master — a value, a formula, a style — keeps the merge, as typing into the
merged cell does in LibreOffice: a long date written into a title merged across three columns
still spans them. Writing to a hidden cell undoes the whole merge, since the value written would
stay hidden otherwise: every previously hidden cell becomes independent again and reveals its
own value — ODF already stores it internally under `table:covered-table-cell`, exactly as
LibreOffice would when manually un-merging. `Cell` objects already obtained before the write
remain valid and are automatically repointed to their new individual XML element;
`sheet.size` never changes as a result of unrolling.

### Automatic sheet growth

Writing to an address outside the current extent (`sheet.size`) grows the sheet instead of
raising — existing rows are widened with blank cells if needed, then new full-width blank
rows are appended — including growing a completely empty sheet (`size == (0, 0)`):

```python
sheet.size            # (9, 2)
sheet["E12"].value = "corner"
sheet.size            # (12, 5): rows 10-12 added, columns C-E added, everything else blank
```

A plain read (`sheet["Z1"].value` with no assignment) never grows anything — only a write
triggers growth. New rows/cells don't inherit any particular style.

Growing first takes back what the file holds past `sheet.size`: with columns D to R empty
but formatted, writing to D1 lands in D1 and keeps D1's formatting. So with the rows below
the data: a chart anchored in row 16, past the grid, stays there when a footer is written in
row 18. A run of repeated rows is widened once for all its rows, and writing into it then
unrolls it, as above.

### Displayed text: how `.text` is produced on write

ODF stores both a cell's value (`office:value`) and the text as displayed (`text:p`), formatted
per the document's locale. On write, `odsslicer` produces that text in three layers, first one
that applies wins — except for dates and times, which try the second one first:

1. **Learn from an example.** It looks for another cell of the same format in the document
   (preferring the cell's own prior content), compares its raw value to its displayed text to
   infer a pattern (decimal separator, decimal count, prefix/suffix, or a date pattern), checks
   the pattern reproduces the example exactly, and applies it:

   ```python
   sheet["A6"].text    # "200,00 %" (value 2.0)
   sheet["A6"].value = 0.5
   sheet["A6"].text    # "50,00 %" — same style as the cell's previous content
   ```

   For "general" numbers (plain `float`, not percentage/currency) only the decimal separator
   is reused — never the decimal count, which would truncate precision.

2. **Read the real format.** If no usable example exists, it reads the cell's own resolved
   `NumberFormat` (see [Number formats](#number-formats)) — decimal places, grouping, currency
   symbol, or a date/time layout from `.components`:

   ```python
   table = ODSReader.new()             # a blank document: nothing anywhere to learn from
   sheet = table.sheet("Sheet1")
   fmt = NumberFormat.create(table, NumberFormatSpec("currency", 2, currency_symbol="$", grouping=True))
   sheet["A1"].style.number_format = fmt
   sheet["A1"].value = 1234.5
   sheet["A1"].text                     # "1 234,50 $" in a French document — read from the real format, not guessed
   ```

   The separators are those of the format's locale, the document's if it names none, as
   LibreOffice shows them — a no-break space between thousands in French, `'` in Switzerland — and
   `1,234.50` for a language outside its table. Real spreadsheet applications recompute the
   display text from the format on open anyway, so this cached text mostly matters to
   `odsslicer`'s own `.text` reads.

   A date or time goes to this layer first: its format gives its layout in full, and every
   date written into a cell with no format gets one (see [`Cell.value` and
   `save()`](#cellvalue-and-save)), while an example could be a cell formatted otherwise.

   ```python
   sheet["A8"].text    # "28/02/21", in a DD/MM/YY format
   sheet["A8"].value = date(2030, 1, 5)
   sheet["A8"].text    # "05/01/30"
   ```

   A duration is shown as LibreOffice shows it: wrapped around the clock by a time format
   (`128:45` shows as `08:45:00`), counted in full by an elapsed-time `[HH]:MM:SS` one. A
   format with AM/PM counts the hours on a 12-hour clock (`01:45 PM`). Days of the week and
   months named in full or abbreviated come in the format's language, else the document's —
   `Sunday, September 27, 2026`, `dim. 27 sept.`, and declined next to a day in the languages
   that decline them, Polish `27 września` — from LibreOffice's own names for 67 locales.
   Fractions of a second come as the format asks, in the locale's separator, and rounded as
   LibreOffice rounds them: never carried into the seconds by a clock format (59.996 s shows
   as `00:59.99`), carried by an elapsed-time one (`00:01:00.00`); without decimals, seconds
   are cut. A format LibreOffice writes with `number:format-source="language"` shows as the
   system's regional settings say, not as its elements do, and a format naming days or months
   in a language outside those 67 cannot be rendered either: its text comes from an example
   instead — a cell shown with the very same format, not merely holding a date — else from
   the third layer.

3. **Plain Python conversion**, only if neither layer applies — ISO for dates and date-times,
   hours in full for a duration (`128:45:00`). For a date or time, that now means a cell
   formatted for another kind of value, such as a currency, which keeps its format.

### Data validation and drop-down lists

`Cell.validation` is what the cell lets a user type into it, a `Validation` — `None` if anything
goes. Assign one to a cell or to a whole selection:

```python
from odsslicer import Validation

sheet["B2:B40"].validation = Validation("list", choices=["yes", "no", "absent"])
sheet["C2:C40"].validation = Validation("list", source="$Lists.$A$2:$A$20")   # entries kept in cells
sheet["D2:D40"].validation = Validation("decimal", "between", 0, 20,
                                        error_title="Mark", error_message="From 0 to 20")
sheet["E2"].validation = Validation("date", ">=", dt.date(2026, 9, 1))
sheet["F2"].validation = Validation("length", "<=", 40)                       # of the text typed
sheet["G2"].validation = Validation("formula", formula="ISNUMBER(G2)")        # anything making it true
sheet["H2"].validation = Validation(input_title="Note", input_message="Free text")

sheet["B2"].validation.choices          # ('yes', 'no', 'absent')
sheet["B2"].validation = None           # takes the rule off
```

| Field | Meaning |
|---|---|
| `kind` | `"any"` (default), `"integer"`, `"decimal"`, `"date"`, `"time"`, `"length"`, `"list"`, `"formula"` |
| `operator`, `value`, `value2` | `=`, `!=`, `<`, `<=`, `>`, `>=` with one value; `between`, `not between` with two, bounds included. A number, a date, a time, or a formula given as text (`"B4+1"`) |
| `choices` or `source` | A list's entries: text and numbers, or the range holding them |
| `formula` | What must be true, for the kind `"formula"` |
| `allow_empty` | The cell may be emptied (`True`) |
| `dropdown`, `sort_choices` | Show the button opening the list (`True`); list the entries in ascending order (`False`) |
| `input_title`, `input_message` | Shown when the cell is selected |
| `on_error` | What becomes of an entry refused: `"stop"` (default) rejects it, `"warning"` and `"information"` let the user keep it, `None` says nothing |
| `error_title`, `error_message` | The message shown then |

- A reference with no `$` counts from the first cell assigned to and moves with the others, as in a
  formula filled down; read from a cell, it is the one that cell has. Anchor the `source` of a list:
  `"A2:A9"` would slide down by one for each row.
- It bears on what a user types: writing `.value` neither checks the rule nor removes it.
- A `Validation` is a frozen record. To change one, give the cell another:
  `cell.validation = dataclasses.replace(cell.validation, allow_empty=False)`.
- A rule odsslicer cannot make sense of reads as the kind `"unknown"`, its text in `formula`; it
  stays as it is in the file and cannot be assigned.
- A cell prepared for typing is often blank and past the data: its rule is read there too.

---

## 3. Files and sheets

### Creating a new file from scratch

`ODSReader.new(sheet_name="Sheet1")` creates a brand new, empty spreadsheet — not backed by
any file on disk — with a single sheet:

```python
table = ODSReader.new()                 # or ODSReader.new(sheet_name="Budget")
sheet = table.sheet("Sheet1")
sheet["A1"].value = "Total"
sheet["B1"].formula = "SUM(A2:A10)"
table.add_sheet("Data")

table.save("new_workbook.ods")          # a path is required: there's no source file to default to
```

A valid, empty ODF document needs several non-trivial pieces beyond `content.xml` — a
`mimetype`, `META-INF/manifest.xml`, `styles.xml`, `meta.xml`, `settings.xml` — so `.new()` is
bootstrapped from a minimal template bundled with the package. Everything else works exactly
as on a document opened from an existing file.

### Adding, renaming, reordering, deleting sheets

```python
summary = table.add_sheet("Summary")    # new empty sheet, appended last
summary.size                              # (0, 0)

table.rename_sheet("Sheet1", "Q4 Budget")
table.move_sheet("Q4 Budget", 0)         # make it the first tab (0-based index)
table.delete_sheet("Data")
```

- `add_sheet` raises `ValueError` for an empty name or one already in use.
- `rename_sheet` also rewrites any formula elsewhere in the document that references the
  sheet by name — `OldName.A1` becomes `NewName.A1` (quoted, `'New Name'.A1`, if needed).
  An unqualified reference within the renamed sheet's own formulas (`.A1`, meaning "this
  sheet") needs no rewrite. Charts, names, filters, validations, conditional formats, pivot
  tables and print ranges follow as well. Raises `KeyError` for an unknown `old_name`, `ValueError` for an
  empty `new_name` or one already in use.
- `move_sheet(name, index)` raises `KeyError` for an unknown name, `ValueError` if `index`
  is out of range.
- `delete_sheet` raises `KeyError` for an unknown name and `ValueError` for the document's
  last remaining sheet (an ODF spreadsheet needs at least one). What was laid on the sheet goes
  with it — its filters, the pivot tables showing there. A formula or a name reading it from
  elsewhere is left as it is: a spreadsheet shows an error there, until a sheet of that name is
  added again, which is how to replace a sheet.

### Protecting a sheet

```python
sheet.protect()                                    # no password
sheet.protect("secret", allow=["select_protected", "select_unprotected", "autofilter"])
sheet.protection                                   # None, or a SheetProtection
sheet.protection.has_password, sheet.protection.allowed
sheet.unprotect()                                  # whatever the password

sheet["B2"].style.protection = "none"              # a cell that stays open to typing
```

A protected sheet refuses changes to its cells in a spreadsheet, but for those whose style says
otherwise, and asks for the password, if there is one, before taking the protection off. `allow`
names what stays allowed: `"select_protected"` and `"select_unprotected"` cells (the default),
`"insert_rows"`, `"insert_columns"`, `"delete_rows"`, `"delete_columns"`, `"autofilter"`, `"pivot"`.

It guards against slips, not against anyone: the content is in the file in the clear, and
`odsslicer` writes to a protected sheet and unprotects it without the password.

### Frozen rows and columns

```python
sheet.freeze_panes = "B2"      # the first row and the first column stay on screen
sheet.freeze_panes = "A3"      # the first two rows, no column
sheet.freeze_panes             # "A3"
sheet.freeze_panes = None      # everything scrolls
```

`freeze_panes` names the first cell that scrolls: what is above it and at its left does not. A
window merely split, whose parts all scroll, reads `None`.

ODF has no place for this in the sheet: it is a setting of the application, in `settings.xml`,
written the way LibreOffice does. A renamed sheet keeps its frozen rows, and rows inserted or
deleted leave their number as it is, as in LibreOffice.

### Page layout and printing

```python
page = sheet.page
page.paper = "A4"                       # or A3, A5, Letter, Legal; page.width, page.height for another
page.orientation = "landscape"
page.margin_top = page.margin_bottom = "1.5cm"      # and margin_left, margin_right
page.fit_width = 1                      # shrunk to one page wide, as many high as it takes
page.scale = 80                         # or a percentage, which replaces the fit
page.center_horizontally = True         # and center_vertically
page.grid = page.headings = True        # the lines between cells, the column letters and row numbers
page.first_page_number = 1              # None goes on from the sheet before

page.header = "Marks"                   # in the middle
page.footer = HeaderFooter(left="{date}", center="{sheet}", right="{page} / {pages}")
page.footer = None

sheet.title_rows = "1:2"                # printed again on every page; title_columns = "A:A"
sheet.print_ranges = "A1:F40"           # or several, each on pages of its own; None for everything
sheet.row_style(20).page_break = True   # row 21 starts a page; column_style(...) the same
```

All of it reads back the same way. In a header or a footer, `{page}`, `{pages}`, `{sheet}`,
`{title}`, `{file}`, `{date}` and `{time}` stand for what they name, a brace meant as one is
doubled, and a newline starts a new line. What formats a part of a header is dropped when it is
written, as is a header of its own for the left pages or the first.

Sheets nobody set up share one page style, "Default": the first write gives the sheet a copy of
its own, so that no other prints differently. These live in `styles.xml`, which is then
written back from its tree instead of being copied through — only then.

Print ranges follow the rows and columns inserted or deleted. Turning the paper swaps its width and
height. A document that gives no paper prints on its country's, A4 or Letter.

---

## 4. Rows, columns and ranges

### Inserting rows and columns

```python
sheet.insert_row(2)              # one blank row before row 2 (0-based): row 2 moves to 3
sheet.insert_rows(2, 5)          # five blank rows at once
sheet.insert_rows(sheet.n_rows)  # the sheet's height as position: below the data
sheet.insert_column(1)           # one blank column before column B
sheet.insert_columns(1, 3)
```

It behaves like a spreadsheet's "insert rows above" / "insert columns before":

- **Formula references follow the cells**, anywhere in the document — see [References
  follow structural edits](#references-follow-structural-edits). A range straddling
  the insertion point stretches (`SUM(A2:A10)` with rows inserted before row 5 becomes
  `SUM(A2:A12)`); a range starting at or below the insertion point moves whole.
- **A merge straddling the insertion point grows** to include the new rows/columns; merges
  above or below simply move.
- **Column widths stay with their columns**: the column definitions shift too, print titles'
  included, and the new columns repeat the definition of the column they push right — its
  width, its visibility, the default cell style of a column formatted as a whole — as
  LibreOffice does.
- **What the file holds past the grid moves too**: a chart or a shape anchored below the
  data, a formatted cell there, moves down with the rows after the insertion point, and
  sideways with the columns.
- **Deleting a row or a column keeps what is anchored in it**: a chart, a shape or an image
  moves into the cell taking its place, at the same address, as LibreOffice keeps it — where
  it used to go with the cell it was anchored to.
- The new rows/columns are **blank** — no values, no styles. Use [`copy`](#copying-cells-and-ranges)
  to bring formatting onto them.

Raises `IndexError` for a position outside `0..n_rows` (or `0..n_cols`), `ValueError` for a
`count` below 1. Files written by LibreOffice or Excel declare the whole 16,384 × 1,048,576
grid through trailing filler rows and columns (1,024 columns before LibreOffice 7.4); on such
a file, insertions give that filler back, so the document never exceeds the application's
maximum, which would make it drop data on open. A smaller sheet grows.

### Deleting rows and columns

```python
sheet.delete_row(3)              # 0-based; shifts every row below it up by one
sheet.delete_rows([3, 7, 20])    # several at once - indexes as they currently are
sheet.delete_column(0)           # shifts every column to its right left by one
```

When removing many rows, prefer one `delete_rows` call: the document-wide formula-reference
adjustment (below) runs once instead of once per row — 10-15× faster for 100 rows, more on
big documents. `delete_rows` validates every index before removing anything (atomic on
`IndexError`), ignores duplicates, and treats indexes as pre-deletion positions.

Any merge intersecting the removed row/column is undone first (see [Merged
cells](#merged-cells)) rather than left with a now-wrong span. Raise `IndexError` for an
out-of-range index. Formula references throughout the document are adjusted — see [References
follow structural edits](#references-follow-structural-edits).

### Copying cells and ranges

`Sheet.copy(source, dest)` copies a cell or rectangular range onto `dest` (its top-left
corner), like a spreadsheet's copy-paste — value, formula (with relative references shifted,
`$A$1` stays put), style, and [what the cell lets one type](#data-validation-and-drop-down-lists)
all come along:

```python
sheet.copy("A1", "C1")           # single cell
sheet.copy("A1:B2", "D5")        # a whole range, same shape at the new anchor
```

Grows the sheet first if needed, and is safe when `source` and `dest` overlap (every source
cell is read before any destination cell is written). A merged source cell copies whatever
value/style it individually carries — the merge itself is not replicated.

### Sorting a range

`Sheet.sort(source, by, *, ascending=True)` sorts the rows of `source` in place, by the values in
column `by` (an absolute column index within `source`):

```python
sheet.sort("A2:C10", by=1)                   # sort rows 2-10 by column B, ascending
sheet.sort("A2:C10", by=1, ascending=False)
```

A stable sort — rows with equal keys keep their relative order — and `None` always sorts last
regardless of `ascending`. Each row's value/formula/style moves together; a formula's
references shift by that row's own displacement, so a same-row formula like `=B2*C2` still
refers to its own, now-relocated row. Raises `ValueError` if `by` falls outside `source`'s
columns.

### Merged cells

A cell's merge state is readable without triggering any automatic un-merging:

```python
cell.is_merged           # True for either the master or one of the hidden/covered cells
cell.is_merge_master     # True only for the top-left cell of the range
cell.is_covered          # True only for a hidden table:covered-table-cell
cell.merge_master        # the top-left Cell of the range, from any cell in it — or None
cell.merge_span          # (n_rows, n_cols), or None
cell.merge_range         # "A1:C2"-style address string, or None
```

`Sheet.merge(address)` merges a rectangular selection into one cell: the top-left cell becomes
the master and keeps its value; every other cell becomes hidden — nothing is erased, its
content just stops showing, exactly as `unmerge` expects. `Sheet.unmerge(address)` undoes the
merge covering `address` (any single cell in the range, master or covered):

```python
sheet.merge("A1:C2")
sheet["A1"].merge_range     # "A1:C2"
sheet.unmerge("B2")         # any cell in the range works, not just the master
```

`merge` grows the sheet first if needed; raises `ValueError` for a single-cell range or if any
cell is already part of another merge. A range already merged the same way is left as it is:
code written for 0.13, where writing into a merge's master undid the merge, merges it again
after the write. `unmerge` raises `ValueError` if `address` isn't a single cell, or isn't part
of any merge.

### Autofilters

```python
sheet.autofilter = "A1:D40"      # buttons on the header row, A1:D1
sheet.autofilter                 # "A1:D40", or None
sheet.autofilter = None          # takes them off, and shows the rows the filter hid
```

The criteria are chosen in the spreadsheet: `odsslicer` keeps those of a file but neither writes nor
applies any. They last as long as the range does: assigning another one — to take in rows added
below, say — drops them and shows every row again. A named database range at that very address gets
the buttons itself. A sheet has one autofilter here; in a file with several, each on its named range,
the first is read, and assigning one takes the buttons off the others.

### Grouping and hiding rows and columns

```python
sheet.group_rows("3:8")                       # a click folds them away
sheet.group_columns("B:D", collapsed=True)    # folded already
sheet.group_rows("3:8", collapsed=True)       # a group that exists: folded, or shown
sheet.row_groups                              # [OutlineGroup("3:8", level=1, collapsed=True)]
sheet.ungroup_rows("3:8")                     # shown again if it was folded; groups in it stay

sheet.row_style(4).visible = False            # row 5 alone, with no button to bring it back
```

Groups nest: one stands within another, around it or apart from it, and `ValueError` says which
group a new one would cut through. A row inserted between the rows of a group joins it, as does
one inserted right after its last — unless it is folded, where the new row would not show —
and one inserted before its first does not; LibreOffice does the same.

`visible` reads `False` for any hidden row: by hand, in a folded group, or by a filter.

Rows and columns printed again on every page are held the same way:

```python
sheet.title_rows = "1:2"
sheet.title_columns = "A:A"
sheet.title_rows = None
```

---

## 5. Formulas

### Writing a formula

`Cell.formula` accepts ordinary spreadsheet syntax — `A1`-style references, `$` for absolute
rows/columns, ranges, `,`-separated function arguments, cross-sheet references:

```python
sheet["C1"].formula = "A2+A3"           # or "=A2+A3" — the leading '=' is optional
sheet["C1"].is_formula   # True
sheet["C1"].formula      # "of:=[.A2]+[.A3]" — normalized to ODF's own syntax
sheet["C1"].value        # None: no calculation engine, nothing computes a cached result

sheet["C2"].formula = "$A$2+$A$3"           # absolute references
sheet["C3"].formula = "SUM(A1:A3)"          # ranges
sheet["C4"].formula = "IF(A1>0,1,-1)"       # comma-separated arguments
sheet["C5"].formula = "Sheet2.A1"           # cross-sheet
sheet["C6"].formula = "'My Sheet'.A1:A3"    # cross-sheet, quoted name
sheet["C7"].formula = "$Élèves.A1"          # an absolute sheet, as LibreOffice makes them
sheet["C8"].formula = None                  # clears the formula
```

Internally ODF uses `[.A1]` for references, `;` between arguments, and an `of:=` language
prefix. Setting `.formula` translates ordinary syntax into that form (commas inside quoted
string literals are left alone). If the formula already contains a `[` it's assumed to be
hand-written in ODF syntax and is passed through unchanged — an escape hatch for anything the
translation doesn't cover (named ranges, 3D references).

Function names are written as given, so they must be the names ODF stores: a function taken
from Excel is usually stored with a `COM.MICROSOFT.` prefix — `COM.MICROSOFT.CONCAT(A1,B1)`,
where a plain `CONCAT(A1,B1)` shows as `#NAME?` in LibreOffice.

Writing a formula auto-materializes repeated/merged cells and auto-grows the sheet if needed;
writing `.value` or `.formula` clears the other.

There's no formula evaluator: `.value` reads back as `None` until a real spreadsheet
application opens the file and recalculates — this matches how ODF represents a formula with
no cached result.

### Reading a formula back in ordinary syntax

`.formula` always returns the raw ODF form. `.formula_friendly` translates it back to ordinary
syntax — the exact reverse of what `.formula = "..."` accepts:

```python
cell.formula
# 'of:=IF(OFFSET([$Notes.$C$3];[.I$1];[.$A3]+[.$A$1])=0;"";OFFSET([$Notes.$C$3];[.I$1];[.$A3]+[.$A$1]))'
cell.formula_friendly
# '=IF(OFFSET($Notes.$C$3,I$1,$A3+$A$1)=0,"",OFFSET($Notes.$C$3,I$1,$A3+$A$1))'
```

`None` if the cell has no formula. Best-effort: a construct the write-side translation doesn't
cover is passed through untranslated rather than guessed at.

### Filling a formula across a range

`Cell.fill_formula(target)` copies a cell's formula into every cell of `target`, shifting
relative references the way a spreadsheet's fill handle does — a `$`-anchored reference stays
put on whichever axis it locks:

```python
sheet["B2"].formula = "$A1+1"
sheet["B2"].fill_formula("B3:B10")
# B3 -> "=$A2+1", B4 -> "=$A3+1", ..., B10 -> "=$A9+1"
```

`target` can be an address string or a selection (`sheet["B3:B10"]`), in any direction.
Raises `ValueError` if the source cell has no formula, or if a shifted reference would fall
off the sheet.

### Formula templates with `{r}`/`{c}`

`.formula` on a range can use `{r}`/`{c}` placeholders, expanded **per cell** using that
cell's own 1-indexed row/column:

```python
sheet["A2:A10"].formula = "$A{r-1}+1"
# A2  -> "of:=[.$A1]+1"
# A3  -> "of:=[.$A2]+1"
# ...
# A10 -> "of:=[.$A9]+1"
```

A placeholder can hold a small arithmetic expression (`+`, `-`, `*`, `//`) over `r`/`c`.
`{c}` is always a plain **column number** (1-indexed), not a letter. A pattern with no `{...}`
broadcasts as-is.

Escape literal braces (e.g. an array constant `{1,2,3}`) by doubling them, like
`str.format`; the doubled content is passed through completely untouched:

```python
sheet["A1"].formula = "SUM({{1,2,3}})"   # -> "of:=SUM({1,2,3})"
```

Only what you write is expanded: a formula read from the file keeps its braces, text or an
inline array, when an edit rewrites its references — structural edits, `copy`, `sort`,
`fill_formula`, `rename_sheet`.

### References follow structural edits

Several operations rewrite formulas so they keep pointing at the same cells:

- `delete_row`/`delete_column`: every formula in the document that points into the affected
  sheet (its own formulas, and any other sheet's formula qualified with its name) has
  references past the removed row/column shifted:

  ```python
  sheet["C5"].formula = "A6+A7"
  sheet.delete_row(3)             # above both A6 and A7 — both shift up by one
  sheet["C4"].formula_friendly    # "=A5+A6" — C5's own content, now at C4
  ```

  As in LibreOffice, a range whose first or last row is removed keeps the rows left of it —
  deleting row 3 turns `SUM(A2:A3)` into `SUM(A2:A2)` — and a reference to a removed cell, or
  a range removed whole, becomes `#REF!` (`[#REF!]` in the file), which LibreOffice shows as
  such.

- `insert_rows`/`insert_columns`: references at or past the insertion point move forward, `$`
  locks included (the referenced cell moved, the formula wasn't filled):

  ```python
  sheet["C1"].formula = "SUM(A2:A3)+$A$7"
  sheet.insert_rows(2, 3)         # inside A2:A3, above A7
  sheet["C1"].formula_friendly    # "=SUM(A2:A6)+$A$10"
  ```

- `rename_sheet`: explicitly qualified references (`OldName.A1`) are rewritten to the new
  name; unqualified ones within the sheet itself need no change.

All of them take references to other sheets in the forms LibreOffice writes: an absolute
sheet (`$Sheet2.A1`, what clicking a cell of another sheet gives), a name starting with an
accented letter, unquoted (`Élèves.A1`), and a range whose end, with no sheet name of its own,
is on its start's sheet (`$Sheet2.A1:.A5`).

A whole column or row (`$Data.C:.C`) follows too, and a range that runs to the last row of the
sheet still does after an insertion. A range over several sheets (`$Jan.A1:$Mar.B9`) is left as
it is: it is one rectangle for all of them, which the edit of one sheet cannot move.

What holds ranges outside the cells follows the same edits, `rename_sheet` included:

| What | Deleted whole |
| --- | --- |
| charts: their ranges, and the cell their frame ends in | keep their address |
| named ranges and expressions | `#REF!` |
| conditional formats, and the cells their conditions name | removed |
| validations: the cells their conditions name | `#REF!` in the condition |
| filters, sorts and subtotals (database ranges) | removed |
| pivot tables: their source, and where their result is | keep a row or a column |
| print ranges, scenarios | keep a row or a column |
| label ranges, consolidations, sparklines | removed |
| form controls bound to cells | unbound |

- A filter, a sort or subtotals stay on their columns when one is inserted or deleted among
  them; a criterion on a deleted column goes with it.
- A relative reference in a **name** (`[.B6]`) is an offset from the cell using the name, and
  does not move.
- Conditions count their relative references from the first cell they apply to. When it is
  deleted, the others keep the condition they had, where LibreOffice turns it into `#REF!`.
- Inserted cells are blank: rows inserted inside a conditional format's range are in it, but have
  no validation until you give them one.

Other operations:

- `copy`, `sort`, `fill_formula`: relative references shift by the displacement; `$`-anchored
  ones stay put.

Since there's no calculation engine, any formula whose text changes has its cached displayed
value cleared — it shows blank until a real spreadsheet application recalculates it.

---

## 6. Pivot tables

`Sheet.create_pivot_table(source, target, *, rows=..., columns=..., values=..., name=...)` writes
a pivot table's ODF definition ("data pilot table" in ODF terms) — same philosophy as
formulas: `odsslicer` describes what to compute, a real spreadsheet application computes it:

```python
# source data with a header row: Category | Region | Amount
sheet.create_pivot_table(
    "A1:C100",                     # source range (first row = field headers)
    "E1",                          # top-left of where the result will go
    rows=["Category"],             # row categories
    columns=["Region"],            # column categories
    values={"Amount": "sum"},      # aggregated field -> function
    name="SalesPivot",             # optional, defaults to "DataPilotTable{n}"
)
```

`source` may be sheet-qualified (`"Data.A1:C100"`) to pull from another sheet. Valid
aggregation functions: `"sum"`, `"average"`, `"count"`, `"countnums"` (numeric values only),
`"max"`, `"min"`, `"product"`, `"stdev"`, `"stdevp"`, `"var"`, `"varp"`. Raises `ValueError`
for a field not found in the source's header row, an unknown function, or a name already in
use.

**Unlike a formula, a pivot table is not recomputed automatically on open.** Every conformant
reader recalculates formulas on load; a pivot table needs an explicit refresh (Data > Pivot
Table > Refresh in LibreOffice) before its result appears at `target`. Confirmed against a
real LibreOffice: a file holding only the definition opens fine, the definition is fully
recognized and editable from the pivot UI, but the target area stays empty until refreshed.
`odsslicer` writes only the definition, never a computed grid — unless you let LibreOffice do
it for you with [`recalculate()` / `save(recalculate=True)`](#7-recalculating-with-libreoffice),
which refreshes every pivot table and materializes its output.

### Charts

```python
sheet.create_chart("A1:C13", "E1", kind="line", title="In and out", x_title="Month", y_title="€")
report.create_chart("Data.A1:B6", "B2", kind="pie", width="12cm", height="8cm")
```

`Sheet.create_chart(source, target, *, kind="column", title=None, x_title=None, y_title=None,
stacked=False, legend=None, width="16cm", height="9cm")` draws the cells of `source` in a chart whose
top left corner is that of the cell `target`.

- The first row of `source` names the series, one a column. Its first column holds the categories, or
  the abscissas of a scatter chart, unless it is the only column. `source` may name another sheet.
- `kind` is `"column"`, `"bar"` (the same, lying), `"line"`, `"area"`, `"pie"` — of a single series —
  or `"scatter"`. The first four can be `stacked`.
- A chart of several series and a pie have a legend, unless `legend` is `True` or `False`.

Unlike a pivot table, a chart needs no refresh: the spreadsheet draws it from the cells on opening. Its
ranges [follow structural edits](#references-follow-structural-edits), like those of the charts the
file already had, and it moves with the cell it is anchored to.

A chart is made once: `odsslicer` lists, changes and removes none. Its colors, fonts and scales are
LibreOffice's defaults, to be changed there.

---

## 7. Recalculating with LibreOffice

`odsslicer` has no calculation engine of its own — formulas are written but not evaluated
(`.value` is `None`), and pivot tables are written as definitions only. `recalculate(path)`
closes that gap by delegating to a **local LibreOffice**, run headless: it opens the file,
recalculates every formula (including ones whose cached value went stale because you changed
an input cell), refreshes every pivot table (materializing its output grid), and replaces the
file with the result:

```python
from odsslicer import ODSReader, recalculate

table = ODSReader("workbook.ods")
sheet = table.sheet("Sheet1")
sheet["A2"].value = 100.0                 # A5 = SUM(A2:A3) now has a stale cached value
sheet["C1"].formula = "A2*2"              # fresh formula, no value yet
sheet.create_pivot_table("A1:B50", "E1", rows=["Category"], values={"Amount": "sum"})

table.save("out.ods", recalculate=True)    # save, then let LibreOffice compute everything

computed = ODSReader("out.ods")            # reopen to read the results back
computed.sheet("Sheet1")["A5"].value        # 103.0 — recomputed, not the stale 6.4
computed.sheet("Sheet1")["C1"].value        # 200.0
computed.sheet("Sheet1")["E1"].value        # "Category" — the pivot's output grid is now real cells
```

`save(path, recalculate=True)` is a convenience for `save(path)` followed by
`recalculate(path)`; the standalone function works on any existing `.ods` file. The in-memory
document is *not* reloaded — reopen the file to read computed values. A run takes a couple of
seconds (LibreOffice start-up).

**How it works, and what it needs.** LibreOffice is started with a throwaway user profile in a
temporary directory (`-env:UserInstallation=…`), so your own LibreOffice profile is never
touched, and it runs a small script through LibreOffice's *own* embedded Python via the
scripting framework — no system-side `python-uno` is required, only the `soffice` executable.
The subprocess environment is shielded automatically: your Python's `PYTHONPATH`/`PYTHONHOME`/
`LD_LIBRARY_PATH` — and any foreign interpreter on `PATH`, e.g. an active venv — are kept away
from LibreOffice's embedded interpreter, which would otherwise crash on some builds.
LibreOffice re-saves the whole file in its own serialization, exactly as if you had opened it
and hit Save, so expect it to grow and be normalized.

**Replacing the file.** LibreOffice loads the workbook where it is, then saves its result to a
temporary file next to it (`.name.ods.<random>.tmp`), in the workbook's own format, and
`recalculate()` renames that file over the workbook once LibreOffice reports the save complete
— as `save()` does, with the same consequences (see [`Cell.value` and
`save()`](#cellvalue-and-save)). A program reading the workbook meanwhile gets the old version
or the recalculated one, never a partial file, and a run that fails, times out or is
interrupted (Ctrl-C) leaves the workbook as it was, with no temporary file behind. On macOS and
Linux, a timeout or Ctrl-C also stops LibreOffice itself, whatever wrapper script started it —
Homebrew's `soffice` is one — and deletes the lock files it leaves next to the workbook.

**Configuring the command.** The command line lives in one module-level list you can edit at
the top of your script:

```python
import odsslicer
odsslicer.LIBREOFFICE_COMMAND          # ["soffice", "--headless", "--norestore", "--nologo", "--nodefault"]
odsslicer.LIBREOFFICE_COMMAND[0] = "/opt/libreoffice/program/soffice"   # a specific build
```

The first element is the executable; the rest are the flags every run gets (the throwaway
profile and the script URL are appended per call). A bare name is looked up on `PATH`, then in
the usual install locations (macOS app bundle, `/usr/bin`, `/usr/lib/libreoffice`, `/opt`,
snap, Windows `Program Files`); an explicit absolute path is taken at its word. Raises
`FileNotFoundError` if no executable can be found, `PermissionError` for a read-only workbook,
before LibreOffice starts, and `RuntimeError` if LibreOffice fails, times out (`timeout=120`
seconds by default), or runs but doesn't save the result (which is how a silently-not-executed
script shows up — e.g. when another LibreOffice instance already owns the profile). When the
script itself raised, the `RuntimeError` gives its traceback.

### Running LibreOffice yourself

What `recalculate()` does to start LibreOffice is public, for code that runs it for something
else — a macro of its own, a conversion:

- `find_libreoffice()` returns the executable, found as described above from
  `LIBREOFFICE_COMMAND[0]`, and raises `FileNotFoundError` if there is none;
- `libreoffice_command(profile)` returns the command starting it headless on a user profile of
  its own, in the folder `profile`: the executable, the flags of `LIBREOFFICE_COMMAND[1:]`, and
  `-env:UserInstallation=` the folder's URL. LibreOffice creates the profile if the folder holds
  none. Append what it should do;
- `libreoffice_environment(environ=None)` returns a copy of `environ` (`os.environ` by default)
  shielded as described above: without `PYTHONPATH`, `PYTHONHOME`, `LD_LIBRARY_PATH` and
  `DYLD_LIBRARY_PATH`, and with a `PATH` that leaves out every folder holding a `python3`, and
  ends with the system's `/usr/local/bin`, `/usr/bin` and `/bin` on macOS and Linux.

```python
import subprocess
import tempfile
from pathlib import Path

from odsslicer import libreoffice_command, libreoffice_environment

with tempfile.TemporaryDirectory() as tmp:          # a throwaway profile
    command = [*libreoffice_command(Path(tmp) / "profile"),
               "--convert-to", "csv", "--outdir", "csv", "workbook.ods"]
    subprocess.run(command, env=libreoffice_environment(), check=True, timeout=120)
```

A Python macro of your own runs as `recalculate()` runs its: written into the profile's
`user/Scripts/python` folder before LibreOffice starts, and named on the command line by its URL,
`vnd.sun.star.script:<file>.py$<function>?language=Python&location=user`. It takes no
arguments: pass them in variables of the environment `libreoffice_environment()` returns.
`soffice` exits with status 0 even when the macro raises, or does not run: have the macro write
a report to a file, and read it. And on a timeout, `subprocess.run()` kills the process it
started, on some installs a wrapper script (Homebrew's `soffice` is one), not LibreOffice: start
it in a session of its own (`start_new_session=True`) and kill its process group, as
`recalculate()` does.

### From the command line

LibreOffice's own command line does a similar round trip without Python: `--convert-to` loads
each file and saves it again, and an `.ods` converted to `.ods` comes out with the results of
its formulas cached in it:

```bash
soffice --headless --convert-to ods --outdir recalculated/ workbook.ods
```

`soffice` is `/Applications/LibreOffice.app/Contents/MacOS/soffice` on macOS, `soffice` or
`libreoffice` on Linux; `--convert-to` has been there since the LibreOffice 3.x series. What
follows was verified with LibreOffice 25.8.4 on macOS, and against its source code:

- **It never overwrites its input.** The result goes to `--outdir` (the current directory by
  default) under the input's name, and pointing `--outdir` at the input's own folder fails with
  `Error: Please verify input parameters... (SfxBaseModel::impl_store <…> failed:
  0x4c0c(Error Area:Sfx Class:Write Code:12))` — while `soffice` still exits with status 0.
  Convert into another folder, check that the output exists, then move it over the original.
- **What gets recalculated on load.** Formulas without a cached result — every formula whose
  text `odsslicer` rewrote — and volatile functions (`NOW()`, `RAND()`, `INDIRECT()`,
  `OFFSET()`…) always are, and so are formulas in a cell with no style at all, of its own or of
  its column: LibreOffice computes them to find them a number format. The others keep their
  cached results — stale, if `odsslicer` changed a value they read: a total in bold, a formula
  in a column formatted as a whole — unless *Tools > Options > LibreOffice Calc > Formula >
  Recalculation on File Load > ODF spreadsheet (not saved by LibreOffice)* says otherwise; it
  defaults to *Never recalculate*. *Always recalculate* (`ODFRecalcMode` = `0` in the profile)
  forces a full recalculation of every ODF file on load — files saved by LibreOffice included,
  whatever the label says: only *Prompt user* looks at which program saved the file. No
  command-line switch sets it; it lives in the user profile.
- **A profile of its own.** `-env:UserInstallation=file:///…` points LibreOffice at a separate
  profile: that is how to pass the setting above without changing your own, and it keeps the
  run independent of a LibreOffice already open on your desktop.
- **Pivot tables are not refreshed**, *Always recalculate* or not: their output area stays
  empty. Only `recalculate()` refreshes them.
- **References to other workbooks come out as `Err:540`**, whatever the options: only
  `recalculate(update_links=True)` reads them — see
  [References to other workbooks](#references-to-other-workbooks).

A complete run, with a throwaway profile set to *Always recalculate* and the result moved back
in place:

```bash
profile=$(mktemp -d)
mkdir -p "$profile/user"
cat > "$profile/user/registrymodifications.xcu" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="ODFRecalcMode" oor:op="fuse"><value>0</value></prop></item>
</oor:items>
EOF
out=$(mktemp -d)
soffice "-env:UserInstallation=file://$profile" --headless --convert-to ods --outdir "$out" workbook.ods
test -s "$out/workbook.ods" && mv "$out/workbook.ods" workbook.ods
rm -rf "$profile" "$out"
```

### Which one to use

| | `recalculate()` / `save(recalculate=True)` | `soffice --convert-to ods` |
| --- | --- | --- |
| Runs from | Python, right after `odsslicer` writes | any shell, Makefile or CI job |
| Formulas | all recalculated (`calculateAll()`) | all, guaranteed only with *Always recalculate* in the profile |
| Pivot tables | refreshed | left empty |
| Output | the file itself, replaced in one step | a new file in `--outdir`, to move back yourself |
| Failure | raises `RuntimeError` or `FileNotFoundError`, the file left as it was | printed, exit status 0 even when nothing was written |
| Profile | throwaway, set up for you | your own, unless you pass `-env:UserInstallation` |
| References to other workbooks | read with `update_links=True`, for trusted workbooks; `Err:540` otherwise | `Err:540` |

Use `recalculate()` whenever the file comes out of Python code anyway. The command line suits
shell pipelines, batches (`--convert-to` takes several files in one LibreOffice start) and
files `odsslicer` never touched.

### References to other workbooks

A workbook can pull cells from another file, either written out in a formula
(`='file:///…/students.ods'#$Students.B2`) or built at run time, as in `OFFSET(INDIRECT($B$1);…)`
with the address in `B1`. Recalculated headless, those cells come out as **`Err:540`**
("External content disabled") — always with `soffice --convert-to`, and with `recalculate()`
unless you pass `update_links=True` — and `odsslicer` then reads the string `"Err:540"`. This
happens even to a file that displayed them correctly when it was last saved from LibreOffice:

- LibreOffice reads another file for a formula only once link updates are allowed for the
  document — in the application, by the *Allow updating* button of the "Automatic update of
  external links has been disabled." bar. Until then, a formula that needs the other file
  evaluates to `Err:540`. Headless, updates are allowed only to a load that asks for them.
- `INDIRECT()` and `OFFSET()` are volatile, recomputed on every load: a plain conversion, with
  no recalculation option at all, already replaces their cached results with `Err:540`.
- When at least one formula writes the reference out, LibreOffice also saves the values it read
  from that file into the workbook — a hidden sheet named after the file, which `sheets_names`
  lists — and reuses them instead of reading the file, stale or not. A workbook that reaches
  the other file only through `INDIRECT()` saves no such copy.

No command-line switch changes this, and no configuration does either: `--convert-to` loads
files without an `UpdateDocMode`, which Calc treats as "never update links" whatever the
profile says. *Update links when opening: Always (from trusted locations)*, the *Low* macro
security level and a trusted file location, all set together, still gave `Err:540` with
`--convert-to`: they only matter to a load that asks for link updates.

`recalculate()` asks for them when you pass **`update_links=True`**, and so does `save()` with
`recalculate=True` (without it, `save()` raises `ValueError`):

```python
from odsslicer import recalculate

recalculate("workbook.ods", update_links=True)                   # an existing file
table.save("workbook.ods", recalculate=True, update_links=True)  # right after writing it
```

LibreOffice then updates every link of the workbook before recalculating, as *Allow updating*
would: formulas reading another workbook compute from that file as it is now, whether they
write the reference out or build it with `INDIRECT()`, and a saved copy of its values is read
again rather than reused.

**It is off by default, and meant for workbooks you trust**, because it lets the workbook
decide what LibreOffice reads: any file its formulas name, and any URL — `WEBSERVICE()` fetches
one, a reference to a remote workbook downloads it. One formula can read a local file and send
what it read to a server, which is precisely what LibreOffice's check guards against. For its
run, `recalculate()` makes the workbook's folder a trusted location in its throwaway profile —
your own LibreOffice settings stay untouched — and loads the workbook with macros disabled.

Once a run has updated the links, the workbook holds LibreOffice's copy of what it read (see
above), and a later run without `update_links=True` may fall back on that copy, stale, rather
than give `Err:540`: keep passing it for such a workbook.

**What it takes**, should you drive LibreOffice from your own script — this is what
`recalculate()` does, verified with LibreOffice 25.8.4 and against its source:

1. `UpdateDocMode` = `3` (`FULL_UPDATE`) among the load arguments;
2. the workbook's own folder among the profile's trusted file locations — `SecureURL` under
   `/org.openoffice.Office.Common/Security/Scripting`, a list of folder URLs. LibreOffice
   updates links without asking only for a document in a trusted location (or at the *Low*
   macro security level, which trusts everything); anywhere else `FULL_UPDATE` falls back to
   asking, and headless nobody answers. Trusting the other file's folder is not enough. The
   folder URL must be spelled the way LibreOffice spells the document's own URL, which leaves
   characters such as `'`, `&`, `+`, `(` and `)` unescaped where Python's `Path.as_uri()`
   escapes them: written into the profile from Python, it misses folders named with those.
   `recalculate()` sets it from inside LibreOffice, from the URL it loads;
3. a `.uno:UpdateTableLinks` dispatch before `calculateAll()`, so that a saved copy of the
   other file's values (see above) is read again rather than reused. Without such a copy, the
   first two are enough.

The whole script is `_LIBREOFFICE_RECALC_SCRIPT`, in `odsslicer/libreoffice.py`.

## 8. Styles

ODF splits a cell's formatting across two concerns: a `table:style-name` pointing to a
`<style:style>` (the cell's *visual* look — in `content.xml`'s automatic styles or
`styles.xml`'s named styles like `"Good"`), and, separately, a `style:data-style-name`
pointing to a `<number:*-style>` (the cell's real *display format*). `odsslicer` resolves
both, including inheritance via `style:parent-style-name`.

All style classes are importable from the top-level package: `from odsslicer import
CellStyle, NumberFormat, Border, RowStyle, ColumnStyle, TableStyle`.

### Reading a cell's style

```python
style = sheet["A7"].style
style.bold                            # False
style.italic, style.underline, style.strikethrough
style.font_family, style.font_size, style.font_color
style.superscript, style.subscript    # derived from style.text_position
style.background_color                # None, or e.g. "#ffdbb6"
style.horizontal_align, style.vertical_align
style.rotation                         # degrees, or None
style.wrap_text, style.shrink_to_fit
style.writing_mode                     # e.g. "lr-tb"
style.protection                       # raw style:cell-protect value, or None
style.border_top                       # None, or a Border("0.74pt solid #808080")
style.border_bottom, style.border_left, style.border_right
style.diagonal_bl_tr, style.diagonal_tl_br
style.number_format                    # None, or a NumberFormat (see below)
style.cell_properties, style.text_properties   # raw flattened attribute dicts, escape hatch
```

`Cell.style` is `None` only if the cell has no owning `ODSReader`. A cell with no style of
its own resolves to its column's default cell style, where LibreOffice keeps the formatting of
a column formatted as a whole; with neither, it returns a `CellStyle` with every property
`None`/`False`, which a write turns into a real one — carrying the column's formatting over.
A `Border` has `.width`/`.style`/`.color`; ODF's literal `"none"` resolves to `None`.

A `CellStyle` is a view of the document, not a copy of it: each property is read from the XML
when asked for, so a style kept in a variable reads what another view wrote since, and follows
the style the cell shows with now, its value too for a conditional format. The same goes for
`RowStyle`, `ColumnStyle` and `TableStyle`.

### Writing cell styles

Every property above (except `.conditions` on number formats, see below) is writable:

```python
sheet["A1"].style.bold = True
sheet["A1"].style.font_color = "#FF0000"
sheet["A1"].style.background_color = "#FFFF00"
sheet["A1"].style.horizontal_align = "center"
sheet["A1"].style.wrap_text = True
sheet["A1"].style.rotation = 45
```

The first write on a given cell forks it its own private automatic style — off the cell's
current style as parent, so every other already-resolved property keeps applying — and reuses
that same forked style for every later write on the same cell, so setting several properties
never affects any other cell that used to share the original style:

```python
sheet["A1"].style_name                      # None, or some shared style like "ce9"
sheet["A1"].style.bold = True
sheet["A1"].style_name                      # "ocs1" — a new style, private to A1
sheet["A1"].style.italic = True             # reuses "ocs1", doesn't fork again
```

### Copying a style from one cell to another

```python
sheet["B1"].style = sheet["A1"].style   # or = sheet["A1"], or = "ce9" (a raw style name)
sheet["B1"].style = None                # clears B1's style
```

This points the target at the *same* underlying style as the source — safe even if shared,
since a later individual property write forks a private copy on the spot.

### Borders

`border_top`/`border_bottom`/`border_left`/`border_right` accept a `Border`, a raw ODF
shorthand string, or `None`:

```python
sheet["A1"].style.border_top = "0.5pt solid #000000"
sheet["A1"].style.border_bottom = None        # explicitly no border on that side
```

Because the four sides resolve as one block from a single style, setting one side re-writes
the other three explicitly from whatever's currently resolved, so they're never silently
lost. `diagonal_bl_tr`/`diagonal_tl_br` resolve independently: `None` removes the override
(falls back to inherited), the string `"none"` forces no diagonal.

### Number formats

`.number_format` has `.family` (`"number"`/`"percentage"`/`"currency"`/`"date"`/`"time"`/
`"boolean"`/`"text"`), `.decimal_places`, `.grouping`, `.currency_symbol`, `.font_color`, and
for date/time styles `.components` (the ordered layout, e.g. `[("day", "long"), ("text",
"/"), ("month", "long"), ...]`) and `.elapsed`, true for a time counted in full, `[HH]:MM`,
rather than around the clock.

Assign an existing one (from another cell, or by style name), or build one from scratch:

```python
sheet["B1"].style.number_format = sheet["A7"].style.number_format   # or = "N108"

from odsslicer import NumberFormat, NumberFormatSpec

pct = NumberFormat.create(table, NumberFormatSpec("percentage", 1))
eur = NumberFormat.create(table, NumberFormatSpec("currency", 2, currency_symbol="€", grouping=True))
dmy = NumberFormat.create(table, NumberFormatSpec("date", components=[
    ("day", "long"), ("text", "/"), ("month", "long"), ("text", "/"), ("year", "long"),
]))
hm = NumberFormat.create(table, NumberFormatSpec("time", components=[
    ("hours", "long"), ("text", "h"), ("minutes", "long"),
]))
hours = NumberFormat.create(table, NumberFormatSpec("time", components=[
    ("hours", "long"), ("text", ":"), ("minutes", "long"),
], elapsed=True))
sheet["C1"].style.number_format = pct
```

`create(reader, spec)` builds the format a `NumberFormatSpec` describes: its `family`, then
`decimal_places` (by position or by name) and, by name, `grouping`/`min_integer_digits` for
numeric families, `currency_symbol` (required for `"currency"`), `components` (required for
`"date"`/`"time"`, any sequence of pairs, kept as a tuple), `elapsed=True` for a `"time"`
format counting in full — `[HH]:MM`, where 26 hours show as 26:00 rather than 02:00 — and
`font_color` for any family. The spec checks itself when it is made, so a currency without its
symbol raises `ValueError` before anything is written; it is immutable, and can be kept and
reused for several documents. A percentage's
sign goes where LibreOffice's standard format for the document's locale puts it: `50%` in
en-US, `50 %` in fr-FR, a no-break space before it in de-DE, `%50` in tr-TR, and bare after
the number for a locale LibreOffice does not know. `sheet["C1"].style.number_format = None`
removes the format.

### Conditional number formats

A number format can be conditional — e.g. negatives in red. On read,
`Cell.style.number_format` is already resolved against the cell's own value; `.conditions`
(list of `(condition, NumberFormat)`) and `.resolve(value)` on the base format expose the
mechanism:

```python
sheet["A7"].value                              # 2.0
sheet["A7"].style.number_format.name           # "N108P0" — already resolved for this value
sheet["A7"].style.number_format.font_color     # None (only the negative variant is red)
```

Write one with `.add_condition(condition, target)` — `target` applies whenever `condition`
(ODF's `"value()>=0"`-style syntax) matches:

```python
positive = NumberFormat.create(table, NumberFormatSpec("currency", 2, currency_symbol="€"))
negative = NumberFormat.create(table, NumberFormatSpec("currency", 2, currency_symbol="€", font_color="#FF0000"))
positive.add_condition("value()<0", negative)
sheet["A1"].style.number_format = positive
```

Only the comparison subset of ODF's condition language is understood (`value()>=0`,
`value()<100`...); an unsupported condition is never matched, so `.resolve()` falls back to the
base format rather than guessing.

### Row, column and sheet styles

`Sheet.row_style(row)` / `Sheet.column_style(col)` / `Sheet.style` resolve the little
formatting ODF attaches at those levels — all writable:

```python
sheet.row_style(0).height        # e.g. "0.452cm", or None
sheet.row_style(0).optimal_height
sheet.row_style(0).visible
sheet.row_style(0).page_break    # the row starts a page when printed; the same for a column
sheet.column_style(0).width      # e.g. "2.258cm", or None
sheet.column_style(0).visible
sheet.style.tab_color            # the sheet tab's color, or None
sheet.style.visible

sheet.row_style(0).height = "1cm"
sheet.column_style(0).width = "5cm"
sheet.column_style(2).visible = False
sheet.style.tab_color = "#FF0000"
```

Any of the three is `None` if out of range or the `Sheet` has no owning `ODSReader`; a column
is out of range past the columns the sheet declares, which LibreOffice limits to those it
uses. The print titles' columns count where they stand, though LibreOffice declares them
apart, in a group of their own. Like cell styles, the first write forks a private style reused on later writes — since these don't
chain via `parent-style-name`, the fork copies the current properties verbatim, so setting
only `.height` doesn't reset `.visible`.

---

## 9. Cell comments

`Cell.comment` reads a cell's note (`office:annotation`) — `None` if it has none:

```python
cell.comment                                 # None, or a Comment
cell.comment = "Follow up with finance"      # creates one (or replaces an existing one's text)
cell.comment.text                            # "Follow up with finance"
cell.comment.author = "Antonin"
cell.comment.date = datetime.now()
cell.comment.visible = True                  # pinned open, rather than only shown on hover
cell.comment = None                          # removes it
```

`.text` joins ODF's multiple `text:p` paragraphs with `\n` on read, and splits on `\n` back
into paragraphs on write, so a multi-line note round-trips. A comment never interferes with
the cell's own value: writing `.value` keeps the comment.

---

## 10. Cell hyperlinks

`Cell.hyperlink` reads a cell's link URL (a `<text:a>` wrapping the cell's whole text) —
`None` if it has none:

```python
cell.hyperlink                          # None, or a URL
cell.value = "Anthropic"
cell.hyperlink = "https://anthropic.com" # wraps the cell's current text in a link
cell.hyperlink = None                   # unwraps it, leaving the plain text in place
```

Setting a hyperlink on an empty cell gives it empty text to wrap first. Writing a new `.value`
afterwards replaces the text, link included, as in a real spreadsheet. A link on part of the text
is a run's, below.

### Rich text: parts of a cell's text

```python
cell.runs = ["Total ", TextRun("net", bold=True), " en €"]
cell.runs      # [TextRun('Total '), TextRun('net', bold=True), TextRun(' en €')]
cell.value     # "Total net en €"

cell.runs = ["See ", TextRun("the site", hyperlink="https://example.org")]
cell.runs = [replace(run, bold=None) for run in cell.runs]      # dataclasses.replace
```

`Cell.runs` is the text of a cell in pieces, each with what sets it apart from the rest: `bold`,
`italic`, `underline`, `strikethrough`, `superscript`, `subscript`, `font_family`, `font_size`
(`"14pt"`), `font_color` (`"#ff0000"`) and `hyperlink`. `None` leaves a property to the cell's style;
`False` turns it off where the cell has it on. A `TextRun` is a value: change the list and assign it.

`.value` and `.text` are the plain text, as ever: the texts of the runs, joined. Assigning runs makes
the cell a text, as assigning a string to `.value` does; assigning `.value` replaces the text and its
looks alike. Runs looking like one the cell had keep its style, with what `TextRun` has no name for,
such as a shadow. `Sheet.copy` and `Sheet.sort` take it all along.

LibreOffice gives a link the look of the run right before it: put some plain text in between.

---

## 11. Document properties

`ODSReader.properties` gives structured, writable access to `meta.xml` — the document
properties behind LibreOffice's "File > Properties" dialog:

```python
props = table.properties
props.title              # None, or e.g. "Q4 Budget"
props.subject
props.description
props.creator             # who last saved it (dc:creator)
props.initial_creator     # who originally created it
props.generator           # the app that last saved it, e.g. "LibreOffice/25.8..." — read-only
props.keywords            # a list, e.g. ["budget", "2026"]

props.title = "Q4 Budget"
props.keywords = ["budget", "2026"]     # replaces the whole list
props.title = None                       # clears the field
```

Arbitrary custom properties (`meta:user-defined`) are available dict-style; a custom
property's Python type round-trips through ODF's own `meta:value-type` (`str`/`float`/`bool`/
`datetime.date`, anything else raises `TypeError`):

```python
props["Client"] = "Acme Corp"
props["Amount"] = 42.5
props["Approved"] = True
props["Due"] = date(2026, 12, 31)
props["Client"]           # "Acme Corp"
"Client" in props          # True
del props["Client"]
props.custom               # a dict snapshot of every custom property
```

---

## 12. Performance

Measured with `benchmarks/bench.py` (kept in the repo — run it to re-measure on your own
machine): synthetic workbooks of N rows × 5 columns (ids, text, floats, ratios, one formula
column), one fresh process per size, median of three runs; Apple M4, Python 3.14, lxml 6.1, a
load average of 2.7 to 4.3. The last column is 0.16.1, the last release on BeautifulSoup, run
interleaved with 1.0 on the same machine.

| operation | 1,000 rows | 10,000 rows | 100,000 rows | 100,000 rows, 0.16.1 |
|---|---|---|---|---|
| generate + save (bulk writes) | 0.09 s | 0.88 s | 8.9 s | 22 s |
| file size | 0.04 MB | 0.29 MB | 2.8 MB | 2.9 MB |
| open (XML parse) | 2 ms | 21 ms | 0.21 s | 8.0 s |
| first sheet access (`load()`) | 10 ms | 0.10 s | 1.06 s | 1.72 s |
| full read (`to_numpy`) | < 1 ms | 7 ms | 72 ms | 0.35 s |
| read / write one cell | < 1 ms | < 1 ms | < 1 ms | < 1 ms |
| write a 1,000-cell range | 8 ms | 11 ms | 33 ms | 0.34 s |
| `sort` 1,000 rows | 32 ms | 34 ms | 58 ms | 0.41 s |
| `delete_row` (single) | 7 ms | 66 ms | 0.66 s | 0.70 s |
| delete 10 rows, one by one | 56 ms | 0.59 s | 5.9 s | 6.6 s |
| `delete_rows` (10 at once) | 6 ms | 58 ms | 0.59 s | 0.64 s |
| `copy` a 1,000×2 block into new columns | 49 ms | 0.15 s | 1.2 s | 3.5 s |
| `save` | 6 ms | 35 ms | 0.33 s | 3.4 s |
| peak memory (RSS) | 62 MB | 169 MB | 1.26 GB | 2.23 GB |

No operation is slower than with 0.16.1, at any of the three sizes; the deletions, whose cost
is the pass over every formula (below), are the ones 1.0 leaves nearly as they were. On a real
gradebook, `NotesReference.ods` - three sheets, styles, notes, merged and repeated cells -
opening and loading every sheet takes 9 ms instead of 46 (`benchmarks/time_open.py`, median
of 9 fresh processes).

What the numbers mean in practice:

- **Time scales linearly** with document size for whole-document operations (open, save,
  full read), and the per-cell constants are small. **Memory is the real limit**: every
  position of the grid gets a `Cell`, on top of the lxml tree - opening and loading the
  100,000-row × 5-column sheet in a fresh process peaks at 0.85 GB, about 1.7 KB per cell
  (1.38 GB with 0.16.1; the 1.26 GB above includes generating the workbook in the same
  process). Beyond that scale, `odsslicer` is the wrong tool; use a streaming reader like
  `python-calamine` for pure reading.
- **Opening is parsing, loading is building the grid.** `ODSReader(path)` parses the parts
  and stops there; the first access to a sheet builds a `Cell` per position, and that is now
  most of what opening and loading a large sheet costs: 1.06 of 1.27 s at 100,000 rows (7.6 s
  with 0.16.1, where BeautifulSoup built a Python object for every element while parsing). The
  positions a repeated cell or row stands for are copies of its first reading.
- **Local operations don't scale with document size**: reading or writing a cell, writing a
  range, sorting a range — their cost depends on the operation's own size only.
- **Deleting many rows: batch it.** Each `delete_row`/`delete_column` call runs one
  document-wide formula-reference adjustment pass, so a loop of N deletions pays N passes —
  `delete_rows([...])` pays exactly one (10-15× faster for 100 rows at 10k, and growing with
  document size).
- **Copying into new columns** pays for growing every existing row first (`grow_to`) — the
  cost is proportional to the sheet's height, not just the copied block.
- **Keeping whitespace as written cost a few per cent on open, and no memory** (0.14.2 to
  0.16): every part was parsed with its document element named as whitespace-preserving (see
  [`Cell.value` and `save()`](#cellvalue-and-save)), and BeautifulSoup then checked each
  element it opened and closed - lxml keeps it as written, at no cost. Measured on the same synthetic
  workbooks, open time in fresh processes, interleaved, median of 7 runs (3 at 100,000 rows),
  before and after that change on one machine: +1.1 % at 1,000 rows, +1.9 % at 10,000, +2.4 % at
  100,000; peak RSS within 0.5 % at every size.
- A subtle one, fixed in 0.10: writing values of a format with **no example anywhere in the
  document** (e.g. the first dates into a numbers-only sheet) used to trigger a full-document
  scan per cell (~33 ms each on a 10k-row sheet). The display-inference lookups are now lazy;
  the same writes cost ~1 ms each.
- Another, fixed in 0.15.0: **writing past the data grows the sheet one row per cell**, and
  from 0.14.0 each new row was placed after the last one with BeautifulSoup's `insert_after`,
  which finds that row by scanning the table from its first row — so writing a column of N
  rows past the data cost N²/2 comparisons. `generate + save` took 246 s at 100,000 rows
  instead of 32 s (Apple M4, Python 3.14, one fresh process each, the same machine before and
  after); median of 5 interleaved runs of the bulk writes alone: 3.8 s → 3.2 s at 10,000 rows,
  15.7 s → 9.9 s at 30,000. The rows then went in at an index counted from the end of the table,
  and the cost was linear again; since 1.0 each goes right after the one before (lxml's
  `addnext`, in constant time), never by index, which lxml's `insert` walks to.
  `benchmarks/bench_insertions.py` times the edits that place many elements at once, at
  20,000 rows: writing a column past the data 0.44 s (1.04 s with 0.16.1), inserting 20,000
  rows 0.07 s (0.15 s), inserting 10 columns 0.49 s (1.18 s), writing into a run of 20,000
  repeated rows 0.09 s (0.20 s).

### How it compares to other readers

Measured with `benchmarks/compare_readers.py` on the competitors' home turf: a purely
numeric matrix (N rows × 5 float columns, one sheet) read in full into Python values.
Contenders: [`odfdo`](https://pypi.org/project/odfdo/) 3.27 (the other maintained full
read/write library) and [`python-calamine`](https://pypi.org/project/python-calamine/) 0.9
(the Rust streaming reader), with odsslicer 0.16.1 for reference. Fresh subprocess per
measurement, median of 3 runs, library import excluded; same machine as above.

Read time:

| Rows (×5 float columns) | odsslicer 1.0 | odsslicer 0.16.1 | odfdo | python-calamine |
|---|---|---|---|---|
| 100 | 2 ms | 12 ms | 3 ms | < 1 ms |
| 1,000 | 14 ms | 82 ms | 26 ms | 1 ms |
| 10,000 | 134 ms | 0.89 s | 0.25 s | 12 ms |
| 100,000 | 1.4 s | 12.3 s | 2.6 s | 0.12 s |

Peak memory (RSS):

| Rows (×5 float columns) | odsslicer 1.0 | odsslicer 0.16.1 | odfdo | python-calamine |
|---|---|---|---|---|
| 1,000 | 57 MB | 75 MB | 54 MB | 25 MB |
| 10,000 | 139 MB | 277 MB | 119 MB | 33 MB |
| 100,000 | 968 MB | 2.2 GB | 768 MB | 115 MB |

The honest conclusion: **for reading values in bulk, python-calamine is about ten times
faster than odsslicer**, and takes an eighth of its memory at 100,000 rows: it streams from compiled Rust
without building any DOM. Since 1.0, odsslicer reads about twice as fast as odfdo, at a
quarter more memory - before, it was the slowest of the three by far. The gap with calamine is
the structural price of odsslicer's editable model (a full XML tree plus a `Cell` object per
cell carrying formats, styles, formulas and write support), not an accident — and it is why
the README says to use `python-calamine` when all you need is to read values fast.
odsslicer's sweet spot is reading *and rewriting* documents whose formatting must survive.

## 13. Known limitations

- **No calculation engine of its own.** Formulas are written and translated but not
  evaluated by `odsslicer` (`.value` is `None` until a spreadsheet application recalculates),
  and pivot tables are written as definitions only. Use
  [`recalculate()` / `save(recalculate=True)`](#7-recalculating-with-libreoffice) to have a
  local LibreOffice compute both. Without it, LibreOffice recomputes on open only the formulas
  with no cached result — those `odsslicer` wrote or rewrote — the volatile ones, and those in
  a cell with no style at all, its own or its column's: a styled total whose inputs changed
  shows its old result, unless LibreOffice is set to recalculate on load (see [From the
  command line](#from-the-command-line)). A pivot table needs an explicit refresh. Formulas that read another workbook come back
  as `Err:540` from a headless recalculation, unless `recalculate()` updates links
  (`update_links=True`, for workbooks you trust) — see
  [References to other workbooks](#references-to-other-workbooks).
- **Named ranges and 3D references** (`Sheet1:Sheet3.A1`) aren't translated by the friendly
  formula syntax — write them in ODF's bracket syntax directly (the `[` escape hatch).
- **A number in a cell with no number format** shows as Python writes it, `1234.5`, unless another
  cell of the document gives an example to follow (see [Displayed
  text](#displayed-text-how-text-is-produced-on-write)). Real applications recompute it on open.
- **A range over several sheets does not follow structural edits** (`$Jan.A1:$Mar.B9`), nor do
  the arrows LibreOffice's Detective draws. Everything else that names cells does — see
  [References follow structural edits](#references-follow-structural-edits).
- **Not covered:** the criteria of an autofilter, reading or changing a chart once made, embedded images —
  charts and images stay in the file, and structural edits keep them where they belong, see above.
- **Padding after the data is not loaded.** Empty rows repeated more than 1,000 times at the
  bottom of a sheet (LibreOffice and Excel declare its full 1,048,576-row height that way) and
  more than 10 empty columns at its right stay out of the grid, of `sheet.size` and of full
  reads, though not out of the file — so does a last row holding no data: `cell.style` does
  not read the formatting there. Empty rows and
  columns between data are always loaded, however many: a sheet with a value or a note in row
  1,000,000 costs a million rows of memory. A warning is logged if a row-length inconsistency
  remains after that cleanup.

---

## 14. Appendix: notable bug fixes

Bugs found and fixed while developing the module, before the first release — all covered by
regression tests. Those found since are in the
[CHANGELOG](https://github.com/antnardo/odsslicer/blob/master/CHANGELOG.md), each with the
issue it was reported in.

1. **Reading boolean cells**: the `"boolean"` format looked up `office:value` instead of
   `office:boolean-value`, and converted with `bool(s)` — `True` for the non-empty string
   `"false"`. A real ODF boolean always read back as `False`. Fixed.
2. **`Cell.text`/`str(cell)` returned the literal string `"None"`** for a cell whose
   `<text:p>` is empty or spread across several nodes (`<text:span>`), because bs4's
   `p.string` is `None` whenever there isn't exactly one text child. Fixed with
   `p.get_text()` — which in turn dropped the spaces, tabs and line breaks ODF writes as
   elements, fixed in 0.14.3 ([#27](https://github.com/antnardo/odsslicer/issues/27)).
3. **Growing an empty sheet (or one with a trailing empty row) could corrupt it on the next
   save/reload** — `load()` discarded such rows from memory but not from the XML, and
   `grow_to` appended after them. Fixed: stray rows were discarded first — and are now taken
   back into the grid instead, since they can hold charts or formatting
   ([#10](https://github.com/antnardo/odsslicer/issues/10)).
4. **A formula-only cell was wrongly `is_empty`**, so `load()`'s trailing-empty-row trim could
   silently drop it. Fixed: `is_empty` now checks the formula.
5. **Writing to the only sheet of a minimal document failed** — nothing anywhere to copy a
   namespace template from. Both `grow_to` and `_set_text` now fall back to building a
   correctly namespace-qualified element from scratch.
6. **Style forking keyed off the style *name*'s shape** broke as soon as two cells legitimately
   shared a forked style (via `cell.style = other.style`/`Sheet.copy`): editing one silently
   mutated the other. Fixed by tracking ownership on the `Cell` object itself.
7. **A cell's value `text:p` wasn't scoped to direct children** — once cell comments (which
   nest their own `text:p`) were added, the comment's paragraph could be mistaken for the
   cell's value. Fixed with `recursive=False` on every value `text:p` lookup.

## 15. What changes in 1.0

odsslicer 1.0 drops BeautifulSoup and reads and writes the XML with lxml alone: opening and
loading a 100,000-row sheet takes 1.3 s instead of 7.6 s, with 40 % less memory, and no
operation is slower than in 0.16 (measured in [section 12](#12-performance)). It also settles
the public API before freezing it. What indexing a sheet, `Cell`, `CellStyle`, values, styles
and formulas do stays as it is. What changes, decided before the code was written (ROADMAP.md,
steps 4 and 6, and the audit before 1.0):

- **One place to import from: `odsslicer`.** `odsslicer.classes`, the compatibility module left
  from the time the package was one file, is removed. `odsslicer` exports every public name,
  `Sheet`, `Cell`, `ArrayValues`, `string_address` and `string_to_col` among them; the internals
  `odsslicer.classes` re-exported (`EMPTY_CELL_BS`, `TAG_CELL`, `RE_STRING_CELL`,
  `MAX_REPEAT_ROWS`, `MAX_REPEAT_COLS`) are no longer public, and the limits it re-exported and
  nothing used (`MAX_ROWS_PER_SHEET`, `MAX_COLS_PER_SHEET`, `MAX_CELLS_PER_SHEET`,
  `MAX_CHARS_PER_CELL`, `MAX_SHEETS`) are gone.

- **`Sheet`'s duplicate accessors are removed.** `get_row`, `get_rows`, `get_cell`, `get_cells`,
  `get_row_slice`, `get_col`, `get_cols`, `empty_row` and `empty_col` did what indexing does;
  `Sheet.address`, `Sheet.string_address` and `Sheet.string_to_col` what `sheet["B2:C5"]` and the
  functions `string_address` and `string_to_col` do. A malformed address raises `ValueError`
  saying what is wrong, where `Sheet.address` raised it without a message, raised `TypeError` on
  `"A1:B"`, and read `"A:B1"` as `"A:B"` and `"A0"` as the cell in
  column A of the last row.
- **Running LibreOffice is public**: `find_libreoffice()`, `libreoffice_command(profile)` and
  `libreoffice_environment()` (see [Running LibreOffice yourself](#running-libreoffice-yourself))
  replace the private `_find_libreoffice` and `_path_without_foreign_pythons` code outside
  odsslicer had to call to start LibreOffice as `recalculate()` does.
- **Flags are passed by name.** Every boolean parameter of the public API is keyword-only, and
  so is every parameter after one: `ODSReader(path, verbose=True)`, `ODSReader.new(verbose=True)`,
  `save(path, recalculate=True, timeout=60, update_links=True)`, `export_content_xml(pretty=False)`,
  `sort(source, by, ascending=False)`, `NumberFormatSpec(family, decimal_places,
  grouping=True, ...)`, `recalculate(path, timeout, update_links=True)`. A `True` passed by
  position said nothing at the call of what it switched on; it now raises `TypeError`.
- **`NumberFormat.create(reader, spec)` takes a `NumberFormatSpec`**, new and exported, in place
  of its nine parameters: the same fields, in the same order, in an immutable record that checks
  itself when it is made (`ValueError` for a currency without its symbol, say) and can be kept
  and reused. `components` may still be given as a list; the spec keeps it as a tuple.
- **`Sheet.create_pivot_table` takes its fields by name**: `rows`, `columns`, `values` and `name`
  are keyword-only, after `source` and `target`. Four lists and a dict in a row said nothing of
  which was which at the call.
- **`Sheet.name` is read from the sheet's element** (`table:name`), as `Sheet.stylename` and
  `Sheet.size` are: it was a copy taken on loading, which `ODSReader.rename_sheet` kept up to
  date. It cannot be assigned: `sheet.name = "New"` raises `AttributeError`, saying to call
  `rename_sheet`, which also rewrites the formulas and charts that name the sheet - assigning
  the copy renamed nothing in the file.
- **`Cell.attrs` and `Sheet.attrs` are removed.** They were the element's own attribute
  dictionary, with the file's prefixed keys, and writing to them bypassed everything the library
  keeps consistent. Their one common use has a property of its own: `cell.attrs.get("table:style-name")`
  is `cell.style_name`. A sheet's name, style and the rest are its properties (`sheet.name`,
  `sheet.style`).
- **The escape hatches to the XML are lxml elements and trees**: `reader.data`,
  `reader.styles_data`, `reader.meta_data` and `reader.settings_data` are trees
  (`lxml.etree._ElementTree`), `reader.tables` a list of elements, `sheet.table` and `cell.cell`
  elements. Code that searched them with bs4 (`find`, `find_all`) uses lxml's (`find`, `iter`,
  `xpath`), with names spelled by namespace URI - `odsslicer.xmltree.qn` spells them from the
  usual prefixes:

  ```python
  from odsslicer.xmltree import qn

  cell = sheet["A1"]
  cell.cell.get(qn("table:formula"))                         # was cell.attrs.get("table:formula")
  [p.text for p in cell.cell.iterchildren(qn("text:p"))]     # was cell.cell.find_all("text:p", recursive=False)
  reader.data.getroot().iter(qn("table:named-range"))        # was reader.data.find_all("table:named-range")
  ```

  An element taken out of the document - the cells of a deleted sheet, say - stays readable,
  where bs4 emptied it; `save()` no longer writes it either way.
- **`CellStyle.cell_properties` and `text_properties` keep their keys** as they read before,
  prefixed the way the ODF specification writes them (`"fo:background-color"`), whatever prefix
  the file itself uses. An attribute of a namespace the specification does not name - LibreOffice's
  `officeooo:rsid` - keeps the file's prefix, as before.
- **A document whose XML is malformed raises `MalformedDocumentError`** (a `ValueError`, like
  `EncryptedDocumentError`), where it opened silently repaired: a truncated part read with
  cells missing, and `save()` wrote that back. No file among 500 real ones needs the repair.
  `content.xml`, `styles.xml` and `meta.xml` raise when the document is opened; a part read on
  demand raises when it is read: `settings.xml` on the first access to `settings_data`, a
  chart's own content at the first structural edit, before the edit changes anything.
- **A document that binds the ODF namespaces to other prefixes reads like any other** (a
  `table` namespace written `tab:`, say): it read with no sheet at all, and what odsslicer writes
  into it takes its prefixes. And a formula written into a document that does not declare the
  OpenFormula prefix gets the prefix the document binds to it (`openformula:=...`), or a
  declaration of `of` on the root of `content.xml` - it was written `of:=...` with no
  declaration.
- **`content.xml` comes out of `save()` in other bytes, the same canonical form**, as every part
  odsslicer serialises: under the XML declaration it was read with (bs4 wrote
  `encoding="utf-8"`), `&apos;` and `&quot;` written out, an empty element as `<x/>`, and
  without the namespace declarations bs4 repeated on some of the elements it created.
  `export_content_xml(pretty=True)` indents with lxml.
- **An element is known by its namespace and local name**, not its local name alone: an element of
  another namespace that a file writes among the rows - a `<x:table-row>` - read as a row of the
  sheet, where LibreOffice skips it, as odsslicer now does. Likewise the parts of a number format:
  `<number:text>` and LibreOffice's `<loext:text>` are its text, an element of another namespace
  no part of it.
- **lxml 5.0 or later** is required, and BeautifulSoup no longer is.

### Upgrading from 0.x

What code written for 0.x has to change, break by break - nothing, if it imports from `odsslicer`,
indexes sheets with `sheet[...]`, reads and writes cells and styles, and passes flags by name.
Each pair below is the 0.x line, then its 1.0 equivalent.

**Running LibreOffice** goes through public functions:

```python
from odsslicer.libreoffice import LIBREOFFICE_COMMAND, _find_libreoffice, _path_without_foreign_pythons
command = [_find_libreoffice(), *LIBREOFFICE_COMMAND[1:], f"-env:UserInstallation={profile.as_uri()}"]
env = dict(os.environ)                                          # 0.x, then popping the Python
env["PATH"] = _path_without_foreign_pythons(env.get("PATH", ""))   # variables one by one

from odsslicer import libreoffice_command, libreoffice_environment
command = libreoffice_command(profile)                          # 1.0
env = libreoffice_environment()
```

**Flags by position** raise `TypeError`: name them.

```python
ODSReader(path, True)                                   # 0.x
ODSReader(path, verbose=True)                           # 1.0
table.save("out.ods", True)                             # 0.x
table.save("out.ods", recalculate=True)                 # 1.0, and timeout= and update_links= by name too
table.export_content_xml(False)                         # 0.x
table.export_content_xml(pretty=False)                  # 1.0
sheet.sort("A2:C10", 1, False)                          # 0.x
sheet.sort("A2:C10", 1, ascending=False)                # 1.0
recalculate("out.ods", 120, True)                       # 0.x
recalculate("out.ods", 120, update_links=True)          # 1.0
```

**`NumberFormat.create`** takes the format's description as one `NumberFormatSpec`, whose
fields are `create`'s former parameters, `family` and `decimal_places` by position, the others
by name:

```python
from odsslicer import NumberFormat, NumberFormatSpec

NumberFormat.create(table, "number", 2, True)                                    # 0.x
NumberFormat.create(table, NumberFormatSpec("number", 2, grouping=True))         # 1.0

NumberFormat.create(table, "currency", decimal_places=2, currency_symbol="€")    # 0.x
NumberFormat.create(table, NumberFormatSpec("currency", 2, currency_symbol="€")) # 1.0

NumberFormat.create(table, "time", components=[("hours", "long"), ("text", ":"),
                                               ("minutes", "long")], elapsed=True)       # 0.x
NumberFormat.create(table, NumberFormatSpec("time", components=[("hours", "long"), ("text", ":"),
                                                                ("minutes", "long")], elapsed=True))  # 1.0
```

The old call raises `TypeError` - the family alone, `NumberFormat.create(table, "number")`,
with a message saying to wrap it in a `NumberFormatSpec`. A spec is checked when it is made
and is immutable, so one can be built once and given to `create` for several documents.

**`Sheet.create_pivot_table`** takes `rows`, `columns`, `values` and `name` by name; by position
they raise `TypeError`:

```python
sheet.create_pivot_table("A1:C5", "E1", ["Category"], ["Region"], {"Amount": "sum"})   # 0.x
sheet.create_pivot_table("A1:C5", "E1", rows=["Category"], columns=["Region"],
                         values={"Amount": "sum"})                                   # 1.0
```

**`Sheet.name`** is read only; rename a sheet through its reader:

```python
sheet.name = "Totals"                       # 0.x: the Sheet object's copy alone, not the file
reader.rename_sheet(sheet.name, "Totals")   # 1.0, and 0.x: the file, its formulas and charts
sheet.name                                  # "Totals"
```

**`Cell.attrs` and `Sheet.attrs`.** What they were read for has a property:

```python
cell.attrs.get("table:style-name")      # 0.x
cell.style_name                         # 1.0 - and since 0.16.0: the name, None if the cell has none
cell.style                              # the style itself, resolved, readable and writable

cell.attrs.get("table:formula")         # 0.x
cell.formula                            # 1.0: the ODF formula, "of:=SUM([.A1:.A3])"
cell.formula_friendly                   # in ordinary syntax, "=SUM(A1:A3)"

sheet.attrs["table:name"]               # 0.x
sheet.name                              # 1.0
sheet.attrs.get("table:style-name")     # 0.x
sheet.style                             # 1.0: its TableStyle, resolved and writable
```

Any other attribute is read on the element, by namespace URI:
`cell.cell.get(qn("table:number-columns-repeated"))`, with `qn` from `odsslicer.xmltree`.

**A search in the XML.** `reader.data`, `styles_data`, `meta_data` and `settings_data` are
`lxml.etree._ElementTree`s, `cell.cell`, `sheet.table` and the items of `reader.tables`
elements; names are spelled by namespace URI, which `qn` builds from the usual prefixes. bs4's
`find` and `find_all` searched every descendant, unless told `recursive=False`; lxml's `find`
and `findall` look at the children only, and `iter` at every descendant:

```python
from odsslicer.xmltree import qn

# 0.x: BeautifulSoup
reader.data.find_all("table:named-range")
cell.cell.find_all("text:p", recursive=False)
cell.cell.find("office:annotation")
cell.cell.get_text()
cell.cell.attrs
reader.settings_data.find("config:config-item", {"config:name": "ActiveTable"})

# 1.0: lxml
reader.data.getroot().iter(qn("table:named-range"))
cell.cell.iterchildren(qn("text:p"))
next(cell.cell.iter(qn("office:annotation")), None)
"".join(cell.cell.itertext())
cell.cell.attrib                        # keyed by URI: "{urn:oasis:...:table:1.0}style-name"
next(
    (item for item in reader.settings_data.getroot().iter(qn("config:config-item"))
     if item.get(qn("config:name")) == "ActiveTable"),
    None,
)
```

Writing into these trees is what it was: possible, and outside what the library keeps
consistent. `save()` writes `content.xml` and `meta.xml` out of their trees, and copies the
other parts byte for byte unless odsslicer itself wrote to them: a change made directly in
`styles_data` or `settings_data` is not saved, in 1.0 as in 0.x.

**`odsslicer.classes`** is removed: everything public is imported from `odsslicer`.

```python
from odsslicer.classes import Sheet, Cell, ArrayValues, string_address     # 0.x
from odsslicer import Sheet, Cell, ArrayValues, string_address             # 1.0
```

`EMPTY_CELL_BS`, the element a position past the sheet reads from, is no longer public; the
position says as much:

```python
cell = sheet["Z1000"]
cell.cell is EMPTY_CELL_BS                                  # 0.x: past the sheet's extent
cell.row >= sheet.n_rows or cell.col >= sheet.n_cols        # 1.0
```

`MAX_ROWS_PER_SHEET`, `MAX_COLS_PER_SHEET`, `MAX_CELLS_PER_SHEET`, `MAX_CHARS_PER_CELL` and
`MAX_SHEETS`, LibreOffice's limits, which `odsslicer.classes` re-exported and odsslicer never
used, are gone:

```python
from odsslicer.classes import MAX_ROWS_PER_SHEET    # 0.x
MAX_ROWS_PER_SHEET = 2**20                          # 1.0: a constant of your own
```

**`Sheet`'s duplicate accessors** are removed: index the sheet. Each 0.x accessor returned a
list of `Cell`, or a list of lists; indexing returns the same cells in an `ArrayValues`, whose
`.array` is that list.

```python
sheet.get_cell(i, j)                        # 0.x
sheet[i, j]                                 # 1.0, a Cell, blank past the data as before

sheet.get_row(i)                            # 0.x
sheet[i]                                    # 1.0
sheet.get_rows(slice(0, 3))                 # 0.x
sheet[0:3]                                  # 1.0
sheet.get_row_slice(i, slice(1, 4))         # 0.x
sheet[i, 1:4]                               # 1.0
sheet.get_cells(slice(0, 3), slice(1, 4))   # 0.x
sheet[0:3, 1:4]                             # 1.0
sheet.get_col(j)                            # 0.x
sheet[:, j]                                 # 1.0
sheet.get_cols(slice(1, 3))                 # 0.x
sheet[:, 1:3]                               # 1.0

sheet.empty_row(sheet.n_rows)               # 0.x: blank cells, past the data
sheet[sheet.n_rows]                         # 1.0: the same, indexed
sheet.empty_col(sheet.n_cols)               # 0.x
sheet[:, sheet.n_cols]                      # 1.0

Sheet.string_address(0, 27)                 # 0.x
string_address(0, 27)                       # 1.0: "AB1", from odsslicer import string_address
Sheet.string_to_col("AZ")                   # 0.x
string_to_col("AZ")                         # 1.0: 51
Sheet.address("B2:C5")                      # 0.x: (slice(1, 5), slice(1, 3))
sheet["B2:C5"]                              # 1.0: the cells; each knows its .row and .col
```

**`MalformedDocumentError`**, new. 0.x opened a malformed document repaired, with what the
repair dropped missing, and `save()` wrote that back; 1.0 raises, naming the part:

```python
from odsslicer import MalformedDocumentError

try:
    reader = ODSReader(path)                    # content.xml, styles.xml, meta.xml
except MalformedDocumentError as error:         # a ValueError, as EncryptedDocumentError is
    ...
```

`settings.xml` raises on the first read of `settings_data`, and a chart's own content at the
first structural edit (`insert_rows`, `insert_columns`, `delete_rows`, `delete_column`,
`rename_sheet`), before the edit changes anything.

**BeautifulSoup is no longer installed with odsslicer**: code that imports `bs4` itself depends
on it in its own right.

`CellStyle.cell_properties` and `text_properties` keep their keys, and `export_content_xml()` its
signature (`pretty=True` indents as lxml does).
