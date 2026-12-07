"""A marker-shaped element inside another (Q58, decided as option (c), ADR 0022 B6).

The outer element is set apart as a whole or kept; if it is kept, the
marker-shaped elements inside it are decided on their own. So a linked number
that holds a footnote marker, ``<a href="#a1">2<sup>1</sup></a>``, reads "21",
"2" or nothing, never "1" alone.
"""

from __future__ import annotations

import itertools
import random

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.html_dom import Segment, extract_segments, parse_markdown
from docularity.scoring.lattice import Trie, cheapest_reading, spelled
from docularity.scoring.metrics import text_f1
from docularity.scoring.normalize import normalize_text
from docularity.scoring.noted import NotedRun, NotedText
from docularity.scoring.pieces import UnitText, text_pieces
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import SCORERS, Family
from docularity.scoring.tokens import tokenize


def text(value: str) -> dict[str, object]:
    return {"type": "text", "text": value}


def ref(identifier: str) -> dict[str, object]:
    return {"type": "footnote_ref", "id": identifier}


def note(identifier: str, value: str) -> dict[str, object]:
    return {
        "type": "footnote",
        "id": identifier,
        "blocks": [{"type": "paragraph", "inlines": [text(value)]}],
    }


def tree(*blocks: dict[str, object], **parts: object) -> DocTree:
    return DocTree.model_validate({"schema_version": "1", "blocks": list(blocks), **parts})


def values(document: DocTree, markdown: str) -> dict[str, float | None]:
    reference, candidate = build_reference(document), project_markdown(markdown)
    # The docularity family: these tests hold the allocation of body and furniture and the
    # policy's forms, which the field-standard metrics do not read (their own tests do).
    return {
        name: scorer.score(reference, candidate).value
        for name, scorer in SCORERS.items()
        if scorer.family is Family.DOCULARITY
    }


def text_f1_score(document: DocTree, markdown: str) -> MetricScore:
    return text_f1.score(build_reference(document).text, project_markdown(markdown).text)


def tokens(value: str) -> tuple[str, ...]:
    return tuple(tokenize(normalize_text(value)))


#: The independent reviewer's case: a cell holding "Tabelle " and a link into the
#: document whose text is "2" followed by a footnote reference. 1.2.0 read the
#: link as one element, "21" or nothing, and scored the tree's own reference
#: rendering text_f1 0.889, table_cell_f1 0.5 and teds_policy 0.875.
LINKED_NUMBER = tree(
    {
        "type": "table",
        "rows": [
            {
                "cells": [
                    {
                        "inlines": [
                            text("Tabelle "),
                            {"type": "link", "href": "#a1", "inlines": [text("2"), ref("fn1")]},
                        ]
                    },
                    {"inlines": [text("Wert")]},
                ]
            }
        ],
    },
    footnotes=[note("fn1", "Ein Hinweis")],
)


# ---------------------------------------------------------------------------
# The projection keeps the inner element apart from the outer one
# ---------------------------------------------------------------------------


def test_the_inner_element_is_an_element_of_its_own() -> None:
    body = parse_markdown('Tabelle <a href="#a1">2<sup>1</sup></a>')
    markers = [segment for segment in extract_segments(body) if segment.marker]
    assert [(s.text, s.outer) for s in markers] == [("2", ()), ("1", (markers[0].element,))]
    assert markers[1].element != markers[0].element


def test_a_wrapper_around_one_marker_is_that_marker() -> None:
    """Markdown footnote syntax renders a link inside a superscript; the two are
    one element, as before (nothing inside it is text of the superscript's own)."""
    body = parse_markdown("Wort[^1]\n\n[^1]: Note\n")
    markers = [segment for segment in extract_segments(body) if segment.marker]
    assert markers[0].text == "[1]"
    assert markers[0].outer == ()
    assert {s.element for s in markers if s.text == "[1]"} == {markers[0].element}


def test_a_superscript_run_that_is_the_whole_element_adds_no_element() -> None:
    body = parse_markdown('<a href="#x">¹²</a> und <sup>³</sup>')
    markers = [segment for segment in extract_segments(body) if segment.marker]
    assert [(s.text, s.outer) for s in markers] == [("¹²", ()), ("³", ())]


def test_readings_of_a_linked_number_holding_a_marker() -> None:
    (piece,) = [p for p in project_markdown('<a href="#a1">2<sup>1</sup></a>').text if p.parts]
    assert piece.n_markers == 2
    readings = {
        piece.read(inline) for inline in itertools.product((True, False), repeat=piece.n_markers)
    }
    # Outer kept, inner kept / outer kept, inner apart / outer apart as a whole.
    assert readings == {(("21",), ()), (("2",), (("1",),)), ((), (("21",),))}


