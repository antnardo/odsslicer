"""Formulas as text: translated between the ordinary syntax a user writes
(`=SUM(A1:B3, Sheet2.C1)`) and ODF's (`of:=SUM([.A1:.B3]; [Sheet2.C1])`),
their references found and taken apart, shifted by a fill or a copy, and
`{r}`/`{c}` templates expanded per cell.

Regular expressions over the formula, not a parser of OpenFormula: what
odsslicer rewrites is references, and a reference is a bracketed
`[Sheet.A1:.B3]` in ODF syntax, which no other part of a formula can be
mistaken for - string literals aside, which every pass splits off first.
A parser would also have to know every function and operator the
formulas of real files use, for none of which odsslicer has a use. The
other direction, ordinary syntax into ODF's, has no brackets to go by: a
reference is recognised by its shape, a function name like `LOG10(` told
apart by the parenthesis after it, and a formula already holding a `[` is
taken as ODF syntax and left alone - the escape hatch for what the
translation does not cover. A template's placeholder is evaluated as a
Python expression restricted to arithmetic on `r` and `c`, checked node by
node before it runs.

A structural edit and a renaming reach every formula of the document, and
every range written elsewhere in it: what they do to a reference is `edits`',
on the addresses read here (`_Address`). Nothing here is public
(`__all__` is empty): its API is `Cell.formula`, `Cell.formula_friendly`
and `Cell.fill_formula`, and the edits that keep formulas pointing at their
cells."""

import ast
import functools
import re
from collections.abc import Callable
from dataclasses import dataclass

from odsslicer.addresses import string_address, string_to_col

__all__: list[str] = []

_FORMULA_LANGUAGE_PREFIX = re.compile(r"^[A-Za-z][\w.-]*:=")

# A1-style cell reference, optionally with $ absolute markers on either part
# (A2, $A2, A$2, $A$2). Column letters capped at 3 (XFD-style) is generous
# enough and helps the "not a function name" heuristic below.
_CELL_REF = r"\$?[A-Za-z]{1,3}\$?[0-9]+"
# an optional leading sheet qualifier: SheetName. or 'Sheet Name'. (the quoted
# form allows spaces/special characters, doubled '' for a literal quote). As
# LibreOffice writes them, a name may start with any letter - Élèves - and
# carry a `$`, an absolute sheet, for a reference made by clicking a cell of
# another sheet: missing both skipped such references (issue #14)
_SHEET_NAME = r"(?:\$?(?:'(?:[^']|'')*'|[^\W\d]\w*))"
_FRIENDLY_REF_RE = re.compile(
    rf"(?<![A-Za-z0-9_$'.])"
    rf"(?:(?P<sheet>{_SHEET_NAME})\.)?"
    rf"(?P<start>{_CELL_REF})"
    rf"(?::(?P<end>{_CELL_REF}))?"
)
# split on quoted string literals ("..." with "" as an escaped quote), so
# translation never touches text that happens to look like a cell reference
_STRING_LITERAL_RE = re.compile(r'("(?:[^"]|"")*")')


def _translate_friendly_formula(body: str) -> str:
    """Translate Excel/Calc-style formula text into ODF's own syntax: bare
    references (`A2`, `$A$2`) and ranges (`A1:B3`) become `[.A2]`/`[.$A$2]`/
    `[.A1:.B3]`, sheet-qualified references (`Sheet2.A1`, `'My Sheet'.A1:B3`)
    become `[Sheet2.A1]`/`['My Sheet'.A1:.B3]`, and `,` argument separators
    become `;` — outside of quoted string literals, which are left untouched.

    A token immediately followed by `(` is assumed to be a function call
    (e.g. `LOG10(`), not a cell reference, and is left alone. Checked as a
    plain lookup on the character *after* the match rather than baked into
    the regex as a lookahead: a lookahead there would only make the engine
    backtrack into a shorter (but still `(`-free) match instead of rejecting
    the token outright - e.g. "LOG10(" would wrongly become "[.LOG1]0(".
    """

    def translate_refs(segment: str) -> str:
        out = []
        pos = 0
        for m in _FRIENDLY_REF_RE.finditer(segment):
            if m.start() < pos:
                continue  # overlaps a token already emitted, e.g. within a range
            if m.end() < len(segment) and segment[m.end()] == "(":
                continue  # function call, e.g. LOG10( - leave it untouched
            out.append(segment[pos : m.start()])
            sheet, start, end = m.group("sheet"), m.group("start"), m.group("end")
            prefix = f"{sheet}." if sheet else "."
            out.append(f"[{prefix}{start}:.{end}]" if end else f"[{prefix}{start}]")
            pos = m.end()
        out.append(segment[pos:])
        return "".join(out)

    parts = _STRING_LITERAL_RE.split(body)
    for i in range(0, len(parts), 2):  # even indices: outside string literals
        parts[i] = translate_refs(parts[i]).replace(",", ";")
    return "".join(parts)


