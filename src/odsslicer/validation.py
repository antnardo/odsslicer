"""Validation: what a cell lets one type into it - a whole number between two
bounds, a date, an entry of a drop-down list - and the messages shown for it.

ODF writes a rule once, in the document's `<table:content-validations>`, and
each cell it applies to names it. Its `table:condition` is a small language
of its own (`cell-content-is-whole-number() and cell-content-is-between(1,10)`)
whose references count from the rule's base cell. `Validation` is the rule as
a spreadsheet's dialog shows it for one cell: a frozen record, so that one
read from a cell can be compared, changed with `dataclasses.replace` and given
to other cells, with nothing in it pointing at the document. `_condition` and
`_read_condition` translate it both ways, `_Validations` keeps the document's
list of them.

A condition outside the ones LibreOffice writes reads as a rule of kind
`"unknown"` holding its text, rather than as something it is not; a cell's
rule is never rewritten unless one is assigned.
"""

import contextlib
import datetime as dt
import decimal
import numbers
import re
from collections.abc import Iterator, Sequence
from dataclasses import KW_ONLY, dataclass
from typing import TYPE_CHECKING, Any, cast

from lxml import etree

from odsslicer.constants import EMPTY_CELL
from odsslicer.formulas import (
    _Address,
    _friendly_formula,
    _normalize_odf_formula,
    _quote_odf_sheet_name,
    _shift_odf_formula,
)
from odsslicer.gridxml import _cell_element_at
from odsslicer.xmltree import (
    child,
    children,
    insert_before,
    new,
    paragraph_text,
    qn,
    set_paragraph_text,
    unset,
)

if TYPE_CHECKING:
    from odsslicer.cell import Cell
    from odsslicer.reader import ODSReader

__all__ = ["Validation"]

_NAME = qn("table:name")
_CONDITION = qn("table:condition")
_BASE = qn("table:base-cell-address")
_ALLOW_EMPTY = qn("table:allow-empty-cell")
_DISPLAY_LIST = qn("table:display-list")
_DISPLAY = qn("table:display")
_TITLE = qn("table:title")
_MESSAGE_TYPE = qn("table:message-type")
_VALIDATION_NAME = qn("table:content-validation-name")

# the kinds comparing the cell's content with one value or two, by the
# condition asking for that content
_TYPE_CONDITIONS = {
    "integer": "cell-content-is-whole-number()",
    "decimal": "cell-content-is-decimal-number()",
    "date": "cell-content-is-date()",
    "time": "cell-content-is-time()",
}
_COMPARING = (*_TYPE_CONDITIONS, "length")
_KINDS = ("any", *_COMPARING, "list", "formula")
_COMPARISONS = ("<=", ">=", "!=", "<", ">", "=")
_RANGES = ("between", "not between")
_ON_ERROR = ("stop", "warning", "information")


