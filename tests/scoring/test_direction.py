"""Every metric has a direction, and a failed attempt gets its worst value (question S15-Q4).

The maintainer decided S15-Q4 (a) on 2026-12-05: the registry says for each metric whether
higher or lower is better, and from that its best and its worst value; a failed or
unscorable attempt gets the worst value wherever the metric applies. The six metrics of
slice 1 are similarities, higher is better, worst 0 and best 1. The tests below register a
distance next to them (:mod:`support.directions`) to show that nothing assumes 0 is the
worst value any longer.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from docularity.adapters.contract import ScoreStatus
from docularity.runner.layout import RunLayout
from docularity.scoring.oracle import read_oracle
from docularity.scoring.records import MetricScore, ScoreRecord, failed_metric_score, read_scores
from docularity.scoring.reference import build_reference
from docularity.scoring.registry import SCORERS, Direction, score_failure, worst_value
from support.directions import DISTANCE, register
from support.factories import doc_tree
from support.pipeline import ALL_METRICS, SLICE_ONE_METRICS, make_scored_run, unscorable_behavior

# ---------------------------------------------------------------------------
# The registry
# ---------------------------------------------------------------------------


def test_a_direction_fixes_the_best_and_the_worst_value() -> None:
    """Every score is a proportion in [0, 1], so the direction says which end is which."""
    assert (Direction.HIGHER_IS_BETTER.best, Direction.HIGHER_IS_BETTER.worst) == (1.0, 0.0)
    assert (Direction.LOWER_IS_BETTER.best, Direction.LOWER_IS_BETTER.worst) == (0.0, 1.0)


@pytest.mark.parametrize("metric", SLICE_ONE_METRICS)
def test_the_metrics_of_slice_one_are_higher_is_better_from_zero_to_one(metric: str) -> None:
    scorer = SCORERS[metric]
    assert scorer.direction is Direction.HIGHER_IS_BETTER
    assert (scorer.best, scorer.worst) == (1.0, 0.0)
    assert scorer.lower_is_better is False
    assert worst_value(metric) == 0.0


def test_every_registered_metric_states_its_direction() -> None:
    for name, scorer in SCORERS.items():
        assert scorer.name == name
        assert isinstance(scorer.direction, Direction), name
        assert {scorer.best, scorer.worst} == {0.0, 1.0}, name


def test_a_registered_distance_is_lower_is_better_from_one_to_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    register(monkeypatch)
    scorer = SCORERS[DISTANCE]
    assert scorer.lower_is_better is True
    assert (scorer.best, scorer.worst) == (0.0, 1.0)
    assert worst_value(DISTANCE) == 1.0


def test_the_worst_value_of_a_metric_without_a_scorer_is_not_guessed() -> None:
    with pytest.raises(ValueError, match="unknown metric"):
        worst_value(DISTANCE)


# ---------------------------------------------------------------------------
# A failed attempt's scores
# ---------------------------------------------------------------------------


def test_a_failed_attempt_gets_each_metrics_worst_value_where_it_applies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    register(monkeypatch)
    reference = build_reference(doc_tree("doc-0"))
    scores = score_failure(("text_f1", DISTANCE, "table_cell_f1"), reference)
    assert scores["text_f1"] == MetricScore(value=0.0)
    assert scores[DISTANCE] == MetricScore(value=1.0)
    # The document has no table: the metric does not apply, whatever the outcome.
    assert scores["table_cell_f1"] == MetricScore(value=None)


def test_the_score_of_a_failure_is_the_worst_value_given() -> None:
    assert failed_metric_score(True, 1.0) == MetricScore(value=1.0)
    assert failed_metric_score(True, 0.0) == MetricScore(value=0.0)
    assert failed_metric_score(False, 1.0) == MetricScore(value=None)


def _failed(metric: str, value: float | None, status: ScoreStatus = "timeout") -> ScoreRecord:
    return ScoreRecord(
        run_id="r",
        engine="e",
        config="default",
        doc_id="d",
        repetition=0,
        status=status,
        metrics={metric: MetricScore(value=value)},
    )


def test_a_failed_attempt_scores_a_distance_at_one(monkeypatch: pytest.MonkeyPatch) -> None:
    register(monkeypatch)
    assert _failed(DISTANCE, 1.0).metrics[DISTANCE].value == 1.0
    assert _failed(DISTANCE, None).metrics[DISTANCE].value is None
    for better in (0.0, 0.5, 0.99):
        with pytest.raises(ValidationError, match=f"{DISTANCE} score other than the worst value"):
            _failed(DISTANCE, better)
    with pytest.raises(ValidationError, match="other than the worst value"):
        _failed(DISTANCE, 0.0, status="unscorable")


def test_a_failed_attempt_scores_a_similarity_at_zero() -> None:
    assert _failed("text_f1", 0.0).metrics["text_f1"].value == 0.0
    for better in (0.01, 0.5, 1.0):
        with pytest.raises(ValidationError, match="text_f1 score other than the worst value"):
            _failed("text_f1", better)


def test_a_metric_without_a_scorer_is_held_to_either_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Whichever way a metric points, its worst value is 0 or 1; a value between is no failure's.

    Before the distance is registered its name has no scorer; afterwards only 1 is its worst.
    """
    assert _failed(DISTANCE, 0.0).metrics[DISTANCE].value == 0.0
    assert _failed(DISTANCE, 1.0).metrics[DISTANCE].value == 1.0
    with pytest.raises(ValidationError, match="other than the worst value"):
        _failed(DISTANCE, 0.5)
    register(monkeypatch)
    with pytest.raises(ValidationError, match="other than the worst value"):
        _failed(DISTANCE, 0.0)


# ---------------------------------------------------------------------------
# A scored run
# ---------------------------------------------------------------------------


def test_failed_and_unscorable_attempts_of_a_run_get_the_worst_value_of_each_metric(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """shaky's alpha-doc-1 is unscorable and its alpha-doc-2 failed; the rest is faithful."""
    register(monkeypatch)
    run = make_scored_run(tmp_path, behavior=unscorable_behavior, metrics=("text_f1", DISTANCE))
    records = {(r.engine, r.doc_id): r for r in read_scores(run.layout.scores)}

    unscorable = records[("shaky", "alpha-doc-1")]
    failed = records[("shaky", "alpha-doc-2")]
    assert (unscorable.status, failed.status) == ("unscorable", "error")
    for record in (unscorable, failed):
        assert record.metrics["text_f1"].value == 0.0
        assert record.metrics[DISTANCE].value == 1.0

    faithful = records[("steady", "alpha-doc-1")]
    assert faithful.metrics["text_f1"].value == 1.0
    assert faithful.metrics[DISTANCE].value == 0.0

    oracle = read_oracle(RunLayout(run.run_dir))
    assert {record.metrics[DISTANCE].value for record in oracle} == {0.0}
