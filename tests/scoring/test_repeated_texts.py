"""A sanctioned repetition of a text that holds marker-shaped elements (Q59,
decided as option (a), ADR 0022 B5).

Before the remaining words are read, whole occurrences of every repeatable text
are looked for on all readings of the output, and each surplus occurrence is
read the way that spells it: a merged cell's value written again in a covered
cell (policy 4.1, form 3) and a header or footer text the engine repeats
(policy 2) count once, also where a copy carries a marker-shaped element.
"""

from __future__ import annotations

from hypothesis import assume, given, settings

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.metrics import text_f1
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import SCORERS, Family
from support.forms import Form
from support.overlap_trees import in_a_p1_limit
from support.trees import doc_trees


def text(value: str) -> dict[str, object]:
    return {"type": "text", "text": value}


def ref(identifier: str) -> dict[str, object]:
    return {"type": "footnote_ref", "id": identifier}


def paragraph(*inlines: dict[str, object]) -> dict[str, object]:
    return {"type": "paragraph", "inlines": list(inlines)}


def note(identifier: str, value: str) -> dict[str, object]:
    return {"type": "footnote", "id": identifier, "blocks": [paragraph(text(value))]}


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


def text_score(document: DocTree, markdown: str) -> MetricScore:
    return text_f1.score(build_reference(document).text, project_markdown(markdown).text)


#: A merged cell "Wert" with a footnote reference, over two rows; 5 reference
#: tokens (Wert, a, b, Eine, Fussnote), and "Wert" may appear once more.
MERGED = tree(
    {
        "type": "table",
        "rows": [
            {
                "cells": [
                    {"inlines": [text("Wert"), ref("fn1")], "rowspan": 2},
                    {"inlines": [text("a")]},
                ]
            },
            {"cells": [{"inlines": [text("b")]}]},
        ],
    },
    footnotes=[note("fn1", "Eine Fussnote")],
)

_NOTE = "\n\n<sup>1</sup> Eine Fussnote\n"


def pipe(anchor: str, covered: str) -> str:
    return f"| {anchor} | a |\n|---|---|\n| {covered} | b |" + _NOTE


#: A three-token document whose only text is a footer "1, 2"; an engine writes it
#: as a link into the document, which is marker-shaped.
FOOTER = tree(
    paragraph(text(" ")),
    regions=[{"type": "region", "kind": "footer", "blocks": [paragraph(text("1, 2"))]}],
)


# ---------------------------------------------------------------------------
# The reviewer's cases
# ---------------------------------------------------------------------------


def test_the_merged_value_duplicated_with_its_marker_in_both_cells() -> None:
    """The reviewer's case: 0.909 on 1.2.0 before this change, 1.0 on 1.1.0. Since ADR
    0028 the covered cell is a surplus copy (A4): its 'Wert' is neutral and its marker free."""
    assert values(MERGED, pipe("Wert<sup>1</sup>", "Wert<sup>1</sup>")) == {
        "text_f1": 1.0,
        "region_recall": None,
        "footnote_recall": 1.0,
        "heading_f1": None,
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }
    counts = text_score(MERGED, pipe("Wert<sup>1</sup>", "Wert<sup>1</sup>")).counts
    assert (counts["absorbed"], counts["markers_counted"]) == (1, 0)


def test_the_merged_value_duplicated_with_the_marker_in_one_copy() -> None:
    for anchor, covered in (("Wert<sup>1</sup>", "Wert"), ("Wert", "Wert<sup>1</sup>")):
        assert values(MERGED, pipe(anchor, covered))["text_f1"] == 1.0, (anchor, covered)


def test_a_footer_the_engine_repeats_as_a_marker_shaped_link() -> None:
    """The reviewer's case: the second copy's link was set apart, so the copy was
    no longer a whole repetition (0.667 in this three-token document)."""
    for copies in (2, 3, 5):
        markdown = "\n\n".join(["[1, 2](#x)"] * copies) + "\n"
        result = text_score(FOOTER, markdown)
        assert result.value == 1.0, (copies, result)


