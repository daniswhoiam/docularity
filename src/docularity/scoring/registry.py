"""The scorer registry: metric name -> versioned scorer (SPEC 3.5, "Versioning").

A run spec names metrics; this is where those names resolve. The versions
recorded in a receipt come from here.

Every metric also states its direction here (question S15-Q4, decided (a) on
2026-12-05): whether higher or lower is better. Every score is a proportion in
[0, 1] (:class:`~docularity.scoring.records.MetricScore`), so the direction fixes
the best value and the worst. A failed or unscorable attempt gets the worst value
wherever the metric applies (:func:`score_failure`), and everything that checks or
recomputes that, or reads a score's sense (the score records, ``verify``, the
bounds of the baselines and the oracle, the export), asks the registry for it.
Nothing outside this module decides a metric's direction by its name.
"""

from __future__ import annotations

import enum
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from docularity.adapters.limits import OUTPUT_LIMITS_VERSION
from docularity.scoring.allocation import allocation_of
from docularity.scoring.allocation_reference import AllocationReference
from docularity.scoring.bootstrap import BOOTSTRAP_VERSION
from docularity.scoring.candidate import Candidate
from docularity.scoring.grid import TABLE_PROJECTION_VERSION
from docularity.scoring.grits_tables import TableScores, written_grids
from docularity.scoring.html_dom import MARKDOWN_PROJECTION_VERSION
from docularity.scoring.labels import LIST_LABEL_VERSION
from docularity.scoring.metrics import (
    footnote_recall,
    grits_con,
    grits_top,
    heading_f1,
    ned,
    region_recall,
    table_cell_f1,
    teds,
    teds_policy,
    teds_s,
    text_f1,
)
from docularity.scoring.normalize import NORMALIZER_VERSION
from docularity.scoring.records import (
    REFERENCE_TABLES,
    UNPAIRED_OUTPUT_TABLES,
    MetricScore,
    failed_metric_score,
    mean_of_tables,
)
from docularity.scoring.reference import REFERENCE_PROJECTION_VERSION, Reference
from docularity.scoring.teds_reading import TableValues
from docularity.scoring.tokens import TOKENIZER_VERSION


class Direction(enum.Enum):
    """Which way a metric is better (question S15-Q4).

    A score lies in [0, 1], so the direction says which end is the best value and
    which the worst: a similarity is best at 1, a distance at 0.
    """

    HIGHER_IS_BETTER = "higher is better"
    LOWER_IS_BETTER = "lower is better"

    @property
    def best(self) -> float:
        return 1.0 if self is Direction.HIGHER_IS_BETTER else 0.0

    @property
    def worst(self) -> float:
        """What a failed or unscorable attempt scores wherever the metric applies."""
        return 0.0 if self is Direction.HIGHER_IS_BETTER else 1.0


class Family(enum.Enum):
    """Which of the two sets of metrics a metric belongs to (question S15-Q7).

    The report shows the families side by side and never mixes them: the metrics of one family
    read an output under the representation policy, the others as the field's own code does.
    """

    DOCULARITY = "docularity"
    """Defined by docularity under its representation policy."""
    FIELD_STANDARD = "field-standard"
    """Defined elsewhere and computed here as the field computes it (ADR 0038 to 0040)."""


@dataclass(frozen=True)
class Scorer:
    name: str
    version: str
    applies: Callable[[Reference], bool]
    """Whether the metric applies to a document. Decided by the reference alone."""
    score: Callable[[Reference, Candidate], MetricScore]
    direction: Direction
    """Which way the metric is better; its best and its worst value follow (S15-Q4)."""
    family: Family = Family.DOCULARITY
    tables: Callable[[Reference], int] | None = None
    """For a metric scored per reference table (ADR 0022, decision B1): how many tables a
    document has for it, decided by the reference alone. A score then holds one value per
    table (:attr:`~docularity.scoring.records.MetricScore.per_table`), a mean over documents
    is taken over tables, and a failed attempt gets the worst value for each. None for a
    metric with one value per document."""

    @property
    def per_table(self) -> bool:
        return self.tables is not None

    @property
    def best(self) -> float:
        return self.direction.best

    @property
    def worst(self) -> float:
        return self.direction.worst

    @property
    def lower_is_better(self) -> bool:
        return self.direction is Direction.LOWER_IS_BETTER


