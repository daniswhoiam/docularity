"""Regressions from the independent review of the 1.2.0 rework.

One test (or a few) per repair. Cost tests compare the scorer with the
projection of the same output on the same machine, so that they hold on any
machine and fail on the cost they guard against.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.metrics import text_f1
from docularity.scoring.reference import build_reference, build_table_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import SCORERS
from docularity.scoring.tables import _Fitter, align, fit  # pyright: ignore[reportPrivateUsage]
from support.tables import html_table
from support.trees import doc_trees


def text(value: str) -> dict[str, object]:
    return {"type": "text", "text": value}


def paragraph(value: str) -> dict[str, object]:
    return {"type": "paragraph", "inlines": [text(value)]}


def ref(identifier: str) -> dict[str, object]:
    return {"type": "footnote_ref", "id": identifier}


def note(identifier: str, value: str) -> dict[str, object]:
    return {"type": "footnote", "id": identifier, "blocks": [paragraph(value)]}


def tree(*blocks: dict[str, object], **parts: object) -> DocTree:
    return DocTree.model_validate({"schema_version": "1", "blocks": list(blocks), **parts})


def seconds(work: Callable[[], object]) -> float:
    """The faster of two runs, to keep scheduling noise out of a ratio."""
    best = float("inf")
    for _ in range(2):
        started = time.process_time()
        work()
        best = min(best, time.process_time() - started)
    return best


# ---------------------------------------------------------------------------
# The fitting ranks the shape of a form above repeated cells
# ---------------------------------------------------------------------------

#: A ground-truth table whose first row holds only two references and whose
#: second row starts a merged "12". The reference rendering writes the markers
#: as <sup>1</sup><sup>2</sup>, which kept in place read "12": dropping the soft
#: row then pairs the markers with the merged cell's anchor and the real "12"
#: with a covered position, as many matched cells and one repeated more. Found
#: by the property of SPEC 3.6 under fresh randomness (teds_policy 2/3).
_MARKERS_ABOVE_A_MERGED_VALUE = tree(
    {
        "type": "table",
        "rows": [
            {"cells": [{"inlines": [ref("fn1"), ref("fn2")]}, {"inlines": []}]},
            {"cells": [{"inlines": [text("12")], "rowspan": 2}, {"inlines": [ref("fn3")]}]},
            {"cells": [{"inlines": []}]},
        ],
    },
    footnotes=[note("fn1", "eins"), note("fn2", "Anhang "), note("fn3", " ")],
)


def test_markers_that_spell_a_merged_value_do_not_shift_the_table() -> None:
    document = _MARKERS_ABOVE_A_MERGED_VALUE
    markdown = render_reference_markdown(document)
    assert "<sup>1</sup><sup>2</sup>" in markdown
    reference, candidate = build_reference(document), project_markdown(markdown)
    for name, scorer in SCORERS.items():
        result = scorer.score(reference, candidate)
        assert result.value in (None, 1.0), (name, result)
    pair = fit(reference.tables.tables[0], candidate.tables[0], markers_possible=True)
    assert (pair.tally.matched, pair.tally.wrong, pair.tally.repeated) == (1, 0, 0)
    assert pair.output.n_rows == pair.reference.n_rows == 3


# ---------------------------------------------------------------------------
# Fitting a direction without options takes no search
# ---------------------------------------------------------------------------

_values = st.sampled_from(["", "", "a", "b", "a b", "<sup>1</sup>", "x<sup>2</sup>"])


@settings(max_examples=300, deadline=None)
@given(doc_trees(), st.lists(st.lists(_values, min_size=1, max_size=4), min_size=1, max_size=5))
def test_the_short_ways_of_fitting_find_what_alternating_finds(
    tree: DocTree, rows: list[list[str]]
) -> None:
    """Where at most one direction has lines that may be left out or kept, fit()
    fits that direction once instead of alternating from two starts; the best
    rank must be the one alternating finds."""
    reference = build_table_reference(tree)
    markers_possible = reference.n_footnotes > 0
    outputs = project_markdown(
        render_reference_markdown(tree)
        + "\n"
        + html_table(*("".join(f"<td>{value}</td>" for value in row) for row in rows))
    ).tables
    for grid in reference.tables:
        for layout in outputs:
            fitter = _Fitter(grid, layout, markers_possible=markers_possible)
            alternating = max(
                fitter.ascend(rows_first=rows_first, keep_optional=keep_optional)[0]
                for rows_first in (True, False)
                for keep_optional in (False, True)
            )
            pair = fit(grid, layout, markers_possible=markers_possible)
            if layout.extended_to(grid.n_rows) is None:
                assert (pair.tally.matched, -pair.tally.wrong) == alternating[:2]
            else:
                assert (pair.tally.matched, -pair.tally.wrong) >= alternating[:2]


def test_many_small_tables_against_ten_tables_cost_about_what_projecting_them_costs() -> None:
    """2,000 one-cell output tables against ten 3 x 3 ground-truth tables: every
    pair used to be fitted four times over, alternating directions that had no
    options (about twelve times the projection; now under two)."""

    def small(number: int) -> dict[str, object]:
        rows = [
            {"cells": [{"inlines": [text(f"t{number}_{row}{col}")]} for col in range(3)]}
            for row in range(3)
        ]
        return {"type": "table", "rows": rows}

    document = tree(*(small(number) for number in range(10)))
    reference = build_reference(document).tables
    markdown = "".join(f"<table><tr><td>t{k % 10}_00</td></tr></table>\n" for k in range(2000))
    projecting = seconds(lambda: project_markdown(markdown))
    candidate = project_markdown(markdown)
    # align() itself: the metrics share its result through a cache.
    scoring = seconds(lambda: align(reference.tables, candidate.tables, markers_possible=False))
    assert scoring < 5.0 * max(projecting, 0.05), (projecting, scoring)


# ---------------------------------------------------------------------------
# Step (d) of text_f1 (step (c) in the reviewed rework) reads running text only
# ---------------------------------------------------------------------------


@settings(max_examples=300, deadline=None)
@given(st.text(st.sampled_from("ab1.,\u00b9\u00b2\u0301"), min_size=1, max_size=10), st.data())
def test_the_running_tokens_of_a_reading_are_those_read_gives(
    raw: str, data: st.DataObject
) -> None:
    markdown = "".join(f"<sup>{char}</sup>" if char == "1" else char for char in raw)
    for piece in project_markdown(markdown).text:
        if not piece.n_markers:
            continue
        count = piece.n_markers
        mask = tuple(data.draw(st.lists(st.booleans(), min_size=count, max_size=count)))
        running = text_f1._running(piece, mask)  # pyright: ignore[reportPrivateUsage]
        assert running == piece.read(mask)[0]
