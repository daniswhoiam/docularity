"""The baseline adapters of SPEC 3.7 and their bounds."""

from __future__ import annotations

import pytest

from docularity.baselines import (
    BASELINE_ADAPTERS,
    EMPTY_MARGIN,
    FLATTENED_TABLE_CELL_F1,
    ORACLE_MARGIN,
    ORACLE_MINIMUM,
    Bound,
    baseline_bounds,
    is_baseline,
    oracle_bounds,
)
from support.directions import DISTANCE, register
from support.pipeline import SLICE_ONE_METRICS

METRICS = ("text_f1", "heading_f1", "table_cell_f1", "teds_policy")


def test_the_two_baselines_of_the_spec() -> None:
    assert BASELINE_ADAPTERS == ("empty", "raw-text")
    assert is_baseline("empty")
    assert is_baseline("raw-text")
    assert not is_baseline("steady")
    assert baseline_bounds("steady", METRICS) == ()


def test_empty_must_score_at_most_one_hundredth_on_every_metric() -> None:
    """SPEC 3.7: "all metrics <= 0.01": within 0.01 of the worst value, which is 0 for each."""
    assert EMPTY_MARGIN == 0.01
    assert baseline_bounds("empty", METRICS) == tuple(
        Bound(metric=metric, kind="at most", limit=0.01) for metric in METRICS
    )
    assert baseline_bounds("empty", ("text_f1",)) == (
        Bound(metric="text_f1", kind="at most", limit=0.01),
    )


def test_the_oracle_must_score_at_least_0_99_on_every_metric() -> None:
    """Decision D3: within 0.01 of the best value, which is 1 for each metric of slice 1."""
    assert (ORACLE_MARGIN, ORACLE_MINIMUM) == (0.01, 0.99)
    assert oracle_bounds(SLICE_ONE_METRICS) == tuple(
        Bound(metric=metric, kind="at least", limit=0.99) for metric in SLICE_ONE_METRICS
    )


def test_the_bounds_on_a_distance_are_read_in_its_direction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """S15-Q4: the same rules, the other way round. The floor is at least 0.99 and the ceiling
    at most 0.01; raw-text names its metrics and is bounded on no other."""
    register(monkeypatch)
    assert baseline_bounds("empty", ("text_f1", DISTANCE)) == (
        Bound(metric="text_f1", kind="at most", limit=0.01),
        Bound(metric=DISTANCE, kind="at least", limit=0.99),
    )
    assert oracle_bounds((DISTANCE, "text_f1")) == (
        Bound(metric=DISTANCE, kind="at most", limit=0.01),
        Bound(metric="text_f1", kind="at least", limit=0.99),
    )
    assert baseline_bounds("raw-text", (DISTANCE,)) == ()
    (floor,) = baseline_bounds("empty", (DISTANCE,))
    assert [floor.holds(value) for value in (1.0, 0.99, 0.98)] == [True, True, False]
    (ceiling,) = oracle_bounds((DISTANCE,))
    assert [ceiling.holds(value) for value in (0.0, 0.01, 0.02)] == [True, True, False]


def test_a_metric_without_a_scorer_has_no_bound() -> None:
    """Its direction is unknown, so no bound can be stated; V5 fails a run that names it."""
    assert baseline_bounds("empty", ("text_f1", DISTANCE)) == (
        Bound(metric="text_f1", kind="at most", limit=0.01),
    )
    assert oracle_bounds((DISTANCE,)) == ()


def test_raw_text_bounds() -> None:
    """SPEC 3.7: text_f1 >= 0.9; heading_f1 <= 0.1; table_cell_f1 <= the flattened-text value."""
    assert baseline_bounds("raw-text", METRICS) == (
        Bound(metric="text_f1", kind="at least", limit=0.9),
        Bound(metric="heading_f1", kind="at most", limit=0.1),
        Bound(metric="table_cell_f1", kind="at most", limit=FLATTENED_TABLE_CELL_F1),
    )
    assert FLATTENED_TABLE_CELL_F1 == 0.0
    # Bounds follow the run's metrics and their order; teds_policy has no bound.
    assert baseline_bounds("raw-text", ("teds_policy", "heading_f1")) == (
        Bound(metric="heading_f1", kind="at most", limit=0.1),
    )


def test_a_bound_holds_at_its_limit() -> None:
    at_most = Bound(metric="m", kind="at most", limit=0.01)
    assert at_most.holds(0.0)
    assert at_most.holds(0.01)
    assert not at_most.holds(0.0100001)
    at_least = Bound(metric="m", kind="at least", limit=0.9)
    assert at_least.holds(1.0)
    assert at_least.holds(0.9)
    assert not at_least.holds(0.8999999)


def test_the_bounds_of_the_field_standard_metrics() -> None:
    """Question S15-Q8, decided (a) on 2026-12-05."""
    field = ("ned", "teds", "teds_s", "grits_con", "grits_top")
    tables = field[1:]
    # empty: at the worst value of every metric, which is 1 for the distance.
    assert baseline_bounds("empty", field) == (
        Bound(metric="ned", kind="at least", limit=0.99),
        *(Bound(metric=metric, kind="at most", limit=0.01) for metric in tables),
    )
    # raw-text: no table, so every reference table is without a partner; no bound on ned.
    assert baseline_bounds("raw-text", field) == tuple(
        Bound(metric=metric, kind="at most", limit=0.01) for metric in tables
    )
    # The oracle: at the best value of every metric.
    assert oracle_bounds(field) == (
        Bound(metric="ned", kind="at most", limit=0.01),
        *(Bound(metric=metric, kind="at least", limit=0.99) for metric in tables),
    )
