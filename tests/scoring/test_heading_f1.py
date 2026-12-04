"""``heading_f1``: definition, relative levels, and what counts as a heading."""

from __future__ import annotations

import time

from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import OutputHeading, project_markdown
from docularity.scoring.html_dom import Segment
from docularity.scoring.metrics import heading_f1
from docularity.scoring.pieces import TextPiece, UnitText
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import (
    HeadingReference,
    ReferenceHeading,
    build_heading_reference,
)

type Spec = tuple[int, str]


def reference(
    *headings: Spec, regions: tuple[str, ...] = (), n_footnotes: int = 0
) -> HeadingReference:
    return HeadingReference(
        headings=tuple(ReferenceHeading(level, tuple(text.split())) for level, text in headings),
        region_texts=frozenset(tuple(text.split()) for text in regions),
        n_footnotes=n_footnotes,
    )


def output(*headings: Spec) -> list[OutputHeading]:
    return [OutputHeading(level, UnitText.plain(tuple(text.split()))) for level, text in headings]


def prf(result: MetricScore) -> tuple[float, float, float]:
    assert result.value is not None
    assert result.precision is not None
    assert result.recall is not None
    return result.precision, result.recall, result.value


def score(ref: HeadingReference, *headings: Spec) -> MetricScore:
    return heading_f1.score(ref, output(*headings))


REPORT = reference((1, "Bericht"), (2, "Zahlen"), (2, "Ausblick"), (3, "Risiken"))

# ---------------------------------------------------------------------------
# The definition
# ---------------------------------------------------------------------------


def test_the_same_headings_score_one() -> None:
    result = score(REPORT, (1, "Bericht"), (2, "Zahlen"), (2, "Ausblick"), (3, "Risiken"))
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts == {"matched": 4, "reference": 4, "output": 4, "left_out": 0, "offset": 0}


def test_order_does_not_matter() -> None:
    result = score(REPORT, (3, "Risiken"), (2, "Ausblick"), (1, "Bericht"), (2, "Zahlen"))
    assert prf(result) == (1.0, 1.0, 1.0)


def test_no_headings_in_the_output_scores_zero() -> None:
    assert prf(score(REPORT)) == (0.0, 0.0, 0.0)


def test_a_missing_heading_costs_recall_only() -> None:
    result = score(REPORT, (1, "Bericht"), (2, "Zahlen"), (3, "Risiken"))
    assert prf(result) == (1.0, 0.75, 6 / 7)


def test_an_added_heading_costs_precision_only() -> None:
    result = score(
        REPORT, (1, "Bericht"), (2, "Zahlen"), (2, "Ausblick"), (3, "Risiken"), (2, "Anhang")
    )
    assert prf(result) == (0.8, 1.0, 8 / 9)


def test_text_must_be_the_same_tokens() -> None:
    ref = reference((1, "Jahresbericht 2025"))
    assert prf(score(ref, (1, "Jahresbericht 2025"))) == (1.0, 1.0, 1.0)
    assert prf(score(ref, (1, "jahresbericht 2025"))) == (0.0, 0.0, 0.0)
    assert prf(score(ref, (1, "Jahresbericht"))) == (0.0, 0.0, 0.0)
    assert prf(score(ref, (1, "Jahresbericht 2025 neu"))) == (0.0, 0.0, 0.0)


def test_headings_are_a_multiset() -> None:
    ref = reference((1, "Titel"), (2, "Übersicht"), (2, "Übersicht"))
    assert prf(score(ref, (1, "Titel"), (2, "Übersicht"))) == (1.0, 2 / 3, 0.8)
    result = score(ref, (1, "Titel"), (2, "Übersicht"), (2, "Übersicht"), (2, "Übersicht"))
    assert prf(result) == (0.75, 1.0, 6 / 7)


def test_the_metric_does_not_apply_without_headings() -> None:
    assert heading_f1.score(reference(), output((1, "Titel"))) == MetricScore(value=None)
    assert not heading_f1.applies(reference())


# ---------------------------------------------------------------------------
# Relative levels (policy section 3)
# ---------------------------------------------------------------------------


