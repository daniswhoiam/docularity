"""The baseline adapters of SPEC 3.7 and their bounds."""

from __future__ import annotations

from docularity.baselines import (
    BASELINE_ADAPTERS,
    FLATTENED_TABLE_CELL_F1,
    Bound,
    baseline_bounds,
    is_baseline,
)

METRICS = ("text_f1", "heading_f1", "table_cell_f1", "teds_policy")


def test_the_two_baselines_of_the_spec() -> None:
    assert BASELINE_ADAPTERS == ("empty", "raw-text")
    assert is_baseline("empty")
    assert is_baseline("raw-text")
    assert not is_baseline("steady")
    assert baseline_bounds("steady", METRICS) == ()


def test_empty_must_score_at_most_one_hundredth_on_every_metric() -> None:
    """SPEC 3.7: "all metrics <= 0.01"."""
    assert baseline_bounds("empty", METRICS) == tuple(
        Bound(metric=metric, kind="at most", limit=0.01) for metric in METRICS
    )
    assert baseline_bounds("empty", ("text_f1",)) == (
        Bound(metric="text_f1", kind="at most", limit=0.01),
    )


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
