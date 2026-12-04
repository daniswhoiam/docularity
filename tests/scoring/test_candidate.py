"""Text pieces: how marker-shaped elements are carried to the scorer, and how it reads them."""

from __future__ import annotations

import pytest

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import TextPiece, project_markdown
from docularity.scoring.metrics import text_f1
from docularity.scoring.reference import TextReference, build_text_reference

#: The back-reference arrow as the footnote renderer writes it, "\u21a9\ufe0e", normalized:
#: U+FE0E is a default-ignorable code point (ADR 0022 A8).
BACK_ARROW = "\u21a9"

type Words = tuple[str, ...]


def pieces(markdown: str) -> list[TextPiece]:
    return list(project_markdown(markdown).text)


def reference(tokens: str, *, n_footnotes: int) -> TextReference:
    return TextReference(tokens=tuple(tokens.split()), repeatable=(), n_footnotes=n_footnotes)


def readings(markdown: str) -> list[tuple[Words, tuple[Words, ...], Words]]:
    """Per piece: tokens with markers apart, the marker elements, tokens with markers in place."""
    result: list[tuple[Words, tuple[Words, ...], Words]] = []
    for piece in pieces(markdown):
        apart, markers = piece.read([False] * piece.n_markers)
        inline, none = piece.read([True] * piece.n_markers)
        assert apart == piece.tokens
        assert tuple(token for element in markers for token in element) == piece.marker_tokens
        assert none == ()
        result.append((apart, markers, inline))
    return result


def test_plain_text_is_one_piece() -> None:
    assert pieces("one two\n\nthree") == [TextPiece(tokens=("one", "two", "three"))]


def test_a_marker_glued_to_a_word_gives_that_word_two_readings() -> None:
    assert readings("before word<sup>1</sup> after") == [
        (("before",), (), ("before",)),
        (("word",), (("1",),), ("word1",)),
        (("after",), (), ("after",)),
    ]


def test_a_marker_after_punctuation_reads_the_same_either_way() -> None:
    assert readings("word.[^1]\n\n[^1]: note") == [
        (("word", "."), (("[", "1", "]"),), ("word", ".", "[", "1", "]")),
        (("note",), (), ("note",)),
        ((), ((BACK_ARROW,),), (BACK_ARROW,)),
    ]


def test_a_marker_standing_alone_is_a_piece_without_running_text() -> None:
    assert readings("Intro [3](#page-3)") == [
        (("Intro",), (), ("Intro",)),
        ((), (("3",),), ("3",)),
    ]


def test_whitespace_inside_markup_still_separates_words() -> None:
    assert readings("word <sup>1</sup>next") == [
        (("word",), (), ("word",)),
        (("next",), (("1",),), ("1next",)),
    ]
    assert readings("word<sup> 1 </sup>next")[0] == (("word",), (), ("word",))


def test_block_boundaries_separate_words() -> None:
    assert readings("<p>end</p><p><sup>1</sup>start</p>") == [
        (("end",), (), ("end",)),
        (("start",), (("1",),), ("1start",)),
    ]


def test_each_marker_shaped_element_in_a_word_is_read_on_its_own() -> None:
    (piece,) = pieces("a<sup>1</sup>b<sup>2</sup>")
    assert piece.n_markers == 2
    assert piece.read([False, False]) == (("ab",), (("1",), ("2",)))
    assert piece.read([True, False]) == (("a1b",), (("2",),))
    assert piece.read([False, True]) == (("ab2",), (("1",),))
    assert piece.read([True, True]) == (("a1b2",), ())


# ---------------------------------------------------------------------------
# Reading marker-shaped elements with the ground truth in hand
# ---------------------------------------------------------------------------


def test_footnote_marker_glued_to_a_word_is_read_as_a_marker() -> None:
    ref = reference("some word here", n_footnotes=1)
    text, markers = text_f1.resolve_markers(ref, pieces("some word<sup>1</sup> here"))
    assert (text, markers) == (["some", "word", "here"], [("1",)])
    assert text_f1.score(ref, pieces("some word<sup>1</sup> here")).value == 1.0


