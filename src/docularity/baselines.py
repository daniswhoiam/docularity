"""The baseline adapters of SPEC 3.7 and the bounds their scores must stay within.

SPEC 3.7 defines two adapters that are not engines under test but instruments
for testing the scorers:

==========  =============================  ==========================================
Adapter     Expected behaviour             Bounds
==========  =============================  ==========================================
``empty``   outputs nothing                all metrics <= 0.01
``raw-text``  plain text dump, no structure  ``text_f1`` >= 0.9; ``heading_f1`` <= 0.1;
                                           ``table_cell_f1`` <= the value the policy
                                           implies for flattened text;
                                           ``region_recall`` >= 0.9 and
                                           ``footnote_recall`` >= 0.9 (decision D2);
                                           ``teds``, ``teds_s``, ``grits_con`` and
                                           ``grits_top`` <= 0.01 (question S15-Q8)
==========  =============================  ==========================================

**The two recall metrics** (policy 0.2, section 2.1) are bounded for ``raw-text`` by
decision D2 of the S1 remainder spec: its dump holds every header, footer and footnote
text (ADR 0009), so it must find at least 0.9 of them. ``empty`` is bounded on them like
on every metric.

**The field-standard metrics** (slice 1.5; question S15-Q8, decided (a) on 2026-12-05).
``empty`` and the oracle are bounded on them like on every metric, in each metric's
direction: ``empty`` scores at least 0.99 on ``ned``, a distance, and at most 0.01 on the
four table metrics; the oracle at most 0.01 and at least 0.99. ``raw-text`` has no table,
so every reference table is without a partner and scores 0: it is bounded at 0.01 on the
four table metrics. It has no bound on ``ned`` in this slice: its dump holds the tables'
text as plain text, which the reference text leaves out, so its distance depends on how
much of a document is table.

**The oracle** (decision D3) is not an adapter. Its row, every document's reference
rendering scored, must score at least :data:`ORACLE_MINIMUM` on every metric that
applies (:func:`oracle_bounds`).

**Each metric's direction** (question S15-Q4, decided (a) on 2026-12-05). The bounds that
hold for every metric are read in that metric's direction, which the scorer registry
gives: ``empty`` stays within :data:`EMPTY_MARGIN` of a metric's worst value, and the
oracle within :data:`ORACLE_MARGIN` of its best. Where higher is better (every metric of
slice 1) that is "at most 0.01" and "at least 0.99", as SPEC 3.7 and decision D3 state
them; where lower is better it is "at least 0.99" and "at most 0.01". ``raw-text`` is
bounded on the metrics SPEC 3.7 and decision D2 name, each stated in that metric's own
values. A metric without a scorer has no known direction and gets no bound; V5 fails a
run that names one.

"If a baseline leaves its bounds, the scorers are suspect." The report shows
each baseline next to its bounds, and ``docularity verify`` (check V6) fails a
run in which one is out of bounds.

The two adapter names are part of the specification of the harness itself.
They are the only adapter names the core knows, and they name no
document-processing engine (SPEC principle 1 is about engines).

**The value for flattened text.** A plain text dump contains no table, so no
cell can match: ``table_cell_f1`` is 0 wherever it applies. The scorer fixtures
named ``flattened-text`` define that value (SPEC 3.7: "define it in fixtures").
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from docularity.scoring.registry import SCORERS, Direction, Scorer

EMPTY: Final = "empty"
RAW_TEXT: Final = "raw-text"

#: SPEC 3.7, ``empty``: "all metrics <= 0.01". In each metric's direction (S15-Q4): within
#: this distance of its worst value.
EMPTY_MARGIN: Final = 0.01

#: ``table_cell_f1`` of a document's text without any table (see the module docstring).
FLATTENED_TABLE_CELL_F1: Final = 0.0

type BoundKind = Literal["at most", "at least"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Bound(_Model):
    """One bound on a baseline's mean score over the documents a metric applies to."""

    metric: str
    kind: BoundKind
    limit: float

    def holds(self, observed: float) -> bool:
        return observed <= self.limit if self.kind == "at most" else observed >= self.limit


