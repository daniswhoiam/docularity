"""The bit-vector Levenshtein distance (ADR 0038): the same number as the plain dynamic programme.

:func:`docularity.scoring.tree_edit.levenshtein` is the plain table of Wagner and Fischer, one
cell at a time. It is the definition here: the bit-vector algorithm must give exactly its number
for every pair, and it exists only because the table is too slow for whole documents.
"""

from __future__ import annotations

import random
import time
from collections.abc import Hashable, Sequence

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.scoring.edit_distance import levenshtein_distance
from docularity.scoring.tree_edit import levenshtein

# --- published and hand-derived values -----------------------------------------------------


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        # RapidFuzz documentation, Levenshtein.distance: "lewenstein" and "levenshtein" are at
        # distance 2 (substitute w by v, insert h); normalized similarity 1 - 2/11 = 0.8181...
        ("lewenstein", "levenshtein", 2),
        # Wagner and Fischer's textbook pairs, as test_tree_edit.py has them
        ("kitten", "sitting", 3),
        ("flaw", "lawn", 2),
        ("intention", "execution", 5),
        ("Straße", "Strasse", 2),
        # empty and one-sided: the other string's length
        ("", "", 0),
        ("", "a", 1),
        ("abc", "", 3),
        ("", "x" * 100, 100),
        # one symbol against many: all but one deleted, or everything replaced
        ("a", "a" * 70, 69),
        ("b", "a" * 70, 70),
        # reversal of three distinct symbols: two substitutions
        ("abc", "cba", 2),
        # sequences of other hashable symbols
        ((1, 2, 3, 4), (2, 3, 4, 5), 2),
        (["Haus", "Baum"], ["Baum", "Haus"], 2),
    ],
)
def test_known_values(first: Sequence[Hashable], second: Sequence[Hashable], expected: int) -> None:
    assert levenshtein_distance(first, second) == expected
    assert levenshtein_distance(second, first) == expected


def test_the_hugging_face_cer_example() -> None:
    """The character error rate card of Hugging Face ``evaluate`` (as cited in
    docs/slices/s1.5.md, section 9): two prediction and reference pairs, pooled, give
    0.34146341463414637, which is 14 edits over the references' 41 characters. CER divides by
    the reference's length, not the longer one, so this checks the distances only."""
    predictions = ["this is the prediction", "there is an other sample"]
    references = ["this is the reference", "there is another one"]
    edits = [levenshtein_distance(p, r) for p, r in zip(predictions, references, strict=True)]
    assert sum(edits) == 14
    assert sum(edits) / sum(len(r) for r in references) == 0.34146341463414637


@pytest.mark.parametrize("length", [1, 2, 29, 30, 31, 60, 61, 62, 63, 64, 65, 127, 128, 129, 1000])
def test_patterns_at_word_and_digit_boundaries(length: int) -> None:
    """The vectors hold one bit per symbol of the shorter string; lengths around Python's 30-bit
    digits and 64-bit words are where a mask or a carry would go wrong first."""
    rng = random.Random(length)
    first = "".join(rng.choice("ab") for _ in range(length))
    second = "".join(rng.choice("ab") for _ in range(length + rng.randrange(3)))
    assert levenshtein_distance(first, second) == levenshtein(first, second)


# --- against the plain table on many random pairs ------------------------------------------

_SMALL = st.text(alphabet="abc", max_size=24)
_MIXED = st.text(alphabet="ab ,.äß ", max_size=40)


@settings(max_examples=3000, deadline=None)
@given(_SMALL, _SMALL)
def test_equals_the_plain_table_on_a_small_alphabet(first: str, second: str) -> None:
    assert levenshtein_distance(first, second) == levenshtein(first, second)


@settings(max_examples=1500, deadline=None)
@given(_MIXED, _MIXED)
def test_equals_the_plain_table_with_spaces_punctuation_and_letters(
    first: str, second: str
) -> None:
    assert levenshtein_distance(first, second) == levenshtein(first, second)