def test_marker_shaped_content_glued_to_a_word_is_read_as_content() -> None:
    # The ground truth really says "x2": the element is content, not a marker.
    for n_footnotes in (0, 1):
        ref = reference("see x2 now", n_footnotes=n_footnotes)
        text, markers = text_f1.resolve_markers(ref, pieces("see x[2](#eq2) now"))
        assert (text, markers) == (["see", "x2", "now"], [])


def test_a_page_number_linked_like_a_marker_is_read_as_content() -> None:
    for n_footnotes in (0, 2):
        ref = reference("Intro 3 Method 7", n_footnotes=n_footnotes)
        output = "Intro [3](#p3)\n\nMethod [7](#p7)"
        text, markers = text_f1.resolve_markers(ref, pieces(output))
        assert (text, markers) == (["Intro", "3", "Method", "7"], [])
        assert text_f1.score(ref, pieces(output)).value == 1.0


def test_a_tie_keeps_the_marker_reading() -> None:
    ref = reference("word .", n_footnotes=1)
    text, markers = text_f1.resolve_markers(ref, pieces("word.<sup>[1]</sup>"))
    assert (text, markers) == (["word", "."], [("[", "1", "]")])


def test_readings_are_chosen_piece_by_piece() -> None:
    # One real footnote marker and one real page-number link in the same document.
    ref = reference("claim made see p3", n_footnotes=1)
    output = "claim<sup>1</sup> made see p[3](#page3)"
    text, markers = text_f1.resolve_markers(ref, pieces(output))
    assert (text, markers) == (["claim", "made", "see", "p3"], [("1",)])
    assert text_f1.score(ref, pieces(output)).value == 1.0


def test_the_reference_multiset_limits_how_often_content_reading_wins() -> None:
    # "00" is wanted once. The second glued pair cannot match it again.
    ref = reference("00 0", n_footnotes=0)
    text, markers = text_f1.resolve_markers(ref, pieces("0[0](#a) 0[0](#b)"))
    assert text == ["00", "0"]
    assert markers == [("0",)]


def test_a_marker_and_marker_shaped_content_in_the_same_word() -> None:
    # A real footnote marker and real content, both marker-shaped, glued together.
    ref = reference("00 0", n_footnotes=1)
    output = "[^n]0[0](#anchor)\n\n[^n]: 0"
    text, markers = text_f1.resolve_markers(ref, pieces(output))
    assert text == ["00", "0"]
    assert markers == [("[", "1", "]"), (BACK_ARROW,)]
    assert text_f1.score(ref, pieces(output)).value == 1.0


def test_a_word_whose_elements_need_different_readings_is_searched_exhaustively() -> None:
    """Two content links and two footnote markers in one word: every reading that
    changes a single element from either all-markers or all-content matches nothing."""
    ref = reference("Seite12 erste zweite", n_footnotes=2)
    output = (
        'Seite<a href="#s1">1</a><a href="#s2">2</a><sup>1</sup><sup>2</sup>\n\n'
        "<sup>1</sup> erste\n\n<sup>2</sup> zweite"
    )
    text, markers = text_f1.resolve_markers(ref, pieces(output))
    assert text == ["Seite12", "erste", "zweite"]
    assert markers == [("1",), ("2",), ("1",), ("2",)]
    assert text_f1.score(ref, pieces(output)).value == 1.0


def test_a_marker_is_not_read_as_content_just_because_its_digit_is_missing_elsewhere() -> None:
    """Reading '[2]' in place adds two brackets for one matched digit: the score
    drops, so the marker stays a marker and the dropped '2' stays missing."""
    ref = reference("Siehe Abschnitt 2 . Text", n_footnotes=1)
    output = "Siehe Abschnitt. Text[^2]\n\n[^2]: x"
    result = text_f1.score(reference("Siehe Abschnitt 2 . Text x", n_footnotes=1), pieces(output))
    assert result.recall == pytest.approx(5 / 6)
    assert result.precision == 1.0
    assert ref.n_footnotes == 1


def test_junk_glued_to_a_word_never_costs_the_word() -> None:
    ref = reference("plain word", n_footnotes=0)
    result = text_f1.score(ref, pieces("plain word<sup>9</sup>"))
    assert result.recall == 1.0
    assert result.precision == pytest.approx(2 / 3)  # the "9" is added content here


