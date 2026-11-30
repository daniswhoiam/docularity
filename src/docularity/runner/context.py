"""Loading a run directory for the steps that come after execution.

``score``, ``report`` and ``verify`` all start from the same files. This module
reads them and cross-checks the pins that tie them together, so that no later
step can quietly work on a corpus or a spec other than the one the run used.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from docularity.corpus.manifest import LoadedManifest, load_manifest
from docularity.jsonl import JsonlError
from docularity.runner.attempts import AttemptKey, AttemptRecord, read_attempts
from docularity.runner.layout import RunLayout, RunState
from docularity.runner.receipt import Receipt, read_receipt
from docularity.runner.spec import LoadedRunSpec, RunSpecError, load_run_spec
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


def read_state(layout: RunLayout) -> RunState:
    if not layout.state.is_file():
        raise RunLoadError(f"{layout.root} is not a run directory (no {layout.state.name})")
    try:
        return RunState.model_validate_json(layout.state.read_bytes())
    except ValidationError as exc:
        raise RunLoadError(f"{layout.state} is invalid: {exc}") from exc


def load_run(run_dir: Path, *, corpus_manifest: Path | None = None) -> RunContext:
    """Load a completed run and check its pins.

    ``corpus_manifest`` overrides the manifest location recorded in ``run.json``
    (for a corpus that was moved). The manifest's hash must still equal the one
    pinned in the run spec and in the receipt.
    """
    layout = RunLayout(run_dir.resolve())
    state = read_state(layout)

    try:
        spec = load_run_spec(layout.spec)
    except RunSpecError as exc:
        raise RunLoadError(str(exc)) from exc

    if not layout.receipt.is_file():
        raise RunLoadError(
            f"{layout.root} has no receipt: the run did not complete. Resume it with "
            "`docularity run` before scoring, reporting or verifying."
        )
    try:
        receipt = read_receipt(layout.receipt)
    except ValidationError as exc:
        raise RunLoadError(f"{layout.receipt} is invalid: {exc}") from exc

    manifest_path = corpus_manifest or layout.resolve(state.corpus_manifest)
    if not manifest_path.is_file():
        raise RunLoadError(f"corpus manifest not found: {manifest_path}")
    try:
        manifest = load_manifest(manifest_path)
    except ValidationError as exc:
        raise RunLoadError(f"{manifest_path} is not a valid corpus manifest: {exc}") from exc

    if manifest.sha256 != spec.spec.corpus.sha256:
        raise RunLoadError(
            f"corpus manifest hash {manifest.sha256} differs from the hash pinned in the "
            f"run spec ({spec.spec.corpus.sha256})"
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
