"""Attempt records (``attempts.jsonl``) and isolation evidence (``evidence.jsonl``).

One attempt is one execution of one engine on one document. Every attempt gets
exactly one record, whatever its outcome (SPEC principle 2). The attempt record
carries the fields SPEC 3.4 lists and nothing else; what the container runtime
reported about the container that ran the attempt goes into a parallel evidence
record with the same identity, which is what V7 and V8 check.

The evidence record also carries the harness's own measurements of the run, so
that an attempt record is a function of its evidence record and the stored
result file alone. The evidence is appended first; if the process dies before
the attempt record follows, a resumed run writes the attempt record from the
evidence instead of running a container that already finished.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, model_validator

from docularity.adapters.contract import OK_STATUS, AdapterName, AttemptStatus, ConfigName
from docularity.corpus.manifest import DocId, Sha256
from docularity.jsonl import read_records

#: How much of a container's stderr the harness keeps (SPEC 3.3: "last 4 KB").
STDERR_TAIL_BYTES = 4096


class AttemptKey(NamedTuple):
    """Identity of an attempt within a run. Resume and completeness are keyed by it."""

    engine: str
    config: str
    doc_id: str
    repetition: int


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Identified(_Model):
    run_id: Annotated[str, Field(min_length=1)]
    engine: AdapterName
    """The adapter name, as listed in the run spec."""
    config: ConfigName
    doc_id: DocId
    repetition: Annotated[int, Field(ge=0)]
    """Zero-based repetition index."""

    @property
    def key(self) -> AttemptKey:
        return AttemptKey(self.engine, self.config, self.doc_id, self.repetition)


class AttemptRecord(_Identified):
    status: AttemptStatus
    output_sha256: Sha256 | None
    """SHA-256 of the UTF-8 bytes of ``output.content``; null unless status is ok."""
    wall_ms: Annotated[float, Field(ge=0)]
    """Wall time of the container run as measured by the harness."""
    exit_code: int | None
    """The container's exit code; null if the harness killed it on timeout."""
    stderr_tail: str
    started_at: str
    finished_at: str

    @model_validator(mode="after")
    def _hash_iff_ok(self) -> AttemptRecord:
        if (self.status == OK_STATUS) != (self.output_sha256 is not None):
            raise ValueError("output_sha256 must be set exactly when status is 'ok'")
        return self

    @property
    def failed(self) -> bool:
        return self.status != OK_STATUS


class MountEvidence(_Model):
    source: str
    destination: str
    read_write: bool
    type: str


class ContainerEvidence(_Identified):
    """What the container runtime reported about the container of one attempt, and
    what the harness measured while it ran."""

    container_id: Annotated[str, Field(min_length=1)]
    container_name: str
    image_ref: str
    """The image reference the harness asked for."""
    image_id: str
    """The image the runtime says the container was created from."""
    argv: tuple[str, ...]
    """The arguments passed to the container (the adapter command line)."""
    network_mode: str
    networks: tuple[str, ...]
    readonly_rootfs: bool
    mounts: tuple[MountEvidence, ...]
    tmpfs: tuple[str, ...]
    input_dir: str
    """Host directory mounted at /in, relative to the run directory."""
    output_dir: str
    """Host directory mounted at /out, relative to the run directory."""
    output_dir_fresh: bool
    """The harness created ``output_dir`` itself, empty, right before this attempt."""
    removed: bool
    """The runtime confirmed that the container was removed after the attempt."""
    oom_killed: bool | None
    timed_out: bool
    """The harness timeout expired and the harness killed the container."""
    exit_code: int | None
    """The container's exit code; null if the harness killed it on timeout."""
    wall_ms: Annotated[float, Field(ge=0)]
    """Wall time of the container run as measured by the harness."""
    stderr_tail: str
    """The last 4 KB of the container's standard error, as the runtime kept them."""
    started_at: str
    finished_at: str
    harness_note: str | None = None
    """Why the harness assigned ``timeout`` or ``malformed``, when it did."""


def read_attempts(path: Path) -> list[AttemptRecord]:
    return read_records(path, AttemptRecord)


def read_evidence(path: Path) -> list[ContainerEvidence]:
    return read_records(path, ContainerEvidence)
