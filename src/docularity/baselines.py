"""The baseline adapters of SPEC 3.7 and the bounds their scores must stay within.

SPEC 3.7 defines two adapters that are not engines under test but instruments
for testing the scorers:

==========  =============================  ==========================================
Adapter     Expected behaviour             Bounds
==========  =============================  ==========================================
``empty``   outputs nothing                all metrics <= 0.01
``raw-text``  plain text dump, no structure  ``text_f1`` >= 0.9; ``heading_f1`` <= 0.1;
                                           ``table_cell_f1`` <= the value the policy
                                           implies for flattened text
==========  =============================  ==========================================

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

EMPTY: Final = "empty"
RAW_TEXT: Final = "raw-text"

#: SPEC 3.7, ``empty``: "all metrics <= 0.01".
EMPTY_MAXIMUM: Final = 0.01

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


#: SPEC 3.7, ``raw-text``. No bound is stated for any other metric.
_RAW_TEXT_BOUNDS: Final = (
    Bound(metric="text_f1", kind="at least", limit=0.9),
    Bound(metric="heading_f1", kind="at most", limit=0.1),
    Bound(metric="table_cell_f1", kind="at most", limit=FLATTENED_TABLE_CELL_F1),
)

BASELINE_ADAPTERS: Final = (EMPTY, RAW_TEXT)


def is_baseline(adapter: str) -> bool:
    return adapter in BASELINE_ADAPTERS


def baseline_bounds(adapter: str, metrics: Sequence[str]) -> tuple[Bound, ...]:
    """The bounds that apply to ``adapter`` on a run with ``metrics``, in metric order.

    Empty for an adapter that is not a baseline.
    """
    if adapter == EMPTY:
        return tuple(
            Bound(metric=metric, kind="at most", limit=EMPTY_MAXIMUM) for metric in metrics
        )
    if adapter == RAW_TEXT:
        by_metric = {bound.metric: bound for bound in _RAW_TEXT_BOUNDS}
        return tuple(by_metric[metric] for metric in metrics if metric in by_metric)
    return ()
