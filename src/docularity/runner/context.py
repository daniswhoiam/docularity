"""Loading a run directory for the steps that come after execution.

``score``, ``report`` and ``verify`` all start from the same files. This module
reads them and cross-checks the pins that tie them together, so that no later
step can quietly work on a corpus or a spec other than the one the run used.

Every problem becomes a :class:`RunLoadError`, never a traceback. A run
directory may come from elsewhere and may hold anything readable in place of a
run file, so a message says where and why a file is wrong, never what it
contains.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from docularity.canonical import sha256_bytes
from docularity.corpus.manifest import LoadedManifest, Manifest
from docularity.jsonl import (
    FileReadError,
    JsonlError,
    describe_error,
    read_regular_file,
    sha256_regular_file,
    validation_problem,
)
from docularity.runner.attempts import AttemptKey, AttemptRecord, read_attempts
from docularity.runner.layout import RunLayout, RunState
from docularity.runner.receipt import Receipt
from docularity.runner.spec import LoadedRunSpec, RunSpecError, parse_run_spec
from docularity.scoring.aggregate import DocRef, EngineKey, expected_keys


class RunLoadError(Exception):
    """A run directory is incomplete, unreadable or inconsistent with its pins."""


@dataclass(frozen=True)
class RunContext:
    layout: RunLayout
    spec: LoadedRunSpec
    state: RunState
    manifest: LoadedManifest
    attempts: tuple[AttemptRecord, ...]
    receipt: Receipt

    @property
    def docs(self) -> tuple[DocRef, ...]:
        return tuple(DocRef(entry.id, entry.category) for entry in self.manifest.manifest.documents)

    @property
    def engines(self) -> tuple[EngineKey, ...]:
        return tuple(EngineKey(engine.adapter, engine.config) for engine in self.spec.spec.engines)

    @property
    def expected_keys(self) -> list[AttemptKey]:
        return expected_keys(self.docs, self.engines, self.spec.spec.repetitions)


def run_layout(run_dir: Path) -> RunLayout:
    try:
        return RunLayout(run_dir.resolve())
    except (OSError, ValueError, RuntimeError) as exc:
        raise RunLoadError(f"{run_dir} cannot be resolved: {describe_error(exc)}") from exc


def read_run_file(path: Path, *, missing: str) -> bytes:
    """The bytes of a file the run needs; ``missing`` is the message if it does not exist."""
    try:
        data = read_regular_file(path)
    except FileReadError as exc:
        raise RunLoadError(str(exc)) from exc
    if data is None:
        raise RunLoadError(missing)
    return data


def load_run_file[M: BaseModel](path: Path, model: type[M], *, missing: str) -> M:
    """A JSON file of the run, validated against ``model``."""
    data = read_run_file(path, missing=missing)
    try:
        return model.model_validate_json(data)
    except ValidationError as exc:
        raise RunLoadError(f"{path} is invalid: {validation_problem(exc)}") from exc


def read_state(layout: RunLayout) -> RunState:
    return load_run_file(
        layout.state,
        RunState,
        missing=f"{layout.root} is not a run directory (no {layout.state.name})",
    )


def read_run_spec(path: Path) -> LoadedRunSpec:
    data = read_run_file(path, missing=f"run spec not found: {path}")
    try:
        return parse_run_spec(data, path)
    except RunSpecError as exc:
        raise RunLoadError(f"{path} is not a valid run spec: {_spec_problem(exc)}") from exc


def _spec_problem(exc: RunSpecError) -> str:
    """Why a run spec was refused, from the error underneath: its message quotes the file."""
    cause = exc.__cause__
    if isinstance(cause, ValidationError | UnicodeDecodeError):
        return describe_error(cause)
    if isinstance(cause, yaml.MarkedYAMLError) and cause.problem_mark is not None:
        mark = cause.problem_mark
        return f"not valid YAML (line {mark.line + 1}, column {mark.column + 1})"
    if isinstance(cause, yaml.YAMLError):
        return "not valid YAML"
    return "refused"


def manifest_location(layout: RunLayout, state: RunState) -> Path:
    """Where ``run.json`` says the corpus manifest is."""
    try:
        return layout.resolve(state.corpus_manifest)
    except (OSError, ValueError, RuntimeError) as exc:
        raise RunLoadError(
            f"{layout.state}: corpus_manifest cannot be resolved: {describe_error(exc)}"
        ) from exc


def load_pinned_manifest(path: Path, pinned: str) -> LoadedManifest:
    """The corpus manifest at ``path``, which must hash to ``pinned``.

    The hash is compared before anything is parsed: a path that leads to some
    other file is refused without that file being read as a manifest.
    """
    try:
        digest = sha256_regular_file(path)
    except FileReadError as exc:
        raise RunLoadError(f"corpus manifest: {exc}") from exc
    if digest is None:
        raise RunLoadError(f"corpus manifest not found: {path}")
    if digest != pinned:
        raise RunLoadError(
            f"corpus manifest hash {digest} differs from the hash pinned in the run spec ({pinned})"
        )
    data = read_run_file(path, missing=f"corpus manifest not found: {path}")
    if sha256_bytes(data) != pinned:
        raise RunLoadError(f"corpus manifest {path} changed while it was being read")
    try:
        manifest = Manifest.model_validate_json(data)
    except ValidationError as exc:
        raise RunLoadError(
            f"{path} is not a valid corpus manifest: {validation_problem(exc)}"
        ) from exc
    return LoadedManifest(manifest=manifest, path=path.resolve(), sha256=pinned)


def load_run(run_dir: Path, *, corpus_manifest: Path | None = None) -> RunContext:
    """Load a completed run and check its pins.

    ``corpus_manifest`` overrides the manifest location recorded in ``run.json``
    (for a corpus that was moved). The manifest's hash must still equal the one
    pinned in the run spec and in the receipt.
    """
    layout = run_layout(run_dir)
    state = read_state(layout)
    spec = read_run_spec(layout.spec)
    receipt = load_run_file(
        layout.receipt,
        Receipt,
        missing=(
            f"{layout.root} has no receipt: the run did not complete. Resume it with "
            "`docularity run` before scoring, reporting or verifying."
        ),
    )
    manifest = load_pinned_manifest(
        corpus_manifest or manifest_location(layout, state), spec.spec.corpus.sha256
    )

    if receipt.corpus_manifest_sha256 != manifest.sha256:
        raise RunLoadError("receipt pins a different corpus manifest than the run spec")
    if receipt.run_spec_sha256 != spec.sha256:
        raise RunLoadError("receipt pins a different run spec than the one in the run directory")
    if receipt.run_id != state.run_id:
        raise RunLoadError("receipt and run.json disagree on the run id")

    try:
        attempts = read_attempts(layout.attempts)
    except JsonlError as exc:
        raise RunLoadError(str(exc)) from exc

    return RunContext(
        layout=layout,
        spec=spec,
        state=state,
        manifest=manifest,
        attempts=tuple(attempts),
        receipt=receipt,
    )
