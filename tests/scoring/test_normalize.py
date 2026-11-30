"""Policy section 5, steps 3 to 6: normalization."""

from __future__ import annotations

import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st

from docularity.scoring.normalize import normalize_text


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
        "−",  # nor is the minus sign
        "‐",  # nor the Unicode hyphen
        "′",  # nor the prime
        "²",  # NFC, not NFKC: superscript two stays
        "ﬁ",  # and the fi ligature stays
        "\u200b",  # a zero-width space is not whitespace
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
