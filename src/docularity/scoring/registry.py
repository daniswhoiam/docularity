"""The scorer registry: metric name -> versioned scorer (SPEC 3.5, "Versioning").

A run spec names metrics; this is where those names resolve. The versions
recorded in a receipt come from here.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from docularity.adapters.limits import OUTPUT_LIMITS_VERSION
from docularity.scoring.allocation import allocation_of
from docularity.scoring.allocation_reference import AllocationReference
from docularity.scoring.bootstrap import BOOTSTRAP_VERSION
from docularity.scoring.candidate import Candidate
from docularity.scoring.grid import TABLE_PROJECTION_VERSION
from docularity.scoring.html_dom import MARKDOWN_PROJECTION_VERSION
from docularity.scoring.labels import LIST_LABEL_VERSION
from docularity.scoring.metrics import (
    footnote_recall,
    heading_f1,
    region_recall,
    table_cell_f1,
    teds_policy,
    text_f1,
)
from docularity.scoring.normalize import NORMALIZER_VERSION
from docularity.scoring.records import MetricScore, failed_metric_score
from docularity.scoring.reference import REFERENCE_PROJECTION_VERSION, Reference
from docularity.scoring.tokens import TOKENIZER_VERSION


@dataclass(frozen=True)
class Scorer:
    name: str
    version: str
    applies: Callable[[Reference], bool]
    """Whether the metric applies to a document. Decided by the reference alone."""
    score: Callable[[Reference, Candidate], MetricScore]


def _furniture(reference: Reference) -> AllocationReference:
    if reference.furniture is None:  # pragma: no cover - build_reference always sets it
        raise ValueError("the reference has no allocation view")
    return reference.furniture


def _allocated(reference: Reference, candidate: Candidate):
    return allocation_of(_furniture(reference), candidate.blocks)


SCORERS: Final[Mapping[str, Scorer]] = {
    text_f1.NAME: Scorer(
        name=text_f1.NAME,
        version=text_f1.VERSION,
        applies=lambda reference: text_f1.applies_to_body(_furniture(reference)),
        score=lambda reference, candidate: text_f1.score_body(
            _furniture(reference), _allocated(reference, candidate)
        ),
    ),
    region_recall.NAME: Scorer(
        name=region_recall.NAME,
        version=region_recall.VERSION,
        applies=lambda reference: region_recall.applies(_furniture(reference)),
        score=lambda reference, candidate: region_recall.score(
            _furniture(reference), _allocated(reference, candidate)
        ),
    ),
    footnote_recall.NAME: Scorer(
        name=footnote_recall.NAME,
        version=footnote_recall.VERSION,
        applies=lambda reference: footnote_recall.applies(_furniture(reference)),
        score=lambda reference, candidate: footnote_recall.score(
            _furniture(reference), _allocated(reference, candidate)
        ),
    ),
    heading_f1.NAME: Scorer(
        name=heading_f1.NAME,
        version=heading_f1.VERSION,
        applies=lambda reference: heading_f1.applies(reference.headings),
        score=lambda reference, candidate: heading_f1.score(reference.headings, candidate.headings),
    ),
    table_cell_f1.NAME: Scorer(
        name=table_cell_f1.NAME,
        version=table_cell_f1.VERSION,
        applies=lambda reference: table_cell_f1.applies(reference.tables),
        score=lambda reference, candidate: table_cell_f1.score(reference.tables, candidate.tables),
    ),
    teds_policy.NAME: Scorer(
        name=teds_policy.NAME,
        version=teds_policy.VERSION,
        applies=lambda reference: teds_policy.applies(reference.tables),
        score=lambda reference, candidate: teds_policy.score(reference.tables, candidate.tables),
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
    """Scores of a failed attempt: 0 on every metric that applies (SPEC principle 2)."""
    return {
        scorer.name: failed_metric_score(scorer.applies(reference)) for scorer in resolve(metrics)
    }
