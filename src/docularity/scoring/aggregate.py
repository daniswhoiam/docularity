"""Aggregation: per document, then per category, then overall (SPEC 3.5).

Definitions
-----------
* **Document score**: the mean of a metric over that document's repetitions.
  Failed repetitions contribute 0.
* **Category / overall score**: the mean of document scores over the documents
  the metric applies to. Applicability comes from the ground truth alone, so the
  denominator is the same for every engine. It never depends on which attempts
  succeeded.
* **Failure rate**: failed attempts divided by all attempts.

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

from docularity.adapters.contract import ATTEMPT_STATUSES, OK_STATUS
from docularity.runner.attempts import AttemptKey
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


class GroupAggregate(_Model):
    n_docs: int
    n_attempts: int
    n_failed: int
    failure_rate: float
    status_counts: dict[str, int]
    metrics: dict[str, MetricAggregate]


class EngineAggregate(_Model):
    engine: str
    config: str
    overall: GroupAggregate
    by_category: dict[str, GroupAggregate]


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
    status_counts: dict[str, int] = dict.fromkeys(ATTEMPT_STATUSES, 0)
    for doc in docs:
        for repetition in range(repetitions):
            key = AttemptKey(engine.engine, engine.config, doc.doc_id, repetition)
            status_counts[by_key[key].status] += 1
    n_attempts = len(docs) * repetitions
    n_failed = n_attempts - status_counts[OK_STATUS]

    metric_aggregates: dict[str, MetricAggregate] = {}
    for metric in metrics:
        values = [value for doc in docs if (value := per_doc[doc.doc_id][metric]) is not None]
        mean = math.fsum(values) / len(values) if values else None
        metric_aggregates[metric] = MetricAggregate(mean=mean, n_docs=len(values))

    return GroupAggregate(
        n_docs=len(docs),
        n_attempts=n_attempts,
        n_failed=n_failed,
        failure_rate=n_failed / n_attempts if n_attempts else 0.0,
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
