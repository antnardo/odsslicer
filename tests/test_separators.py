"""The separators of a number by locale, against what LibreOffice shows."""

import pytest

from odsslicer.dateformats import _STANDARD_FORMATS
from odsslicer.separators import _separators

# LibreOffice 26.8's text of -1234567.5 in each locale's standard grouped format
SHOWN = {
    "-1\xa0234\xa0567,50": (
        "fr-FR fr-CA fr-LU pt-PT sv-SE sv-FI nb-NO nn-NO fi-FI pl-PL cs-CZ sk-SK hu-HU "
        "bg-BG et-EE lv-LV ru-RU uk-UA be-BY"
    ),
    "-1.234.567,50": (
        "fr-BE de-DE de-AT de-LU es-ES es-AR es-CO es-CL es-US it-IT pt-BR nl-NL nl-BE "
        "ca-ES gl-ES eu-ES da-DK is-IS ro-RO el-GR hr-HR sl-SI sr-RS lt-LT tr-TR id-ID"
    ),
    "-1'234'567.50": ("fr-CH de-CH it-CH"),
    "-1,234,567.50": (
        "en-US en-GB en-CA en-AU en-NZ en-IE en-ZA es-MX es-PE he-IL ja-JP ko-KR zh-CN "
        "zh-TW zh-HK ms-MY th-TH"
    ),
    "-12,34,567.50": ("en-IN hi-IN"),
}


def test_every_locale_of_the_table_is_checked():
    assert {code for codes in SHOWN.values() for code in codes.split()} == set(_STANDARD_FORMATS)


@pytest.mark.parametrize(
    ("text", "code"), [(text, c) for text, codes in SHOWN.items() for c in codes.split()]
)
def test_number_shows_as_in_libreoffice(text, code):
    assert _separators(*code.split("-")).number(-1234567.5, 2, grouped=True) == text


@pytest.mark.parametrize(
    ("language", "country", "text"),
    [("fr", "SN", "1\xa0234,5"), ("en", None, "1,234.5"), ("xx", "YY", "1,234.5"), (None, None, "1,234.5")],
)
def test_locale_the_table_lacks_takes_its_languages_or_a_point(language, country, text):
    assert _separators(language, country).number(1234.5, 1, grouped=True) == text


@pytest.mark.parametrize(
    ("value", "decimals", "grouped", "text"),
    [
        (999.5, 0, True, "1\xa0000"),
        (123, 2, True, "123,00"),
        (1234.5, 1, False, "1234,5"),
        (-0.4, 0, True, "-0"),
        (1e6, 0, True, "1\xa0000\xa0000"),
        (float("nan"), 2, True, "nan"),
        (float("-inf"), 2, True, "-inf"),
    ],
)
def test_digits_are_grouped_by_three(value, decimals, grouped, text):
    assert _separators("fr", "FR").number(value, decimals, grouped=grouped) == text
