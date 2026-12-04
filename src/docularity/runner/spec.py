"""Run spec (``run.yaml``): what to execute and against which pinned corpus (SPEC 3.4)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal, cast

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
    spec_version: Literal["0.2"]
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


def _sequences_as_tuples(value: object) -> object:
    """The YAML document with every sequence turned into a tuple, and nothing else changed.

    Strict validation takes a tuple field only from a tuple, and a YAML sequence
    is how a run spec writes one, so sequences are converted before validation.
    A set (YAML's ``!!set``) stays a set and is refused: it has no order, and
    the order of engines and metrics is the order of the report.
    """
    if isinstance(value, dict):
        mapping = cast("dict[object, object]", value)
        return {key: _sequences_as_tuples(item) for key, item in mapping.items()}
    if isinstance(value, list):
        return tuple(_sequences_as_tuples(item) for item in cast("list[object]", value))
    return value


def parse_run_spec(raw: bytes, path: Path) -> LoadedRunSpec:
    """The run spec in ``raw``, which was read from ``path``.

    The run spec is read strictly (SPEC 3.4; ADR 0022, decision C5, which
    settles question Q35): a value of the wrong type is an error, never
    converted. The string ``"1"`` is not the integer 1, ``true`` is neither a
    number nor a count, and bytes are not a name. A whole number is a number,
    so ``timeout_s: 60`` stays valid. A mapping that repeats a key is refused
    as well (decision record 0029): with lenient reading, two files that differ
    in bytes, and so in their pinned hash, could describe the same run, and a
    reader of the file could take a value for the one in force that is not.

    A refusal names the place and the reason and never renders the offending
    value: a run spec is also read from run directories under verification,
    where the file may be anything, and rendering a value can cost far more
    than reading it did.
    """
    try:
        document = _sequences_as_tuples(parse_yaml(raw, unique_keys=True))
        spec = RunSpec.model_validate(document, strict=True)
    except YamlError as exc:
        raise RunSpecError(f"{path} is not a valid run spec: {exc}") from exc
    except ValidationError as exc:
        raise RunSpecError(f"{path} is not a valid run spec: {validation_problem(exc)}") from exc
    except RecursionError as exc:
        raise RunSpecError(f"{path} is not a valid run spec: nested too deeply") from exc
    return LoadedRunSpec(spec=spec, path=path.resolve(), raw=raw, sha256=sha256_bytes(raw))


def load_run_spec(path: Path) -> LoadedRunSpec:
    if not path.is_file():
        raise RunSpecError(f"run spec not found: {path}")
    return parse_run_spec(path.read_bytes(), path)
