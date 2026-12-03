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
    pairwise_differences,
)
from docularity.scoring.bootstrap import mean_interval, paired_difference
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
        "ok": 1, "error": 1, "unsupported": 0, "timeout": 1, "malformed": 0, "unscorable": 0,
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


# ---------------------------------------------------------------------------
# Confidence intervals and pairwise differences (SPEC 3.5)
# ---------------------------------------------------------------------------

FOUR = tuple(DocRef(name, "prose") for name in "abcd")


def test_every_mean_comes_with_the_bootstrap_interval_of_its_document_scores() -> None:
    values = {"a": 0.0, "b": 0.25, "c": 0.5, "d": 1.0}
    scores = [record(doc, value) for doc, value in values.items()]
    (result,) = aggregate(FOUR, (ENGINE,), 1, ("m",), scores)
    shown = result.overall.metrics["m"]
    assert shown.mean == 0.4375
    assert shown.interval == mean_interval(list(values.values()))
    assert shown.interval is not None
    assert shown.interval.low <= 0.4375 <= shown.interval.high
    assert result.by_category["prose"].metrics["m"].interval == shown.interval


def test_the_interval_of_a_category_uses_only_its_documents() -> None:
    scores = [record("a", 1.0), record("b", 0.0), record("c", 0.5)]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    assert result.by_category["prose"].metrics["m"].interval == mean_interval([1.0, 0.0])
    assert result.by_category["tables"].metrics["m"].interval == mean_interval([0.5])
    assert result.overall.metrics["m"].interval == mean_interval([1.0, 0.0, 0.5])


def test_identical_document_scores_give_an_interval_of_no_width() -> None:
    scores = [record(doc.doc_id, 0.75) for doc in FOUR]
    (result,) = aggregate(FOUR, (ENGINE,), 1, ("m",), scores)
    interval = result.overall.metrics["m"].interval
    assert interval is not None
    assert (interval.low, interval.high) == (0.75, 0.75)


def test_a_metric_that_applies_to_no_document_has_no_interval() -> None:
    scores = [record(doc.doc_id, None) for doc in FOUR]
    (result,) = aggregate(FOUR, (ENGINE,), 1, ("m",), scores)
    assert result.overall.metrics["m"].mean is None
    assert result.overall.metrics["m"].interval is None


def test_the_interval_is_taken_over_documents_not_over_repetitions() -> None:
    """Two repetitions are averaged first: the interval sees one score per document."""
    scores = [
        record("a", 1.0, repetition=0),
        record("a", 0.0, repetition=1, status="timeout"),
        record("b", 1.0, repetition=0),
        record("b", 1.0, repetition=1),
        record("c", 0.0, repetition=0, status="error"),
        record("c", 0.0, repetition=1, status="error"),
    ]
    (result,) = aggregate(DOCS, (ENGINE,), 2, ("m",), scores)
    assert result.overall.metrics["m"].interval == mean_interval([0.5, 1.0, 0.0])


def test_pairwise_differences_list_every_pair_once_in_run_spec_order() -> None:
    third = EngineKey("three", "tuned")
    engines = (OTHER, ENGINE, third)
    scores = [record(doc.doc_id, 0.5, engine=engine) for engine in engines for doc in FOUR]
    pairs = pairwise_differences(FOUR, engines, 1, ("m",), scores)
    assert [(p.engine, p.config, p.other_engine, p.other_config) for p in pairs] == [
        ("two", "default", "one", "default"),
        ("two", "default", "three", "tuned"),
        ("one", "default", "three", "tuned"),
    ]
    assert pairwise_differences(FOUR, (ENGINE,), 1, ("m",), scores[4:8]) == ()


def test_a_pairwise_difference_is_first_minus_second_on_the_same_documents() -> None:
    ours = {"a": 1.0, "b": 0.5, "c": 0.5, "d": 0.0}
    theirs = {"a": 0.5, "b": 0.5, "c": 0.0, "d": 0.25}
    scores = [record(doc, value) for doc, value in ours.items()]
    scores += [record(doc, value, engine=OTHER) for doc, value in theirs.items()]
    (pair,) = pairwise_differences(FOUR, (ENGINE, OTHER), 1, ("m",), scores)
    shown = pair.metrics["m"]
    assert shown.n_docs == 4
    assert shown.difference == paired_difference(list(ours.values()), list(theirs.values()))
    assert shown.difference is not None
    assert shown.difference.mean == 0.1875

    (reverse,) = pairwise_differences(FOUR, (OTHER, ENGINE), 1, ("m",), scores)
    mirrored = reverse.metrics["m"].difference
    assert mirrored is not None
    assert mirrored.mean == -0.1875
    assert (mirrored.interval.low, mirrored.interval.high) == (
        -shown.difference.interval.high,
        -shown.difference.interval.low,
    )


def test_a_pair_is_compared_only_on_documents_the_metric_applies_to() -> None:
    scores = [
        record("a", 1.0),
        record("b", None),
        record("c", 0.0),
        record("a", 0.5, engine=OTHER),
        record("b", None, engine=OTHER),
        record("c", 0.5, engine=OTHER),
    ]
    (pair,) = pairwise_differences(DOCS, (ENGINE, OTHER), 1, ("m",), scores)
    assert pair.metrics["m"].n_docs == 2
    assert pair.metrics["m"].difference == paired_difference([1.0, 0.0], [0.5, 0.5])


def test_a_pair_on_a_metric_that_applies_nowhere_has_no_difference() -> None:
    scores = [record(doc.doc_id, None, engine=engine) for engine in (ENGINE, OTHER) for doc in FOUR]
    (pair,) = pairwise_differences(FOUR, (ENGINE, OTHER), 1, ("m",), scores)
    assert pair.metrics["m"].n_docs == 0
    assert pair.metrics["m"].difference is None


def test_two_engines_with_the_same_scores_differ_by_exactly_nothing() -> None:
    values = [0.25, 1.0, 0.0, 0.75]
    scores = [
        record(doc.doc_id, value, engine=engine)
        for engine in (ENGINE, OTHER)
        for doc, value in zip(FOUR, values, strict=True)
    ]
    (pair,) = pairwise_differences(FOUR, (ENGINE, OTHER), 1, ("m",), scores)
    difference = pair.metrics["m"].difference
    assert difference is not None
    assert (difference.mean, difference.interval.low, difference.interval.high) == (0.0, 0.0, 0.0)


def test_pairwise_differences_refuse_incomplete_records() -> None:
    scores = [record(doc.doc_id, 1.0) for doc in FOUR]
    with pytest.raises(AggregationError):
        pairwise_differences(FOUR, (ENGINE, OTHER), 1, ("m",), scores)
    with pytest.raises(AggregationError):
        pairwise_differences((), (ENGINE,), 1, ("m",), [])