def test_many_markers_do_not_make_scoring_slow() -> None:
    words = [f"w{index % 500}" for index in range(6000)]
    output = " ".join(
        word + (f"<sup>{index % 90 + 1}</sup>" if index % 4 == 0 else "")
        for index, word in enumerate(words)
    )
    ref = TextReference(tokens=tuple(words), repeatable=(), n_footnotes=500)
    result = text_f1.score(ref, pieces(output))
    assert result.value == 1.0
    assert result.counts["markers_ignored"] == 1500


def test_toc_page_numbers_count_as_content_end_to_end() -> None:
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "Einleitung "},
                        {
                            "type": "link",
                            "href": "#seite-3",
                            "inlines": [{"type": "text", "text": "3"}],
                        },
                    ],
                }
            ],
        }
    )
    ref = build_text_reference(tree)
    assert text_f1.score(ref, pieces("Einleitung [3](#seite-3)")).value == 1.0
    dropped = text_f1.score(ref, pieces("Einleitung"))
    assert dropped.recall == 0.5


# ---------------------------------------------------------------------------
# text_f1 1.2.0: how readings are decided without a search
# ---------------------------------------------------------------------------


def _scored(tree: DocTree, markdown: str) -> float | None:
    return text_f1.score(build_text_reference(tree), pieces(markdown)).value


def _text(value: str) -> dict[str, object]:
    return {"type": "text", "text": value}


def test_a_word_is_read_as_the_reference_word_it_spells() -> None:
    """Step (b): placing words on reference words, with the numbers they have."""
    ref = TextReference(
        tokens=("Seite1", "Seite"), repeatable=(), n_footnotes=1, words=("Seite1", "Seite")
    )
    output = "Seite[1](#s1) Seite<sup>2</sup>"
    text, markers = text_f1.resolve_markers(ref, pieces(output))
    assert (text, markers) == (["Seite1", "Seite"], [("2",)])


def test_words_with_text_of_their_own_are_placed_before_marker_only_words() -> None:
    """A note label "1" and a cell "1" with a marker glued to it: the cell must read
    "1", although the label could read "1" as well (step b, then d)."""
    referenced: list[dict[str, object]] = [_text("1"), {"type": "footnote_ref", "id": "n"}]
    note: dict[str, object] = {
        "type": "footnote",
        "id": "n",
        "blocks": [{"type": "paragraph", "inlines": [_text("und")]}],
    }
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [{"type": "table", "rows": [{"cells": [{"inlines": referenced}]}]}],
            "footnotes": [note],
        }
    )
    markdown = "<table><tr><td>1<sup>1</sup></td></tr></table>\n\n<sup>1</sup> und\n"
    assert _scored(tree, markdown) == 1.0


def test_a_marker_only_word_contributes_tokens_the_reference_still_lacks() -> None:
    """Step (d) is lenient by the token: ``[1]`` standing alone gives its "1" to a
    reference "1" nothing else accounts for; its brackets are set apart, and the
    element counts against the markers a footnote may carry."""
    ref = TextReference(tokens=("body", "1", "text"), repeatable=(), n_footnotes=1)
    text, markers = text_f1.resolve_markers(ref, pieces("body text <sup>[1]</sup>"))
    assert (text, markers) == (["body", "text", "1"], [("[", "]")])
    without_footnotes = TextReference(tokens=("body", "1", "text"), repeatable=(), n_footnotes=0)
    result = text_f1.score(without_footnotes, pieces("body text <sup>[1]</sup>"))
    assert result.counts["markers_counted"] == 2  # no marker is free without footnotes


def test_a_header_the_document_carries_twice_may_be_glued_twice() -> None:
    """Spare words: the reference rendering writes both copies of the header."""
    header: dict[str, object] = {
        "type": "region",
        "kind": "header",
        "blocks": [{"type": "paragraph", "inlines": [_text("Fläche m²")]}],
    }
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [{"type": "paragraph", "inlines": [_text("Text")]}],
            "regions": [header, header],
        }
    )
    assert build_text_reference(tree).spare_words == ("Fläche", "m²")
    assert _scored(tree, "Fläche m²\n\nFläche m²\n\nText\n") == 1.0
