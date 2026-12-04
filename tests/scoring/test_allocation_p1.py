"""ADR 0028 P1 (test T-P1): a tree's own rendering, in every accepted form and their
combinations, scores 1.0 on every metric that applies.

Two sources of trees:

* the corpus generator's 200 trees (seed 2026), each in a rotating subset of the forms so
  that every form is used on many trees;
* :func:`support.overlap_trees.overlap_trees`, built to make body, header, footer, footnote
  and merged-cell texts overlap. The limits L1, L6 and L7 of ADR 0028 section 8 are excluded
  per (tree, form), each by its own test (:func:`support.overlap_trees.in_a_p1_limit`).
"""

from __future__ import annotations

from functools import cache

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.generator import CATEGORY_ORDER, build_tree, plan_corpus
from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.reference import build_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import SCORERS
from support.forms import Form, Merged, all_forms, render_form
from support.overlap_trees import in_a_p1_limit, overlap_trees

#: Every metric of slice 1 (SPEC 3.5), the two recall metrics of policy 0.2 section 2.1 among them.
METRICS = (
    "text_f1",
    "region_recall",
    "footnote_recall",
    "heading_f1",
    "table_cell_f1",
    "teds_policy",
)

FORMS = tuple(all_forms())
CORPUS_SEED = 2026
FORMS_PER_TREE = 6


def below_one(tree: DocTree, markdown: str) -> dict[str, float | None]:
    """The metrics that apply and score below 1.0 (a metric not registered counts as such)."""
    reference = build_reference(tree)
    candidate = project_markdown(markdown)
    low: dict[str, float | None] = {}
    for metric in METRICS:
        scorer = SCORERS.get(metric)
        if scorer is None:
            low[metric] = None
            continue
        if not scorer.applies(reference):
            continue
        value = scorer.score(reference, candidate).value
        if value != 1.0:
            low[metric] = value
    return low


def test_every_form_is_a_distinct_rendering_choice() -> None:
    assert len({form.name for form in FORMS}) == len(FORMS)
    assert {form.refs for form in FORMS} == {"markdown", "sup", "unicode"}
    assert {form.merged for form in FORMS} == {"spans", "anchor", "duplicated"}


@cache
def corpus_trees() -> tuple[DocTree, ...]:
    return tuple(
        build_tree(CORPUS_SEED, planned.category, planned.index)[0]
        for planned in plan_corpus(200, CATEGORY_ORDER)
    )


def _corpus_cases() -> list[tuple[int, int]]:
    return [
        (index, (index * FORMS_PER_TREE + offset) % len(FORMS))
        for index in range(200)
        for offset in range(FORMS_PER_TREE)
    ]


@pytest.mark.parametrize(("index", "form_index"), _corpus_cases())
def test_corpus_trees_score_one_in_every_form(index: int, form_index: int) -> None:
    tree = corpus_trees()[index]
    form = FORMS[form_index]
    limit = in_a_p1_limit(tree, form)
    if limit is not None:
        pytest.skip(f"ADR 0028 limit {limit}")
    assert below_one(tree, render_form(tree, form)) == {}, form.name


@settings(max_examples=400, deadline=None, derandomize=True)
@given(overlap_trees(), st.sampled_from(FORMS))
def test_overlapping_trees_score_one_in_every_form(tree: DocTree, form: Form) -> None:
    if in_a_p1_limit(tree, form) is not None:
        return
    assert below_one(tree, render_form(tree, form)) == {}, form.name


# ---------------------------------------------------------------------------
# Findings 3 to 5 of WP2, fixed by ADR 0028 versions 4.3 and 4.4 (A4, E28)
# ---------------------------------------------------------------------------


def _finding_tree(regions: list[dict[str, object]], paragraph: str | None) -> DocTree:
    blocks: list[dict[str, object]] = []
    if paragraph is not None:
        blocks.append({"type": "paragraph", "inlines": [{"type": "text", "text": paragraph}]})
    blocks.append(
        {
            "type": "table",
            "rows": [
                {
                    "cells": [
                        {"inlines": [{"type": "text", "text": "Annual"}], "rowspan": 2},
                        {"inlines": [{"type": "text", "text": "Kiwi"}]},
                    ]
                },
                {"cells": [{"inlines": [{"type": "text", "text": "Lime"}]}]},
            ],
        }
    )
    return DocTree.model_validate({"schema_version": "1", "blocks": blocks, "regions": regions})