def test_a_consistent_shift_is_not_penalized() -> None:
    deeper = score(REPORT, (2, "Bericht"), (3, "Zahlen"), (3, "Ausblick"), (4, "Risiken"))
    assert prf(deeper) == (1.0, 1.0, 1.0)
    assert deeper.counts["offset"] == 1

    ref = reference((2, "Zahlen"), (3, "Risiken"), (6, "Fußnote"))
    shallower = score(ref, (1, "Zahlen"), (2, "Risiken"), (5, "Fußnote"))
    assert prf(shallower) == (1.0, 1.0, 1.0)
    assert shallower.counts["offset"] == -1


def test_the_largest_possible_shift() -> None:
    assert prf(score(reference((1, "a")), (6, "a"))) == (1.0, 1.0, 1.0)
    assert prf(score(reference((6, "a")), (1, "a"))) == (1.0, 1.0, 1.0)


def test_an_inconsistent_shift_loses_the_headings_that_do_not_follow_it() -> None:
    """Title and sections both rendered at level 1: no single offset fits all four."""
    result = score(REPORT, (1, "Bericht"), (1, "Zahlen"), (1, "Ausblick"), (2, "Risiken"))
    assert prf(result) == (0.75, 0.75, 0.75)
    assert result.counts["offset"] == -1


def test_shuffled_levels() -> None:
    ref = reference((1, "a"), (2, "b"), (3, "c"))
    result = score(ref, (3, "a"), (1, "b"), (2, "c"))
    assert prf(result) == (2 / 3, 2 / 3, 2 / 3)
    assert result.counts["offset"] == -1


def test_all_headings_flattened_to_one_level() -> None:
    ref = reference((1, "a"), (2, "b"), (2, "c"), (3, "d"))
    result = score(ref, (2, "a"), (2, "b"), (2, "c"), (2, "d"))
    assert prf(result) == (0.5, 0.5, 0.5)
    assert result.counts["offset"] == 0


def test_offsets_that_agree_equally_well_are_reported_in_a_fixed_order() -> None:
    ref = reference((1, "a"), (3, "b"))
    result = score(ref, (2, "a"), (2, "b"))
    assert prf(result) == (0.5, 0.5, 0.5)
    assert result.counts["offset"] == 1
    assert heading_f1.OFFSETS == (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5)


def test_levels_matter_for_headings_with_the_same_text() -> None:
    ref = reference((1, "Übersicht"), (2, "Übersicht"), (3, "Ende"))
    assert prf(score(ref, (2, "Übersicht"), (1, "Übersicht"), (3, "Ende"))) == (1.0, 1.0, 1.0)
    assert prf(score(ref, (2, "Übersicht"), (2, "Übersicht"), (3, "Ende"))) == (2 / 3, 2 / 3, 2 / 3)


# ---------------------------------------------------------------------------
# Marker-shaped elements in a heading
# ---------------------------------------------------------------------------


def marked(word: str, *markers: str) -> UnitText:
    """A one-word heading text followed by marker-shaped elements: ``marked("Kapitel", "1")``."""
    parts = (Segment(word, marker=False), *(Segment(marker, marker=True) for marker in markers))
    return UnitText(pieces=(TextPiece(tokens=(word,), parts=parts),))


def test_a_heading_matches_in_any_of_its_readings() -> None:
    ref = reference((1, "Ergebnisse"), (2, "Seite3"), n_footnotes=1)
    headings = [OutputHeading(1, marked("Ergebnisse", "1")), OutputHeading(2, marked("Seite", "3"))]
    assert prf(heading_f1.score(ref, headings)) == (1.0, 1.0, 1.0)


def test_without_footnotes_only_the_reading_that_keeps_everything_is_open() -> None:
    """There is no marker a marker-shaped element could be, so it is not read away."""
    ref = reference((1, "Ergebnisse"), (2, "Seite3"))
    headings = [OutputHeading(1, marked("Ergebnisse", "1")), OutputHeading(2, marked("Seite", "3"))]
    assert prf(heading_f1.score(ref, headings)) == (0.5, 0.5, 0.5)