def test_a_footer_copy_whose_word_boundaries_differ_is_still_a_copy() -> None:
    """``[1,2](#x)`` is one word that spells the tokens 1 , 2 of "1, 2"."""
    for markdown in ("1, 2\n\n[1,2](#x)\n", "[1,2](#x)\n\n[1,2](#x)\n", "[1, 2](#x)\n\n1, 2\n"):
        assert text_score(FOOTER, markdown).value == 1.0, markdown


# ---------------------------------------------------------------------------
# What stays a defect
# ---------------------------------------------------------------------------


def test_a_copy_beyond_the_allowance_costs_precision() -> None:
    """Three times "Wert" with its marker, where the policy allows two: the third
    copy is read "Wert1" (no reference token is left for it, and keeping the
    marker sets apart nothing), 3 marker elements are within the budget of one
    footnote, so 5 of 5 reference tokens are matched by 6 counted output tokens
    (7 running, 1 absorbed): F1 = 10/11."""
    markdown = pipe("Wert<sup>1</sup>", "Wert<sup>1</sup>") + "\nWert<sup>1</sup>\n"
    result = text_score(MERGED, markdown)
    assert result.value == 10 / 11
    assert result.counts["absorbed"] == 1


def test_a_fragment_of_a_repeatable_text_is_not_a_repetition() -> None:
    """A footer "Seite 1, 2" whose copy lacks "Seite": the copy's link is not a
    whole repetition, so its tokens are added content. The document has no
    footnotes, so the link set apart would count all the same."""
    document = tree(
        paragraph(text(" ")),
        regions=[{"type": "region", "kind": "footer", "blocks": [paragraph(text("Seite 1, 2"))]}],
    )
    result = text_score(document, "Seite [1, 2](#x)\n\n[1, 2](#x)\n")
    # 4 reference tokens matched; 3 more running or set-apart tokens counted.
    assert result.value == 8 / 11
    assert result.counts["absorbed"] == 0


def test_the_reference_rendering_is_untouched() -> None:
    for document in (MERGED, FOOTER):
        assert text_score(document, render_reference_markdown(document)).value == 1.0


def footer(*texts: str) -> list[dict[str, object]]:
    return [
        {"type": "region", "kind": "footer", "blocks": [paragraph(text(value))]} for value in texts
    ]


def link(href: str, value: str) -> dict[str, object]:
    return {"type": "link", "href": href, "inlines": [text(value)]}


# ---------------------------------------------------------------------------
# Copies of a repeated text compete with the words the reference holds
# elsewhere only where nothing else can be placed
# ---------------------------------------------------------------------------


def test_plain_copies_do_not_crowd_out_a_word_held_elsewhere() -> None:
    """A footer "a" repeated three times as plain text, and a link into the
    document whose text is "a" in the body: the copies used up both "a" of the
    reference, so the link was set apart and, without footnotes, counted (found
    by comparing with 1.1.0 on the property inputs: an engine repeating the
    footers of a tree's own rendering scored 0.994)."""
    document = tree(paragraph(link("#x", "a")), regions=footer("a"))
    assert text_score(document, "[a](#x)\n\na\n\na\n\na\n").value == 1.0


def test_copies_do_not_take_another_word() -> None:
    """A footer "2²" repeated three times and a linked "2" in the body: two
    copies would be placed, one on "2²" and one on "2" (its superscript set
    apart), leaving the link nothing. A copy takes a copy slot instead."""
    document = tree(paragraph(link("#k", "2")), regions=footer("2²"))
    assert text_score(document, "[2](#k)\n\n2²\n\n2²\n\n2²\n").value == 1.0