def _region(kind: str, text: str) -> dict[str, object]:
    return {
        "type": "region",
        "kind": kind,
        "blocks": [{"type": "paragraph", "inlines": [{"type": "text", "text": text}]}],
    }


@pytest.mark.parametrize("merged", ["spans", "anchor", "duplicated"])
def test_e28_f3_duplicated_merged_value_and_a_footer_equal_to_a_unit(merged: Merged) -> None:
    """E28, F3: A4 takes the surplus copy out before B1, so the body's need shows."""
    tree = _finding_tree([_region("footer", "Annual Report")], "Annual Report")
    assert below_one(tree, render_form(tree, Form(merged=merged))) == {}


@pytest.mark.parametrize("merged", ["spans", "anchor", "duplicated"])
def test_e28_f4_merged_value_inside_a_repeated_footer(merged: Merged) -> None:
    """E28, F4: A4 looks only at table cells; C3 skips occurrences inside held lines."""
    tree = _finding_tree(
        [_region("header", "Annual Report"), _region("footer", "Annual Report")], None
    )
    assert below_one(tree, render_form(tree, Form(merged=merged))) == {}


def _f5_tree() -> DocTree:
    return DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "Annual"},
                        {"type": "footnote_ref", "id": "n0"},
                    ],
                },
                *_finding_tree([], None).model_dump(mode="json")["blocks"],
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": "n0",
                    "blocks": [
                        {"type": "paragraph", "inlines": [{"type": "text", "text": "Annual"}]}
                    ],
                }
            ],
        }
    )


@pytest.mark.parametrize("merged", ["spans", "anchor", "duplicated"])
def test_e28_f5_duplicated_copy_does_not_take_the_units_claim(merged: Merged) -> None:
    """E28, F5: B2 never claims an occurrence in a surplus copy's cell."""
    tree = _f5_tree()
    assert below_one(tree, render_form(tree, Form(merged=merged))) == {}


# ---------------------------------------------------------------------------
# Findings 6 to 8 of WP2, fixed by ADR 0028 versions 4.6 and 4.7
# ---------------------------------------------------------------------------


def _note_tree(note: str, regions: list[dict[str, object]]) -> DocTree:
    return DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "Zinc"},
                        {"type": "footnote_ref", "id": "n0"},
                    ],
                }
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": "n0",
                    "blocks": [{"type": "paragraph", "inlines": [{"type": "text", "text": note}]}],
                }
            ],
            "regions": regions,
        }
    )


def test_finding_6_a_note_written_in_superscript_digits_beside_its_label() -> None:
    """Version 4.6: Q102's "fills its block" ignores the label word, so the note "²" is
    found beside its label in every form that writes notes at the end."""
    tree = _note_tree("²", [])
    for form in FORMS:
        if form.notes == "end":
            assert below_one(tree, render_form(tree, form)) == {}, form.name


def test_findings_7_and_7b_a_header_requirement_never_takes_a_labelled_occurrence() -> None:
    """Versions 4.6 and 4.7: header "1 Annual", footer "Annual", note "Annual" score 1 in
    every form. B3 never gives a header or footer requirement a labelled occurrence (finding
    7), and serves them before the note's requirement of the same line text (finding 7b)."""
    tree = _note_tree("Annual", [_region("header", "1 Annual"), _region("footer", "Annual")])
    for form in FORMS:
        assert below_one(tree, render_form(tree, form)) == {}, form.name


def test_finding_8_a_released_word_labels_no_other_note() -> None:
    """Version 4.7: A2' releases the word "1" for n1's line, and it then labels no occurrence
    of its block, so the inline n1 "Annual Annual" is not read as n0 twice."""
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "Zinc"},
                        {"type": "footnote_ref", "id": "n0"},
                    ],
                },
                {
                    "type": "table",
                    "rows": [
                        {
                            "cells": [
                                {
                                    "inlines": [
                                        {"type": "text", "text": "1"},
                                        {"type": "footnote_ref", "id": "n1"},
                                    ]
                                },
                                {"inlines": [{"type": "text", "text": "Lime"}]},
                            ]
                        }
                    ],
                },
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": ident,
                    "blocks": [{"type": "paragraph", "inlines": [{"type": "text", "text": text}]}],
                }
                for ident, text in (("n0", "Annual"), ("n1", "Annual Annual"))
            ],
        }
    )
    for form in FORMS:
        assert below_one(tree, render_form(tree, form)) == {}, form.name