def _furniture(reference: Reference) -> AllocationReference:
    if reference.furniture is None:  # pragma: no cover - build_reference always sets it
        raise ValueError("the reference has no allocation view")
    return reference.furniture


def _allocated(reference: Reference, candidate: Candidate):
    return allocation_of(_furniture(reference), candidate.blocks)


def _table_count(reference: Reference) -> int:
    return len(reference.tables.tables)


def _per_table(values: Sequence[float], unpaired_output: int) -> MetricScore:
    """The score of a document on a metric scored per table, from its tables' values."""
    per_table = tuple(values)
    return MetricScore(
        value=mean_of_tables(per_table),
        per_table=per_table,
        counts={REFERENCE_TABLES: len(per_table), UNPAIRED_OUTPUT_TABLES: unpaired_output},
    )


def _teds_score(values: TableValues | None) -> MetricScore:
    if values is None:
        return MetricScore(value=None)
    return _per_table(values.values, values.unpaired_output)


def _grits_score(scores: TableScores | None) -> MetricScore:
    if scores is None:
        return MetricScore(value=None)
    return _per_table(scores.f, scores.unpaired_output)


SCORERS: Final[Mapping[str, Scorer]] = {
    text_f1.NAME: Scorer(
        name=text_f1.NAME,
        version=text_f1.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        applies=lambda reference: text_f1.applies_to_body(_furniture(reference)),
        score=lambda reference, candidate: text_f1.score_body(
            _furniture(reference), _allocated(reference, candidate)
        ),
    ),
    region_recall.NAME: Scorer(
        name=region_recall.NAME,
        version=region_recall.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        applies=lambda reference: region_recall.applies(_furniture(reference)),
        score=lambda reference, candidate: region_recall.score(
            _furniture(reference), _allocated(reference, candidate)
        ),
    ),
    footnote_recall.NAME: Scorer(
        name=footnote_recall.NAME,
        version=footnote_recall.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        applies=lambda reference: footnote_recall.applies(_furniture(reference)),
        score=lambda reference, candidate: footnote_recall.score(
            _furniture(reference), _allocated(reference, candidate)
        ),
    ),
    heading_f1.NAME: Scorer(
        name=heading_f1.NAME,
        version=heading_f1.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        applies=lambda reference: heading_f1.applies(reference.headings),
        score=lambda reference, candidate: heading_f1.score(reference.headings, candidate.headings),
    ),
    table_cell_f1.NAME: Scorer(
        name=table_cell_f1.NAME,
        version=table_cell_f1.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        applies=lambda reference: table_cell_f1.applies(reference.tables),
        score=lambda reference, candidate: table_cell_f1.score(reference.tables, candidate.tables),
    ),
    teds_policy.NAME: Scorer(
        name=teds_policy.NAME,
        version=teds_policy.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        applies=lambda reference: teds_policy.applies(reference.tables),
        score=lambda reference, candidate: teds_policy.score(reference.tables, candidate.tables),
    ),
    ned.NAME: Scorer(
        name=ned.NAME,
        version=ned.VERSION,
        direction=Direction.LOWER_IS_BETTER,
        family=Family.FIELD_STANDARD,
        applies=lambda reference: ned.applies(_furniture(reference)),
        score=lambda reference, candidate: ned.score(_furniture(reference), candidate.blocks),
    ),
    teds.NAME: Scorer(
        name=teds.NAME,
        version=teds.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        family=Family.FIELD_STANDARD,
        tables=_table_count,
        applies=lambda reference: teds.applies(reference.tables),
        score=lambda reference, candidate: _teds_score(
            teds.score(reference.tables, reference.tables.written, candidate.tables)
        ),
    ),
    teds_s.NAME: Scorer(
        name=teds_s.NAME,
        version=teds_s.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        family=Family.FIELD_STANDARD,
        tables=_table_count,
        applies=lambda reference: teds_s.applies(reference.tables),
        score=lambda reference, candidate: _teds_score(
            teds_s.score(reference.tables, reference.tables.written, candidate.tables)
        ),
    ),
    grits_con.NAME: Scorer(
        name=grits_con.NAME,
        version=grits_con.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        family=Family.FIELD_STANDARD,
        tables=_table_count,
        applies=lambda reference: grits_con.applies(reference.tables),
        score=lambda reference, candidate: _grits_score(
            grits_con.score(
                reference.tables, written_grids(reference.tables.written), candidate.tables
            )
        ),
    ),
    grits_top.NAME: Scorer(
        name=grits_top.NAME,
        version=grits_top.VERSION,
        direction=Direction.HIGHER_IS_BETTER,
        family=Family.FIELD_STANDARD,
        tables=_table_count,
        applies=lambda reference: grits_top.applies(reference.tables),
        score=lambda reference, candidate: _grits_score(
            grits_top.score(
                reference.tables, written_grids(reference.tables.written), candidate.tables
            )
        ),
    ),
}