def test_readings_are_shared_out_so_that_as_many_headings_match_as_possible() -> None:
    ref = reference((1, "Kapitel"), (1, "Kapitel1"), n_footnotes=1)
    either = OutputHeading(1, marked("Kapitel", "1"))
    plain = OutputHeading(1, UnitText.plain(("Kapitel",)))
    assert prf(heading_f1.score(ref, [either, either])) == (1.0, 1.0, 1.0)
    assert prf(heading_f1.score(ref, [either, plain])) == (1.0, 1.0, 1.0)
    assert prf(heading_f1.score(ref, [plain, either])) == (1.0, 1.0, 1.0)
    assert prf(heading_f1.score(ref, [plain, plain])) == (0.5, 0.5, 0.5)


def test_a_heading_fills_one_place_whatever_its_readings() -> None:
    ref = reference((1, "Kapitel"), (1, "Kapitel1"), n_footnotes=1)
    assert prf(heading_f1.score(ref, [OutputHeading(1, marked("Kapitel", "1"))])) == (
        1.0,
        0.5,
        2 / 3,
    )


def test_each_marker_shaped_element_is_decided_on_its_own() -> None:
    """A linked page number that is content next to a footnote marker that is not."""
    ref = reference((1, "Anhang3"), n_footnotes=1)
    mixed = OutputHeading(1, marked("Anhang", "3", "1"))
    assert prf(heading_f1.score(ref, [mixed])) == (1.0, 1.0, 1.0)


def test_any_number_of_markers_in_a_heading_is_handled() -> None:
    """The reviewer's case: seven marker-shaped elements, of which one is content."""
    words = ("Anhang", "A", *(str(number) for number in range(1, 8)))
    ref = reference((1, "Anhang A"), n_footnotes=7)
    pieces = (
        TextPiece(tokens=("Anhang",)),
        *(TextPiece(tokens=(), parts=(Segment(word, marker=True),)) for word in words[1:]),
    )
    heading = OutputHeading(1, UnitText(pieces=pieces))
    assert prf(heading_f1.score(ref, [heading])) == (1.0, 1.0, 1.0)


# ---------------------------------------------------------------------------
# From Markdown and trees
# ---------------------------------------------------------------------------


def text(value: str) -> list[dict[str, object]]:
    return [{"type": "text", "text": value}]


def tree(*blocks: dict[str, object], **extra: object) -> DocTree:
    return DocTree.model_validate({"schema_version": "1", "blocks": list(blocks), **extra})


def heading(level: int, value: str) -> dict[str, object]:
    return {"type": "heading", "level": level, "inlines": text(value)}


def paragraph(value: str) -> dict[str, object]:
    return {"type": "paragraph", "inlines": text(value)}


DOCUMENT = tree(
    heading(1, "Jahresbericht „2025“"),
    paragraph("Einleitung."),
    heading(2, "Zahlen – Überblick"),
    paragraph("Text."),
    heading(3, "Risiken"),
)


def score_markdown(document: DocTree, markdown: str) -> MetricScore:
    return heading_f1.score(build_heading_reference(document), project_markdown(markdown).headings)


def test_atx_setext_and_html_headings_are_all_headings() -> None:
    markdown = (
        'Jahresbericht "2025"\n====================\n\nEinleitung.\n\n'
        "<h2>Zahlen - Überblick</h2>\n\nText.\n\n### Risiken ###\n"
    )
    assert prf(score_markdown(DOCUMENT, markdown)) == (1.0, 1.0, 1.0)


def test_heading_text_is_normalized_and_formatting_is_not_scored() -> None:
    markdown = (
        "# *Jahresbericht* “2025”\n\nEinleitung.\n\n"
        "## Zahlen&nbsp;— [Überblick](https://example.org)\n\nText.\n\n### **Risiken**\n"
    )
    assert prf(score_markdown(DOCUMENT, markdown)) == (1.0, 1.0, 1.0)


def test_a_heading_written_as_a_bold_paragraph_is_missing() -> None:
    """Policy section 3: "scores as a missing heading in heading_f1"."""
    markdown = (
        '# Jahresbericht "2025"\n\nEinleitung.\n\n**Zahlen - Überblick**\n\nText.\n\n### Risiken\n'
    )
    assert prf(score_markdown(DOCUMENT, markdown)) == (1.0, 2 / 3, 0.8)


def test_a_paragraph_promoted_to_a_heading_is_added() -> None:
    markdown = (
        '# Jahresbericht "2025"\n\n## Einleitung.\n\n'
        "## Zahlen - Überblick\n\nText.\n\n### Risiken\n"
    )
    assert prf(score_markdown(DOCUMENT, markdown)) == (0.75, 1.0, 6 / 7)