# ---------------------------------------------------------------------------
# The limits of P1 (ADR 0028 section 8.1, Q118): each pinned at its smallest trees and the
# scores the ADR states, so that the suite turns red if the behaviour changes
# ---------------------------------------------------------------------------

type Json = dict[str, object]
#: text_f1, region_recall, footnote_recall (None where the metric does not apply)
type Values = tuple[float | None, float | None, float | None]


def _t(text: str) -> Json:
    return {"type": "text", "text": text}


def _ref(ident: str) -> Json:
    return {"type": "footnote_ref", "id": ident}


def _para(*inlines: Json) -> Json:
    return {"type": "paragraph", "inlines": list(inlines)}


def _link(href: str, text: str) -> Json:
    return {"type": "link", "href": href, "inlines": [_t(text)]}


def _note(ident: str, *inlines: Json) -> Json:
    return {"type": "footnote", "id": ident, "blocks": [_para(*inlines)]}


def _lines(kind: str, *lines: Json) -> Json:
    """A header or footer whose lines are the given paragraphs."""
    return {"type": "region", "kind": kind, "blocks": list(lines)}


def _tree(**parts: object) -> DocTree:
    return DocTree.model_validate({"schema_version": "1", **parts})


def _values(tree: DocTree, markdown: str) -> Values:
    reference = build_reference(tree)
    candidate = project_markdown(markdown)
    one, two, three = (
        SCORERS[metric].score(reference, candidate).value
        for metric in ("text_f1", "region_recall", "footnote_recall")
    )
    return (one, two, three)


def _in_group(form: Form, group: str) -> bool:
    """``group`` is "other" or "field=value,field=value" over the fields of ``Form``."""
    return group == "other" or all(
        str(getattr(form, field)) == value
        for field, value in (part.split("=") for part in group.split(","))
    )


def _pinned(tree: DocTree, name: str, expected: dict[str, Values | None]) -> None:
    """Each form scores what ``expected`` gives for the first group it falls in. A group given
    None is not pinned here (the ADR states no scores for it); its forms are only required to
    score 1 or to lie in a named limit. Every form below 1 lies in a named limit, and some form
    lies in the limit ``name`` itself."""
    for form in FORMS:
        values = _values(tree, render_form(tree, form))
        group = next(key for key in expected if _in_group(form, key))
        pinned = expected[group]
        if pinned is not None:
            assert values == pytest.approx(pinned), form.name
        if any(value is not None and value != pytest.approx(1.0) for value in values):
            assert in_a_p1_limit(tree, form) is not None, (form.name, values)
    assert any(in_a_p1_limit(tree, form) == name for form in FORMS)


def test_limit_l6_a_typed_number_before_its_own_reference() -> None:
    """L6, widened (ADR 0028 §8.1, Q118): paragraph "1" + a reference to note 1
    "Estimated.", typed (`1¹` | `1 Estimated.`): 2/3, -, 1 (policy: 1, -, 1); the other forms
    score 1."""
    tree = _tree(blocks=[_para(_t("1"), _ref("n1"))], footnotes=[_note("n1", _t("Estimated."))])
    _pinned(
        tree,
        "L6",
        {"notes=end,labels=typed": (2 / 3, None, 1.0), "other": (1.0, None, 1.0)},
    )


def test_limit_l6_a_typed_number_before_a_note_of_equal_text() -> None:
    """L6, widened (ADR 0028 §8.1, Q118; m != n): heading "1" + a reference to n1, paragraph
    "Zinc" + a reference to n0, both notes "Estimated.", typed: 4/5, -, 1 (policy: 1, -, 1)."""
    tree = _tree(
        blocks=[
            {"type": "heading", "level": 2, "inlines": [_t("1"), _ref("n1")]},
            _para(_t("Zinc"), _ref("n0")),
        ],
        footnotes=[_note("n0", _t("Estimated.")), _note("n1", _t("Estimated."))],
    )
    _pinned(
        tree,
        "L6",
        {"notes=end,labels=typed": (4 / 5, None, 1.0), "other": (1.0, None, 1.0)},
    )


