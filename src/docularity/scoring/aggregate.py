"""Aggregation: per document, then per category, then overall (SPEC 3.5).

Definitions
-----------
* **Document score**: the mean of a metric over that document's repetitions.
  Failed repetitions contribute the metric's worst value, which their score
  records hold (question S15-Q4; 0 for the metrics of slice 1).
* **Category / overall score**: the mean of document scores over the documents
  the metric applies to. Applicability comes from the ground truth alone, so the
  denominator is the same for every engine. It never depends on which attempts
  succeeded.
* **A metric scored per table** (ADR 0022, decision B1; question S15-Q6): its
  score records hold one value per reference table
  (:attr:`~docularity.scoring.records.MetricScore.per_table`). A table's score is
  the mean of its value over the document's repetitions, and a category or
  overall score is the mean of table scores over every reference table of the
  documents the metric applies to: a document with three tables counts three
  times. How many tables a document has comes from the ground truth alone, so
  this denominator, too, is the same for every engine; records that disagree on
  it are refused. Everything below that speaks of the values a mean is taken
  over means one value per document, or one per reference table for such a
  metric (``n_samples``).
* **Failure rate**: failed attempts divided by all attempts. An attempt failed
  when the runner recorded any status but ``ok``.
* **Unscorable rate**: ``unscorable`` attempts divided by all attempts: ``ok``
  attempts whose output exceeds a published output limit (ADR 0022, decision
  B4). They are not failures of the run and not successes either: they get a
  rate of their own next to the failure rate, and like failures they score the
  worst value and stay in every denominator (decision D8 of the S1 remainder
  spec).
* **Producer breakdown**: the same groups by the producer that wrote each
  document (its manifest provenance), next to the categories (S1 remainder
  spec, WP5). With every tree rendered by every producer, each producer's group
  holds one rendering of every tree.
* **Confidence interval of a mean**: the 95 % percentile bootstrap interval over
  the values the mean is taken over (:mod:`docularity.scoring.bootstrap`),
  resampling the trees they were rendered from: the renderings of one tree are
  drawn together (decision D4), and with them every table of each rendering.
* **Pairwise difference**: for two engines and a metric, the difference of
  their overall means with its paired 95 % interval: both engines are resampled
  on the same trees (SPEC 3.5, decision D4). It is the first mean minus the
  second whichever way the metric points, so a positive difference favours the
  first engine where higher is better and the second where lower is better.

The denominators come from the corpus manifest and the run spec, not from the
score records. Aggregation refuses to run on an incomplete or inconsistent set
of records instead of averaging over whatever happens to be there.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Sequence
from functools import partial
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict

from docularity.adapters.contract import OK_STATUS, SCORE_STATUSES, UNSCORABLE_STATUS
from docularity.corpus.generator import tree_id
from docularity.corpus.manifest import ManifestEntry
from docularity.runner.attempts import AttemptKey
from docularity.scoring.bootstrap import (
    Interval,
    PairedDifference,
    mean_interval,
    paired_difference,
)
from docularity.scoring.records import UNPAIRED_OUTPUT_TABLES, ScoreRecord


class DocRef(NamedTuple):
    doc_id: str
    category: str
    producer: str
    """The producer that wrote the document, as its manifest provenance says."""
    tree: str | None = None
    """The ground-truth tree the document was rendered from (``<category>-<index:03d>``,
    :func:`docularity.corpus.generator.tree_id`); None if the generator did not name it, and
    then the document is a tree of its own (decision D4)."""

    @property
    def tree_key(self) -> str:
        """What the bootstrap resamples this document as: its tree, or itself (decision D4)."""
        return self.tree if self.tree is not None else self.doc_id


def document_refs(entries: Iterable[ManifestEntry]) -> tuple[DocRef, ...]:
    """The documents of a corpus manifest, in manifest order, with producer and tree.

    A tree is named by the generator's document id (ADR 0025, decision 5), so both
    renderings of one tree name it; :func:`check_trees` confirms they share their ground
    truth.
    """
    return tuple(
        DocRef(entry.id, entry.category, entry.provenance.producer, tree_id(entry))
        for entry in entries
    )


def check_trees(entries: Sequence[ManifestEntry]) -> None:
    """Raise :class:`AggregationError` unless the documents of each tree share their ground truth.

    The renderings of one tree are resampled together (decision D4) because they hold the same
    content: the generator writes the same tree for each of them, byte for byte (ADR 0025). Two
    documents that name one tree but pin different ground truths are not two renderings of it,
    and the intervals would pair them on a guess.
    """
    first: dict[str, ManifestEntry] = {}
    for entry, doc in zip(entries, document_refs(entries), strict=True):
        seen = first.setdefault(doc.tree_key, entry)
        if seen.gt_sha256 != entry.gt_sha256:
            raise AggregationError(
                f"documents {seen.id} and {entry.id} are renderings of tree {doc.tree_key}, but "
                "their ground truths differ (gt_sha256): the renderings of a tree are resampled "
                "together, so the corpus cannot be reported on"
            )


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
    """Number of documents the metric applies to."""
    n_samples: int
    """Number of values ``mean`` is taken over, its denominator: ``n_docs``, or for a metric
    scored per table the number of reference tables of those documents."""
    interval: Interval | None = None
    """95 % bootstrap interval of ``mean`` over those values; null with ``mean``."""
    unpaired_output_tables: int | None = None
    """For a metric scored per table: how many output tables without a partner the group's
    attempts hold, over all repetitions. They are counted and not charged (question S15-Q6),
    so the report shows the count beside the mean. Only attempts on documents the metric
    applies to are counted: an output table in a document without a reference table is not.
    Null for every other metric and where the metric applies to no document of the group."""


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
    by_producer: dict[str, GroupAggregate]
    """The same groups by the producer that wrote each document (S1 remainder spec, WP5)."""


class PairwiseMetric(_Model):
    n_docs: int
    """Number of documents the metric applies to: both engines are compared on these."""
    n_samples: int
    """Number of values each mean is taken over: ``n_docs``, or for a metric scored per table
    the number of reference tables of those documents."""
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


#: The values of one document on one metric: one, or one per reference table for a metric
#: scored per table; None where the metric does not apply.
type Samples = tuple[float, ...] | None

#: engine -> doc_id -> metric -> the document's values
type DocumentScores = dict[EngineKey, dict[str, dict[str, Samples]]]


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


def _shapes(
    metrics: Sequence[str], scores: Sequence[ScoreRecord]
) -> dict[tuple[str, str], int | None]:
    """For each document and metric, what its records hold: None where the metric does not
    apply, 0 for one value per document, or the number of reference tables. Applicability and
    the number of tables are properties of the document, so every record of it must agree."""
    shapes: dict[tuple[str, str], int | None] = {}
    for record in scores:
        for metric in metrics:
            score = record.metrics[metric]
            shape = (
                None
                if not score.applicable
                else 0
                if score.per_table is None
                else len(score.per_table)
            )
            previous = shapes.setdefault((record.doc_id, metric), shape)
            if previous == shape:
                continue
            if previous is None or shape is None:
                raise AggregationError(
                    f"records disagree on whether {metric} applies to {record.doc_id}"
                )
            raise AggregationError(
                f"records disagree on how many tables {metric} has in {record.doc_id}"
            )
    return shapes


def document_scores(
    docs: Sequence[DocRef],
    engines: Sequence[EngineKey],
    repetitions: int,
    metrics: Sequence[str],
    scores: Sequence[ScoreRecord],
) -> DocumentScores:
    """Collapse repetitions: for each engine, document and metric, the document's values, each
    the mean over its repetitions (one value, or one per reference table)."""
    by_key = _index_scores(docs, engines, repetitions, metrics, scores)
    shapes = _shapes(metrics, scores)

    result: DocumentScores = {}
    for engine in engines:
        per_doc: dict[str, dict[str, Samples]] = {}
        for doc in docs:
            values: dict[str, Samples] = {}
            for metric in metrics:
                shape = shapes[(doc.doc_id, metric)]
                if shape is None:
                    values[metric] = None
                    continue
                per_repetition: list[tuple[float, ...]] = []
                for repetition in range(repetitions):
                    key = AttemptKey(engine.engine, engine.config, doc.doc_id, repetition)
                    score = by_key[key].metrics[metric]
                    assert score.value is not None  # the shapes were checked above
                    per_repetition.append(
                        (score.value,) if score.per_table is None else score.per_table
                    )
                values[metric] = tuple(
                    math.fsum(sample) / repetitions for sample in zip(*per_repetition, strict=True)
                )
            per_doc[doc.doc_id] = values
        result[engine] = per_doc
    return result


def _samples(
    docs: Sequence[DocRef], per_doc: dict[str, dict[str, Samples]], metric: str
) -> tuple[int, list[float], list[str]]:
    """What a mean of ``metric`` over ``docs`` is taken over: the number of documents the
    metric applies to, their values in order, and each value's tree (decision D4: a tree is
    drawn with every value of every one of its renderings)."""
    n_docs = 0
    values: list[float] = []
    trees: list[str] = []
    for doc in docs:
        samples = per_doc[doc.doc_id][metric]
        if samples is None:
            continue
        n_docs += 1
        values.extend(samples)
        trees.extend([doc.tree_key] * len(samples))
    return n_docs, values, trees


def _group(
    engine: EngineKey,
    docs: Sequence[DocRef],
    repetitions: int,
    metrics: Sequence[str],
    by_key: dict[AttemptKey, ScoreRecord],
    per_doc: dict[str, dict[str, Samples]],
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
        n_docs, values, trees = _samples(docs, per_doc, metric)
        per_table = [
            score
            for doc in docs
            for repetition in range(repetitions)
            if (
                score := by_key[
                    AttemptKey(engine.engine, engine.config, doc.doc_id, repetition)
                ].metrics[metric]
            ).per_table
            is not None
        ]
        metric_aggregates[metric] = MetricAggregate(
            mean=math.fsum(values) / len(values) if values else None,
            n_docs=n_docs,
            n_samples=len(values),
            # Decision D4: the renderings of a tree are resampled together.
            interval=mean_interval(values, trees) if values else None,
            unpaired_output_tables=sum(
                score.counts.get(UNPAIRED_OUTPUT_TABLES, 0) for score in per_table
            )
            if per_table
            else None,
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
    producers = sorted({doc.producer for doc in docs})

    aggregates: list[EngineAggregate] = []
    for engine in engines:
        group = partial(
            _group,
            engine,
            repetitions=repetitions,
            metrics=metrics,
            by_key=by_key,
            per_doc=per_engine[engine],
        )
        aggregates.append(
            EngineAggregate(
                engine=engine.engine,
                config=engine.config,
                overall=group(docs),
                by_category={
                    category: group([doc for doc in docs if doc.category == category])
                    for category in categories
                },
                by_producer={
                    producer: group([doc for doc in docs if doc.producer == producer])
                    for producer in producers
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
                # Applicability and the number of tables are properties of the document, so
                # both sides hold the same values in the same order, on the same trees.
                n_docs, ours, trees = _samples(docs, per_engine[first], metric)
                _, theirs, _ = _samples(docs, per_engine[second], metric)
                # Decision D4: both engines are resampled on the same trees.
                compared[metric] = PairwiseMetric(
                    n_docs=n_docs,
                    n_samples=len(ours),
                    difference=paired_difference(ours, theirs, trees) if ours else None,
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