_ODF_BRACKET_RE = re.compile(r"\[([^\[\]]*)\]")


def _odf_ref_to_friendly(inner: str) -> str:
    """`.A1` -> `A1`, `.$A$1` -> `$A$1`, `Sheet2.A1` -> `Sheet2.A1` (already
    friendly) - the reverse of the single-reference half of
    `_translate_friendly_formula`."""
    return inner[1:] if inner.startswith(".") else inner


def _translate_odf_formula_to_friendly(body: str) -> str:
    """Reverse of `_translate_friendly_formula`: turn ODF bracket references
    (`[.A1]`, `[.A1:.B3]`, `[Sheet2.A1]`) back into ordinary `A1`-style
    syntax, and `;` argument separators back into `,` (outside quoted string
    literals). Best-effort - a bracket whose content isn't a plain reference
    or range (a named range, an unusual construct) is passed through as-is.
    """

    def translate_refs(segment: str) -> str:
        def replace(m: re.Match[str]) -> str:
            inner = m.group(1)
            if ":" in inner:
                start, end = inner.split(":", 1)
                return f"{_odf_ref_to_friendly(start)}:{_odf_ref_to_friendly(end)}"
            return _odf_ref_to_friendly(inner)

        return _ODF_BRACKET_RE.sub(replace, segment)

    parts = _STRING_LITERAL_RE.split(body)
    for i in range(0, len(parts), 2):
        parts[i] = translate_refs(parts[i]).replace(";", ",")
    return "".join(parts)


_SHEET_QUALIFIED_RE = re.compile(rf"^(?:(?P<sheet>{_SHEET_NAME})\.)?(?P<addr>.+)$")
_ADDRESS_RE = re.compile(
    rf"(?:(?P<sheet>{_SHEET_NAME})?(?P<dot>\.))?"
    r"(?:(?P<column_lock>\$?)(?P<column>[A-Za-z]{1,3}))?"
    r"(?:(?P<row_lock>\$?)(?P<row>[0-9]+))?"
)


@dataclass(frozen=True, slots=True)
class _Address:
    """One cell address of an ODF reference, in its parts: `$Sheet2.A$1`,
    `.A1`, `A1`, or half of a whole column or row, `.C` in `.C:.C`, whose
    `row` - or `column` - is `None`. Rows and columns are 0-based; `sheet` is
    as written, `$` and quotes included."""

    sheet: "str | None"
    dot: str
    column_lock: str
    column: "int | None"
    row_lock: str
    row: "int | None"

    @classmethod
    @functools.lru_cache(maxsize=4096)
    def parse(cls, text: str) -> "_Address | None":
        """The address `text` is, `None` if it is none: a name, `#REF!`, a
        reference into another file. Cached: an edit reads every reference of
        the document, and a column of formulas says the same ones."""
        m = _ADDRESS_RE.fullmatch(text)
        if m is None or (m["column"] is None and m["row"] is None):
            return None
        return cls(
            sheet=m["sheet"],
            dot=m["dot"] or "",
            column_lock=m["column_lock"] or "",
            column=string_to_col(m["column"].upper()) if m["column"] else None,
            row_lock=m["row_lock"] or "",
            row=int(m["row"]) - 1 if m["row"] else None,
        )

    @property
    def text(self) -> str:
        """The address as ODF writes it."""
        column = "" if self.column is None else self.column_lock + string_address(0, self.column)[:-1]
        row = "" if self.row is None else f"{self.row_lock}{self.row + 1}"
        return f"{self.sheet or ''}{self.dot}{column}{row}"

    @property
    def sheet_name(self) -> "str | None":
        """The name of the sheet it names, `None` if it names none."""
        return _unquote_odf_sheet_name(self.sheet) if self.sheet else None

    @property
    def shape(self) -> "tuple[bool, bool]":
        """Whether it says a row, and a column."""
        return self.row is not None, self.column is not None

    def index(self, axis: int) -> "int | None":
        """Its row for `axis` 0, its column for 1."""
        return self.column if axis else self.row

    def locked(self, axis: int) -> bool:
        """Whether a `$` locks its row (`axis` 0) or its column."""
        return bool(self.column_lock if axis else self.row_lock)

    def at(self, axis: int, index: int) -> "_Address":
        """The same address at row (`axis` 0) or column `index`."""
        column, row = (index, self.row) if axis else (self.column, index)
        # not `dataclasses.replace`, five times slower: once per reference moved
        return _Address(self.sheet, self.dot, self.column_lock, column, self.row_lock, row)


