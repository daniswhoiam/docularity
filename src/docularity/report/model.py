"""The report as data (``report.json``).

Everything the Markdown report shows is in here, and nothing else is: the
Markdown is rendered from this model alone. A report never carries a composite
score or a ranking (SPEC principle 7), and engines appear in run-spec order.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from docularity.runner.receipt import Receipt
from docularity.scoring.aggregate import GroupAggregate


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


class Report(_Model):
    schema_version: Literal["1"]
    run_id: str
    spec_version: str
    policy_version: str
    metrics: tuple[str, ...]
    repetitions: int
    timeout_s: float
    corpus: CorpusSummary
    engines: tuple[EngineReport, ...]
    receipt: Receipt
    known_limitations: tuple[str, ...]
