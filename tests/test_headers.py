"""The text of a page's header, and its XML."""

import pytest

from odsslicer import HeaderFooter
from odsslicer.headers import _read, _write
from odsslicer.xmltree import new, parse, qn

NS = 'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
NS += 'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'


def header(inside, attrs=""):
    return parse(f"<style:header {NS} {attrs}>{inside}</style:header>".encode()).getroot()


@pytest.mark.parametrize(
    "content",
    [
        HeaderFooter("Left", "{page} / {pages}", "{sheet}"),
        HeaderFooter(right="{date} {time}  {title}{file}"),
        HeaderFooter(center="one\ntwo {{braces}}\tand a tab"),
        HeaderFooter(left="  leading  and   inner spaces "),
    ],
)
def test_what_is_written_reads_back(content):
    element = new("style:header")
    _write(element, content)
    assert _read(element) == content


def test_header_with_no_region_is_in_the_middle():
    assert _read(header("<text:p>Page <text:page-number>1</text:page-number></text:p>")) == HeaderFooter(
        center="Page {page}"
    )


def test_field_and_text_in_formatted_spans_are_read():
    count = "<text:page-count><text:span>9</text:span></text:page-count>"
    inside = f"<text:p>{{<text:span>{count}}}</text:span>a</text:p>"
    assert _read(header(inside)).center == "{{{pages}}}a"


@pytest.mark.parametrize(
    "element", [None, header("<text:p/>"), header("<text:p>x</text:p>", 'style:display="false"')]
)
def test_empty_or_hidden_header_is_none(element):
    assert _read(element) is None


def test_writing_replaces_everything_and_displays_it():
    element = header("<text:p>old</text:p>", 'style:display="false"')
    _write(element, HeaderFooter("new"))
    assert element.get(qn("style:display")) is None
    assert _read(element) == HeaderFooter("new")


@pytest.mark.parametrize("text", ["{author}", "{}", "{page:2}", "{page!r}", "{page", "}"])
def test_unknown_field_or_lone_brace_is_refused(text):
    with pytest.raises(ValueError, match=r"field of a header|doubled"):
        HeaderFooter(text)


def test_anything_but_text_is_refused():
    with pytest.raises(TypeError, match="center"):
        HeaderFooter(center=3)
