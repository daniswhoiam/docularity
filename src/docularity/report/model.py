"""The report as data (``report.json``).

Everything the Markdown report shows is in here, and nothing else is: the
Markdown is rendered from this model alone. A report never carries a composite
score or a ranking (SPEC principle 7), and engines appear in run-spec order.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from docularity.baselines import BoundKind
from docularity.runner.receipt import Receipt
from docularity.scoring.aggregate import GroupAggregate, PairwiseAggregate


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CorpusSummary(_Model):
    manifest_sha256: str
    n_documents: int
    categories: dict[str, int]
    """Category -> number of documents."""
    producers: dict[str, int]
    """Producer -> number of documents it wrote."""


class EngineReport(_Model):
    adapter: str
    config: str
    engine: str
    engine_version: str
    license: str
    nondeterministic: bool
    image_digest: str | None
    overall: GroupAggregate
    by_category: dict[str, GroupAggregate]
    by_producer: dict[str, GroupAggregate]
    """Producer -> the same group over the documents it wrote (S1 remainder spec, WP5)."""


class BaselineCheck(_Model):
    """One bound of SPEC 3.7 next to what the baseline scored."""

    metric: str
    kind: BoundKind
    limit: float
    observed: float | None
    """The baseline's mean over the documents the metric applies to, or over their reference
    tables for a metric scored per table; null if there are none."""
    n_docs: int
    n_samples: int
    """Number of values ``observed`` is the mean of: ``n_docs``, or the number of reference
    tables of those documents for a metric scored per table."""
    within: bool | None
    """Whether the bound holds; null if the metric applies to no document of the corpus."""


class BaselineReport(_Model):
    adapter: str
    config: str
    checks: tuple[BaselineCheck, ...]


class OracleReport(_Model):
    """The oracle row (decision D3): every document's reference rendering, scored.

    Its records are in ``oracle.jsonl`` (question Q119); it is aggregated like an engine
    over the same documents, and bounded at 0.99 on every metric that applies.
    """

    overall: GroupAggregate
    by_category: dict[str, GroupAggregate]
    by_producer: dict[str, GroupAggregate]
    checks: tuple[BaselineCheck, ...]
    """The bound of decision D3 on every metric of the run, next to the overall mean."""


class BootstrapSummary(_Model):
    """How the confidence intervals of this report were computed."""

    version: str
    resamples: int
    seed: int
    confidence: float


class Report(_Model):
    schema_version: Literal["4"]
    """4: every engine carries ``by_producer``, the breakdown by producer next to the one
    by category, and the report carries the ``oracle`` row (S1 remainder spec, WP5;
    decision D3). 3: every group carries ``n_unscorable`` and ``unscorable_rate``, and its
    ``status_counts`` count ``unscorable`` (decision D8)."""
    run_id: str
    spec_version: str
    policy_version: str
    metrics: tuple[str, ...]
    repetitions: int
    timeout_s: float
    corpus: CorpusSummary
    engines: tuple[EngineReport, ...]
    pairwise: tuple[PairwiseAggregate, ...]
    """Every pair of engines, in run-spec order, compared over all documents."""
    baselines: tuple[BaselineReport, ...]
    """The baseline adapters of SPEC 3.7 that took part in the run, with their bounds."""
    oracle: OracleReport
    """The oracle row, next to the baselines (decision D3)."""
    bootstrap: BootstrapSummary
    receipt: Receipt
    known_limitations: tuple[str, ...]
