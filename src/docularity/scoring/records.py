"""Score records (``scores.jsonl``): one per attempt, whatever its outcome."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from docularity.adapters.contract import OK_STATUS, AdapterName, ConfigName, ScoreStatus
from docularity.corpus.manifest import DocId
from docularity.jsonl import read_records
from docularity.runner.attempts import AttemptKey

UnitInterval = Annotated[float, Field(ge=0.0, le=1.0)]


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
    counts: dict[str, int] = {}
    """Raw counts behind the value (for example matched, reference and output units)."""

    @property
    def applicable(self) -> bool:
        return self.value is not None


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
                if score.value is not None and score.value not in _worst_values(name):
                    raise ValueError(
                        f"failed attempt has a {name} score other than the worst value"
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


def failed_metric_score(applicable: bool, worst: float) -> MetricScore:
    """The score of a failed attempt: the metric's ``worst`` value where it applies, null where
    it does not (S15-Q4; :func:`docularity.scoring.registry.score_failure` gives the value)."""
    return MetricScore(value=worst if applicable else None)


def read_scores(path: Path) -> list[ScoreRecord]:
    return read_records(path, ScoreRecord)
