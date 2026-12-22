"""A cell's text in pieces of different looks: `TextRun`, and the XML of
`Cell.runs`.

ODF writes a word in bold as a `<text:span>` naming a style of the family
`text`, a link as a `<text:a>`, one inside the other or not, in the paragraphs
of the cell. Read, they are flattened to a list of runs, each a text and what
sets it apart from the rest of the cell; written, a list of runs is that XML
again, one span a run at most.

A `TextRun` says what `CellStyle` says of text, and no more. The files hold
more - a shadow, the language a word is checked in -, most of it left there
by an application without anybody asking. A run written back with the look of
one the cell had keeps the style of that one, and all that with it, so that
editing a word leaves the others as they were (see `_RichText.styles_in`).

A run is a value rather than a view on its span, as the cell's text itself
is rewritten under it. `TextRun` is public, the rest is `Cell.runs`'."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, fields, replace
from typing import TYPE_CHECKING

from lxml import etree

from odsslicer.styles import _STRUCK, _line_drawn, _struck_through
from odsslicer.xmltree import (
    attributes,
    child,
    children,
    clone,
    new,
    paragraph_text,
    qn,
    remove,
    set_paragraph_text,
    unwrap,
)

if TYPE_CHECKING:
    from odsslicer.catalog import _StyleCatalog

__all__ = ["TextRun"]

_SPAN = qn("text:span")
_LINK = qn("text:a")
_HREF = qn("xlink:href")
_STYLE_NAME = qn("text:style-name")


@dataclass(frozen=True, slots=True, repr=False)
class TextRun:
    """A piece of a cell's text, and what sets it apart: `None` for what is as
    in the rest of the cell, `False` for what is not even if it is there. The
    names are those of `CellStyle`; `hyperlink` is the URL it leads to."""

    text: str
    bold: "bool | None" = None
    italic: "bool | None" = None
    underline: "bool | None" = None
    strikethrough: "bool | None" = None
    superscript: "bool | None" = None
    subscript: "bool | None" = None
    font_family: "str | None" = None
    font_size: "str | None" = None
    font_color: "str | None" = None
    hyperlink: "str | None" = None

    def __post_init__(self) -> None:
        for name in ("text", "font_family", "font_size", "font_color", "hyperlink"):
            value = getattr(self, name)
            if not isinstance(value, str) and (value is not None or name == "text"):
                raise TypeError(f"TextRun.{name} must be a string, got {type(value)!r}")
        if self.superscript and self.subscript:
            raise ValueError("a TextRun is superscript or subscript, not both")

    def __repr__(self) -> str:
        said = [(field.name, getattr(self, field.name)) for field in fields(self)[1:]]
        return ", ".join([f"TextRun({self.text!r}", *(f"{k}={v!r}" for k, v in said if v is not None)]) + ")"

    @property
    def _look(self) -> "TextRun":
        """What its style says: neither the text nor the link."""
        return replace(self, text="", hyperlink=None)


def _from_attributes(attrs: "dict[str, str]") -> TextRun:
    """The look the text properties `attrs` give."""
    raised = lowered = None
    if height := attrs.get("style:text-position", "").split():
        if height[0] == "sub" or height[0].startswith("-"):
            lowered = True
        elif height[0].rstrip("%") != "0":
            raised = True
        else:
            raised = lowered = False
    weight, slant = attrs.get("fo:font-weight"), attrs.get("fo:font-style")
    return TextRun(
        "",
        bold=None if weight is None else weight == "bold",
        italic=None if slant is None else slant == "italic",
        underline=_line_drawn(attrs.get("style:text-underline-style")),
        strikethrough=_line_drawn(*(attrs.get(name) for name in _STRUCK)),
        superscript=raised,
        subscript=lowered,
        font_family=attrs.get("style:font-name", attrs.get("fo:font-family")),
        font_size=attrs.get("fo:font-size"),
        font_color=attrs.get("fo:color"),
    )


def _to_attributes(run: TextRun) -> "dict[str, str]":
    """The text properties giving `run` its look."""
    attrs = {}
    if run.bold is not None:
        attrs["fo:font-weight"] = "bold" if run.bold else "normal"
    if run.italic is not None:
        attrs["fo:font-style"] = "italic" if run.italic else "normal"
    if run.underline is not None:
        attrs["style:text-underline-style"] = "solid" if run.underline else "none"
        if run.underline:
            attrs["style:text-underline-width"] = "auto"
            attrs["style:text-underline-color"] = "font-color"
    if run.strikethrough is not None:
        attrs.update(_struck_through(run.strikethrough))
    if run.superscript or run.subscript:
        attrs["style:text-position"] = "super 58%" if run.superscript else "sub 58%"
    elif run.superscript is not None or run.subscript is not None:
        attrs["style:text-position"] = "0% 100%"
    for name, value in (
        ("style:font-name", run.font_family),
        ("fo:font-size", run.font_size),
        ("fo:color", run.font_color),
    ):
        if value is not None:
            attrs[name] = value
    return attrs


class _RichText:
    """The runs of a cell element, in a document whose styles `catalog` has."""

    def __init__(self, cell: etree._Element, catalog: "_StyleCatalog | None") -> None:
        self._cell = cell
        self._catalog = catalog
        self._styles: dict[str, dict[str, str]] = {}

    # reading

    def read(self, text: "str | None") -> "list[TextRun]":
        """The runs making up `text`, the cell's - the whole of it in one if
        the paragraphs say another, `office:string-value` having the last word
        (see `Cell.__init__`)."""
        runs: list[TextRun] = []
        for i, paragraph in enumerate(children(self._cell, "text:p")):
            pieces = [run for run, _ in self._pieces(paragraph)]
            if i:  # the end of a line goes with what it ends
                last = runs.pop() if runs else TextRun("")
                runs.append(replace(last, text=last.text + "\n"))
            for run in pieces:
                if runs and replace(runs[-1], text="") == replace(run, text=""):
                    runs[-1] = replace(run, text=runs[-1].text + run.text)
                else:
                    runs.append(run)
        if "".join(run.text for run in runs) != (text or ""):
            return [TextRun(text)] if text else []
        return runs

    def _pieces(self, paragraph: etree._Element) -> "Iterator[tuple[TextRun, str | None]]":
        """The runs of `paragraph`, unmerged, each with the name of the style
        that alone gives it its look, if one does."""

        def walk(
            element: etree._Element, attrs: "dict[str, str]", link: "str | None", names: "tuple[str, ...]"
        ) -> "Iterator[tuple[TextRun, str | None]]":
            if element.tag in (_SPAN, _LINK):
                name = element.get(_STYLE_NAME)
                if name is not None:
                    attrs, names = {**attrs, **self._resolved(name)}, (*names, name)
                if element.tag == _LINK:
                    link = element.get(_HREF, link)
            look = replace(_from_attributes(attrs), hyperlink=link)
            only = names[0] if len(names) == 1 else None
            plain = new("text:p")  # the text between two spans, whatever elements encode it
            plain.text = element.text
            for inside in element.iterchildren(etree.Element):
                if inside.tag in (_SPAN, _LINK):
                    if value := paragraph_text(plain):
                        yield replace(look, text=value), only
                    yield from walk(inside, attrs, link, names)
                    plain = new("text:p")
                    plain.text = inside.tail
                else:
                    copied = clone(inside)
                    copied.tail = inside.tail
                    plain.append(copied)
            if value := paragraph_text(plain):
                yield replace(look, text=value), only

        yield from walk(paragraph, {}, None, ())

    def _resolved(self, name: str) -> "dict[str, str]":
        """The text properties of the text style `name`, its ancestors' under
        its own."""
        if name not in self._styles:
            attrs: dict[str, str] = {}
            seen: set[str] = set()
            current: str | None = name
            while self._catalog is not None and current is not None and current not in seen:
                seen.add(current)
                style = self._catalog.find_style(current, family="text")
                props = child(style, "style:text-properties") if style is not None else None
                if props is not None:
                    attrs = {**attributes(props), **attrs}
                current = style.get(qn("style:parent-style-name")) if style is not None else None
            self._styles[name] = attrs
        return self._styles[name]

    # writing

    def styles_in(self) -> "dict[TextRun, str]":
        """The styles the cell's runs have now, by the look they give."""
        found: dict[TextRun, str] = {}
        for paragraph in children(self._cell, "text:p"):
            for run, name in self._pieces(paragraph):
                if name is not None:
                    found.setdefault(run._look, name)
        return found

    def write(self, runs: "list[TextRun]", styles: "dict[TextRun, str]") -> None:
        """Have the paragraphs of the cell, there already, one a line, hold
        `runs` - in `styles` where one fits, else in styles of the document's
        made for them."""
        paragraphs = iter(children(self._cell, "text:p"))
        paragraph = self._emptied(next(paragraphs))
        for run in runs:
            for i, line in enumerate(run.text.split("\n")):
                if i:
                    paragraph = self._emptied(next(paragraphs))
                if line:
                    self._append(paragraph, replace(run, text=line), styles)

    @staticmethod
    def _emptied(paragraph: etree._Element) -> etree._Element:
        for element in list(paragraph):
            element.tail = None
            remove(element)
        paragraph.text = None
        return paragraph

    def _append(self, paragraph: etree._Element, run: TextRun, styles: "dict[TextRun, str]") -> None:
        # the link within the span: LibreOffice Calc, where a link is a field
        # rather than text, shows nothing of a span within a link
        holder = paragraph
        attrs = _to_attributes(run)
        if attrs:
            name = styles.get(run._look)
            if name is None:
                if self._catalog is None:
                    raise RuntimeError("a cell with no owning ODSReader cannot hold formatted text")
                name = styles[run._look] = self._catalog.text_style(attrs)
            holder = new("text:span", {"text:style-name": name})
            paragraph.append(holder)
        if run.hyperlink is not None:
            link = new("text:a", {"xlink:href": run.hyperlink, "xlink:type": "simple"})
            holder.append(link)
            holder = link
        if holder is not paragraph:
            set_paragraph_text(holder, run.text)
            return
        # through a span, so that its spaces are encoded whatever is before it
        span = new("text:span")
        paragraph.append(span)
        set_paragraph_text(span, run.text)
        unwrap(span)


def _as_runs(value: "Iterable[TextRun | str]") -> "list[TextRun]":
    """`value`, what a user gives `Cell.runs`, as runs that say something."""
    if isinstance(value, str | TextRun) or not isinstance(value, Iterable):
        raise TypeError(f"cell.runs must be a list of TextRun or strings, got {type(value)!r}")
    runs = [TextRun(run) if isinstance(run, str) else run for run in value]
    for run in runs:
        if not isinstance(run, TextRun):
            raise TypeError(f"cell.runs must hold TextRun or strings, got {type(run)!r}")
    return [run for run in runs if run.text]


def _is_rich(cell: etree._Element) -> bool:
    """Whether the text of the element `cell` has links or looks of its own."""
    return any(True for paragraph in children(cell, "text:p") for _ in paragraph.iterchildren(_SPAN, _LINK))