def test_headings_count_wherever_they_stand() -> None:
    markdown = (
        '> # Jahresbericht "2025"\n\n- ## Zahlen - Überblick\n\n'
        "<table><tr><td><h3>Risiken</h3></td></tr></table>\n"
    )
    assert prf(score_markdown(DOCUMENT, markdown)) == (1.0, 1.0, 1.0)


def test_headings_without_text_and_hidden_headings_do_not_count() -> None:
    markdown = (
        '# Jahresbericht "2025"\n\n#\n\n## \n\n<h2></h2>\n\n<h2 hidden>Geheim</h2>\n\n'
        "## Zahlen - Überblick\n\n### Risiken\n"
    )
    result = score_markdown(DOCUMENT, markdown)
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["output"] == 3


def test_seven_hashes_are_not_a_heading() -> None:
    assert project_markdown("####### zu tief\n").headings == ()


def test_a_footnote_reference_in_a_heading_is_optional() -> None:
    document = tree(
        {
            "type": "heading",
            "level": 1,
            "inlines": [*text("Ergebnisse"), {"type": "footnote_ref", "id": "n"}],
        },
        paragraph("Text."),
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Vorläufig.")]}],
    )
    for markdown in (
        "# Ergebnisse\n\nText.\n\nVorläufig.\n",
        "# Ergebnisse[^1]\n\nText.\n\n[^1]: Vorläufig.\n",
        "# Ergebnisse<sup>1</sup>\n\nText.\n\n<sup>1</sup> Vorläufig.\n",
        "# Ergebnisse<sup>[a]</sup>\n\nText.\n\nVorläufig.\n",
    ):
        assert prf(score_markdown(document, markdown)) == (1.0, 1.0, 1.0), markdown
    # A marker typed as plain text is part of the heading's text.
    assert prf(score_markdown(document, "# Ergebnisse1\n\nText.\n")) == (0.0, 0.0, 0.0)


def test_a_heading_holding_only_a_footnote_reference_is_not_a_heading() -> None:
    document = tree(
        {"type": "heading", "level": 1, "inlines": [{"type": "footnote_ref", "id": "n"}]},
        heading(2, "Echt"),
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Anm.")]}],
    )
    ref = build_heading_reference(document)
    assert [(item.level, item.tokens) for item in ref.headings] == [(2, ("Echt",))]


def region(kind: str, value: str) -> dict[str, object]:
    return {"type": "region", "kind": kind, "blocks": [paragraph(value)]}


def test_header_and_footer_text_is_not_part_of_the_heading_sequence() -> None:
    """Policy section 2. A header written as a heading is neither a heading of
    the document nor an added one."""
    document = tree(
        heading(1, "Bericht"),
        paragraph("Text."),
        regions=[region("header", "Muster GmbH"), region("footer", "Seite 1")],
    )
    ref = build_heading_reference(document)
    assert ref.region_texts == {("Muster", "GmbH"), ("Seite", "1")}

    result = score_markdown(document, "## Muster GmbH\n\n# Bericht\n\nText.\n\n###### Seite 1\n")
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["left_out"] == 2
    assert result.counts["output"] == 1

    repeated = score_markdown(document, "# Muster GmbH\n\n# Bericht\n\n# Muster GmbH\n\nText.\n")
    assert prf(repeated) == (1.0, 1.0, 1.0)


def test_a_header_that_repeats_a_heading_may_be_written_as_a_heading_too() -> None:
    """A running title: the header repeats the document's title. One copy is the
    heading; the others are the header, however often an engine repeats it."""
    document = tree(
        heading(1, "Bericht"),
        heading(2, "Zahlen"),
        paragraph("Text."),
        regions=[region("header", "Bericht")],
    )
    assert build_heading_reference(document).region_texts == {("Bericht",)}
    assert prf(score_markdown(document, "# Bericht\n\n## Zahlen\n\nText.\n")) == (1.0, 1.0, 1.0)
    repeated = "### Bericht\n\n# Bericht\n\n## Zahlen\n\nText.\n\n### Bericht\n"
    result = score_markdown(document, repeated)
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts == {"matched": 2, "reference": 2, "output": 2, "left_out": 2, "offset": 0}
    # The header as a heading does not stand in for a missing section.
    missing = score_markdown(document, "### Bericht\n\n# Bericht\n\nText.\n")
    assert prf(missing) == (1.0, 0.5, 2 / 3)