@pytest.mark.parametrize(
    ("notes", "markdown", "today"),
    [
        ((("n0", "²"),), "Zinc²\n", {"text_f1": 1.0, "footnote_recall": 0.0}),
        (
            (("n0", "²"), ("n1", "² ²")),
            "Annual[^n0][^n1]\n\n[^n0]: ²\n\n[^n1]: ² ²\n",
            {"text_f1": 2 / 3, "footnote_recall": 1 / 3},
        ),
    ],
)
def test_limit_l10_a_note_made_only_of_marker_shaped_content(
    notes: tuple[tuple[str, str], ...], markdown: str, today: dict[str, float]
) -> None:
    """L10, widened (ADR 0028 §8.1, Q118): a note whose first line is made only of
    marker-shaped content. The note written inline ("Zinc²") scores 1, -, 0 and the Markdown
    definitions "²" and "² ²" score 2/3, -, 1/3 (policy: 1, -, 1 for both): the inline note is
    never found (Q102), and A3's criterion 2 reads "² ²" as note n0 with the label "²"."""
    body = "Zinc" if len(notes) == 1 else "Annual"
    tree = _tree(
        blocks=[_para(_t(body), *(_ref(ident) for ident, _ in notes))],
        footnotes=[_note(ident, _t(text)) for ident, text in notes],
    )
    reference = build_reference(tree)
    candidate = project_markdown(markdown)
    scores = {metric: SCORERS[metric].score(reference, candidate).value for metric in today}
    assert scores == pytest.approx(today)
    assert in_a_p1_limit(tree, Form(notes="inline")) == "L10"


def test_limit_l10_a_note_made_only_of_a_marker_shaped_link() -> None:
    """L10, widened (ADR 0028 §8.1, Q118): a note made only of the link `[2](#a)`, written
    inline: 1, -, 0 (policy: 1, -, 1); notes at the end score 1."""
    tree = _tree(blocks=[_para(_t("Zinc"), _ref("n0"))], footnotes=[_note("n0", _link("#a", "2"))])
    _pinned(tree, "L10", {"notes=inline": (1.0, None, 0.0), "other": (1.0, None, 1.0)})


def test_limit_l11_a_linked_number_line_read_without_its_link() -> None:
    """L11 (ADR 0028 §8.1, Q118; finding 10 of WP2): A3's criterion 2 reads the header
    "Annual [1](#p1)." as the footer "Annual.": every form scores 1, 2/5 (policy: 1, 1)."""
    tree = _tree(
        blocks=[_para(_t("Zinc"))],
        regions=[
            _lines("header", _para(_t("Annual "), _link("#p1", "1"), _t("."))),
            _lines("footer", _para(_t("Annual."))),
        ],
    )
    _pinned(tree, "L11", {"other": (1.0, 2 / 5, None)})


def test_limit_l12_inline_notes_running_together_with_body_text() -> None:
    """L12 (ADR 0028 §8.1, Q118; finding 11 of WP2): written inline as "Annual Annual Annual
    Annual", A3's fewest occurrences reads the unit as n1 twice: 0, -, 2/3 (policy: 1, -, 1).
    Notes at the end score 1."""
    tree = _tree(
        blocks=[_para(_t("Annual"), _ref("n0"), _ref("n1"))],
        footnotes=[_note("n0", _t("Annual")), _note("n1", _t("Annual Annual"))],
    )
    _pinned(tree, "L12", {"notes=inline": (0.0, None, 2 / 3), "other": (1.0, None, 1.0)})