class UnknownMetricError(ValueError):
    """A run spec names a metric that has no scorer."""


def resolve(metrics: Sequence[str]) -> list[Scorer]:
    unknown = [name for name in metrics if name not in SCORERS]
    if unknown:
        raise UnknownMetricError(f"unknown metric(s) {unknown}; available: {sorted(SCORERS)}")
    return [SCORERS[name] for name in metrics]


def scorer_versions(metrics: Sequence[str]) -> dict[str, str]:
    return {scorer.name: scorer.version for scorer in resolve(metrics)}


def worst_value(metric: str) -> float:
    """The worst value of a registered metric: what a failed or unscorable attempt scores on it
    wherever it applies (S15-Q4). Raises :class:`UnknownMetricError` for a metric without a
    scorer, whose direction nobody here knows."""
    (scorer,) = resolve((metric,))
    return scorer.worst


def component_versions() -> dict[str, str]:
    """Versions of the shared pieces the scores and their aggregates depend on.

    ``output_limits`` decides which outputs are ``unscorable``, so it is pinned
    with the rest (:mod:`docularity.adapters.limits`).
    """
    return {
        "bootstrap": BOOTSTRAP_VERSION,
        "list_labels": LIST_LABEL_VERSION,
        "markdown_projection": MARKDOWN_PROJECTION_VERSION,
        "normalizer": NORMALIZER_VERSION,
        "output_limits": OUTPUT_LIMITS_VERSION,
        "reference_projection": REFERENCE_PROJECTION_VERSION,
        "table_projection": TABLE_PROJECTION_VERSION,
        "tokenizer": TOKENIZER_VERSION,
    }


def score_output(
    metrics: Sequence[str], reference: Reference, candidate: Candidate
) -> dict[str, MetricScore]:
    """Score one successful attempt on every metric."""
    return {scorer.name: scorer.score(reference, candidate) for scorer in resolve(metrics)}


def score_failure(metrics: Sequence[str], reference: Reference) -> dict[str, MetricScore]:
    """Scores of a failed or unscorable attempt: each metric's worst value wherever it applies
    (SPEC principle 2; S15-Q4), 0 for the metrics of slice 1; for a metric scored per table,
    the worst value for every reference table."""
    return {
        scorer.name: failed_metric_score(
            scorer.applies(reference),
            scorer.worst,
            None if scorer.tables is None else scorer.tables(reference),
        )
        for scorer in resolve(metrics)
    }