def test_a_heading_that_holds_only_a_marker_is_neither_rewarded_nor_penalized() -> None:
    """Policy section 2. The ground-truth heading consists of a footnote
    reference alone, so it has no text and is not a heading to find."""
    document = tree(
        {"type": "heading", "level": 1, "inlines": [{"type": "footnote_ref", "id": "n"}]},
        heading(2, "Echt"),
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Anm.")]}],
    )
    for markdown in (
        "## Echt\n\nAnm.\n",
        "# [^1]\n\n## Echt\n\n[^1]: Anm.\n",
        "# <sup>1</sup>\n\n## Echt\n\nAnm.\n",
        "# \u00b9\n\n## Echt\n\nAnm.\n",
    ):
        result = score_markdown(document, markdown)
        assert prf(result) == (1.0, 1.0, 1.0), markdown
        assert result.counts["output"] == 1


def test_without_footnotes_a_heading_of_marker_shaped_text_is_a_heading() -> None:
    document = tree(heading(1, "Titel"), heading(2, "1"))
    assert prf(score_markdown(document, "# Titel\n\n## [1](#eins)\n")) == (1.0, 1.0, 1.0)
    assert prf(score_markdown(document, "# Titel\n\n## <sup>2</sup>\n")) == (0.5, 0.5, 0.5)


def test_a_marker_only_heading_can_still_be_a_heading_of_the_document() -> None:
    """A document with footnotes whose heading text is a number: the linked
    number is the heading, read as content."""
    document = tree(
        heading(1, "7"),
        {"type": "paragraph", "inlines": [*text("Text"), {"type": "footnote_ref", "id": "n"}]},
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Anm.")]}],
    )
    assert prf(score_markdown(document, "# [7](#sieben)\n\nText\n\nAnm.\n")) == (1.0, 1.0, 1.0)


def test_footnote_text_placed_inline_in_a_heading_is_accepted() -> None:
    """Policy section 2: "Inline placement of the footnote text is also accepted"."""
    document = tree(
        {
            "type": "heading",
            "level": 1,
            "inlines": [
                *text("Methodik"),
                {"type": "footnote_ref", "id": "n"},
                *text(" im Detail"),
            ],
        },
        paragraph("Text."),
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Online erhoben.")]}],
    )
    ref = build_heading_reference(document)
    assert ref.headings[0].accepted == (
        ("Methodik", "im", "Detail"),
        ("Methodik", "Online", "erhoben", ".", "im", "Detail"),
    )
    assert prf(score_markdown(document, "# Methodik im Detail\n\nText.\n\nOnline erhoben.\n")) == (
        1.0,
        1.0,
        1.0,
    )
    assert prf(score_markdown(document, "# Methodik Online erhoben. im Detail\n\nText.\n")) == (
        1.0,
        1.0,
        1.0,
    )
    # Only the note of this heading, whole, at the reference.
    assert prf(score_markdown(document, "# Methodik im Detail Online erhoben.\n\nText.\n")) == (
        0.0,
        0.0,
        0.0,
    )
    assert prf(score_markdown(document, "# Methodik Online im Detail\n\nText.\n")) == (
        0.0,
        0.0,
        0.0,
    )


def test_a_heading_inside_a_heading_is_part_of_its_text() -> None:
    """HTML does not let headings nest; what a hostile output nests is one heading."""
    document = tree(heading(1, "Aussen Innen"), paragraph("Text."))
    nested = "<h1>Aussen <div><h2>Innen</h2></div></h1>\n\nText.\n"
    result = score_markdown(document, nested)
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["output"] == 1


def test_each_paragraph_of_a_header_and_the_header_as_a_whole_are_outside() -> None:
    document = tree(
        heading(1, "Bericht"),
        regions=[
            {
                "type": "region",
                "kind": "header",
                "blocks": [paragraph("Muster GmbH"), paragraph("Vertraulich")],
            }
        ],
    )
    assert build_heading_reference(document).region_texts == {
        ("Muster", "GmbH"),
        ("Vertraulich",),
        ("Muster", "GmbH", "Vertraulich"),
    }


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------