@dataclass(frozen=True, slots=True)
class Validation:
    """What may be typed into a cell. Read it from `Cell.validation`, and
    assign one there or to a selection's `validation`:

        Validation("list", choices=["yes", "no"])              # a drop-down list
        Validation("list", source="$Data.$A$2:$A$20")          # its entries in cells
        Validation("integer", "between", 0, 20)
        Validation("date", ">=", dt.date(2026, 9, 1))
        Validation("length", "<=", 40)                         # of the text typed
        Validation("formula", formula="ISNUMBER(B2)")          # anything making it true
        Validation(input_title="Note", input_message="...")    # anything, with a help text

    `operator` is `=`, `!=`, `<`, `<=`, `>`, `>=` with `value` alone, or
    `between`/`not between` with `value` and `value2`, bounds included. A
    `str` value is a formula, `"B4+1"`.

    A reference with no `$` in `value`, `value2`, `source` or `formula`
    counts from the first cell the rule is assigned to and moves with the
    others, as in a formula filled down - which the range a list takes its
    entries from is seldom meant to do.

    `allow_empty` lets the cell be emptied. `dropdown` shows the button
    opening the list, `sort_choices` lists the entries in ascending order.
    `on_error` is what a spreadsheet does with an entry the rule refuses:
    `"stop"` rejects it, `"warning"` and `"information"` say so and let it be
    kept, `None` says nothing. odsslicer writes any value into any cell, as
    LibreOffice does when a macro does."""

    kind: str = "any"
    operator: "str | None" = None
    value: Any = None
    value2: Any = None
    _: KW_ONLY
    choices: "Sequence[str | float]" = ()
    source: "str | None" = None
    formula: "str | None" = None
    allow_empty: bool = True
    dropdown: bool = True
    sort_choices: bool = False
    input_title: "str | None" = None
    input_message: "str | None" = None
    error_title: "str | None" = None
    error_message: "str | None" = None
    on_error: "str | None" = "stop"

    def __post_init__(self) -> None:
        if isinstance(self.choices, str):
            raise TypeError(f"choices must be a sequence of entries, got the text {self.choices!r}")
        # a list given is kept as a tuple: the record is frozen, and compared
        object.__setattr__(self, "choices", tuple(self.choices))
        if self.kind == "unknown":
            return
        if self.kind not in _KINDS:
            raise ValueError(f"unknown kind {self.kind!r} - expected one of {_KINDS}")
        if self.on_error is not None and self.on_error not in _ON_ERROR:
            raise ValueError(f"unknown on_error {self.on_error!r} - expected one of {_ON_ERROR} or None")
        self._check_operands()
        if self.kind == "list":
            if (self.source is None) == (not self.choices):
                raise ValueError("a list takes its entries from either choices or source")
        elif self.choices or self.source is not None:
            raise ValueError(f"choices and source are for a list, not {self.kind!r}")
        if (self.kind == "formula") != (self.formula is not None):
            raise ValueError('formula goes with kind "formula", and only with it')

    def _check_operands(self) -> None:
        """`ValueError` unless the operator has the values it compares with."""
        given = (self.value is not None, self.value2 is not None)
        if self.kind not in _COMPARING:
            if self.operator is not None or any(given):
                raise ValueError(f"operator and values are for {_COMPARING}, not {self.kind!r}")
        elif self.operator in _RANGES:
            if not all(given):
                raise ValueError(f"{self.operator!r} takes two values")
        elif self.operator in _COMPARISONS:
            if given != (True, False):
                raise ValueError(f"{self.operator!r} takes one value")
        else:
            raise ValueError(
                f"unknown operator {self.operator!r} - expected one of {(*_COMPARISONS, *_RANGES)}"
            )


# --- a rule's operands and entries, as text and back


def _expression(formula: str) -> str:
    """A formula as a user writes one, in ODF syntax, without its prefix."""
    return _normalize_odf_formula(formula).split(":=", 1)[1]


def _time_expression(value: "dt.time | dt.datetime") -> str:
    return f"TIME({value.hour};{value.minute};{value.second})"


def _operand(value: Any) -> str:
    """`value` as a condition holds it. A date is `DATE(2026;9;1)`, not the
    number of days a spreadsheet's dialog turns it into, which means nothing
    without the date the document counts them from."""
    if isinstance(value, str):
        return _expression(value)
    if isinstance(value, dt.datetime):
        return f"DATE({value.year};{value.month};{value.day})+{_time_expression(value)}"
    if isinstance(value, dt.date):
        return f"DATE({value.year};{value.month};{value.day})"
    if isinstance(value, dt.time):
        return _time_expression(value)
    if isinstance(value, dt.timedelta):
        return repr(value / dt.timedelta(days=1))
    if isinstance(value, (numbers.Real, decimal.Decimal)) and not isinstance(value, bool):
        return _number_text(value)
    raise TypeError(f"a validation cannot compare with {value!r}, a {type(value).__name__}")


def _number_text(value: Any) -> str:
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"a validation cannot compare with {value!r}")
    if value == int(value):
        return str(int(value))
    return str(value if isinstance(value, decimal.Decimal) else float(value))


_NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
_DATE_RE = re.compile(r"DATE\((\d+);(\d+);(\d+)\)(?:\+TIME\((\d+);(\d+);(\d+)\))?")
_TIME_RE = re.compile(r"TIME\((\d+);(\d+);(\d+)\)")


def _number(text: str) -> "int | float | None":
    """The number `text` is, `None` if it is something else."""
    if not _NUMBER_RE.fullmatch(text):
        return None
    value = float(text)
    return int(value) if value.is_integer() else value


