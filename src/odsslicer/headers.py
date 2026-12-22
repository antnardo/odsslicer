"""The header and the footer of a printed page: `HeaderFooter`, three texts,
and their XML.

A header is mostly text with a few fields in it - the page number, the name
of the sheet - so it is written as text with the fields in braces, `"Page
{page} / {pages}"`, the way a Python format string is, rather than built out
of field objects or spelt in Excel's `&P`. What formats a part of it, a font
or a colour, does not fit in a text: it is dropped from a header written
again, and left as it is in one only read.

`HeaderFooter` is public; where a header goes in the document is `pages`'."""

import string
from dataclasses import dataclass, fields

from lxml import etree

from odsslicer.xmltree import (
    child,
    children,
    clone,
    elements,
    new,
    paragraph_text,
    qn,
    set_paragraph_text,
    unset,
)

__all__ = ["HeaderFooter"]

# field -> the element ODF writes it as
_FIELDS = {
    "page": "text:page-number",
    "pages": "text:page-count",
    "sheet": "text:sheet-name",
    "title": "text:title",
    "file": "text:file-name",
    "date": "text:date",
    "time": "text:time",
}
_FIELD_OF = {qn(name): field for field, name in _FIELDS.items()}
_PARAGRAPH = "text:p"


@dataclass(frozen=True, slots=True)
class HeaderFooter:
    """What a page's header or footer shows on its left, in its middle and on
    its right. `{page}`, `{pages}`, `{sheet}`, `{title}`, `{file}`, `{date}`
    and `{time}` stand for what they name; a brace meant as one is doubled,
    `{{`. A newline starts a new line."""

    left: str = ""
    center: str = ""
    right: str = ""

    def __post_init__(self) -> None:
        for part in fields(self):
            value = getattr(self, part.name)
            if not isinstance(value, str):
                raise TypeError(f"HeaderFooter.{part.name} must be a string, got {type(value)!r}")
            _pieces(value)


def _pieces(value: str) -> "list[tuple[str, str | None]]":
    """`value` cut at its fields: each piece the text before one, and it."""
    try:
        pieces = list(string.Formatter().parse(value))
    except ValueError as exc:
        raise ValueError(f"{value!r}: {exc} - a brace meant as one is doubled") from exc
    for _, field, spec, conversion in pieces:
        if field is not None and (field not in _FIELDS or spec or conversion):
            known = ", ".join(f"{{{name}}}" for name in _FIELDS)
            raise ValueError(f"{value!r}: {{{field}}} is not a field of a header, which are {known}")
    return [(text, field) for text, field, _, _ in pieces]


def _read(element: "etree._Element | None") -> "HeaderFooter | None":
    """The header or footer `element` holds, `None` for one that is empty,
    not displayed, or not there."""
    if element is None or element.get(qn("style:display")) == "false":
        return None
    regions = {side: child(element, f"style:region-{side}") for side in ("left", "center", "right")}
    if any(region is not None for region in regions.values()):
        texts = {side: _text(region) for side, region in regions.items() if region is not None}
    else:
        texts = {"center": _text(element)}  # with no region, it is all in the middle
    found = HeaderFooter(**texts)
    return found if found != HeaderFooter() else None


def _text(holder: etree._Element) -> str:
    lines = []
    for paragraph in children(holder, _PARAGRAPH):
        copy = clone(paragraph)
        for element in list(copy.iter(etree.Element)):
            if element.text:
                element.text = _escaped(element.text)
            if element.tail:
                element.tail = _escaped(element.tail)
        for element in list(copy.iter(etree.Element)):
            field = _FIELD_OF.get(element.tag)
            if field is not None:
                for inside in elements(element):
                    element.remove(inside)
                element.text = f"{{{field}}}"
        lines.append(paragraph_text(copy))
    return "\n".join(lines)


def _escaped(value: str) -> str:
    return value.replace("{", "{{").replace("}", "}}")


def _write(element: etree._Element, content: HeaderFooter) -> None:
    """Make `content` all that the header or footer `element` holds."""
    for old in list(element):
        element.remove(old)
    element.text = None
    unset(element, qn("style:display"))
    for side in ("left", "center", "right"):
        value = getattr(content, side)
        if value:
            region = new(f"style:region-{side}")
            element.append(region)
            for line in value.split("\n"):
                region.append(_paragraph(line))


def _paragraph(line: str) -> etree._Element:
    paragraph = new(_PARAGRAPH)
    for text, field in _pieces(line):
        if text:
            # a span of its own encodes its spaces as `set_paragraph_text`
            # does, whatever comes before it
            span = new("text:span")
            set_paragraph_text(span, text)
            paragraph.append(span)
        if field is not None:
            paragraph.append(new(_FIELDS[field]))
    return paragraph
