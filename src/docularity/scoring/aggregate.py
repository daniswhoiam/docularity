"""Aggregation: per document, then per category, then overall (SPEC 3.5).

Definitions
-----------
* **Document score**: the mean of a metric over that document's repetitions.
  Failed repetitions contribute 0.
* **Category / overall score**: the mean of document scores over the documents
  the metric applies to. Applicability comes from the ground truth alone, so the
  denominator is the same for every engine. It never depends on which attempts
  succeeded.
* **Failure rate**: failed attempts divided by all attempts. An attempt failed
  when the runner recorded any status but ``ok``.
* **Unscorable rate**: ``unscorable`` attempts divided by all attempts: ``ok``
  attempts whose output exceeds a published output limit (ADR 0022, decision
  B4). They are not failures of the run and not successes either: they get a
  rate of their own next to the failure rate, and like failures they score 0
  and stay in every denominator (decision D8 of the S1 remainder spec).
* **Confidence interval of a mean**: the 95 % percentile bootstrap interval over
  the documents the mean is taken over (:mod:`docularity.scoring.bootstrap`).
* **Pairwise difference**: for two engines and a metric, the difference of
  their overall means with its paired 95 % interval: both engines are resampled
  on the same documents (SPEC 3.5).

The denominators come from the corpus manifest and the run spec, not from the
score records. Aggregation refuses to run on an incomplete or inconsistent set
of records instead of averaging over whatever happens to be there.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict

from docularity.adapters.contract import OK_STATUS, SCORE_STATUSES, UNSCORABLE_STATUS
from docularity.runner.attempts import AttemptKey
from docularity.scoring.bootstrap import (
    Interval,
    PairedDifference,
    mean_interval,
    paired_difference,
)
from docularity.scoring.records import ScoreRecord


class DocRef(NamedTuple):
    doc_id: str
    category: str


class EngineKey(NamedTuple):
    engine: str
    config: str


class AggregationError(ValueError):
    """The score records do not match what the run spec and manifest call for."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class MetricAggregate(_Model):
    mean: float | None
    """Null when the metric applies to no document in the group."""
    n_docs: int
    """Number of documents the metric applies to (the denominator of ``mean``)."""
    interval: Interval | None = None
    """95 % bootstrap interval of ``mean`` over those documents; null with ``mean``."""


class GroupAggregate(_Model):
    n_docs: int
    n_attempts: int
    n_failed: int
    """Attempts the runner recorded with a status other than ``ok``."""
    failure_rate: float
    n_unscorable: int
    """``ok`` attempts the score step found beyond a published output limit."""
    unscorable_rate: float
    status_counts: dict[str, int]
    """Attempts per outcome: an ``unscorable`` attempt is counted there, not as ``ok``."""
    metrics: dict[str, MetricAggregate]


class EngineAggregate(_Model):
    engine: str
    config: str
    overall: GroupAggregate
    by_category: dict[str, GroupAggregate]


class PairwiseMetric(_Model):
    n_docs: int
    """Number of documents the metric applies to: both engines are compared on these."""
    difference: PairedDifference | None
    """Mean of the first engine minus mean of the second, with its paired 95 %
    interval. Null when the metric applies to no document."""


class PairwiseAggregate(_Model):
    """Two engines of a run compared on every metric, over all documents."""

    engine: str
    config: str
    other_engine: str
    other_config: str
    metrics: dict[str, PairwiseMetric]


#: engine -> doc_id -> metric -> document score (None where the metric does not apply)
type DocumentScores = dict[EngineKey, dict[str, dict[str, float | None]]]


def expected_keys(
    docs: Sequence[DocRef], engines: Sequence[EngineKey], repetitions: int
) -> list[AttemptKey]:
    """Every attempt a run must contain: engines x documents x repetitions."""
    return [
        AttemptKey(engine.engine, engine.config, doc.doc_id, repetition)
        for engine in engines
        for doc in docs
        for repetition in range(repetitions)
    ]


def _index_scores(
    docs: Sequence[DocRef],
    engines: Sequence[EngineKey],
    repetitions: int,
    metrics: Sequence[str],
    scores: Sequence[ScoreRecord],
) -> dict[AttemptKey, ScoreRecord]:
    expected = expected_keys(docs, engines, repetitions)
    counts = Counter(record.key for record in scores)
    duplicates = sorted(key for key, count in counts.items() if count > 1)
    if duplicates:
        raise AggregationError(f"duplicate score records, e.g. {duplicates[0]}")
    expected_set = set(expected)
    missing = [key for key in expected if key not in counts]
    if missing:
        raise AggregationError(f"{len(missing)} attempt(s) have no score record, e.g. {missing[0]}")
    unexpected = sorted(key for key in counts if key not in expected_set)
    if unexpected:
        raise AggregationError(
            f"{len(unexpected)} score record(s) match no expected attempt, e.g. {unexpected[0]}"
        )
    wanted = set(metrics)
    for record in scores:
        if set(record.metrics) != wanted:
            raise AggregationError(
                f"score record {record.key} has metrics {sorted(record.metrics)}, "
                f"expected {sorted(wanted)}"
            )
    return {record.key: record for record in scores}