_texts = st.sampled_from(["a", "b", "c", "a b", "Übersicht", "x1"])
_specs = st.lists(st.tuples(st.integers(1, 6), _texts), max_size=7)


@settings(max_examples=300, deadline=None)
@given(_specs.filter(bool), _specs)
def test_scores_stay_in_the_unit_interval(wanted: list[Spec], got: list[Spec]) -> None:
    precision, recall, value = prf(score(reference(*wanted), *got))
    assert 0.0 <= precision <= 1.0
    assert 0.0 <= recall <= 1.0
    assert min(precision, recall) <= value <= max(precision, recall)


@settings(max_examples=300, deadline=None)
@given(_specs.filter(bool), st.integers(-5, 5))
def test_the_reference_scores_one_at_any_shift_that_fits(wanted: list[Spec], shift: int) -> None:
    shifted = [(level + shift, text_) for level, text_ in wanted]
    if all(1 <= level <= 6 for level, _ in shifted):
        assert prf(score(reference(*wanted), *shifted)) == (1.0, 1.0, 1.0)


@settings(max_examples=300, deadline=None)
@given(_specs.filter(bool), _specs.filter(bool), st.data())
def test_deleting_a_heading_never_increases_recall(
    wanted: list[Spec], got: list[Spec], data: st.DataObject
) -> None:
    ref = reference(*wanted)
    index = data.draw(st.integers(0, len(got) - 1))
    fewer = got[:index] + got[index + 1 :]
    assert prf(score(ref, *fewer))[1] <= prf(score(ref, *got))[1]


@settings(max_examples=300, deadline=None)
@given(_specs.filter(bool), _specs, st.integers(1, 6), st.data())
def test_adding_a_heading_the_document_lacks_never_increases_precision(
    wanted: list[Spec], got: list[Spec], level: int, data: st.DataObject
) -> None:
    ref = reference(*wanted)
    index = data.draw(st.integers(0, len(got)))
    more = [*got[:index], (level, "zzfremd"), *got[index:]]
    before, after = score(ref, *got), score(ref, *more)
    assert prf(after)[0] <= prf(before)[0]
    assert prf(after)[1] == prf(before)[1]


# ---------------------------------------------------------------------------
# Regressions from the adversarial review of scorer 1.0.0
# ---------------------------------------------------------------------------


def test_a_reading_that_is_header_text_does_not_hide_a_heading_that_matches() -> None:
    """With a footnote in the document, "Anhang" + a linked "A" can be read as
    "Anhang" alone, which is this document's header text. It is still the
    heading "Anhang A"."""
    document = tree(
        {
            "type": "heading",
            "level": 1,
            "inlines": [
                *text("Anhang "),
                {"type": "link", "href": "#anhang-a", "inlines": text("A")},
            ],
        },
        {"type": "paragraph", "inlines": [*text("Text"), {"type": "footnote_ref", "id": "n"}]},
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Anm.")]}],
        regions=[region("header", "Anhang")],
    )
    markdown = 'Anhang\n\n# Anhang <a href="#anhang-a">A</a>\n\nText\n\nAnm.\n'
    result = score_markdown(document, markdown)
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["left_out"] == 0


def test_headings_nested_in_headings_are_read_once() -> None:
    """A chain of headings inside one another is one heading with one text, not
    one heading per level each reading everything below it."""
    words = " ".join(f"w{number}" for number in range(20_000))
    nested = "<h1><div>" * 200 + words + "</div></h1>" * 200
    started = time.process_time()
    headings = project_markdown(nested).headings
    assert time.process_time() - started < 10.0
    assert len(headings) == 1
    assert len(headings[0].text.tokens) == 20_000


def test_very_many_headings_are_scored_in_reasonable_time() -> None:
    ref = reference((1, "Titel"), (2, "Abschnitt"))
    many = [OutputHeading(2, UnitText.plain((f"h{number}",))) for number in range(50_000)]
    started = time.process_time()
    result = heading_f1.score(ref, [OutputHeading(1, UnitText.plain(("Titel",))), *many])
    assert time.process_time() - started < 10.0
    assert result.counts["matched"] == 1
