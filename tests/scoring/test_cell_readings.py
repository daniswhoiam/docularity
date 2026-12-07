"""The readings of an output cell's text for the field-standard table metrics (S15-Q14).

In a document whose ground truth has footnotes, a marker-shaped element in a cell is free
(slice 1, Q80): the reading closest to the reference wins. ``cell_readings`` lists the
readings an output cell can be compared in; the metrics take the closest.
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.scoring.cell_readings import (
    MAX_ELEMENTS_ONE_BY_ONE,
    cell_readings,
    marker_elements,
)
from docularity.scoring.html_dom import extract_segments, parse_markdown, tag_of
from docularity.scoring.normalize import normalize_text
from docularity.scoring.pieces import UnitText, unit_text


def cell_text(inner: str) -> UnitText:
    """The unit text of the one cell of ``<table><tr><td>inner</td></tr></table>``."""
    body = parse_markdown(f"<table><tr><td>{inner}</td></tr></table>\n")
    (cell,) = [element for element in body.iter() if tag_of(element) == "td"]
    return unit_text(cell)


def readings(inner: str, *, footnotes: bool = True) -> tuple[str, ...]:
    return cell_readings(cell_text(inner), markers_possible=footnotes)


def test_without_footnotes_there_is_one_reading() -> None:
    # No footnote in the ground truth: no marker-shaped element can be a marker.
    assert readings("Nord<sup>1</sup>", footnotes=False) == ("Nord1",)
    assert readings("120 m²", footnotes=False) == ("120 m²",)


def test_without_a_marker_shaped_element_there_is_one_reading() -> None:
    assert readings("Nord <b>Süd</b>") == ("Nord Süd",)
    assert readings("") == ("",)


def test_a_marker_kept_first_then_set_apart() -> None:
    assert readings("Nord<sup>1</sup>") == ("Nord1", "Nord")
    assert readings("Nord <sup>1</sup>") == ("Nord 1", "Nord")


def test_content_that_has_the_shape_of_a_marker_keeps_a_reading_with_it() -> None:
    # A run of superscript digits is marker-shaped wherever it stands.
    assert readings("120 m²") == ("120 m²", "120 m")


def test_a_marker_that_is_the_whole_cell() -> None:
    assert readings("<sup>1</sup>") == ("1", "")


def test_up_to_three_elements_every_subset_is_set_apart() -> None:
    # Three elements (1, 2, 3): the empty set first, then each alone, then each pair in
    # order, then all three: 8 subsets, 8 different texts here.
    assert marker_elements(cell_text("a<sup>1</sup> b<sup>2</sup> c<sup>3</sup>")) == (0, 1, 2)
    assert readings("a<sup>1</sup> b<sup>2</sup> c<sup>3</sup>") == (
        "a1 b2 c3",
        "a b2 c3",
        "a1 b c3",
        "a1 b2 c",
        "a b c3",
        "a b2 c",
        "a1 b c",
        "a b c",
    )


def test_beyond_three_elements_all_kept_or_all_set_apart() -> None:
    assert MAX_ELEMENTS_ONE_BY_ONE == 3
    four = "a<sup>1</sup> b<sup>2</sup> c<sup>3</sup> d<sup>4</sup>"
    assert len(marker_elements(cell_text(four))) == 4
    assert readings(four) == ("a1 b2 c3 d4", "a b c d")


def test_an_element_inside_another_goes_with_it() -> None:
    # A link into the document whose text is a number and a footnote marker (Q58): the
    # outer link set apart takes the inner marker with it; the inner one alone leaves "2".
    inner = '<a href="#n1">2<sup>1</sup></a>'
    assert len(marker_elements(cell_text(inner))) == 2
    assert readings(inner) == ("21", "", "2")


def test_an_element_reaching_over_two_words_is_decided_once() -> None:
    assert readings("Nord<sup>1, 2</sup>") == ("Nord1, 2", "Nord")


def test_a_typed_label_stays_text_in_every_reading() -> None:
    assert readings("1. Nord<sup>2</sup>") == ("1. Nord2", "1. Nord")
    assert readings("1. Nord", footnotes=True) == ("1. Nord",)


def test_a_long_run_of_superscript_digits_is_cut_into_elements() -> None:
    # Runs of more than three digits are cut, from their start, into pieces of at most
    # three, each an element of its own (html_dom): x¹²³⁴ holds two.
    assert len(marker_elements(cell_text("x¹²³⁴"))) == 2
    assert readings("x¹²³⁴") == ("x¹²³⁴", "x⁴", "x¹²³", "x")


_CELL_PIECES = st.lists(
    st.sampled_from(
        [
            "a",
            "Wort",
            " ",
            "\u00a0",
            "<b>fett</b>",
            "<i>k</i>",
            "<sup>1</sup>",
            "²",
            "<br>",
            "<p>Absatz</p>",
            "1.",
            "„x“",
            "-",
            "\u200b",
            '<a href="#n1">3</a>',
            "<ul><li>eins</li><li>zwei</li></ul>",
        ]
    ),
    max_size=8,
)


@settings(max_examples=300, deadline=None)
@given(_CELL_PIECES, st.booleans())
def test_the_first_reading_is_the_visible_text_normalized(
    pieces: list[str], footnotes: bool
) -> None:
    """Everything kept: the visible text under the cell, block boundaries as spaces,
    every marker-shaped element and typed label kept, normalized as policy section 5."""
    body = parse_markdown(f"<table><tr><td>{''.join(pieces)}</td></tr></table>\n")
    (cell,) = [element for element in body.iter() if tag_of(element) == "td"]
    visible = "".join(segment.text for segment in extract_segments(cell))
    found = cell_readings(unit_text(cell), markers_possible=footnotes)
    assert found[0] == normalize_text(visible)
    assert len(found) == len(set(found))
    elements = len(marker_elements(unit_text(cell)))
    if not footnotes or not elements:
        assert len(found) == 1
    elif elements <= MAX_ELEMENTS_ONE_BY_ONE:
        assert len(found) <= 2**elements
    else:
        assert len(found) <= 2