def document_scores(
    docs: Sequence[DocRef],
    engines: Sequence[EngineKey],
    repetitions: int,
    metrics: Sequence[str],
    scores: Sequence[ScoreRecord],
) -> DocumentScores:
    """Collapse repetitions: one score per engine, document and metric."""
    by_key = _index_scores(docs, engines, repetitions, metrics, scores)

    applicable: dict[tuple[str, str], bool] = {}
    for record in scores:
        for metric in metrics:
            flag = record.metrics[metric].applicable
            previous = applicable.setdefault((record.doc_id, metric), flag)
            if previous != flag:
                raise AggregationError(
                    f"records disagree on whether {metric} applies to {record.doc_id}"
                )

    result: DocumentScores = {}
    for engine in engines:
        per_doc: dict[str, dict[str, float | None]] = {}
        for doc in docs:
            values: dict[str, float | None] = {}
            for metric in metrics:
                if not applicable[(doc.doc_id, metric)]:
                    values[metric] = None
                    continue
                per_repetition: list[float] = []
                for repetition in range(repetitions):
                    key = AttemptKey(engine.engine, engine.config, doc.doc_id, repetition)
                    value = by_key[key].metrics[metric].value
                    assert value is not None  # applicability was checked above
                    per_repetition.append(value)
                values[metric] = math.fsum(per_repetition) / repetitions
            per_doc[doc.doc_id] = values
        result[engine] = per_doc
    return result


def _group(
    engine: EngineKey,
    docs: Sequence[DocRef],
    repetitions: int,
    metrics: Sequence[str],
    by_key: dict[AttemptKey, ScoreRecord],
    per_doc: dict[str, dict[str, float | None]],
) -> GroupAggregate:
    status_counts: dict[str, int] = dict.fromkeys(SCORE_STATUSES, 0)
    for doc in docs:
        for repetition in range(repetitions):
            key = AttemptKey(engine.engine, engine.config, doc.doc_id, repetition)
            status_counts[by_key[key].status] += 1
    n_attempts = len(docs) * repetitions
    n_unscorable = status_counts[UNSCORABLE_STATUS]
    n_failed = n_attempts - status_counts[OK_STATUS] - n_unscorable

    metric_aggregates: dict[str, MetricAggregate] = {}
    for metric in metrics:
        values = [value for doc in docs if (value := per_doc[doc.doc_id][metric]) is not None]
        metric_aggregates[metric] = MetricAggregate(
            mean=math.fsum(values) / len(values) if values else None,
            n_docs=len(values),
            interval=mean_interval(values) if values else None,
        )

    return GroupAggregate(
        n_docs=len(docs),
        n_attempts=n_attempts,
        n_failed=n_failed,
        failure_rate=n_failed / n_attempts if n_attempts else 0.0,
        n_unscorable=n_unscorable,
        unscorable_rate=n_unscorable / n_attempts if n_attempts else 0.0,
        status_counts=status_counts,
        metrics=metric_aggregates,
    )


def aggregate(
    docs: Sequence[DocRef],
    engines: Sequence[EngineKey],
    repetitions: int,
    metrics: Sequence[str],
    scores: Sequence[ScoreRecord],
) -> tuple[EngineAggregate, ...]:
    """Aggregate score records per engine, overall and per category.

    ``docs`` and ``engines`` define the denominators. Raises
    :class:`AggregationError` unless ``scores`` holds exactly one record for
    every engine x document x repetition.
    """
    if not docs:
        raise AggregationError("cannot aggregate over an empty corpus")
    by_key = _index_scores(docs, engines, repetitions, metrics, scores)
    per_engine = document_scores(docs, engines, repetitions, metrics, scores)
    categories = sorted({doc.category for doc in docs})

    aggregates: list[EngineAggregate] = []
    for engine in engines:
        per_doc = per_engine[engine]
        aggregates.append(
            EngineAggregate(
                engine=engine.engine,
                config=engine.config,
                overall=_group(engine, docs, repetitions, metrics, by_key, per_doc),
                by_category={
                    category: _group(
                        engine,
                        [doc for doc in docs if doc.category == category],
                        repetitions,
                        metrics,
                        by_key,
                        per_doc,
                    )
                    for category in categories
                },
            )
        )
    return tuple(aggregates)


def pairwise_differences(
    docs: Sequence[DocRef],
    engines: Sequence[EngineKey],
    repetitions: int,
    metrics: Sequence[str],
    scores: Sequence[ScoreRecord],
) -> tuple[PairwiseAggregate, ...]:
    """Every pair of engines, in run-spec order, compared over all documents.

    A pair is listed once, the engine that comes first in the run spec first.
    Raises :class:`AggregationError` like :func:`aggregate`.
    """
    if not docs:
        raise AggregationError("cannot aggregate over an empty corpus")
    per_engine = document_scores(docs, engines, repetitions, metrics, scores)
    pairs: list[PairwiseAggregate] = []
    for index, first in enumerate(engines):
        for second in engines[index + 1 :]:
            compared: dict[str, PairwiseMetric] = {}
            for metric in metrics:
                # Applicability is a property of the document, so one side decides it.
                applicable = [
                    doc.doc_id for doc in docs if per_engine[first][doc.doc_id][metric] is not None
                ]
                ours = [_value(per_engine[first][doc_id][metric]) for doc_id in applicable]
                theirs = [_value(per_engine[second][doc_id][metric]) for doc_id in applicable]
                compared[metric] = PairwiseMetric(
                    n_docs=len(applicable),
                    difference=paired_difference(ours, theirs) if applicable else None,
                )
            pairs.append(
                PairwiseAggregate(
                    engine=first.engine,
                    config=first.config,
                    other_engine=second.engine,
                    other_config=second.config,
                    metrics=compared,
                )
            )
    return tuple(pairs)


def _value(score: float | None) -> float:
    assert score is not None  # document_scores gives every engine the same applicability
    return score
