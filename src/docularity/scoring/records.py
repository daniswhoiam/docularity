"""Score records (``scores.jsonl``): one per attempt, whatever its outcome."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from docularity.adapters.contract import OK_STATUS, AdapterName, ConfigName, ScoreStatus
from docularity.corpus.manifest import DocId
from docularity.jsonl import read_records
from docularity.runner.attempts import AttemptKey

UnitInterval = Annotated[float, Field(ge=0.0, le=1.0)]

#: The counts a score of a metric scored per table holds (question S15-Q6): how many reference
#: tables the document has, and how many output tables have no partner among them. The
#: second is counted and not charged; the report shows it beside the mean.
REFERENCE_TABLES = "reference_tables"
UNPAIRED_OUTPUT_TABLES = "unpaired_output_tables"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class MetricScore(_Model):
    """One metric on one attempt.

    ``value`` is null exactly when the metric does not apply to the document.
    Whether a metric applies is decided by the ground truth alone (for example a
    table metric on a document without tables), never by what an engine produced,
    so the set of documents a metric is averaged over is the same for every engine.
    A failed attempt scores the metric's worst value wherever it applies: 0 for a
    metric where higher is better, 1 for one where lower is better (S15-Q4).
    """

    value: UnitInterval | None
    precision: UnitInterval | None = None
    recall: UnitInterval | None = None
    per_table: tuple[UnitInterval, ...] | None = None
    """For a metric scored per reference table (ADR 0022, decision B1; S15-Q6): one value per
    table of the ground truth that holds text, in document order. ``value`` is their mean.
    Null for every other metric and wherever the metric does not apply. How many tables there
    are is decided by the ground truth alone, as applicability is: a table the output does not
    have is here at the worst value, and so is every table of a failed attempt."""
    counts: dict[str, int] = {}
    """Raw counts behind the value (for example matched, reference and output units)."""

    @model_validator(mode="after")
    def _value_is_the_mean_of_its_tables(self) -> MetricScore:
        if self.per_table is None:
            return self
        if self.value is None:
            raise ValueError("a metric that does not apply has no values per table")
        if not self.per_table:
            raise ValueError("a metric scored per table needs at least one table")
        if self.value != mean_of_tables(self.per_table):
            raise ValueError("the value of a metric scored per table is the mean of its tables")
        return self

    @property
    def applicable(self) -> bool:
        return self.value is not None


def mean_of_tables(values: tuple[float, ...]) -> float:
    """The value of a document on a metric scored per table: the exactly rounded sum of its
    tables' values over their number."""
    return math.fsum(values) / len(values)


class ScoreRecord(_Model):
    """The scores of one attempt.

    ``status`` is the attempt's status, except that an ``ok`` output beyond a
    published output limit is ``unscorable`` here while its attempt record keeps
    ``ok`` (SPEC 3.3; ADR 0022, decision B4). Every status other than ``ok``
    scores each metric's worst value wherever the metric applies, as the scorer
    registry gives it (question S15-Q4); a record that says otherwise is invalid.
    """

    run_id: Annotated[str, Field(min_length=1)]
    engine: AdapterName
    config: ConfigName
    doc_id: DocId
    repetition: Annotated[int, Field(ge=0)]
    status: ScoreStatus
    metrics: dict[str, MetricScore]

    @model_validator(mode="after")
    def _failures_score_the_worst_value(self) -> ScoreRecord:
        if self.status != OK_STATUS:
            for name, score in self.metrics.items():
                worst = _worst_values(name)
                values = (score.value, *(score.per_table or ()))
                if any(value is not None and value not in worst for value in values):
                    raise ValueError(
                        f"failed attempt has a {name} score other than the worst value"
                    )
        return self

    @model_validator(mode="after")
    def _tables_where_the_metric_is_scored_per_table(self) -> ScoreRecord:
        for name, score in self.metrics.items():
            per_table = _scored_per_table(name)
            if per_table is None or score.value is None:
                continue
            if per_table != (score.per_table is not None):
                raise ValueError(
                    f"{name} is {'' if per_table else 'not '}scored per table, but the record "
                    f"holds {'no' if per_table else 'a'} value per table"
                )
        return self

    @property
    def key(self) -> AttemptKey:
        return AttemptKey(self.engine, self.config, self.doc_id, self.repetition)


def _worst_values(metric: str) -> tuple[float, ...]:
    """What a failed attempt may score on ``metric`` where it applies: its worst value (S15-Q4).

    The scorer registry says what that is. A metric without a scorer in this harness has no
    known direction, but its worst value is one end of [0, 1] whichever way it points, so a
    value between the ends is refused for it all the same.
    """
    # Imported here, not above: the registry imports this module for MetricScore.
    from docularity.scoring.registry import SCORERS, Direction

    scorer = SCORERS.get(metric)
    if scorer is not None:
        return (scorer.worst,)
    return tuple(direction.worst for direction in Direction)


def _scored_per_table(metric: str) -> bool | None:
    """Whether ``metric`` is scored per reference table, as the scorer registry says; None for
    a metric without a scorer in this harness, of which nothing is known here."""
    # Imported here, not above: the registry imports this module for MetricScore.
    from docularity.scoring.registry import SCORERS

    scorer = SCORERS.get(metric)
    return None if scorer is None else scorer.per_table


def failed_metric_score(applicable: bool, worst: float, tables: int | None = None) -> MetricScore:
    """The score of a failed attempt: the metric's ``worst`` value where it applies, null where
    it does not (S15-Q4; :func:`docularity.scoring.registry.score_failure` gives the value).

    ``tables`` is the number of reference tables of a metric scored per table: each of them
    gets the worst value, so a failure counts for as many tables as the ground truth has.
    """
    if not applicable:
        return MetricScore(value=None)
    if tables is None:
        return MetricScore(value=worst)
    if tables < 1:
        raise ValueError("a metric scored per table applies to a document with at least one table")
    return MetricScore(value=worst, per_table=(worst,) * tables)


def read_scores(path: Path) -> list[ScoreRecord]:
    return read_records(path, ScoreRecord)
