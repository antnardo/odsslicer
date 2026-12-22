"""The separators of a number - decimal, and between thousands - by locale, as
LibreOffice shows them.

A number format says that the thousands are grouped, not with what: `1 234,50`
in French, `1.234,50` in German, `1'234.50` in Switzerland. Until 1.1 a number
written into a cell showed with a point and commas whatever the locale, unless
another cell gave an example to follow, next to dates that did follow it.

The table is LibreOffice's, for the locales of `dateformats`: its formatter
showing -1234567.5 in the standard grouped format of each (26.8; the decimal
separators, taken from 25.8 for `datenames`, came out the same). The space is
a no-break one, U+00A0. India groups by two past the first thousand,
`12,34,567.50`.

Nothing here is public (`__all__` is empty): `display` reads it to render a
number, `datenames` the fractions of a second.
"""

from dataclasses import dataclass

from odsslicer.dateformats import _STANDARD_FORMATS

__all__: list[str] = []

_POINT_LOCALES = frozenset(
    {
        "de-CH",
        "en-AU",
        "en-CA",
        "en-GB",
        "en-IE",
        "en-IN",
        "en-NZ",
        "en-US",
        "en-ZA",
        "es-MX",
        "es-PE",
        "fr-CH",
        "he-IL",
        "hi-IN",
        "it-CH",
        "ja-JP",
        "ko-KR",
        "ms-MY",
        "th-TH",
        "zh-CN",
        "zh-HK",
        "zh-TW",
    }
)

# the locales grouping with something else than the one of a point and a comma
# that is not their decimal separator
_SPACE_LOCALES = frozenset(
    {
        "be-BY",
        "bg-BG",
        "cs-CZ",
        "et-EE",
        "fi-FI",
        "fr-CA",
        "fr-FR",
        "fr-LU",
        "hu-HU",
        "lv-LV",
        "nb-NO",
        "nn-NO",
        "pl-PL",
        "pt-PT",
        "ru-RU",
        "sk-SK",
        "sv-FI",
        "sv-SE",
        "uk-UA",
    }
)
_APOSTROPHE_LOCALES = frozenset({"de-CH", "fr-CH", "it-CH"})
_INDIAN_LOCALES = frozenset({"en-IN", "hi-IN"})


@dataclass(frozen=True, slots=True)
class _Separators:
    """A locale's decimal separator, what it puts between groups of digits,
    and whether these are of two digits past the first three."""

    decimal: str = "."
    grouping: str = ","
    by_two: bool = False

    def number(self, value: float, decimals: int, *, grouped: bool) -> str:
        """`value` with `decimals` decimals, its thousands `grouped` or not."""
        plain = f"{value:.{decimals}f}"
        sign, digits = ("-", plain[1:]) if plain.startswith("-") else ("", plain)
        whole, point, fraction = digits.partition(".")
        if grouped and whole.isdigit():
            head, groups = whole[:-3], [whole[-3:]]
            size = 2 if self.by_two else 3
            while head:
                head, group = head[:-size], head[-size:]
                groups.insert(0, group)
            whole = self.grouping.join(groups)
        return f"{sign}{whole}{self.decimal if point else ''}{fraction}"


def _separators(language: "str | None", country: "str | None") -> _Separators:
    """The separators of `language`-`country`, those of the language's first
    locale in the table for a country it does not know; a point and commas
    for a language it does not know, or none."""
    locale = f"{language}-{country}"
    if locale not in _STANDARD_FORMATS:
        known = (code for code in _STANDARD_FORMATS if code.startswith(f"{language}-"))
        locale = next(known, "en-US")
    decimal = "." if locale in _POINT_LOCALES else ","
    if locale in _SPACE_LOCALES:
        grouping = "\xa0"
    elif locale in _APOSTROPHE_LOCALES:
        grouping = "'"
    else:
        grouping = "," if decimal == "." else "."
    return _Separators(decimal, grouping, by_two=locale in _INDIAN_LOCALES)