# a string literal, which is skipped, or a bracketed reference. In one
# pattern, read left to right: splitting on the quotes first would cut
# through a sheet name holding one, `['12" pipes'.A1]`
_STRING_OR_BRACKET_RE = re.compile(r'"(?:[^"]|"")*"|\[([^\[\]]*)\]')


def _sub_references(formula: str, rewrite: Callable[[str], str]) -> str:
    """`formula` with the content of every bracketed reference put through
    `rewrite`, what a string literal holds left as it is."""

    def replaced(m: re.Match[str]) -> str:
        return m.group(0) if m.group(1) is None else f"[{rewrite(m.group(1))}]"

    return _STRING_OR_BRACKET_RE.sub(replaced, formula)


# one item of a list separated by spaces, which a quoted sheet name may hold
_ADDRESS_LIST_ITEM_RE = re.compile(r"(?:'(?:[^']|'')*'|[^\s'])+")


def _split_addresses(ranges: str) -> "list[str]":
    """The ranges of a list as charts, filters and print ranges hold them,
    separated by spaces: `Report.A5:Report.A11 'My sheet'.B4`."""
    return _ADDRESS_LIST_ITEM_RE.findall(ranges)


def _split_range(address: str) -> "list[str]":
    """The first cell of a range and its last, one and the same for a range
    of a single cell. A quoted sheet name may hold a colon."""
    return re.findall(r"(?:'(?:[^']|'')*'|[^':])+", address)


def _shift_odf_reference(inner: str, drow: int, dcol: int) -> str:
    """Shift the address or addresses of one bracket's content (`.A1`,
    `.A1:.B3`, `Sheet2.A1`, `.C:.C`) by `(drow, dcol)`, honoring `$` locks on
    each axis independently - the way a spreadsheet's fill handle adjusts
    relative references when a formula is copied. Anything that isn't a
    plain cell address (e.g. a named range) is returned untouched. Raises
    `ValueError` if the shifted position would fall off the sheet."""

    def shift_one(part: str) -> str:
        address = _Address.parse(part)
        if address is None:
            return part
        for axis, distance in enumerate((drow, dcol)):
            index = address.index(axis)
            if index is None or address.locked(axis):
                continue
            if index + distance < 0:
                raise ValueError(f"shifting {part!r} by (row={drow}, col={dcol}) would move it off the sheet")
            address = address.at(axis, index + distance)
        return address.text

    return ":".join(shift_one(part) for part in inner.split(":", 1))


def _shift_odf_formula(formula: str, drow: int, dcol: int) -> str:
    """Shift every reference in an already ODF-syntax formula (as stored by
    `Cell.formula`) by `(drow, dcol)`. Used by `Cell.fill_formula` to
    replicate a formula across a range the way a spreadsheet's fill handle
    does."""
    return _sub_references(formula, lambda inner: _shift_odf_reference(inner, drow, dcol))


def _unquote_odf_sheet_name(raw: str) -> str:
    """`'My Sheet'` -> `My Sheet` (undoing the doubled-`''` escape), or
    `Sheet2` unchanged - the reverse of the quoting `_SHEET_NAME` matches -
    and `$Sheet2`, an absolute sheet, `Sheet2`."""
    raw = raw.removeprefix("$")
    if raw.startswith("'") and raw.endswith("'"):
        return raw[1:-1].replace("''", "'")
    return raw


_SIMPLE_SHEET_NAME_RE = re.compile(r"^[^\W\d]\w*$")


def _quote_odf_sheet_name(name: str) -> str:
    """The ODF bracket-syntax form of a sheet name: unquoted if it's a
    plain identifier, else single-quoted with any embedded `'` doubled -
    the reverse of `_unquote_odf_sheet_name`."""
    if _SIMPLE_SHEET_NAME_RE.match(name):
        return name
    return "'" + name.replace("'", "''") + "'"


# valid table:function values for a data pilot field with orientation="data"
# (ODF 1.2 §19.643.1/19.643.3) - "auto" is deliberately excluded here, since
# it's only meaningful for row/column-orientation fields, not aggregations
_PIVOT_DATA_FUNCTIONS = frozenset(
    {"sum", "average", "count", "countnums", "max", "min", "product", "stdev", "stdevp", "var", "varp"}
)


_TEMPLATE_TOKEN_RE = re.compile(r"\{([^{}]*)\}")
_TEMPLATE_ALLOWED_NODES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.FloorDiv,
    ast.USub,
    ast.UAdd,
    ast.Name,
    ast.Load,
)


