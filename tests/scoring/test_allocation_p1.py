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


@pytest.mark.parametrize(
    ("notes", "markdown", "today"),
    [
        (
            (("n0", "²"),),
            "Zinc²\n",
            {"text_f1": 1.0, "footnote_recall": 0.0},
        ),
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
    """L10 (version 4.6, widened after finding 9): faithful outputs held at today's values.
    The policy's values are 1, -, 1 for both: the note written inline ("Zinc²") is never
    found (Q102 needs it to fill its block), and the Markdown definition "² ²" is read, by
    A3's criterion 2, as note n0 with the label "²". A change to the limit shows here."""
    body = "Zinc" if len(notes) == 1 else "Annual"
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": body},
                        *({"type": "footnote_ref", "id": ident} for ident, _ in notes),
                    ],
                }
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": ident,
                    "blocks": [{"type": "paragraph", "inlines": [{"type": "text", "text": text}]}],
                }
                for ident, text in notes
            ],
        }
    )
    reference = build_reference(tree)
    candidate = project_markdown(markdown)
    scores = {metric: SCORERS[metric].score(reference, candidate).value for metric in today}
    assert scores == pytest.approx(today)


def test_limit_l11_a_linked_number_line_read_without_its_link() -> None:
    """L11 (finding 10 of WP2): A3's criterion 2 reads the header "Annual [1](#p1)." as
    the footer "Annual.". The faithful rendering is held at today's values, text_f1 1 and
    region_recall 2/5, in every form; the policy's values are 1, 1. A change to the limit
    shows here."""
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [{"type": "paragraph", "inlines": [{"type": "text", "text": "Zinc"}]}],
            "regions": [
                {
                    "type": "region",
                    "kind": "header",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "inlines": [
                                {"type": "text", "text": "Annual "},
                                {
                                    "type": "link",
                                    "href": "#p1",
                                    "inlines": [{"type": "text", "text": "1"}],
                                },
                                {"type": "text", "text": "."},
                            ],
                        }
                    ],
                },
                _region("footer", "Annual."),
            ],
        }
    )
    for form in FORMS:
        assert below_one(tree, render_form(tree, form)) == {"region_recall": 0.4}, form.name


@pytest.mark.xfail(strict=True, reason="open finding 11 of WP2, sent to the ADR's author")
def test_finding_11_inline_notes_cut_into_the_wrong_notes() -> None:
    """With notes inline, "Annual" + n0 "Annual" + n1 "Annual Annual" is written
    "Annual Annual Annual Annual"; A3's fewest occurrences reads it as n1 twice. The other
    trees of the finding are in the docstring of ``support.overlap_trees.in_finding_11``."""
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "Annual"},
                        {"type": "footnote_ref", "id": "n0"},
                        {"type": "footnote_ref", "id": "n1"},
                    ],
                }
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
    assert below_one(tree, render_form(tree, Form(notes="inline"))) == {}


@pytest.mark.xfail(strict=True, reason="open finding 12 of WP2, sent to the ADR's author")
def test_finding_12_a_header_block_takes_a_release_a_body_unit_needed() -> None:
    """A2' releases in output order, so the header "1 Annual Annual" written first takes a
    release that the body unit "1 Annual" + reference needed: text_f1 10/11."""
    note = [
        ("n0", "Annual"),
        ("n1", "Annual Annual"),
        ("n8", "Checked."),
    ]
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "Zinc"},
                        {"type": "footnote_ref", "id": "n0"},
                        {"type": "footnote_ref", "id": "n1"},
                    ],
                },
                {"type": "paragraph", "inlines": [{"type": "text", "text": "1 Annual Annual"}]},
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "1 Annual"},
                        {"type": "footnote_ref", "id": "n8"},
                    ],
                },
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": ident,
                    "blocks": [{"type": "paragraph", "inlines": [{"type": "text", "text": text}]}],
                }
                for ident, text in note
            ],
            "regions": [_region("header", "1 Annual Annual")],
        }
    )
    assert below_one(tree, render_form(tree, Form())) == {}


@pytest.mark.xfail(strict=True, reason="open finding 13 of WP2, held pending Q118")
def test_finding_13_a_linked_number_cell_loses_the_claim_to_a_header() -> None:
    """B2's fewer-kept order claims the header block "1" before the cell "[1](#t1)", whose
    held occurrence Q101 keeps from crediting the header: region_recall 0."""
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "table",
                    "rows": [
                        {
                            "cells": [
                                {
                                    "inlines": [
                                        {
                                            "type": "link",
                                            "href": "#t1",
                                            "inlines": [{"type": "text", "text": "1"}],
                                        }
                                    ]
                                },
                                {"inlines": [{"type": "text", "text": "Zinc"}]},
                            ]
                        }
                    ],
                }
            ],
            "regions": [_region("header", "1")],
        }
    )
    assert below_one(tree, render_form(tree, Form())) == {}
