"""The reviewer-written fixture sets, held by the suite.

``tests/fixtures/scorer-review/`` holds the cases independent reviewers derived by
hand, kept apart from the agreed fixtures that ``docularity verify`` runs (V5).
Until now only a script ran them (``run_review_fixtures.py``), so a change that
broke one would have passed the suite. This test runs every set and holds each to
exactly its known state:

- every expectation is met, except the cases listed here with the decision that
  leaves each unmet;
- a listed case that the scorers now meet fails the test too, so the list cannot
  outlive its reason.

``wp1/text_f1`` is not run: its 185 cases were written for a ``text_f1`` that still
held headers, footers and footnotes. The same trees and outputs, re-derived for
policy 0.2, are the 185 cases of ``wp2/text-f1-reviewer`` (the set's README).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docularity.scoring.fixtures import load_fixture, run_fixture

REVIEW = Path(__file__).resolve().parents[1] / "fixtures" / "scorer-review"

#: Reviewer cases the scorers do not meet, each with the decision that leaves it so
#: (``docs/slices/s1-remainder-questions.md``). Keys: set, file, case, metric.
NOT_MET: dict[tuple[str, str, str, str], str] = {
    (
        "wp1/heading_f1",
        "reviewer3-heading-markers.yaml",
        "bad-four-superscript-digits",
        "heading_f1",
    ): "Q76 (c): a long run of superscript digits is cut into marker-sized pieces",
    (
        "wp1/table_cell_f1",
        "reviewer3-soft-lines.yaml",
        "reference-only-table-note-inline",
        "table_cell_f1",
    ): "Q77 (a), decided and to be built after the slice (ADR 0030, section 6)",
    (
        "wp1/teds_policy",
        "reviewer3-soft-and-reference-tables.yaml",
        "eq-reference-table-notes-inline",
        "teds_policy",
    ): "Q77 (a), decided and to be built after the slice (ADR 0030, section 6)",
    (
        "wp1/teds_policy",
        "reviewer3-marker-cells.yaml",
        "eq-marker-own-column",
        "teds_policy",
    ): "Q78, deferred: a column that holds only markers is structure",
}

#: Each set with the number of expectations it holds, so that a set that is no longer
#: found, or that lost files, fails here and does not pass by being empty.
SETS: dict[str, int] = {
    "wp1/heading_f1": 100,
    "wp1/table_cell_f1": 93,
    "wp1/teds_policy": 110,
    "wp2/recall-reviewer": 504,
    "wp2/text-f1-reviewer": 720,
}


def _unmet(name: str) -> tuple[int, set[tuple[str, str, str, str]]]:
    """How many expectations the set holds, and which of them the scorers do not meet."""
    total = 0
    unmet: set[tuple[str, str, str, str]] = set()
    for path in sorted((REVIEW / name).rglob("*.yaml")):
        for result in run_fixture(load_fixture(path, path.parent)):
            total += 1
            if not result.passed:
                unmet.add((name, path.name, result.case, result.metric))
    return total, unmet


@pytest.mark.parametrize("name", sorted(SETS))
def test_a_reviewer_set_is_met_except_for_the_listed_cases(name: str) -> None:
    total, unmet = _unmet(name)
    assert total == SETS[name]
    listed = {key for key in NOT_MET if key[0] == name}
    assert unmet - listed == set(), "reviewer cases the scorers no longer meet"
    assert listed - unmet == set(), "listed as not met, but met: take them off the list"


def test_every_listed_case_belongs_to_a_set_that_is_run() -> None:
    assert {key[0] for key in NOT_MET} <= set(SETS)


def test_the_superseded_set_is_the_only_one_left_out() -> None:
    """Every directory that holds reviewer cases is run above, except ``wp1/text_f1``."""
    sets = {"/".join(path.relative_to(REVIEW).parts[:2]) for path in REVIEW.rglob("*.yaml")}
    assert sets == {*SETS, "wp1/text_f1"}