@settings(max_examples=500, deadline=None)
@given(st.text(max_size=60), st.text(max_size=60))
def test_equals_the_plain_table_on_any_unicode(first: str, second: str) -> None:
    """Any code point, astral planes and combining marks included: a symbol is a code point."""
    assert levenshtein_distance(first, second) == levenshtein(first, second)


@settings(max_examples=300, deadline=None)
@given(
    st.lists(st.integers(min_value=0, max_value=5000), max_size=150),
    st.lists(st.integers(min_value=0, max_value=5000), max_size=150),
)
def test_equals_the_plain_table_on_a_large_alphabet(first: list[int], second: list[int]) -> None:
    """Thousands of distinct symbols, most of them occurring once: one bit vector each."""
    assert levenshtein_distance(first, second) == levenshtein(first, second)


@settings(max_examples=200, deadline=None)
@given(st.text(alphabet="ab", min_size=100, max_size=300), st.data())
def test_equals_the_plain_table_on_long_near_copies(text: str, data: st.DataObject) -> None:
    """Longer than a machine word and nearly equal, as an engine's text is to its reference:
    a few random edits."""
    copy = list(text)
    for _ in range(data.draw(st.integers(min_value=0, max_value=6))):
        position = data.draw(st.integers(min_value=0, max_value=len(copy)))
        operation = data.draw(st.sampled_from(["insert", "delete", "replace"]))
        if operation == "insert":
            copy.insert(position, data.draw(st.sampled_from("abc")))
        elif copy and position < len(copy):
            if operation == "delete":
                del copy[position]
            else:
                copy[position] = data.draw(st.sampled_from("abc"))
    other = "".join(copy)
    assert levenshtein_distance(text, other) == levenshtein(text, other)


# --- metric properties of the distance -----------------------------------------------------


@settings(max_examples=500, deadline=None)
@given(_MIXED, _MIXED, _MIXED)
def test_is_a_metric(first: str, second: str, third: str) -> None:
    distance = levenshtein_distance(first, second)
    assert distance == levenshtein_distance(second, first)
    assert (distance == 0) == (first == second)
    assert abs(len(first) - len(second)) <= distance <= max(len(first), len(second))
    assert levenshtein_distance(first, third) <= distance + levenshtein_distance(second, third)


@settings(max_examples=300, deadline=None)
@given(_MIXED, _MIXED, _MIXED, _MIXED)
def test_a_common_prefix_and_suffix_change_nothing(
    first: str, second: str, prefix: str, suffix: str
) -> None:
    """The implementation strips them before the vectors start (ADR 0038): this is the property
    that makes that exact."""
    assert levenshtein_distance(prefix + first + suffix, prefix + second + suffix) == (
        levenshtein(first, second)
    )


# --- speed ---------------------------------------------------------------------------------


def _document_like(rng: random.Random, length: int) -> str:
    """Text with a document's alphabet: words of German and English letters and punctuation."""
    letters = "abcdefghijklmnopqrstuvwxyzäöüßABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    out: list[str] = []
    size = 0
    while size < length:
        word = "".join(rng.choice(letters) for _ in range(rng.randint(1, 12)))
        word += rng.choice(["", "", "", ",", ".", ":", ";", "?", "!"])
        out.append(word)
        size += len(word) + 1
    return " ".join(out)[:length]


def test_two_unrelated_texts_of_60000_characters_compare_in_about_a_second() -> None:
    """WP2's budget (docs/slices/s1.5.md): two whole texts that share no prefix or suffix, so
    every column of the table is computed. Measured on the development machine in ADR 0038
    (0.84 s); the bound, in processor time as ADR 0036 asks of time bounds, leaves room for a
    slower machine and catches a quadratic fallback, which takes many minutes."""
    rng = random.Random(38)
    first = _document_like(rng, 60_000)
    second = _document_like(rng, 60_000)
    start = time.process_time()
    distance = levenshtein_distance(first, second)
    elapsed = time.process_time() - start
    assert 0 < distance <= 60_000
    assert elapsed < 6.0, f"{elapsed:.2f} s"