def test_limit_l13_a_header_block_takes_a_release_a_body_unit_needed() -> None:
    """L13 (ADR 0028 §8.1, Q118; finding 12 of WP2): A2' spends the releases R7 counts for
    body units in output order, so the header "1 Annual Annual" takes the release the unit
    "1 Annual" needed: text_f1 8/11 to 10/11 (policy: 1), 10/11 for the reference rendering;
    the other metrics 1."""
    tree = _tree(
        blocks=[
            _para(_t("Zinc"), _ref("n0"), _ref("n1")),
            _para(_t("1 Annual Annual")),
            _para(_t("1 Annual"), _ref("n8")),
        ],
        footnotes=[
            _note("n0", _t("Annual")),
            _note("n1", _t("Annual Annual")),
            _note("n8", _t("Checked.")),
        ],
        regions=[_lines("header", _para(_t("1 Annual Annual")))],
    )
    _pinned(
        tree,
        "L13",
        {
            "refs=markdown": (10 / 11, 1.0, 1.0),
            "notes=inline": (10 / 11, 1.0, 1.0),
            "other": (8 / 11, 1.0, 1.0),
        },
    )
    assert _values(tree, render_reference_markdown(tree)) == pytest.approx((10 / 11, 1.0, 1.0))


def test_limit_l14_a_linked_number_cell_loses_the_claim_to_a_header() -> None:
    """L14 (ADR 0028 §8.1, Q118; finding 13 of WP2): B2's fewer-kept order claims the header
    block "1" before the cell "[1](#t1)", whose held occurrence Q101 keeps from crediting the
    header. Written once: 1, 0 (policy: 1, 1); written three times: 1, 1."""
    tree = _tree(
        blocks=[
            {
                "type": "table",
                "rows": [{"cells": [{"inlines": [_link("#t1", "1")]}, {"inlines": [_t("Zinc")]}]}],
            }
        ],
        regions=[_lines("header", _para(_t("1")))],
    )
    _pinned(tree, "L14", {"regions=1": (1.0, 0.0, None), "other": (1.0, 1.0, None)})


def test_limit_l15_a_body_unit_read_without_its_link() -> None:
    """L15 (ADR 0028 §8.1, Q118; finding 14 of WP2, L11's mirror on a body unit): the body
    block "0[1]" reads as the header "0" with its link free, so the body loses the link's
    text: every form scores text_f1 2/5 (policy: 1)."""
    tree = _tree(
        blocks=[_para(_t("0"), _link("#anchor", "[1]"))],
        regions=[_lines("header", _para(_t("0")))],
    )
    _pinned(tree, "L15", {"other": (2 / 5, 1.0, None)})


_L16_TREES: dict[str, tuple[dict[str, object], dict[str, Values | None]]] = {
    "a: footer 0² beside header 0": (
        {
            "blocks": [_para(_t("Zinc"))],
            "regions": [_lines("header", _para(_t("0"))), _lines("footer", _para(_t("0²")))],
        },
        {"other": (1.0, 1 / 2, None)},
    ),
    "a: note Annual² beside header Annual": (
        {
            "blocks": [_para(_t("Zinc"), _ref("n0"))],
            "footnotes": [_note("n0", _t("Annual²"))],
            "regions": [_lines("header", _para(_t("Annual")))],
        },
        {"refs=markdown,notes=end": (1.0, 1.0, 0.0), "other": (1.0, 1.0, 1.0)},
    ),
    "a: list items 0, 0², 0 in a cell beside footer 0": (
        {
            "blocks": [
                {
                    "type": "table",
                    "rows": [
                        {
                            "cells": [
                                {"inlines": []},
                                {
                                    "blocks": [
                                        {
                                            "type": "list",
                                            "ordered": False,
                                            "items": [
                                                {"inlines": [_t("0")]},
                                                {"inlines": [_t("0²")]},
                                                {"inlines": [_t("0")]},
                                            ],
                                        }
                                    ]
                                },
                            ]
                        }
                    ],
                }
            ],
            "regions": [_lines("footer", _para(_t("0")))],
        },
        {"other": (4 / 5, 1.0, None)},
    ),
    "b: footer [¹](#anchor) beside body ¹ Zinc": (
        {
            "blocks": [_para(_t("¹ Zinc"), _ref("n0"))],
            "footnotes": [_note("n0", _t("Checked."))],
            "regions": [_lines("footer", _para(_link("#anchor", "¹")))],
        },
        {"regions=1": (1.0, 0.0, 1.0), "other": (1.0, 1.0, 1.0)},
    ),
    "b: footer [1](#anchor) beside body ² and an external link 1,2": (
        {
            "blocks": [_para(_t("²"), _link("https://example.org", "1,2"))],
            "regions": [_lines("footer", _para(_link("#anchor", "1")))],
        },
        {"other": (4 / 5, 1.0, None)},
    ),
}