def test_the_word_spells_the_number_with_the_marker_set_apart() -> None:
    (piece,) = [p for p in project_markdown('<a href="#a1">2<sup>1</sup></a>').text if p.parts]
    found = spelled(piece.word_lattice, Trie.of(["1", "2", "21"]))
    # "1" alone would keep the inner element while the outer one is set apart.
    assert found == {1: 1, 2: 0}
    assert cheapest_reading(piece.word_lattice, "2") == (True, False)
    assert cheapest_reading(piece.word_lattice, "21") == (True, True)
    assert cheapest_reading(piece.word_lattice, "1") is None


def test_a_unit_with_a_nested_marker_matches_each_open_reading() -> None:
    candidate = project_markdown(
        '<table><tr><td>Tabelle <a href="#a1">2<sup>1</sup></a></td></tr></table>'
    )
    unit = candidate.tables[0].cells[0].text
    assert unit.matches(tokens("Tabelle 21"), markers_possible=True)
    assert unit.matches(tokens("Tabelle 2"), markers_possible=True)
    assert unit.matches(tokens("Tabelle"), markers_possible=True)
    assert not unit.matches(tokens("Tabelle 1"), markers_possible=True)
    assert not unit.matches(tokens("Tabelle 2"), markers_possible=False)


def test_the_brackets_of_an_outer_marker_need_not_be_kept() -> None:
    """Option (b) of Q58 would have made the innermost element decide and cost
    the brackets; under (c) the outer superscript is set apart as a whole."""
    document = tree(
        {"type": "paragraph", "inlines": [text("Bericht"), ref("fn1")]},
        footnotes=[note("fn1", "Quelle")],
    )
    markdown = 'Bericht<sup>[<a href="#fn1">1</a>]</sup>\n\n<sup>1</sup> Quelle\n'
    assert values(document, markdown)["text_f1"] == 1.0


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def test_the_reviewers_linked_number_scores_one_on_its_own_rendering() -> None:
    markdown = render_reference_markdown(LINKED_NUMBER)
    assert '<a href="#a1">2<sup>1</sup></a>' in markdown
    assert values(LINKED_NUMBER, markdown) == {
        "text_f1": 1.0,
        "region_recall": None,
        "footnote_recall": 1.0,
        "heading_f1": None,
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }


def test_a_linked_number_holding_a_marker_in_an_html_heading() -> None:
    document = tree(
        {
            "type": "heading",
            "level": 2,
            "inlines": [
                text("Kapitel "),
                {"type": "link", "href": "#k2", "inlines": [text("2"), ref("fn1")]},
            ],
        },
        footnotes=[note("fn1", "Ein Hinweis")],
    )
    markdown = '<h2>Kapitel <a href="#k2">2<sup>1</sup></a></h2>\n\n<sup>1</sup> Ein Hinweis\n'
    assert values(document, markdown) == {
        "text_f1": 1.0,
        "region_recall": None,
        "footnote_recall": 1.0,
        "heading_f1": 1.0,
        "table_cell_f1": None,
        "teds_policy": None,
    }


def test_the_wrong_number_with_a_marker_inside_is_still_wrong() -> None:
    """Writing "3" where the document has "2": no reading of the cell is
    "Tabelle 2". text_f1 reads the body alone (ADR 0028 D1, policy 0.2): the cell's "31" is
    set apart (2 of 3 marker elements), so 2 of the body's 3 tokens are matched by the 2
    written, F1 = 4/5 (8/9 with the note counted in, policy 0.1); the note is credited,
    footnote_recall 1; table_cell_f1: one cell matched, one wrong, of two, F1 = 1/2."""
    markdown = (
        '<table><tr><td>Tabelle <a href="#a1">3<sup>1</sup></a></td><td>Wert</td></tr></table>'
        "\n\n<sup>1</sup> Ein Hinweis\n"
    )
    result = values(LINKED_NUMBER, markdown)
    assert result["text_f1"] == 4 / 5
    assert result["footnote_recall"] == 1.0
    assert result["table_cell_f1"] == 0.5


#: "Chapter 1 ends" with a footnote reference before the full stop, and the note.
#: 6 reference tokens: Chapter, 1, ends, ".", Note, ".".
CHAPTER = tree(
    {"type": "paragraph", "inlines": [text("Chapter 1 ends"), ref("f"), text(".")]},
    footnotes=[note("f", "Note.")],
)


def test_an_inner_element_is_not_kept_while_its_outer_text_is_set_apart() -> None:
    """Found by the independent review of WP1: in ``<a href="#c">9-<sup>1</sup></a>``
    the outer element's text "9-1" is marker-shaped, and reading it token by token
    kept the inner "1" while "9" and "-" were set apart, a reading Q58 (c) does
    not have. The word's readings are "9-1", "9-" and nothing; it is read like a
    word with text of its own: "9-1" matches the one "1" the reference still
    holds, the others match nothing. 8 running tokens (Chapter, 9, -, 1, ends,
    ".", Note, "."), all 6 reference tokens matched: P = 6/8, R = 1, F1 = 12/14."""
    result = text_f1_score(CHAPTER, 'Chapter <a href="#c">9-<sup>1</sup></a> ends.\n\nNote.\n')
    assert result.value == 12 / 14
    assert result.counts["matched"] == 6
    assert result.counts["output"] == 8