def _read_operand(text: str, kind: str, null_date: dt.date) -> Any:
    """The reverse of `_operand` - a number of days read as the date or the
    time it is in a rule on dates or times - and a formula, in ordinary
    syntax, for anything that is no constant."""
    text = text.strip()
    try:
        if m := _DATE_RE.fullmatch(text):
            parts = [int(part) for part in m.groups() if part is not None]
            return dt.date(*parts) if len(parts) == 3 else dt.datetime(*parts)  # type: ignore[arg-type]
        if m := _TIME_RE.fullmatch(text):
            return dt.time(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        number = _number(text)
        if number is not None and kind == "date":
            moment = dt.datetime.combine(null_date, dt.time()) + _days(number)
            return moment.date() if moment.time() == dt.time() else moment
        if number is not None and kind == "time":
            return (dt.datetime.min + _days(number)).time() if 0 <= number < 1 else _days(number)
    except (ValueError, OverflowError):
        number = None  # no date of ours, DATE(2026;13;1) say: the formula it is
    return number if number is not None else _friendly_formula(text)


def _days(number: float) -> dt.timedelta:
    """`number` days, to the second: a fraction of a day is rounded."""
    return dt.timedelta(seconds=round(number * 86_400))


def _quoted(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def _split(text: str, separator: str) -> "list[str]":
    """`text` cut at each `separator` of its top level: not in a string, a
    reference, nor the arguments of a function."""
    pieces, start, depth, quote = [], 0, 0, ""
    for i, char in enumerate(text):
        if quote:
            quote = "" if char == quote else quote
        elif char in "\"'":
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == separator and depth == 0:
            pieces.append(text[start:i])
            start = i + 1
    return [*pieces, text[start:]]


def _entries(text: str) -> "list[str | float] | None":
    """The entries of a list written in its condition, `"yes";"no";3` -
    `None` if it is something else, a range say."""
    entries: list[str | float] = []
    for piece in _split(text, ";"):
        piece = piece.strip()
        number = _number(piece)
        if number is not None:
            entries.append(number)
        elif len(piece) >= 2 and piece[0] == piece[-1] == '"':
            entries.append(piece[1:-1].replace('""', '"'))
        else:
            return None
    return entries


# --- the condition


def _condition(rule: Validation) -> "str | None":
    """`rule`'s `table:condition`, without its prefix - `None` for one that
    lets anything in."""
    if rule.kind == "any":
        return None
    if rule.kind == "formula":
        return f"is-true-formula({_expression(cast(str, rule.formula))})"
    if rule.kind == "list":
        entries = (
            _expression(rule.source)
            if rule.source is not None
            else ";".join(_quoted(c) if isinstance(c, str) else _operand(c) for c in rule.choices)
        )
        return f"cell-content-is-in-list({entries})"
    first = _operand(rule.value)
    if rule.kind == "length":
        subject, test = "cell-content-text-length", ""
    else:
        subject, test = "cell-content", f"{_TYPE_CONDITIONS[rule.kind]} and "
    if rule.operator in _RANGES:
        named = cast(str, rule.operator).replace(" ", "-")
        return f"{test}{subject}-is-{named}({first},{_operand(rule.value2)})"
    return f"{test}{subject}(){rule.operator}{first}"


_COMPARISON_RE = re.compile(r"cell-content(?:-text-length)?\(\)\s*(<=|>=|!=|<|>|=)(.*)", re.DOTALL)
_RANGE_RE = re.compile(r"cell-content(?:-text-length)?-is-(not-)?between\((.*)\)", re.DOTALL)


def _read_condition(condition: str, null_date: dt.date) -> "dict[str, Any]":
    """What `condition` says of a rule, as the arguments of `Validation`."""
    text = re.sub(r"^[A-Za-z][\w.-]*:(?==?[a-z])=?", "", condition.strip())
    if text.startswith("cell-content-is-in-list(") and text.endswith(")"):
        inside = text[len("cell-content-is-in-list(") : -1]
        entries = _entries(inside)
        if entries is not None:
            return {"kind": "list", "choices": entries}
        return {"kind": "list", "source": cast(str, _friendly_formula(inside)).removeprefix("=")}
    if text.startswith("is-true-formula(") and text.endswith(")"):
        return {"kind": "formula", "formula": _friendly_formula(text[len("is-true-formula(") : -1])}
    kind = "length" if text.startswith("cell-content-text-length") else None
    for name, test in _TYPE_CONDITIONS.items():
        if text.startswith(test):
            kind, text = name, re.sub(r"^\s*and\s+", "", text[len(test) :])
    if kind is not None:
        operator, operands = None, []
        if m := _COMPARISON_RE.fullmatch(text):
            operator, operands = m.group(1), [m.group(2)]
        elif m := _RANGE_RE.fullmatch(text):
            operator, operands = "not between" if m.group(1) else "between", _split(m.group(2), ",")
        values = [_read_operand(operand, kind, null_date) for operand in operands if operand.strip()]
        if operator is not None and len(values) == (2 if operator in _RANGES else 1):
            return {
                "kind": kind,
                "operator": operator,
                **dict(zip(("value", "value2"), values, strict=False)),
            }
    return {"kind": "unknown", "formula": condition}


# --- the element


def _message(name: str, title: "str | None", text: "str | None", attrs: "dict[str, str]") -> etree._Element:
    element = new(name, attrs)
    if title is not None:
        element.set(_TITLE, title)
    for line in text.split("\n") if text else ():
        paragraph = new("text:p")
        set_paragraph_text(paragraph, line)
        element.append(paragraph)
    return element


def _read_message(element: "etree._Element | None") -> "tuple[str | None, str | None]":
    if element is None:
        return None, None
    lines = [paragraph_text(p) for p in children(element, "text:p")]
    return element.get(_TITLE), "\n".join(lines) or None


def _element(rule: Validation, prefix: str, base: str) -> etree._Element:
    """The `<table:content-validation>` of `rule`, yet to be named, counting
    its references from the cell `base`."""
    element = new("table:content-validation")
    condition = _condition(rule)
    if condition is not None:
        element.set(_CONDITION, f"{prefix}:{condition}")
    element.set(_ALLOW_EMPTY, "true" if rule.allow_empty else "false")
    if rule.kind == "list":
        # "no", where ODF says "none", which LibreOffice shows the list for
        shown = "sort-ascending" if rule.sort_choices else "unsorted"
        element.set(_DISPLAY_LIST, shown if rule.dropdown else "no")
    element.set(_BASE, base)
    if rule.input_title is not None or rule.input_message is not None:
        element.append(
            _message("table:help-message", rule.input_title, rule.input_message, {"table:display": "true"})
        )
    # written even with no text of its own: without the element, LibreOffice
    # takes any entry in silence
    shown = "false" if rule.on_error is None else "true"
    attrs = {"table:message-type": rule.on_error or "stop", "table:display": shown}
    element.append(_message("table:error-message", rule.error_title, rule.error_message, attrs))
    return element


def _read_element(element: etree._Element, condition: "str | None", null_date: dt.date) -> Validation:
    """The rule `element` is, its condition being `condition`: as the cell
    asking sees it, the references moved."""
    known = _read_condition(condition, null_date) if condition else {"kind": "any"}
    help_message, error = child(element, "table:help-message"), child(element, "table:error-message")
    if help_message is not None and help_message.get(_DISPLAY) != "true":
        help_message = None
    input_title, input_message = _read_message(help_message)
    error_title, error_message = _read_message(error)
    on_error = None
    if error is not None and error.get(_DISPLAY) == "true":
        # "macro", the one other type, runs a macro of the document, which
        # no field here could carry to another cell: it stops the entry too
        on_error = error.get(_MESSAGE_TYPE, "stop")
        on_error = on_error if on_error in _ON_ERROR else "stop"
    display = element.get(_DISPLAY_LIST, "unsorted")
    return Validation(
        **known,
        allow_empty=element.get(_ALLOW_EMPTY, "true") != "false",
        dropdown=display not in ("no", "none"),
        sort_choices=display.startswith("sort"),
        input_title=input_title,
        input_message=input_message,
        error_title=error_title,
        error_message=error_message,
        on_error=on_error,
    )


class _Validations:
    """The rules of `reader`'s document, `<table:content-validations>`."""

    def __init__(self, reader: "ODSReader") -> None:
        self._reader = reader

    def of(self, cell: "Cell") -> "Validation | None":
        """The rule on `cell`, `None` if it has none. A blank cell past the
        grid may well have one, a drop-down list prepared down a column being
        all a form holds: it is looked for in the file."""
        element: etree._Element | None = cell.cell
        if element is EMPTY_CELL and cell.sheet is not None:
            element = _cell_element_at(cell.sheet.table, cell.row, cell.col)
        name = element.get(_VALIDATION_NAME) if element is not None else None
        if name is None:
            return None
        found = next((rule for rule in self._all() if rule.get(_NAME) == name), None)
        return self._seen_from(found, cell) if found is not None else None

    def assign(self, rule: "Validation | None", cells: "Sequence[Cell]") -> None:
        """Put `rule` on `cells`, its references counting from the first of
        them, or take theirs off. The document gets one rule for all of them,
        or uses one it has that says the same - assigning a rule cell by cell
        would otherwise write it as many times. One no cell uses any more
        stays, harmless; LibreOffice drops it as it saves."""
        if rule is not None and not isinstance(rule, Validation):
            raise TypeError(f"validation must be a Validation or None, got {type(rule)!r}")
        if rule is not None and rule.kind == "unknown":
            raise ValueError(f"cannot write a validation of unknown kind: {rule.formula!r}")
        if not cells:
            return
        name = self._name_of(rule, cells[0]) if rule is not None else None
        for cell in cells:
            cell._prepare_for_write()
            if name is None:
                unset(cell.cell, _VALIDATION_NAME)
            else:
                cell.cell.set(_VALIDATION_NAME, name)

    def _name_of(self, rule: Validation, cell: "Cell") -> str:
        """The name of the rule saying what `rule` says from `cell`, added to
        the document if it has none."""
        sheet_name = cell.sheet.name if cell.sheet is not None else ""
        base = f"{_quote_odf_sheet_name(sheet_name)}.{cell.address}"
        element = _element(rule, self._reader._formula_prefix(), base)
        wanted = self._seen_from(element, cell)
        for existing in self._all():
            # one with more in it - a macro it runs - says more than `wanted`
            if (
                existing.find(qn("office:event-listeners")) is None
                and self._seen_from(existing, cell) == wanted
            ):
                return cast(str, existing.get(_NAME))
        used = {existing.get(_NAME) for existing in self._all()}
        n = len(used) + 1
        while f"val{n}" in used:
            n += 1
        element.set(_NAME, f"val{n}")
        self._container().append(element)
        return f"val{n}"

    def _seen_from(self, element: etree._Element, cell: "Cell") -> Validation:
        """The rule `element` is, its relative references as `cell` has them."""
        condition = element.get(_CONDITION)
        base = _Address.parse(element.get(_BASE, ""))
        if condition is not None and base is not None:
            row, col = base.index(0), base.index(1)
            if row is not None and col is not None:
                # a reference off the sheet from here: read as the base cell has it
                with contextlib.suppress(ValueError):
                    condition = _shift_odf_formula(condition, cell.row - row, cell.col - col)
        return _read_element(element, condition, self._null_date())

    def _null_date(self) -> dt.date:
        """The date the document counts its days from."""
        spreadsheet = cast(etree._Element, self._reader._spreadsheet())
        settings = child(spreadsheet, "table:calculation-settings")
        tag = child(settings, "table:null-date") if settings is not None else None
        try:
            return dt.date.fromisoformat(
                (tag.get(qn("table:date-value"), "") if tag is not None else "")[:10]
            )
        except ValueError:
            return dt.date(1899, 12, 30)

    def _all(self) -> "Iterator[etree._Element]":
        spreadsheet = self._reader._spreadsheet()
        container = child(spreadsheet, "table:content-validations") if spreadsheet is not None else None
        if container is not None:
            yield from children(container, "table:content-validation")

    def _container(self) -> etree._Element:
        """The document's list of rules, made if it has none: before the
        sheets, as ODF orders it - LibreOffice ignores one placed after."""
        spreadsheet = cast(etree._Element, self._reader._spreadsheet())
        container = child(spreadsheet, "table:content-validations")
        if container is None:
            container = new("table:content-validations")
            after = (qn("table:label-ranges"), qn("table:table"))
            insert_before(cast(etree._Element, next(spreadsheet.iterchildren(*after))), container)
        return container
