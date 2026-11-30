"""Receipt (``receipt.json``): everything a result is pinned to (SPEC 3.4, principle 4).

The execution part is written once, by ``docularity run``. The ``scoring`` part is
written by ``docularity score`` and records what scored the attempts. A receipt
without a scoring part is incomplete (V9).
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from docularity.adapters.contract import AdapterName, ConfigName
from docularity.canonical import pretty_json, write_text_atomic
from docularity.corpus.manifest import Sha256


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HarnessVersion(_Model):
    version: str
    """The package version."""
    git_sha: str | None
    """Commit the harness ran from; null if it did not run from a git checkout."""
    dirty: bool | None
    """True if the checkout had uncommitted changes; null if unknown."""


class HostInfo(_Model):
    os: str
    machine: str
    cpu: str
    cpu_count: int
    ram_bytes: int
    python: str
    unicode_data: str
    """Unicode database version of the interpreter; normalization and tokenization depend on it."""
    container_runtime: str
    container_client_version: str
    container_server_version: str
    container_os: str
    container_arch: str
    container_cpus: int
    container_mem_bytes: int


class EngineReceipt(_Model):
    """One engine as it actually ran."""

    adapter: AdapterName
    config: ConfigName
    engine: str
    engine_version: str
    license: str
    nondeterministic: bool
    image_declared: str
    """The ``image`` value of adapter.yaml at run time."""
    image_digest: str | None
    """The ``sha256:...`` digest of ``image_declared``; null if it names none. The
    runner starts a run only once the runtime confirmed this digest for the
    image: see ``image_repo_digests``."""
    image_repo_digests: tuple[str, ...]
    """Every ``repo@sha256:...`` name the runtime knew the image by when the run
    started, sorted. This is what the runtime itself said about the image it
    was about to run, and what ties ``image_id`` to the declared digest: the
    declared reference is one of these names, or ``image_id`` is the digest."""
    image_id: str
    """The runtime's image ID. Every container of this engine must report it."""


class ScoringEnvironment(_Model):
    """What the scores depend on besides the scorers themselves.

    Normalization and tokenization use the interpreter's Unicode database, and
    engine output is parsed by third-party parsers. A different version of any
    of them can change a score, so they are pinned next to the scorer versions.
    """

    python: str
    unicode_data: str
    packages: dict[str, str]
    """Distribution name -> installed version of every parser the scorers use."""


class ScoringReceipt(_Model):
    harness: HarnessVersion
    policy_version: str
    scorer_versions: dict[str, str]
    """Metric name -> scorer version, for every metric in the run spec."""
    component_versions: dict[str, str]
    """Versions of shared scoring components (normalizer, tokenizer, projections)."""
    environment: ScoringEnvironment


class Receipt(_Model):
    schema_version: Literal["1"]
    run_id: Annotated[str, Field(min_length=1)]
    spec_version: str
    run_spec_sha256: Sha256
    corpus_manifest_sha256: Sha256
    engines: Annotated[tuple[EngineReceipt, ...], Field(min_length=1)]
    harness: HarnessVersion
    policy_version: str
    host: HostInfo
    started_at: str
    finished_at: str
    scoring: ScoringReceipt | None = None


def read_receipt(path: Path) -> Receipt:
    return Receipt.model_validate_json(path.read_bytes())


def write_receipt(path: Path, receipt: Receipt) -> None:
    write_text_atomic(path, pretty_json(receipt))