#: ``raw-text``'s lower bound on the two recall metrics (decision D2 of the S1 remainder spec).
RAW_TEXT_RECALL_MINIMUM: Final = 0.9

#: ``raw-text``'s upper bound on the field-standard table metrics (question S15-Q8, decided
#: (a) on 2026-12-05): a text dump has no table, so every reference table is without a partner.
RAW_TEXT_TABLE_MAXIMUM: Final = 0.01

#: SPEC 3.7, decision D2 and question S15-Q8, ``raw-text``. No bound is stated for any other
#: metric: none on ``ned`` in slice 1.5 (S15-Q8), whose value is reported.
_RAW_TEXT_BOUNDS: Final = (
    Bound(metric="text_f1", kind="at least", limit=0.9),
    Bound(metric="heading_f1", kind="at most", limit=0.1),
    Bound(metric="table_cell_f1", kind="at most", limit=FLATTENED_TABLE_CELL_F1),
    Bound(metric="region_recall", kind="at least", limit=RAW_TEXT_RECALL_MINIMUM),
    Bound(metric="footnote_recall", kind="at least", limit=RAW_TEXT_RECALL_MINIMUM),
    *(
        Bound(metric=metric, kind="at most", limit=RAW_TEXT_TABLE_MAXIMUM)
        for metric in ("teds", "teds_s", "grits_con", "grits_top")
    ),
)

BASELINE_ADAPTERS: Final = (EMPTY, RAW_TEXT)

#: Decision D3 of the S1 remainder spec: the oracle row scores at least 0.99 on every metric
#: that applies (expected 1.0). In each metric's direction (S15-Q4): within this distance of
#: its best value. The oracle is a ceiling, not an adapter (``scoring.oracle``).
ORACLE_MARGIN: Final = 0.01

#: The oracle's bound on a metric where higher is better: 0.99, as the report's text states
#: it. How the report words the bound of a metric where lower is better is question S15-Q7.
ORACLE_MINIMUM: Final = Direction.HIGHER_IS_BETTER.best - ORACLE_MARGIN


def _from(start: float, toward: float, margin: float) -> float:
    """The value ``margin`` away from ``start`` toward ``toward``: two ends of [0, 1]."""
    return start + margin if toward > start else start - margin


def _no_worse_than(scorer: Scorer, limit: float) -> Bound:
    higher = scorer.direction is Direction.HIGHER_IS_BETTER
    return Bound(metric=scorer.name, kind="at least" if higher else "at most", limit=limit)


def _no_better_than(scorer: Scorer, limit: float) -> Bound:
    higher = scorer.direction is Direction.HIGHER_IS_BETTER
    return Bound(metric=scorer.name, kind="at most" if higher else "at least", limit=limit)


def _scorers(metrics: Sequence[str]) -> list[Scorer]:
    """The scorers of ``metrics``, in their order, leaving out a metric without one."""
    return [SCORERS[metric] for metric in metrics if metric in SCORERS]


def oracle_bounds(metrics: Sequence[str]) -> tuple[Bound, ...]:
    """The bound of decision D3 on each of ``metrics``, in metric order and its direction."""
    return tuple(
        _no_worse_than(scorer, _from(scorer.best, scorer.worst, ORACLE_MARGIN))
        for scorer in _scorers(metrics)
    )


def is_baseline(adapter: str) -> bool:
    return adapter in BASELINE_ADAPTERS


def baseline_bounds(adapter: str, metrics: Sequence[str]) -> tuple[Bound, ...]:
    """The bounds that apply to ``adapter`` on a run with ``metrics``, in metric order.

    Empty for an adapter that is not a baseline. ``empty``'s bound on each metric is read in
    the metric's direction.
    """
    if adapter == EMPTY:
        return tuple(
            _no_better_than(scorer, _from(scorer.worst, scorer.best, EMPTY_MARGIN))
            for scorer in _scorers(metrics)
        )
    if adapter == RAW_TEXT:
        by_metric = {bound.metric: bound for bound in _RAW_TEXT_BOUNDS}
        return tuple(
            by_metric[scorer.name] for scorer in _scorers(metrics) if scorer.name in by_metric
        )
    return ()
