"""The exact matcher: readings with optional parts, checked against listing every reading."""

from __future__ import annotations

import itertools
import random
import unicodedata

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.scoring.html_dom import Segment
from docularity.scoring.lattice import (
    Part,
    Trie,
    build_lattice,
    cheapest_reading,
    is_stable,
    same_tokens,
    spelled,
    token_lattice,
)
from docularity.scoring.normalize import normalize_text
from docularity.scoring.noted import NotedRun, NotedText
from docularity.scoring.pieces import UnitText, text_pieces
from docularity.scoring.tokens import tokenize

#: Letters, digits, punctuation, superscript digits, spaces, and characters that
#: normalization composes with what precedes them: a combining acute, a Hangul
#: vowel after a leading consonant, an Oriya vowel sign that is a starter.
_ALPHABET = "ab12.,(¹²³ \u00a0\u0301á\u1100\u1161\u0b47\u0b3e"
_SPACELESS = _ALPHABET.replace(" ", "").replace("\u00a0", "")


def tokens(text: str) -> tuple[str, ...]:
    return tuple(tokenize(normalize_text(text)))


# ---------------------------------------------------------------------------
# Stable characters
# ---------------------------------------------------------------------------


@settings(max_examples=2000, deadline=None)
@given(st.text(st.sampled_from(_ALPHABET + "\u0323\u0327o\u1100\u11a8\ufb1dk"), max_size=12))
def test_normalization_never_crosses_a_stable_character(text: str) -> None:
    for index, char in enumerate(text):
        if is_stable(char):
            whole = unicodedata.normalize("NFC", text)
            assert whole == unicodedata.normalize("NFC", text[:index]) + unicodedata.normalize(
                "NFC", text[index:]
            ), (text, index)


def test_which_characters_are_stable() -> None:
    for char in ("a", "1", "¹", "."):
        assert is_stable(char)
    assert not is_stable("\u0301")  # combining
    assert not is_stable("\u1161")  # a Hangul vowel joins the consonant before it
    assert not is_stable("\u0b3e")  # a starter that composes with the vowel sign before it


# ---------------------------------------------------------------------------
# Units against ground truth: every subset of elements, every subset of notes
# ---------------------------------------------------------------------------


def output_readings(segments: list[Segment]) -> set[tuple[str, ...]]:
    """Every reading, listed: each element's text kept, or left out (where its
    text holds whitespace, the words on either side stay apart)."""
    elements = sorted({segment.element for segment in segments if segment.marker}, key=str)
    found: set[tuple[str, ...]] = set()
    for kept in itertools.product((False, True), repeat=len(elements)):
        chosen = {element for element, keep in zip(elements, kept, strict=True) if keep}
        text = "".join(
            segment.text
            if not segment.marker or segment.element in chosen
            else (" " if any(c.isspace() for c in segment.text) else "")
            for segment in segments
        )
        found.add(tokens(text))
    return found


def reference_readings(noted: NotedText) -> set[tuple[str, ...]]:
    references = [
        (number, index) for number, run in enumerate(noted.runs) for index in range(len(run.notes))
    ]
    found: set[tuple[str, ...]] = set()
    for inline in itertools.product((False, True), repeat=len(references)):
        chosen = {reference for reference, keep in zip(references, inline, strict=True) if keep}
        found.add(
            tuple(
                token
                for number, run in enumerate(noted.runs)
                for token in tokens(
                    run.text(frozenset(index for owner, index in chosen if owner == number))
                )
            )
        )
    return found


def random_text(rng: random.Random, alphabet: str, longest: int) -> str:
    return "".join(rng.choice(alphabet) for _ in range(rng.randint(1, longest)))


def random_unit(rng: random.Random) -> list[Segment]:
    segments: list[Segment] = []
    element = 0
    for _ in range(rng.randint(1, 6)):
        if rng.random() < 0.5:
            segments.append(Segment(random_text(rng, _ALPHABET, 4), marker=False))
        else:
            alphabet = _ALPHABET if rng.random() < 0.3 else _SPACELESS
            segments.append(Segment(random_text(rng, alphabet, 3), marker=True, element=element))
            element += 1
    return segments


def random_reference(rng: random.Random, segments: list[Segment]) -> NotedText:
    """Often built from one of the unit's own readings, so that many cases match."""
    if rng.random() < 0.6:
        chosen = [s.text for s in segments if not s.marker or rng.random() < 0.5]
        text = "".join(chosen)
    else:
        text = random_text(rng, _ALPHABET, 8)
    runs: list[NotedRun] = []
    for chunk in text.split("\u00a0") if rng.random() < 0.3 else [text]:
        cuts = sorted(rng.sample(range(len(chunk) + 1), k=min(rng.randint(0, 3), len(chunk) + 1)))
        texts = [chunk[start:end] for start, end in itertools.pairwise([0, *cuts, len(chunk)])]
        notes = [random_text(rng, _ALPHABET, 3) for _ in texts[1:]]
        runs.append(NotedRun(texts=tuple(texts), notes=tuple(notes)))
    return NotedText(runs=tuple(runs))