def test_a_word_of_nested_elements_alone_takes_only_q58_readings() -> None:
    """A word of nested elements none of whose readings ("9-2", "9-", nothing)
    matches a token the reference still holds: the fewest tokens win, the whole
    element is set apart, one marker element of the footnote's three. The note
    says "7" for "1": 5 of 6 reference tokens matched by 6 output tokens
    (Chapter, ends, ".", Note, 7, "."), F1 = 10/12."""
    document = tree(
        {"type": "paragraph", "inlines": [text("Chapter ends"), ref("f"), text(".")]},
        footnotes=[note("f", "Note 1.")],
    )
    markdown = 'Chapter <a href="#c">9-<sup>2</sup></a> ends.\n\nNote 7.\n'
    result = text_f1_score(document, markdown)
    assert result.value == 10 / 12


# ---------------------------------------------------------------------------
# The reading model against listing every reading
# ---------------------------------------------------------------------------

_ALPHABET = "ab12.,(¹² ́"
_SPACELESS = _ALPHABET.replace(" ", "")


def _random_text(rng: random.Random, alphabet: str, longest: int) -> str:
    return "".join(rng.choice(alphabet) for _ in range(rng.randint(1, longest)))


def _random_nested(rng: random.Random) -> list[Segment]:
    """Plain text and marker-shaped elements, some holding text of their own
    around further elements, up to three levels deep."""
    segments: list[Segment] = []
    counter = itertools.count()

    def element(outer: tuple[int, ...], depth: int) -> None:
        number = next(counter)
        for _ in range(rng.randint(1, 3)):
            if depth < 3 and rng.random() < 0.4:
                element((*outer, number), depth + 1)
            else:
                alphabet = _ALPHABET if rng.random() < 0.2 else _SPACELESS
                segments.append(
                    Segment(
                        _random_text(rng, alphabet, 2), marker=True, element=number, outer=outer
                    )
                )

    for _ in range(rng.randint(1, 4)):
        if rng.random() < 0.4:
            segments.append(Segment(_random_text(rng, _ALPHABET, 3), marker=False))
        else:
            element((), 1)
    return segments


def _listed(segments: list[Segment]) -> set[tuple[str, ...]]:
    """Every reading, listed by brute force: an element's text is kept only if
    it and every element around it are kept; an element set apart whose own
    text holds whitespace still separates the words on either side."""
    numbers = sorted(
        {n for s in segments if s.marker for n in (*s.outer, s.element) if n is not None}
    )
    found: set[tuple[str, ...]] = set()
    for kept in itertools.product((False, True), repeat=len(numbers)):
        keep = dict(zip(numbers, kept, strict=True))
        pieces: list[str] = []
        #: element set apart -> the index of the piece that stands for it
        stands_for: dict[int, int] = {}
        for segment in segments:
            path = (*segment.outer, segment.element) if segment.marker else ()
            apart = next((n for n in path if n is not None and not keep[n]), None)
            if apart is None:
                pieces.append(segment.text)
                continue
            if apart not in stands_for:
                stands_for[apart] = len(pieces)
                pieces.append("")
            if any(c.isspace() for c in segment.text):
                pieces[stands_for[apart]] = " "
        found.add(tokens("".join(pieces)))
    return found


def test_unit_readings_with_nested_elements_agree_with_listing() -> None:
    rng = random.Random(58)
    matched = 0
    for _ in range(3000):
        segments = _random_nested(rng)
        unit = UnitText(pieces=text_pieces(segments))
        listed = _listed(segments)
        wanted = (
            rng.choice(sorted(listed))
            if rng.random() < 0.6
            else tokens(_random_text(rng, _ALPHABET, 6))
        )
        target = NotedText(runs=(NotedRun(texts=(" ".join(wanted),)),))
        expected = wanted in listed
        assert unit.spells(target, markers_possible=True) == expected, (segments, wanted)
        matched += expected
    assert matched > 1000


def test_word_readings_with_nested_elements_agree_with_listing() -> None:
    rng = random.Random(59)
    for _ in range(2000):
        segments = [s for s in _random_nested(rng) if not any(c.isspace() for c in s.text)]
        if not segments:
            continue
        pieces = [p for p in text_pieces(segments) if p.parts]
        for piece in pieces:
            readings: dict[str, int] = {}
            for inline in itertools.product((True, False), repeat=piece.n_markers):
                running, apart = piece.read(inline)
                word = "".join(running)
                readings[word] = min(readings.get(word, len(apart)), len(apart))
            words = sorted(readings)
            found = spelled(piece.word_lattice, Trie.of(words))
            assert {words[n]: cost for n, cost in found.items()} == readings, piece
            for word in words:
                kept = cheapest_reading(piece.word_lattice, word)
                assert kept is not None
                running, apart = piece.read(kept)
                assert "".join(running) == word
                assert len(apart) == readings[word]
