"""Properties every metric must have on whole documents (SPEC 3.6).

The trees come from a deliberately hostile generator: syntax characters, odd
whitespace, combining marks, marker-shaped links, merged cells, footnotes in
headings and cells.
"""

from __future__ import annotations

import pytest
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree, Heading, Table
from docularity.scoring.candidate import project_markdown
from docularity.scoring.cell_readings import MAX_ELEMENTS_ONE_BY_ONE, marker_elements
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import SCORERS, Family
from support.forms import Form
from support.overlap_trees import in_a_p1_limit, in_limit_l16
from support.tables import document, paragraph, pipe_table, table
from support.trees import doc_trees

METRICS = tuple(SCORERS)


def scores(tree: DocTree, markdown: str) -> dict[str, MetricScore]:
    reference = build_reference(tree)
    candidate = project_markdown(markdown)
    return {name: scorer.score(reference, candidate) for name, scorer in SCORERS.items()}


def test_all_six_metrics_of_slice_1_are_registered() -> None:
    """SPEC 3.5's four, and the two recall metrics of policy 0.2 section 2.1 (ADR 0028): the
    docularity family, registered first."""
    assert tuple(name for name in METRICS if SCORERS[name].family is Family.DOCULARITY) == (
        "text_f1",
        "region_recall",
        "footnote_recall",
        "heading_f1",
        "table_cell_f1",
        "teds_policy",
    )
    assert METRICS[:6] == (
        "text_f1",
        "region_recall",
        "footnote_recall",
        "heading_f1",
        "table_cell_f1",
        "teds_policy",
    )


def test_the_field_standard_metrics_of_slice_1_5_are_registered_after_them() -> None:
    """ADR 0038 to 0040: every property below holds for them too, in each one's direction."""
    assert METRICS[6:] == ("ned", "teds", "teds_s", "grits_con", "grits_top")


#: The metrics whose reading of a cell tries every subset of marker-shaped elements only up
#: to three of them (question S15-Q16, deferred; ADR 0039, ADR 0040).
_READ_CELLS_IN_READINGS = ("teds", "grits_con")


def beyond_the_readings(tree: DocTree, markdown: str) -> bool:
    """The stated limit S15-Q16: in a document with footnotes, an output cell holds more than
    three marker-shaped elements. Only all kept and all set apart are tried there, and a cell
    that mixes markers with marker-shaped content can be read in neither."""
    return len(tree.footnotes) > 0 and any(
        len(marker_elements(cell.text)) > MAX_ELEMENTS_ONE_BY_ONE
        for layout in project_markdown(markdown).tables
        for cell in layout.cells
    )


def _tree(payload: dict[str, object]) -> DocTree:
    return DocTree.model_validate({"schema_version": "1", **payload})


def _text(value: str) -> dict[str, object]:
    return {"type": "text", "text": value}