def test_the_matcher_agrees_with_listing_every_reading() -> None:
    rng = random.Random(20261130)
    agreed = matched = 0
    for _ in range(4000):
        segments = random_unit(rng)
        unit = UnitText(pieces=text_pieces(segments))
        noted = random_reference(rng, segments)
        expected = bool(output_readings(segments) & reference_readings(noted))
        assert unit.spells(noted, markers_possible=True) == expected, (segments, noted)
        agreed += 1
        matched += expected
    assert agreed == 4000
    assert matched > 800  # the cases are not all trivially apart


def test_an_element_with_a_space_inside_is_decided_as_a_whole() -> None:
    """The second review's finding: ``Preis<sup>1, 2</sup>`` is "Preis" or
    "Preis1, 2", never "Preis 2"."""
    segments = [Segment("Preis", marker=False), Segment("1, 2", marker=True, element=0)]
    unit = UnitText(pieces=text_pieces(segments))
    assert unit.matches(("Preis",), markers_possible=True)
    assert unit.matches(("Preis1", ",", "2"), markers_possible=True)
    assert not unit.matches(("Preis", "2"), markers_possible=True)
    assert not unit.matches(("Preis1", ","), markers_possible=True)


def test_any_number_of_elements_in_one_word() -> None:
    """Seven, and seventy, marker-shaped elements glued into one word."""
    for count in (7, 70):
        segments = [Segment("Anhang ", marker=False), Segment("A", marker=True, element=0)]
        segments += [Segment(f"[{n}]", marker=True, element=n) for n in range(1, count)]
        unit = UnitText(pieces=text_pieces(segments))
        assert unit.matches(("Anhang", "A"), markers_possible=True)
        assert unit.matches(("Anhang",), markers_possible=True)
        assert unit.matches(("Anhang", "[", "1", "]"), markers_possible=True)
        assert not unit.matches(("Anhang", "A1"), markers_possible=True)


def test_any_number_of_notes_inline() -> None:
    notes = tuple(f"Quelle {n}." for n in range(8))
    noted = NotedText(runs=(NotedRun(texts=("Ergebnisse", *("",) * 8), notes=notes),))
    one_inline = UnitText.plain(tokens("Ergebnisse Quelle 3."))
    assert one_inline.spells(noted, markers_possible=True)
    two_inline = UnitText.plain(tokens("Ergebnisse Quelle 0. Quelle 7."))
    assert two_inline.spells(noted, markers_possible=True)
    swapped = UnitText.plain(tokens("Ergebnisse Quelle 7. Quelle 0."))
    assert not swapped.spells(noted, markers_possible=True)


def test_without_markers_possible_only_the_kept_reading_is_open() -> None:
    segments = [Segment("Seite", marker=False), Segment("3", marker=True, element=0)]
    unit = UnitText(pieces=text_pieces(segments))
    assert unit.spells(NotedText.plain(("Seite3",)), markers_possible=False)
    assert not unit.spells(NotedText.plain(("Seite",)), markers_possible=False)


# ---------------------------------------------------------------------------
# Words: which strings a word spells, and the reading that spells one
# ---------------------------------------------------------------------------


def word_readings(parts: list[Part]) -> dict[str, list[tuple[bool, ...]]]:
    optional = [index for index, part in enumerate(parts) if part.optional]
    found: dict[str, list[tuple[bool, ...]]] = {}
    for kept in itertools.product((True, False), repeat=len(optional)):
        choice = dict(zip(optional, kept, strict=True))
        text = "".join(part.text for index, part in enumerate(parts) if choice.get(index, True))
        found.setdefault(normalize_text(text), []).append(kept)
    return found


def test_spelled_words_and_cheapest_readings_agree_with_listing() -> None:
    rng = random.Random(7)
    for _ in range(3000):
        parts = [
            Part(random_text(rng, _SPACELESS, 3), optional=rng.random() < 0.6)
            for _ in range(rng.randint(1, 6))
        ]
        listed = word_readings(parts)
        words = sorted({*rng.sample(sorted(listed), k=min(2, len(listed))), "a", "1¹"})
        lattice = build_lattice(parts)
        found = spelled(lattice, Trie.of(words))
        for number, word in enumerate(words):
            ways = listed.get(word, [])
            assert (number in found) == bool(ways), (parts, word)
            if not ways:
                assert cheapest_reading(lattice, word) is None
                continue
            fewest = min(sum(not keep for keep in way) for way in ways)
            assert found[number] == fewest
            # Fewest set apart, then the earliest parts kept.
            best = min(
                (way for way in ways if sum(not keep for keep in way) == fewest),
                key=lambda way: [not keep for keep in way],
            )
            assert cheapest_reading(lattice, word) == best


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        (("a", "b"), ("a", "b"), True),
        (("ab",), ("a", "b"), False),
        (("a", ",", "b"), ("a", ",", "b"), True),
        ((), (), True),
        (("a",), (), False),
    ],
)
def test_fixed_token_sequences(one: tuple[str, ...], other: tuple[str, ...], same: bool) -> None:
    assert same_tokens(token_lattice(one), token_lattice(other)) == same


def test_punctuation_needs_no_space_to_separate_tokens() -> None:
    glued = build_lattice([Part("a,b")])
    spaced = build_lattice([Part("a , b")])
    assert same_tokens(glued, spaced)
    assert not same_tokens(build_lattice([Part("ab")]), build_lattice([Part("a b")]))