def test_a_word_of_the_document_is_not_taken_for_a_copy() -> None:
    """Found by the property of SPEC 3.6 while this step was written: a word can
    read like a copy of a repeatable text (``2<sup>1</sup>`` as "21", a footer the
    document carries twice) while it is a word of its own ("2" with a marker).
    Copy slots are used only where nothing else lets a word be placed."""
    twice = tree(
        {"type": "table", "rows": [{"cells": [{"inlines": [text("2"), ref("fn1")]}]}]},
        footnotes=[note("fn1", "Note")],
        regions=footer("21", "21"),
    )
    linked = tree(
        paragraph(ref("fn1"), text(" ")),
        footnotes=[{"type": "footnote", "id": "fn1", "blocks": [paragraph(link("#anchor", "2²"))]}],
        regions=[{"type": "region", "kind": "footer", "blocks": [paragraph(link("#anchor", "2"))]}],
    )
    assert set(values(twice, render_reference_markdown(twice)).values()) <= {None, 1.0}
    # Under ADR 0028 D1 the second tree has no body (text_f1 does not apply); its note, a
    # linked "2²", is made only of marker-shaped content: limit L10, held at today's value.
    assert values(linked, render_reference_markdown(linked)) == {
        "text_f1": None,
        "region_recall": 1.0,
        "footnote_recall": 0.0,
        "heading_f1": None,
        "table_cell_f1": None,
        "teds_policy": None,
    }


# ---------------------------------------------------------------------------
# A footnote's label does not take a word from a copy of a repeated text
# ---------------------------------------------------------------------------

#: The independent review's tree (reviewer3-footer-vs-label): one footnote, and a
#: footer "Page 1" whose number is a link into the document. 13 reference tokens.
PAGE = tree(
    paragraph(text("Results"), ref("f"), text(" are final.")),
    paragraph(text("Second page text.")),
    regions=[
        {
            "type": "region",
            "kind": "footer",
            "blocks": [paragraph(text("Page "), link("#p1", "1"))],
        }
    ],
    footnotes=[note("f", "Checked twice.")],
)

_BODY = "Results<sup>1</sup> are final.\n\nSecond page text.\n\n"
_LABEL = "<sup>1</sup> Checked twice.\n\n"
_COPY = "Page [1](#p1)\n\n"


def test_a_label_does_not_take_the_number_from_a_copy_of_the_footer() -> None:
    """The label "1", a standalone body marker and the footer's linked "1" all
    spell the reference word "1". The footer's number stands in an occurrence of
    a repeatable text, so it is placed there; the label and the marker are
    markers (the review: 26/27 with the label before or between the copies,
    1.0 with 1.1.0)."""
    outputs = {
        "label between": _BODY + _COPY + _LABEL + _COPY,
        "label first": _LABEL + _BODY + _COPY + _COPY,
        "label last": _BODY + _COPY + _COPY + _LABEL,
        "three copies, label between": _BODY + _COPY + _LABEL + _COPY + _COPY,
        "body marker of its own": "Results <sup>1</sup> are final.\n\nSecond page text.\n\n"
        + _COPY
        + _COPY
        + _LABEL,
    }
    for name, markdown in outputs.items():
        assert text_score(PAGE, markdown).value == 1.0, name


def test_a_label_does_not_take_the_number_from_a_plain_copy_of_the_footer() -> None:
    """The same with the footer written as plain text: its two "1" are running
    text, the reference holds one, and the second copy is sanctioned. The label
    is a marker, not a third "1"."""
    plain = "Page 1\n\n"
    for markdown in (
        _BODY + plain + _LABEL + plain,
        _LABEL + _BODY + plain + plain,
        _BODY + plain + plain + _LABEL,
    ):
        assert text_score(PAGE, markdown).value == 1.0, markdown


# ---------------------------------------------------------------------------
# A header and a footer that share a text: the document carries it twice
# ---------------------------------------------------------------------------

_DRAFT = paragraph(text("Draft "), link("#v1", "1"))

