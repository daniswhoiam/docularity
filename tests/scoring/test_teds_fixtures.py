"""The fixtures of ``teds`` and ``teds_s``, run before the two metrics are registered (ADR 0039).

They live in ``tests/fixtures/scorers-unregistered/`` in the format of
``tests/fixtures/scorers/`` (see the README there). This test runs them with the metric
modules for ``teds`` and ``teds_s`` and with the registry for every other metric a case
names. A ``teds`` or ``teds_s`` value is the mean of the document's per-table values.
At registration the files move to ``tests/fixtures/scorers/teds/`` and this test goes.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docularity.scoring import fixtures as fx
from docularity.scoring.candidate import project_markdown
from docularity.scoring.metrics import teds, teds_s
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_reference
from docularity.scoring.registry import SCORERS
from docularity.scoring.teds_reading import written_tables

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "scorers-unregistered"
UNREGISTERED = {teds.NAME: teds, teds_s.NAME: teds_s}

_FIXTURES = fx.load_fixtures(ROOT)
_CASES = [
    (fixture, case, metric)
    for fixture in _FIXTURES
    for case in fixture.content.cases
    for metric in case.expect
]


def _within(name: str, actual: float | None, bounds: tuple[float, float] | None) -> list[str]:
    if bounds is None:
        return []
    if actual is None or not bounds[0] <= actual <= bounds[1]:
        return [f"{name} = {actual!r} is outside {list(bounds)}"]
    return []


def _problems(score: MetricScore, expectation: fx.Expectation) -> list[str]:
    if not expectation.applicable:
        return [] if not score.applicable else [f"expected not applicable, got {score.value!r}"]
    if not score.applicable:
        return ["not applicable"]
    return [
        *_within("value", score.value, expectation.value),
        *_within("precision", score.precision, expectation.precision),
        *_within("recall", score.recall, expectation.recall),
    ]


@pytest.mark.parametrize(
    ("fixture", "case", "metric"),
    _CASES,
    ids=[f"{fixture.name}/{case.id}[{metric}]" for fixture, case, metric in _CASES],
)
def test_fixture_expectation_holds(
    fixture: fx.LoadedFixture, case: fx.FixtureCase, metric: str
) -> None:
    tree = fixture.content.tree
    reference = build_reference(tree)
    candidate = project_markdown(case.output)
    module = UNREGISTERED.get(metric)
    if module is None:
        score = SCORERS[metric].score(reference, candidate)
    else:
        values = module.score(reference.tables, written_tables(tree), candidate.tables)
        score = MetricScore(value=None if values is None else values.mean)
    assert not _problems(score, case.expect[metric])


def test_the_fixtures_cover_every_kind_for_both_metrics() -> None:
    for metric in UNREGISTERED:
        kinds = {
            case.kind
            for fixture in _FIXTURES
            for case in fixture.content.cases
            if (expectation := case.expect.get(metric)) is not None
            and expectation.applicable
            and not (case.kind == "known-bad" and expectation.expects_one)
        }
        assert kinds == {"perfect", "equivalence", "known-bad"}, metric


def test_no_fixture_here_names_a_registered_teds() -> None:
    """Once ``teds`` is registered these files belong in tests/fixtures/scorers/."""
    assert not set(UNREGISTERED) & set(SCORERS)
