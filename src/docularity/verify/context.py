"""What the checks read, loaded leniently.

``verify`` is run on directories that may be broken in any way, so nothing here
assumes a healthy run. Each accessor either returns the parsed artifact or
raises :class:`UnavailableError` with the reason, which the calling check reports as
a finding. Artifacts are parsed once and shared between checks.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from docularity.corpus.manifest import LoadedManifest, load_manifest
from docularity.jsonl import JsonlError
from docularity.report.model import Report
from docularity.runner.attempts import AttemptKey, AttemptRecord, read_attempts
from docularity.runner.context import RunContext, RunLoadError, load_run
from docularity.runner.layout import RunLayout, RunState
from docularity.runner.receipt import Receipt, read_receipt
from docularity.runner.spec import LoadedRunSpec, RunSpecError, load_run_spec
from docularity.scoring.aggregate import DocRef, EngineKey, expected_keys
from docularity.scoring.records import ScoreRecord, read_scores


class UnavailableError(Exception):
    """An artifact a check needs is missing or cannot be read."""


@dataclass
class VerifyContext:
    run_dir: Path
    repo: Path | None = None
    corpus_manifest: Path | None = None
    _cache: dict[str, object] = field(default_factory=dict[str, object], repr=False)

    @property
    def layout(self) -> RunLayout:
        return RunLayout(self.run_dir.resolve())

    def _once[T](self, name: str, load: Callable[[], T]) -> T:
        if name not in self._cache:
            try:
                self._cache[name] = load()
            except UnavailableError as exc:
                self._cache[name] = exc
        cached = self._cache[name]
        if isinstance(cached, UnavailableError):
            raise cached
        return cached  # type: ignore[return-value]

    # ------------------------------------------------------------ artifacts

    def state(self) -> RunState:
        def load() -> RunState:
            path = self.layout.state
            if not path.is_file():
                raise UnavailableError(f"{path.name} is missing: not a run directory")
            try:
                return RunState.model_validate_json(path.read_bytes())
            except ValidationError as exc:
                raise UnavailableError(f"{path.name} is invalid: {exc}") from exc

        return self._once("state", load)

    def spec(self) -> LoadedRunSpec:
        def load() -> LoadedRunSpec:
            try:
                return load_run_spec(self.layout.spec)
            except RunSpecError as exc:
                raise UnavailableError(str(exc)) from exc

        return self._once("spec", load)

    def manifest(self) -> LoadedManifest:
        """The corpus manifest, which must carry the hash pinned in the run spec."""

        def load() -> LoadedManifest:
            path = self.corpus_manifest or self.layout.resolve(self.state().corpus_manifest)
            if not path.is_file():
                raise UnavailableError(f"corpus manifest not found: {path}")
            try:
                manifest = load_manifest(path)
            except ValidationError as exc:
                raise UnavailableError(f"corpus manifest is invalid: {exc}") from exc
            pinned = self.spec().spec.corpus.sha256
            if manifest.sha256 != pinned:
                raise UnavailableError(
                    f"corpus manifest hash {manifest.sha256} differs from the hash pinned "
                    f"in the run spec ({pinned})"
                )
            return manifest

        return self._once("manifest", load)

    def attempts(self) -> list[AttemptRecord]:
        def load() -> list[AttemptRecord]:
            path = self.layout.attempts
            if not path.is_file():
                raise UnavailableError(f"{path.name} is missing")
            try:
                return read_attempts(path)
            except JsonlError as exc:
                raise UnavailableError(str(exc)) from exc

        return self._once("attempts", load)

    def scores(self) -> list[ScoreRecord]:
        def load() -> list[ScoreRecord]:
            path = self.layout.scores
            if not path.is_file():
                raise UnavailableError(f"{path.name} is missing: run `docularity score`")
            try:
                return read_scores(path)
            except JsonlError as exc:
                raise UnavailableError(str(exc)) from exc

        return self._once("scores", load)

    def receipt(self) -> Receipt:
        def load() -> Receipt:
            path = self.layout.receipt
            if not path.is_file():
                raise UnavailableError(f"{path.name} is missing: the run did not complete")
            try:
                return read_receipt(path)
            except ValidationError as exc:
                raise UnavailableError(f"{path.name} is invalid: {exc}") from exc

        return self._once("receipt", load)

    def report(self) -> Report:
        def load() -> Report:
            path = self.layout.report_json
            if not path.is_file():
                raise UnavailableError(f"{path.name} is missing: run `docularity report`")
            try:
                return Report.model_validate_json(path.read_bytes())
            except ValidationError as exc:
                raise UnavailableError(f"{path.name} is invalid: {exc}") from exc

        return self._once("report", load)

    def run(self) -> RunContext:
        """The run as the scoring and reporting steps load it, pins checked."""

        def load() -> RunContext:
            try:
                return load_run(self.run_dir, corpus_manifest=self.corpus_manifest)
            except RunLoadError as exc:
                raise UnavailableError(str(exc)) from exc

        return self._once("run", load)

    # -------------------------------------------------------------- derived

    def docs(self) -> tuple[DocRef, ...]:
        return tuple(
            DocRef(entry.id, entry.category) for entry in self.manifest().manifest.documents
        )

    def engines(self) -> tuple[EngineKey, ...]:
        return tuple(
            EngineKey(engine.adapter, engine.config) for engine in self.spec().spec.engines
        )

    def expected_keys(self) -> list[AttemptKey]:
        return expected_keys(self.docs(), self.engines(), self.spec().spec.repetitions)


def describe(key: AttemptKey) -> str:
    return f"{key.engine}/{key.config}/{key.doc_id}#{key.repetition}"