def _eval_template_expr(expr: str, context: dict[str, int]) -> int:
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _TEMPLATE_ALLOWED_NODES):
            raise ValueError(f"unsupported expression in formula template: {expr!r}")
        if isinstance(node, ast.Name) and node.id not in context:
            raise ValueError(
                f"unknown name {node.id!r} in formula template {expr!r} "
                f"(only {', '.join(context)} are available)"
            )
    code = compile(tree, "<formula-template>", "eval")
    try:
        value = eval(code, {"__builtins__": {}}, context)
    except TypeError as exc:  # e.g. {r + "a"}: arithmetic on something that isn't a number
        raise ValueError(f"unsupported expression in formula template: {expr!r}") from exc
    # A placeholder stands for a row or a column number. Anything else is a
    # brace the caller meant literally: `{"&A1&"}` parses as a Python string
    # and used to be substituted for its content, silently turning
    # `"{"&A1&"}"` into `"&A1&"` (issue #26).
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(
            f"formula template {expr!r} gives {value!r}, not a row or column number - "
            "a placeholder takes an arithmetic expression of r and c; double the braces "
            "({{...}}) to write a literal one"
        )
    return value


_ESCAPED_BRACES_RE = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)
# NUL-delimited stash markers: guaranteed not to look like a cell reference or
# contain a comma, so they pass unscathed through the friendly-formula
# translation that runs after templating.
_ESCAPE_PLACEHOLDER = "\x00{}\x00"


def _expand_formula_template(pattern: str, row: int, col: int) -> "tuple[str, Callable[[str], str]]":
    """Expand `{...}` placeholders in a formula pattern using the target
    cell's own 1-indexed row (`r`) and column (`c`) — e.g. writing the pattern
    `"$A{r-1}+1"` across A2:A10 makes A2 reference A1, A3 reference A2, etc.
    A pattern with no `{...}` is returned unchanged. Only `+`, `-`, `*`, `//`
    and the names `r`/`c` are allowed inside a placeholder.

    `{{...}}` (doubled braces, as in `str.format`) is an escape hatch for a
    literal `{`/`}` — e.g. an ODF/Excel array-constant literal such as
    `{1,2,3}` would otherwise be read as a (invalid) placeholder expression.
    Returns `(expanded_pattern, restore)`: `restore` must be called on the
    final formula string (after `_normalize_odf_formula`) to put the escaped
    content back, verbatim and untranslated - the caller must apply it last,
    since the escaped content should skip the `,` -> `;` translation too.
    """
    escaped = []

    def stash(m: re.Match[str]) -> str:
        escaped.append(m.group(1))
        return _ESCAPE_PLACEHOLDER.format(len(escaped) - 1)

    pattern = _ESCAPED_BRACES_RE.sub(stash, pattern)

    if "{" in pattern:
        context = {"r": row + 1, "c": col + 1}
        pattern = _TEMPLATE_TOKEN_RE.sub(lambda m: str(_eval_template_expr(m.group(1), context)), pattern)

    def restore(formula: str) -> str:
        for i, content in enumerate(escaped):
            formula = formula.replace(_ESCAPE_PLACEHOLDER.format(i), "{" + content + "}")
        return formula

    return pattern, restore


def _normalize_odf_formula(formula: str) -> str:
    """Turn a user-supplied formula string into ODF's `table:formula` syntax.

    ODF formulas are stored as `<language-prefix>:=<expression>`, e.g.
    `of:=[.A1]+[.A2]` — note the bracketed `[.A1]` cell references and `;`
    argument separators, which are NOT the same as Excel-style `A1`/`,`.

    Accepts either syntax: a formula written with plain `A1`-style references
    (optionally `$`-anchored) and `,` separators, e.g. `"A2+A3"` or
    `"SUM(A1,A2)"`, is translated into ODF's own reference/separator syntax.
    A formula that already contains a `[` is assumed to already be in ODF
    syntax and is left untouched (besides the language prefix below) - this
    is the escape hatch for anything the translation doesn't cover (other
    sheets, named ranges...). Either way, a leading `=` is optional, and the
    default `of:=` language prefix is added unless one is already present.
    """
    if not formula:
        raise ValueError("a formula string is required (pass None to clear the formula)")
    if _FORMULA_LANGUAGE_PREFIX.match(formula):
        return formula
    body = formula[1:] if formula.startswith("=") else formula
    if "[" not in body:
        body = _translate_friendly_formula(body)
    return f"of:={body}"


def _friendly_formula(formula: "str | None") -> "str | None":
    """The reverse of `_normalize_odf_formula`, for display: strip the
    `<language>:=` prefix and translate ODF references/separators back into
    ordinary `A1`-style syntax, e.g. `"of:=[.A2]+[.A3]"` -> `"=A2+A3"`."""
    if formula is None:
        return None
    m = _FORMULA_LANGUAGE_PREFIX.match(formula)
    body = formula[m.end() :] if m else formula
    return f"={_translate_odf_formula_to_friendly(body)}"