#: The second independent review's tree (reviewer4-shared-region-text): 12
#: reference tokens, the shared text "Draft 1" in them once.
SHARED = tree(
    paragraph(text("Results"), ref("f"), text(" hold.")),
    paragraph(text("Second page text.")),
    regions=[
        {"type": "region", "kind": "header", "blocks": [_DRAFT]},
        {"type": "region", "kind": "footer", "blocks": [_DRAFT]},
    ],
    footnotes=[note("f", "Checked twice.")],
)

_SHARED_BODY = "Results<sup>1</sup> hold.\n\nSecond page text.\n\n"
_DRAFT_NOTE = "<sup>1</sup> Checked twice.\n\n"
_DRAFT_COPY = "Draft [1](#v1)\n\n"


def test_a_text_the_document_carries_twice_written_twice() -> None:
    """Header and footer both "Draft [1](#v1)", the note's label between them:
    the two linked "1" stand in the two occurrences of the shared text, the
    label is a marker (the review: 0.96 on 73f0308, 1.0 on 1.1.0)."""
    outputs = {
        "reference rendering": render_reference_markdown(SHARED),
        "label between": _DRAFT_COPY + _SHARED_BODY + _DRAFT_NOTE + _DRAFT_COPY,
        "label first": _DRAFT_NOTE + _DRAFT_COPY + _SHARED_BODY + _DRAFT_COPY,
        "label last": _DRAFT_COPY + _SHARED_BODY + _DRAFT_COPY + _DRAFT_NOTE,
        "three times": _DRAFT_COPY + _SHARED_BODY + _DRAFT_NOTE + _DRAFT_COPY + _DRAFT_COPY,
        "body marker of its own": _DRAFT_COPY
        + "Results <sup>1</sup> hold.\n\nSecond page text.\n\n"
        + _DRAFT_NOTE
        + _DRAFT_COPY,
    }
    for name, markdown in outputs.items():
        assert text_score(SHARED, markdown).value == 1.0, name


def test_a_text_the_document_carries_twice_written_once() -> None:
    """Each distinct header or footer text counts once (policy 2), so the shared
    text written once is faithful. The room the document's second copy gives the
    word "1" belongs to a word standing in a copy of the text, not to the label
    (the review: 0.96 on 73f0308, 1.0 on 1.1.0)."""
    for markdown in (
        _SHARED_BODY + _DRAFT_NOTE + _DRAFT_COPY,
        _DRAFT_NOTE + _SHARED_BODY + _DRAFT_COPY,
        _SHARED_BODY + _DRAFT_NOTE + "Draft 1\n\n",
        _DRAFT_COPY + _SHARED_BODY + _DRAFT_NOTE,
    ):
        assert text_score(SHARED, markdown).value == 1.0, markdown


@settings(max_examples=150, deadline=None)
@given(doc_trees())
def test_a_trees_rendering_scores_one_when_its_header_and_footer_share_a_text(
    document: DocTree,
) -> None:
    """The property of SPEC 3.6 on trees whose header and footer carry the same
    text, which the tree strategies rarely draw.

    Left out: trees whose reference tokens also form the shared text across
    other texts (a body "0" followed by a footnote "00" for a header "0 00").
    Step 3 then counts that accidental occurrence among the reference's own, so
    the second copy is not absorbed; 1.1.0 scores such a rendering the same
    (0.8 in the case drawn). That is a question about step 3 for the maintainer,
    not part of the repetition step tested here."""
    assume(document.regions)
    blocks = document.regions[0].blocks
    shared = document.model_copy(
        update={
            "regions": tuple(
                region.model_copy(update={"kind": kind, "blocks": blocks})
                for region, kind in zip(
                    (document.regions[0], document.regions[0]), ("header", "footer"), strict=True
                )
            )
        }
    )
    repeatable = build_reference(shared).text.repeatable
    assume(all(item.in_reference <= 1 for item in repeatable if item.extra is None))
    if in_a_p1_limit(shared, Form()) is not None:  # ADR 0028 section 8 (4.8, Q118)
        return
    assert values(shared, render_reference_markdown(shared))["text_f1"] in (None, 1.0)
