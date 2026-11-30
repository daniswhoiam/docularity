"""Run spec (``run.yaml``): what to execute and against which pinned corpus (SPEC 3.4)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from docularity.adapters.contract import AdapterName, ConfigName
from docularity.canonical import sha256_bytes
from docularity.corpus.manifest import Sha256
from docularity.jsonl import validation_problem
from docularity.yamlio import YamlError, parse_yaml

DEFAULT_TIMEOUT_S = 60.0

#: The longest per-document timeout a run spec may set: one day. The timeout must
#: be able to fire (SPEC 3.3); an infinite or astronomically large one never does,
#: and a single hanging engine would then hang the run.
MAX_TIMEOUT_S = 86400.0

#: The most repetitions a run spec may ask for. Every step expands engines x
#: documents x repetitions attempt keys, so an unbounded value written as a few
#: bytes would exhaust memory instead of being refused.
MAX_REPETITIONS = 100


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EngineRef(_Model):
    """One engine under test: an adapter directory name plus one of its configs."""

    adapter: AdapterName
    config: ConfigName = "default"


class CorpusRef(_Model):
    manifest: Annotated[str, Field(min_length=1)]
    """Path to ``corpus.json``, relative to the run spec file."""
    sha256: Sha256
    """SHA-256 of the manifest file. The run refuses to start if it differs."""


class RunSpec(_Model):
    spec_version: Literal["0.1"]
    corpus: CorpusRef
    engines: Annotated[tuple[EngineRef, ...], Field(min_length=1)]
    timeout_s: Annotated[float, Field(gt=0, le=MAX_TIMEOUT_S, allow_inf_nan=False)] = (
        DEFAULT_TIMEOUT_S
    )
    repetitions: Annotated[int, Field(ge=1, le=MAX_REPETITIONS)] = 1
    metrics: Annotated[tuple[str, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _no_duplicates(self) -> RunSpec:
        pairs = [(engine.adapter, engine.config) for engine in self.engines]
        if len(set(pairs)) != len(pairs):
            raise ValueError("run spec lists the same adapter and config twice")
        if len(set(self.metrics)) != len(self.metrics):
            raise ValueError("run spec lists the same metric twice")
        return self


class RunSpecError(ValueError):
    """The run spec file is missing or invalid."""


class LoadedRunSpec(BaseModel):
    """A run spec with its raw bytes: the hash pinned in the receipt is of those bytes."""

    model_config = ConfigDict(frozen=True)

    spec: RunSpec
    path: Path
    raw: bytes
    sha256: str

    def manifest_path(self) -> Path:
        return (self.path.parent / self.spec.corpus.manifest).resolve()


def parse_run_spec(raw: bytes, path: Path) -> LoadedRunSpec:
    """The run spec in ``raw``, which was read from ``path``.

    A refusal names the place and the reason and never renders the offending
    value: a run spec is also read from run directories under verification,
    where the file may be anything, and rendering a value can cost far more
    than reading it did.
    """
    try:
        spec = RunSpec.model_validate(parse_yaml(raw))
    except YamlError as exc:
        raise RunSpecError(f"{path} is not a valid run spec: {exc}") from exc
    except ValidationError as exc:
        raise RunSpecError(f"{path} is not a valid run spec: {validation_problem(exc)}") from exc
    return LoadedRunSpec(spec=spec, path=path.resolve(), raw=raw, sha256=sha256_bytes(raw))


def load_run_spec(path: Path) -> LoadedRunSpec:
    if not path.is_file():
        raise RunSpecError(f"run spec not found: {path}")
    return parse_run_spec(path.read_bytes(), path)