@pytest.mark.parametrize("shape", list(_L16_TREES))
def test_limit_l16_a_line_or_unit_read_without_its_marker_shaped_content(shape: str) -> None:
    """L16 (ADR 0028 §8.1, Q118; the family around L11): the smallest trees of shapes (a)
    and (b) at the ADR's scores (policy: 1 everywhere). Two of them state the reference
    rendering's scores: 1, 1, 0 for the note "Annual²" and text_f1 4/5 for the list items."""
    parts, expected = _L16_TREES[shape]
    tree = _tree(**parts)
    _pinned(tree, "L16", expected)
    rendering = _values(tree, render_reference_markdown(tree))
    if shape.startswith("a: note"):
        assert rendering == pytest.approx((1.0, 1.0, 0.0))
    if shape.startswith("a: list"):
        assert rendering == pytest.approx((4 / 5, 1.0, None))


def test_limit_l17_one_text_split_differently_written_in_the_last_split() -> None:
    """L17 (ADR 0028 §8.1, Q118): header "Annual Report" | "Annual" and footer "Annual" |
    "Report Annual" carry one text; written in the footer's split only, once: 1/2, 1/3;
    three times: 1/4, 1/3 (policy: 1, 1). Forms that write both splits score 1."""
    tree = _tree(
        blocks=[_para(_t("Zinc"))],
        regions=[
            _lines("header", _para(_t("Annual Report")), _para(_t("Annual"))),
            _lines("footer", _para(_t("Annual")), _para(_t("Report Annual"))),
        ],
    )
    _pinned(
        tree,
        "L17",
        {
            "shared=last,regions=1": (1 / 2, 1 / 3, None),
            "shared=last,regions=3": (1 / 4, 1 / 3, None),
            "other": (1.0, 1.0, None),
        },
    )


def test_limit_l17_a_line_of_the_first_split_equal_to_a_footnotes_line() -> None:
    """L17 (ADR 0028 §8.1, Q118): paragraph "Zinc" + a reference to the note "Lime"; header
    "Zinc" | "Lime"; footer "Zinc Lime". With Markdown notes at the end, in the footer's split
    only: footnote_recall 0 (policy: 1). With notes inline the tree also lies in L12, whose
    scores the ADR does not state for it; those forms are not pinned here."""
    tree = _tree(
        blocks=[_para(_t("Zinc"), _ref("n0"))],
        footnotes=[_note("n0", _t("Lime"))],
        regions=[
            _lines("header", _para(_t("Zinc")), _para(_t("Lime"))),
            _lines("footer", _para(_t("Zinc Lime"))),
        ],
    )
    _pinned(
        tree,
        "L17",
        {
            "refs=markdown,notes=end,shared=last": (1.0, 1.0, 0.0),
            "notes=inline": None,
            "other": (1.0, 1.0, 1.0),
        },
    )


def test_limit_l18_a_cell_equal_to_a_merged_value_after_its_first_copy() -> None:
    """L18 (ADR 0028 §8.1, Q118): A4 takes the value's own cells in output order, so the
    genuine cell "hold" after the merged cell's first copy is taken as the surplus copy and
    the copy's inline note is held: text_f1 3/4 (policy: 1) in the 18 forms with notes inline
    and merged cells duplicated; the other forms score 1."""
    tree = _tree(
        blocks=[
            {
                "type": "table",
                "rows": [
                    {
                        "cells": [
                            {"inlines": [_t("hold"), _ref("n0")], "rowspan": 2},
                            {"inlines": [_t("Sales")]},
                        ]
                    },
                    {"cells": [{"inlines": [_t("hold")]}]},
                ],
            }
        ],
        footnotes=[_note("n0", _t("Estimated."))],
    )
    _pinned(
        tree,
        "L18",
        {"notes=inline,merged=duplicated": (3 / 4, None, 1.0), "other": (1.0, None, 1.0)},
    )
