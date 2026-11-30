"""Aggregation: per document, then per category, then overall (SPEC 3.5)."""

from __future__ import annotations

import pytest

from docularity.adapters.contract import AttemptStatus
from docularity.scoring.aggregate import (
    AggregationError,
    DocRef,
    EngineKey,
    aggregate,
    document_scores,
    expected_keys,
)
from docularity.scoring.records import MetricScore, ScoreRecord

DOCS = (DocRef("a", "prose"), DocRef("b", "prose"), DocRef("c", "tables"))
ENGINE = EngineKey("one", "default")
OTHER = EngineKey("two", "default")


def record(
    doc_id: str,
    value: float | None,
    *,
    engine: EngineKey = ENGINE,
    repetition: int = 0,
    status: AttemptStatus = "ok",
    metric: str = "m",
) -> ScoreRecord:
    return ScoreRecord(
        run_id="run",
        engine=engine.engine,
        config=engine.config,
        doc_id=doc_id,
        repetition=repetition,
        status=status,
        metrics={metric: MetricScore(value=value)},
    )


def test_expected_keys_are_engines_times_documents_times_repetitions() -> None:
    keys = expected_keys(DOCS, (ENGINE, OTHER), 2)
    assert len(keys) == 2 * 3 * 2
    assert len(set(keys)) == len(keys)
    assert keys[0] == ("one", "default", "a", 0)
    assert keys[-1] == ("two", "default", "c", 1)


def test_overall_is_the_mean_over_documents_not_over_categories() -> None:
    scores = [record("a", 1.0), record("b", 1.0), record("c", 0.0)]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    assert result.overall.metrics["m"].mean == pytest.approx(2 / 3)  # not (1.0 + 0.0) / 2
    assert result.by_category["prose"].metrics["m"].mean == 1.0
    assert result.by_category["tables"].metrics["m"].mean == 0.0
    assert result.overall.n_docs == 3
    assert result.by_category["prose"].n_docs == 2


def test_failed_attempts_score_zero_and_stay_in_the_mean() -> None:
    scores = [
        record("a", 1.0),
        record("b", 0.0, status="timeout"),
        record("c", 0.0, status="error"),
    ]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    assert result.overall.metrics["m"].mean == pytest.approx(1 / 3)
    assert result.overall.metrics["m"].n_docs == 3
    assert (result.overall.n_attempts, result.overall.n_failed) == (3, 2)
    assert result.overall.failure_rate == pytest.approx(2 / 3)
    assert result.overall.status_counts == {
        "ok": 1, "error": 1, "unsupported": 0, "timeout": 1, "malformed": 0,
    }  # fmt: skip


def test_repetitions_are_averaged_within_a_document_first() -> None:
    scores = [
        record("a", 1.0, repetition=0),
        record("a", 0.0, repetition=1, status="malformed"),
        record("b", 0.5, repetition=0),
        record("b", 0.5, repetition=1),
        record("c", 0.25, repetition=0),
        record("c", 0.75, repetition=1),
    ]
    per_doc = document_scores(DOCS, (ENGINE,), 2, ("m",), scores)[ENGINE]
    assert per_doc == {"a": {"m": 0.5}, "b": {"m": 0.5}, "c": {"m": 0.5}}
    (result,) = aggregate(DOCS, (ENGINE,), 2, ("m",), scores)
    assert result.overall.metrics["m"].mean == 0.5
    assert (result.overall.n_attempts, result.overall.n_failed) == (6, 1)
    assert result.overall.failure_rate == pytest.approx(1 / 6)


def test_documents_a_metric_does_not_apply_to_leave_its_mean_only() -> None:
    scores = [record("a", 1.0), record("b", None), record("c", 0.0, status="error")]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    metric = result.overall.metrics["m"]
    assert (metric.mean, metric.n_docs) == (0.5, 2)
    # The attempt on "b" still counts as an attempt.
    assert (result.overall.n_docs, result.overall.n_attempts) == (3, 3)


def test_a_metric_that_applies_nowhere_has_no_mean() -> None:
    scores = [record("a", None), record("b", None), record("c", None)]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    assert result.overall.metrics["m"].mean is None
    assert result.overall.metrics["m"].n_docs == 0


def test_engines_are_reported_in_the_given_order() -> None:
    scores = [record(doc.doc_id, 0.1, engine=engine) for engine in (ENGINE, OTHER) for doc in DOCS]
    results = aggregate(DOCS, (OTHER, ENGINE), 1, ("m",), scores)
    assert [result.engine for result in results] == ["two", "one"]


@pytest.mark.parametrize(
    ("scores", "message"),
    [
        ([record("a", 1.0), record("b", 1.0)], "have no score record"),
        ([record("a", 1.0), record("a", 1.0), record("b", 1.0), record("c", 1.0)], "duplicate"),
        (
            [record("a", 1.0), record("b", 1.0), record("c", 1.0), record("zzz", 1.0)],
            "match no expected attempt",
        ),
        (
            [record("a", 1.0), record("b", 1.0), record("c", 1.0, metric="other")],
            "has metrics",
        ),
    ],
)
def test_incomplete_or_inconsistent_records_are_refused(
    scores: list[ScoreRecord], message: str
) -> None:
    with pytest.raises(AggregationError, match=message):
        aggregate(DOCS, (ENGINE,), 1, ("m",), scores)


def test_records_that_disagree_on_applicability_are_refused() -> None:
    scores = [
        record("a", 1.0),
        record("b", 1.0),
        record("c", 1.0),
        record("a", None, engine=OTHER),
        record("b", 1.0, engine=OTHER),
        record("c", 1.0, engine=OTHER),
    ]
    with pytest.raises(AggregationError, match="disagree on whether m applies to a"):
        aggregate(DOCS, (ENGINE, OTHER), 1, ("m",), scores)


def test_an_empty_corpus_is_refused() -> None:
    with pytest.raises(AggregationError):
        aggregate((), (ENGINE,), 1, ("m",), [])


def test_a_failed_attempt_cannot_carry_a_score() -> None:
    with pytest.raises(ValueError, match="non-zero"):
        record("a", 0.5, status="error")