#: Counterexamples found while reworking the scorers after the second review
#: (exploring with fresh randomness), each a valid tree whose reference rendering
#: did not score 1.0 at some point.
_COUNTEREXAMPLES = [
    # Two headings with the same tokens, one with a trailing space in its text.
    _tree(
        {
            "blocks": [
                {"type": "heading", "level": 1, "inlines": [_text("0")]},
                {"type": "heading", "level": 1, "inlines": [_text("0"), _text(" ")]},
            ]
        }
    ),
    # An empty ordered list item under a list item: rendered as "1. " it could not
    # interrupt the paragraph above and was read as more of it.
    _tree(
        {
            "blocks": [
                {
                    "type": "list",
                    "ordered": False,
                    "items": [
                        {
                            "inlines": [_text("Seite")],
                            "sublists": [
                                {
                                    "type": "list",
                                    "ordered": True,
                                    "items": [{"inlines": [_text(" ")]}],
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    ),
    # A table that holds only a footnote reference is not a table; the output
    # table that shows its marker must not count against teds_policy.
    _tree(
        {
            "blocks": [
                {
                    "type": "table",
                    "rows": [{"cells": [{"inlines": [{"type": "footnote_ref", "id": "fn1"}]}]}],
                },
                {
                    "type": "table",
                    "rows": [{"cells": [{"inlines": []}, {"inlines": [_text("x")]}]}],
                },
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": "fn1",
                    "blocks": [{"type": "paragraph", "inlines": [_text(" und ")]}],
                }
            ],
        }
    ),
    # Found by the independent review of 1.2.0: a soft row whose markers
    # <sup>1</sup><sup>2</sup>, kept, read "12" above a merged "12". The fitting
    # ranked the form that drops the soft row (one repeated cell more, one row
    # off) first, and teds_policy scored that form 2/3.
    _tree(
        {
            "blocks": [
                {
                    "type": "table",
                    "rows": [
                        {
                            "cells": [
                                {
                                    "inlines": [
                                        {"type": "footnote_ref", "id": "fn1"},
                                        {"type": "footnote_ref", "id": "fn2"},
                                    ]
                                },
                                {"inlines": []},
                            ]
                        },
                        {
                            "cells": [
                                {"inlines": [_text("12")], "rowspan": 2},
                                {"inlines": [{"type": "footnote_ref", "id": "fn3"}]},
                            ]
                        },
                        {"cells": [{"inlines": []}]},
                    ],
                }
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": identifier,
                    "blocks": [{"type": "paragraph", "inlines": [_text(value)]}],
                }
                for identifier, value in (("fn1", "eins"), ("fn2", "Anhang "), ("fn3", " "))
            ],
        }
    ),
]


@settings(max_examples=300, deadline=None)
@given(doc_trees())
@example(_COUNTEREXAMPLES[0])
@example(_COUNTEREXAMPLES[1])
@example(_COUNTEREXAMPLES[2])
@example(_COUNTEREXAMPLES[3])
def test_a_trees_own_reference_rendering_scores_one_on_every_metric(tree: DocTree) -> None:
    """ADR 0028 P1 on the reference rendering, outside exactly the named limits of section
    8 (version 4.8, Q118), through :func:`support.overlap_trees.in_a_p1_limit`.

    "One" is each metric's best value (S15-Q4): 1.0 for a similarity, 0.0 for ``ned``. The
    two metrics that read cells in readings are held to it outside their stated limit
    (S15-Q16), where they stay in [0, 1]; a metric scored per table is at its best value for
    every table, with no output table left without a partner."""
    if in_a_p1_limit(tree, Form()) is not None:
        return
    markdown = render_reference_markdown(tree)
    beyond = beyond_the_readings(tree, markdown)
    for name, result in scores(tree, markdown).items():
        if result.value is None:
            continue
        if beyond and name in _READ_CELLS_IN_READINGS:
            assert 0.0 <= result.value <= 1.0, (name, markdown, result)
            continue
        best = SCORERS[name].best
        assert result.value == best, (name, markdown, result)
        assert result.precision in (None, 1.0), (name, markdown, result)
        assert result.recall in (None, 1.0), (name, markdown, result)
        if SCORERS[name].per_table:
            assert result.per_table is not None
            assert set(result.per_table) == {best}, (name, markdown, result)
            assert result.counts["unpaired_output_tables"] == 0, (name, markdown, result)


@settings(max_examples=200, deadline=None)
@given(doc_trees())
def test_whether_a_metric_applies_is_decided_by_the_ground_truth_alone(tree: DocTree) -> None:
    reference = build_reference(tree)
    rendering = render_reference_markdown(tree)
    for output in ("", "# x\n\n| a |\n|---|\n| b |\n", rendering):
        for name, result in scores(tree, output).items():
            assert (result.value is not None) == SCORERS[name].applies(reference), (name, output)


@settings(max_examples=200, deadline=None)
@given(doc_trees())
def test_empty_output_scores_zero_on_every_metric_that_applies(tree: DocTree) -> None:
    """ "Zero" is each metric's worst value (S15-Q4): 0.0 for a similarity, 1.0 for ``ned``,
    and for a metric scored per table the worst value for every reference table."""
    for name, result in scores(tree, "").items():
        worst = SCORERS[name].worst
        assert result.value in (None, worst), name
        if result.per_table is not None:
            assert set(result.per_table) == {worst}, name


@settings(max_examples=200, deadline=None)
@given(doc_trees())
def test_scores_stay_in_the_unit_interval_whatever_the_output(tree: DocTree) -> None:
    other = "# Fremd\n\n" + pipe_table(["x", "y"], ["z", ""]) + "\nText[^1]\n\n[^1]: Anm.\n"
    for output in (other, render_reference_markdown(tree) + "\n" + other):
        for name, result in scores(tree, output).items():
            for number in (result.value, result.precision, result.recall):
                assert number is None or 0.0 <= number <= 1.0, (name, output)


@settings(max_examples=150, deadline=None)
@given(doc_trees(), st.data())
def test_dropping_a_block_never_raises_recall_and_lowers_its_own_metric(
    tree: DocTree, data: st.DataObject
) -> None:
    """Deleting content never increases recall (SPEC 3.6), here for whole blocks.

    Outside the named limit L16 of ADR 0028 section 8.1 (Q118), which holds L10, L11, L14
    and L15: there a line or unit is read without its marker-shaped content as another line,
    so dropping that other line can raise recall. L15's smallest tree, body "0[1](#anchor)"
    beside header "0", raises text_f1 recall from 1/4 to 1 when the header is dropped."""
    if in_limit_l16(tree, Form()):
        return
    rendering = render_reference_markdown(tree)
    full = scores(tree, rendering)
    chunks = rendering.strip("\n").split("\n\n")
    assume(len(chunks) > 1)
    index = data.draw(st.integers(0, len(chunks) - 1))
    without = "\n\n".join(chunk for position, chunk in enumerate(chunks) if position != index)
    for name, result in scores(tree, without).items():
        before = full[name]
        if before.value is None:
            assert result.value is None
            continue
        if before.recall is not None:
            assert result.recall is not None
            assert result.recall <= before.recall, (name, chunks[index])
        assert result.value is not None
        assert result.value <= 1.0


@settings(max_examples=150, deadline=None)
@given(doc_trees(with_regions=False))
def test_appending_foreign_content_never_raises_precision_and_keeps_recall(tree: DocTree) -> None:
    """Adding content never increases precision (SPEC 3.6): a heading, a table and
    text the document does not have, appended after a faithful output."""
    reference = build_reference(tree)
    assume("zzqx" not in reference.text.tokens)
    foreign = "\n\n# zzqx zzqx\n\n" + pipe_table(["zzqx", "zzqx"], ["zzqx", "zzqx"]) + "\nzzqx\n"
    faithful = render_reference_markdown(tree)
    before = scores(tree, faithful)
    for name, result in scores(tree, faithful + foreign).items():
        if result.value is None:
            continue
        was = before[name]
        assert was.value is not None
        if SCORERS[name].per_table:
            # A field-standard table metric (S15-Q6): the foreign table shares nothing with
            # a reference table, so it stays without a partner, is counted and costs nothing.
            assert result.per_table == was.per_table, name
            assert (
                result.counts["unpaired_output_tables"] == was.counts["unpaired_output_tables"] + 1
            ), name
            continue
        if SCORERS[name].lower_is_better:
            # A distance: the foreign text makes the output longer and farther away.
            assert result.value > was.value or was.value == 1.0, name
            continue
        if name in ("region_recall", "footnote_recall"):
            # recall-only metrics of policy 0.2 (ADR 0028): foreign content keeps the recall
            # (the faithful value, which a limit of ADR 0028 section 8 may hold below 1.0)
            assert result.value == before[name].value, name
            continue
        # compared with the faithful output's own scores, which a limit of ADR 0028 section 8
        # may hold below 1.0 (P1); elsewhere they are 1.0
        if result.precision is not None:
            assert was.precision is not None
            assert result.precision < was.precision or was.precision == 0.0, name
            assert result.recall == was.recall, name
        assert result.value < was.value or was.value == 0.0, name


@settings(max_examples=150, deadline=None)
@given(doc_trees(), st.data())
def test_shifting_every_heading_by_the_same_number_of_levels_changes_nothing(
    tree: DocTree, data: st.DataObject
) -> None:
    levels = [block.level for block in tree.blocks if isinstance(block, Heading)]
    if not levels:
        return
    shifts = [
        shift
        for shift in range(-5, 6)
        if shift and min(levels) + shift >= 1 and max(levels) + shift <= 6
    ]
    if not shifts:
        return
    shift = data.draw(st.sampled_from(shifts))
    shifted = tree.model_copy(
        update={
            "blocks": tuple(
                block.model_copy(update={"level": block.level + shift})
                if isinstance(block, Heading)
                else block
                for block in tree.blocks
            )
        }
    )
    result = scores(tree, render_reference_markdown(shifted))["heading_f1"]
    assert result.value in (None, 1.0)


@settings(max_examples=150, deadline=None)
@given(doc_trees(with_footnotes=False))
def test_a_document_without_its_tables_scores_zero_on_the_table_metrics(tree: DocTree) -> None:
    others = tuple(block for block in tree.blocks if not isinstance(block, Table))
    if len(others) == len(tree.blocks):
        return
    filler = document(paragraph("x")).blocks
    stripped = tree.model_copy(update={"blocks": others or filler})
    result = scores(tree, render_reference_markdown(stripped))
    assert result["table_cell_f1"].value in (None, 0.0)
    assert result["teds_policy"].value in (None, 0.0)
    for name in ("teds", "teds_s", "grits_con", "grits_top"):
        # Every reference table is without a partner and scores 0.
        assert result[name].value in (None, 0.0), name
        if result[name].per_table is not None:
            assert set(result[name].per_table or ()) == {0.0}, name


# ---------------------------------------------------------------------------
# Position-preserving edits to one table
# ---------------------------------------------------------------------------
#
# ``table_cell_f1`` compares positions as they are, so the two monotonicity
# properties hold for edits that leave every other cell where it was. They
# cannot hold for all edits: deleting a spurious row moves the rows below it
# back to where they belong.

GRID = [["a", "b", "c"], ["d", "e", "f"], ["g", "h", "i"]]
GRID_TREE = document(table(*GRID))
_positions = st.tuples(st.integers(0, 2), st.integers(0, 2))


def _with(changes: dict[tuple[int, int], str]) -> str:
    rows = [
        [changes.get((row, col), value) for col, value in enumerate(line)]
        for row, line in enumerate(GRID)
    ]
    return pipe_table(*rows)


@settings(max_examples=200, deadline=None)
@given(st.dictionaries(_positions, st.sampled_from(["x", "y", "a", "e"]), max_size=4), st.data())
def test_emptying_a_cell_never_raises_recall(
    changes: dict[tuple[int, int], str], data: st.DataObject
) -> None:
    before = scores(GRID_TREE, _with(changes))["table_cell_f1"]
    position = data.draw(_positions)
    emptied = {**changes, position: ""}
    # Keep every row and column in place: only one cell of the row and of the
    # column is emptied, and the grid is 3 x 3.
    assume(all(value for key, value in emptied.items() if key != position))
    after = scores(GRID_TREE, _with(emptied))["table_cell_f1"]
    assert after.recall is not None
    assert before.recall is not None
    assert after.recall <= before.recall


@settings(max_examples=200, deadline=None)
@given(st.dictionaries(_positions, st.sampled_from(["x", "y", "a", "e"]), max_size=4), st.data())
def test_writing_foreign_text_into_a_cell_never_raises_precision(
    changes: dict[tuple[int, int], str], data: st.DataObject
) -> None:
    before = scores(GRID_TREE, _with(changes))["table_cell_f1"]
    position = data.draw(_positions)
    after = scores(GRID_TREE, _with({**changes, position: "zzfremd"}))["table_cell_f1"]
    assert after.precision is not None
    assert before.precision is not None
    assert after.precision <= before.precision


def test_why_the_properties_need_positions_to_stay_put() -> None:
    """Recorded on purpose: with fixed positions, removing a spurious row helps."""
    tree = document(table(["a", "b"], ["c", "d"]))
    spurious = scores(tree, pipe_table(["x", "y"], ["a", "b"], ["c", "d"]))["table_cell_f1"]
    assert spurious.recall == 0.0
    removed = scores(tree, pipe_table(["a", "b"], ["c", "d"]))["table_cell_f1"]
    assert removed.recall == 1.0
    # The edit distance sees the same output as mostly right.
    assert scores(tree, pipe_table(["x", "y"], ["a", "b"], ["c", "d"]))[
        "teds_policy"
    ].value == pytest.approx(1 - 3 / 10)
