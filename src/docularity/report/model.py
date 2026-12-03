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


class BaselineCheck(_Model):
    """One bound of SPEC 3.7 next to what the baseline scored."""

    metric: str
    kind: BoundKind
    limit: float
    observed: float | None
    """The baseline's mean over the documents the metric applies to; null if there are none."""
    n_docs: int
    within: bool | None
    """Whether the bound holds; null if the metric applies to no document of the corpus."""


class BaselineReport(_Model):
    adapter: str
    config: str
    checks: tuple[BaselineCheck, ...]


class BootstrapSummary(_Model):
    """How the confidence intervals of this report were computed."""

    version: str
    resamples: int
    seed: int
    confidence: float


class Report(_Model):
    schema_version: Literal["3"]
    """3: every group carries ``n_unscorable`` and ``unscorable_rate``, and its
    ``status_counts`` count ``unscorable`` (decision D8 of the S1 remainder spec)."""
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
    bootstrap: BootstrapSummary
    receipt: Receipt
    known_limitations: tuple[str, ...]
