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
    A failed attempt scores 0 on every metric that applies.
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
    scores 0 wherever a metric applies.
    """

    run_id: Annotated[str, Field(min_length=1)]
    engine: AdapterName
    config: ConfigName
    doc_id: DocId
    repetition: Annotated[int, Field(ge=0)]
    status: ScoreStatus
    metrics: dict[str, MetricScore]

    @model_validator(mode="after")
    def _failures_score_zero(self) -> ScoreRecord:
        if self.status != OK_STATUS:
            for name, score in self.metrics.items():
                if score.value not in (None, 0.0):
                    raise ValueError(f"failed attempt has a non-zero {name} score")
        return self

    @property
    def key(self) -> AttemptKey:
        return AttemptKey(self.engine, self.config, self.doc_id, self.repetition)


def failed_metric_score(applicable: bool) -> MetricScore:
    """The score of a failed attempt: 0 where the metric applies, null where it does not."""
    return MetricScore(value=0.0 if applicable else None)


def read_scores(path: Path) -> list[ScoreRecord]:
    return read_records(path, ScoreRecord)
