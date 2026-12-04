"""Policy section 5, steps 3 to 6: normalization."""

from __future__ import annotations

import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st

from docularity.scoring.normalize import (
    DEFAULT_IGNORABLE_RANGES,
    is_default_ignorable,
    normalize_text,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("“quoted”", '"quoted"'),
        ("„German“", '"German"'),
        ("«guillemets»", '"guillemets"'),
        ("‘single’", "'single'"),
        ("‚low single‘", "'low single'"),
        ("‹single guillemets›", "'single guillemets'"),
        ("it’s", "it's"),
        ("1990–2000", "1990-2000"),
        ("wait — what", "wait - what"),
        ("10\u00a0km", "10 km"),
        ("10\u202fkm", "10 km"),
        ("em\u2003space", "em space"),
        ("ideographic\u3000space", "ideographic space"),
        ("tab\tand\nnewline", "tab and newline"),
        ("  many    spaces  ", "many spaces"),
        ("", ""),
        ("   ", ""),
    ],
)
def test_character_mapping_and_whitespace(raw: str, expected: str) -> None:
    assert normalize_text(raw) == expected


def test_nfc_composes_decomposed_characters() -> None:
    assert normalize_text("u\u0308ber") == "über"
    assert normalize_text("über") == "über"


def test_case_is_kept() -> None:
    assert normalize_text("Straße STRASSE straße") == "Straße STRASSE straße"


@pytest.mark.parametrize(
    "untouched",
    [
        "…",  # the ellipsis is not in the policy's mapping
        "′",  # nor the prime
        "\u2043",  # nor the hyphen bullet, which is not a dash (U+2010 to U+2015)
        "\u2016",  # nor the double vertical line just after the dash block
        "²",  # NFC, not NFKC: superscript two stays
        "ﬁ",  # and the fi ligature stays
    ],
)
def test_only_the_characters_the_policy_names_are_mapped(untouched: str) -> None:
    assert normalize_text(f"a{untouched}b") == f"a{untouched}b"


@given(st.text())
def test_normalization_is_idempotent(text: str) -> None:
    once = normalize_text(text)
    assert normalize_text(once) == once


@given(st.text())
def test_result_is_nfc_with_single_inner_spaces(text: str) -> None:
    result = normalize_text(text)
    assert unicodedata.is_normalized("NFC", result)
    assert result == result.strip()
    assert "  " not in result
    assert not any(char.isspace() and char != " " for char in result)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # ADR 0022 A7: every hyphen and dash variant, U+2010 to U+2015, and the minus sign
        ("a\u2010b", "a-b"),  # hyphen
        ("a\u2011b", "a-b"),  # non-breaking hyphen
        ("a\u2012b", "a-b"),  # figure dash
        ("a\u2013b", "a-b"),  # en dash
        ("a\u2014b", "a-b"),  # em dash
        ("a\u2015b", "a-b"),  # horizontal bar
        ("\u22125 \u00b0C", "-5 \u00b0C"),  # minus sign
        # ADR 0022 A8: default-ignorable code points are removed on both sides
        ("co\u00adoperate", "cooperate"),  # soft hyphen
        ("zero\u200bwidth", "zerowidth"),  # zero width space: no word boundary
        ("a\u200c\u200db", "ab"),  # zero width non-joiner and joiner
        ("\u200eleft\u200f", "left"),  # direction marks
        ("\u2066isolated\u2069", "isolated"),  # bidirectional isolates
        ("word\u2060joiner", "wordjoiner"),
        ("\ufeffbom", "bom"),  # zero width no-break space, anywhere
        ("\u2705\ufe0f", "\u2705"),  # variation selector 16
        ("\U000e0001\U000e0065\U000e006etag", "tag"),  # language tags
        ("a \u200b b", "a b"),  # a word of ignorables only leaves one space
        ("\u200b", ""),
        # Removed before composing (ADR 0030): the accent still composes
        ("e\u200b\u0301", "\u00e9"),
        ("e\u034f\u0301", "\u00e9"),  # even across a combining grapheme joiner
    ],
)
def test_policy_0_2_dashes_and_invisible_characters(raw: str, expected: str) -> None:
    assert normalize_text(raw) == expected


def test_default_ignorables_are_the_unicode_15_list() -> None:
    """DerivedCoreProperties.txt, Unicode 15.0.0: 4,174 code points."""
    codes = [code for first, last in DEFAULT_IGNORABLE_RANGES for code in range(first, last + 1)]
    assert len(codes) == len(set(codes)) == 4174
    assert all(is_default_ignorable(chr(code)) for code in codes)
    assert not is_default_ignorable("a")
    assert not is_default_ignorable(" ")


def test_no_default_ignorable_is_whitespace() -> None:
    """Removing them never joins or splits whitespace-delimited words in a way
    the word splitting of :mod:`docularity.scoring.pieces` could not see."""
    for first, last in DEFAULT_IGNORABLE_RANGES:
        for code in range(first, last + 1):
            assert not chr(code).isspace(), hex(code)
            assert normalize_text(f"a{chr(code)}b") == "ab", hex(code)


@given(st.text(alphabet=st.characters(codec="utf-8")))
def test_normalization_is_idempotent_with_ignorables(text: str) -> None:
    once = normalize_text(text + "\u200b\u0301" + text)
    assert normalize_text(once) == once
    assert unicodedata.is_normalized("NFC", once)
