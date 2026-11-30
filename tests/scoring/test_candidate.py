"""Text pieces: how marker-shaped elements are carried to the scorer, and how it reads them."""

from __future__ import annotations

import pytest

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import TextPiece, project_markdown
from docularity.scoring.metrics import text_f1
from docularity.scoring.reference import TextReference, build_text_reference


def pieces(markdown: str) -> list[TextPiece]:
    return list(project_markdown(markdown).text)


def reference(tokens: str, *, has_footnotes: bool) -> TextReference:
    return TextReference(
        tokens=tuple(tokens.split()), optional={}, repeatable=(), has_footnotes=has_footnotes
    )


def readings(markdown: str) -> list[tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]]:
    """Per piece: tokens with markers set apart, the markers, tokens with markers in place."""
    result: list[tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = []
    for piece in pieces(markdown):
        apart, markers = piece.read([False] * piece.n_markers)
        inline, none = piece.read([True] * piece.n_markers)
        assert apart == piece.tokens
        assert markers == piece.marker_tokens
        assert none == ()
        result.append((apart, markers, inline))
    return result


def test_plain_text_is_one_piece() -> None:
    assert pieces("one two\n\nthree") == [TextPiece(tokens=("one", "two", "three"))]


def test_a_marker_glued_to_a_word_gives_that_word_two_readings() -> None:
    assert readings("before word<sup>1</sup> after") == [
        (("before",), (), ("before",)),
        (("word",), ("1",), ("word1",)),
        (("after",), (), ("after",)),
    ]


def test_a_marker_after_punctuation_reads_the_same_either_way() -> None:
    assert readings("word.[^1]\n\n[^1]: note") == [
        (("word", "."), ("[", "1", "]"), ("word", ".", "[", "1", "]")),
        (("note",), (), ("note",)),
        ((), ("\u21a9\ufe0e",), ("\u21a9\ufe0e",)),
    ]


def test_a_marker_standing_alone_is_a_piece_without_running_text() -> None:
    assert readings("Intro [3](#page-3)") == [
        (("Intro",), (), ("Intro",)),
        ((), ("3",), ("3",)),
    ]


def test_whitespace_inside_markup_still_separates_words() -> None:
    assert readings("word <sup>1</sup>next") == [
        (("word",), (), ("word",)),
        (("next",), ("1",), ("1next",)),
    ]
    assert readings("word<sup> 1 </sup>next")[0] == (("word",), (), ("word",))


def test_block_boundaries_separate_words() -> None:
    assert readings("<p>end</p><p><sup>1</sup>start</p>") == [
        (("end",), (), ("end",)),
        (("start",), ("1",), ("1start",)),
    ]


def test_each_marker_shaped_element_in_a_word_is_read_on_its_own() -> None:
    (piece,) = pieces("a<sup>1</sup>b<sup>2</sup>")
    assert piece.n_markers == 2
    assert piece.read([False, False]) == (("ab",), ("1", "2"))
    assert piece.read([True, False]) == (("a1b",), ("2",))
    assert piece.read([False, True]) == (("ab2",), ("1",))
    assert piece.read([True, True]) == (("a1b2",), ())


# ---------------------------------------------------------------------------
# Reading marker-shaped elements with the ground truth in hand
# ---------------------------------------------------------------------------


def test_footnote_marker_glued_to_a_word_is_read_as_a_marker() -> None:
    ref = reference("some word here", has_footnotes=True)
    text, markers = text_f1.resolve_markers(ref, pieces("some word<sup>1</sup> here"))
    assert (text, markers) == (["some", "word", "here"], ["1"])
    assert text_f1.score(ref, pieces("some word<sup>1</sup> here")).value == 1.0


def test_marker_shaped_content_glued_to_a_word_is_read_as_content() -> None:
    # The ground truth really says "x2": the element is content, not a marker.
    for has_footnotes in (False, True):
        ref = reference("see x2 now", has_footnotes=has_footnotes)
        text, markers = text_f1.resolve_markers(ref, pieces("see x[2](#eq2) now"))
        assert (text, markers) == (["see", "x2", "now"], [])


def test_a_tie_keeps_the_marker_reading() -> None:
    ref = reference("word .", has_footnotes=True)
    text, markers = text_f1.resolve_markers(ref, pieces("word.<sup>[1]</sup>"))
    assert (text, markers) == (["word", "."], ["[", "1", "]"])


def test_readings_are_chosen_piece_by_piece() -> None:
    # One real footnote marker and one real page-number link in the same document.
    ref = reference("claim made see p3", has_footnotes=True)
    output = "claim<sup>1</sup> made see p[3](#page3)"
    text, markers = text_f1.resolve_markers(ref, pieces(output))
    assert (text, markers) == (["claim", "made", "see", "p3"], ["1"])
    assert text_f1.score(ref, pieces(output)).value == 1.0


def test_the_reference_multiset_limits_how_often_content_reading_wins() -> None:
    # "00" is wanted once. The second glued pair cannot match it again.
    ref = reference("00 0", has_footnotes=False)
    text, markers = text_f1.resolve_markers(ref, pieces("0[0](#a) 0[0](#b)"))
    assert text == ["00", "0"]
    assert markers == ["0"]


def test_a_marker_and_marker_shaped_content_in_the_same_word() -> None:
    # A real footnote marker and real content, both marker-shaped, glued together.
    ref = reference("00 0", has_footnotes=True)
    output = "[^n]0[0](#anchor)\n\n[^n]: 0"
    text, markers = text_f1.resolve_markers(ref, pieces(output))
    assert text == ["00", "0"]
    assert markers == ["[", "1", "]", "\u21a9\ufe0e"]
    assert text_f1.score(ref, pieces(output)).value == 1.0


def test_junk_glued_to_a_word_never_costs_the_word() -> None:
    ref = reference("plain word", has_footnotes=False)
    result = text_f1.score(ref, pieces("plain word<sup>9</sup>"))
    assert result.recall == 1.0
    assert result.precision == pytest.approx(2 / 3)  # the "9" is added content here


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
