"""Policy section 5, step 7: the tokenizer (version 1)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from docularity.scoring.normalize import normalize_text
from docularity.scoring.tokens import TOKENIZER_VERSION, is_punctuation, tokenize


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hello, world!", ["Hello", ",", "world", "!"]),
        ("...", [".", ".", "."]),
        ('"Hallo", sagte', ['"', "Hallo", '"', ",", "sagte"]),
        ("state-of-the-art", ["state", "-", "of", "-", "the", "-", "art"]),
        ("snake_case_name", ["snake", "_", "case", "_", "name"]),
        ("e.g.", ["e", ".", "g", "."]),
        ("3,14", ["3", ",", "14"]),
        ("100%", ["100", "%"]),
        ("§5", ["§", "5"]),
        ("(a)", ["(", "a", ")"]),
        ("", []),
    ],
)
def test_punctuation_characters_are_tokens_of_their_own(text: str, expected: list[str]) -> None:
    assert tokenize(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("C++", ["C++"]),
        ("a<b", ["a<b"]),
        ("5€", ["5€"]),
        ("x=y", ["x=y"]),
        ("groß", ["groß"]),
        ("great\U0001f44d", ["great\U0001f44d"]),
        ("\U0001f44d\U0001f3fd", ["\U0001f44d\U0001f3fd"]),
        ("m²", ["m²"]),
    ],
)
def test_symbols_digits_and_marks_stay_inside_words(text: str, expected: list[str]) -> None:
    assert tokenize(text) == expected


def test_tokenizer_version_is_pinned() -> None:
    # Changing tokenization changes every score. Bump the version when you do.
    assert TOKENIZER_VERSION == "1"
    assert tokenize("Don't panic – it's 42.") != []
    assert tokenize(normalize_text("Don’t panic – it’s 42.")) == [
        "Don", "'", "t", "panic", "-", "it", "'", "s", "42", ".",
    ]  # fmt: skip


@given(st.text())
def test_tokens_partition_the_normalized_text(text: str) -> None:
    normalized = normalize_text(text)
    tokens = tokenize(normalized)
    assert "".join(tokens) == normalized.replace(" ", "")
    for token in tokens:
        assert token
        assert not any(char.isspace() for char in token)
        if any(is_punctuation(char) for char in token):
            assert len(token) == 1


@given(st.text())
def test_tokenizing_is_stable_under_rejoining(text: str) -> None:
    tokens = tokenize(normalize_text(text))
    assert tokenize(" ".join(tokens)) == tokens
