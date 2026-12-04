"""What the checks read, loaded leniently.

``verify`` is run on directories that may be broken in any way, so nothing here
assumes a healthy run. Each accessor either returns the parsed artifact or
raises :class:`UnavailableError` with the reason, which the calling check reports as
a finding. Artifacts are parsed once and shared between checks. A reason never
quotes what a file contains: the files of a directory under verification may
be anything readable, and findings end up in ``verify.json``.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

from docularity.adapters.runtime import ContainerRuntime
from docularity.corpus.manifest import LoadedManifest
from docularity.jsonl import describe_error, read_records
from docularity.paths import adapters_of, core_package, producers_of, scorer_fixtures_of
from docularity.report.model import Report
from docularity.runner.attempts import (
    AttemptKey,
    AttemptRecord,
    ContainerEvidence,
    read_attempts,
    read_evidence,
)
from docularity.runner.context import (
    RunContext,
    RunLoadError,
    load_pinned_manifest,
    load_run,
    load_run_file,
    manifest_location,
    read_run_file,
    read_run_spec,
    read_state,
)
from docularity.runner.layout import RunLayout, RunState
from docularity.runner.receipt import Receipt
from docularity.runner.spec import LoadedRunSpec
from docularity.scoring.aggregate import DocRef, EngineKey, document_refs
from docularity.scoring.records import ScoreRecord, read_scores


class UnavailableError(Exception):
    """An artifact a check needs is missing or cannot be read."""


def _available[T](load: Callable[[], T]) -> T:
    """``load()``, with every way of failing to read turned into :class:`UnavailableError`."""
    try:
        return load()
    except RunLoadError as exc:
        raise UnavailableError(str(exc)) from exc
    except (OSError, ValueError) as exc:
        raise UnavailableError(describe_error(exc)) from exc


def _json[M: BaseModel](path: Path, model: type[M], hint: str) -> M:
    return load_run_file(path, model, missing=f"{path.name} is missing: {hint}")


def _jsonl[T](path: Path, read: Callable[[Path], list[T]], hint: str = "") -> list[T]:
    """A JSON Lines file of the run, which unlike an empty one must exist."""
    if not path.exists():
        raise UnavailableError(f"{path.name} is missing" + (f": {hint}" if hint else ""))
    return read(path)


@dataclass
class VerifyContext:
    """A run directory and what else the checks may look at.

    Everything besides ``run_dir`` is optional and says where the harness
    itself is: the checkout it runs from, its adapters, its scorer fixtures, its
    own source, and a container runtime. A check that needs one of them and
    does not get it fails with that as its finding.
    """

    run_dir: Path
    repo: Path | None = None
    """The checkout the running harness was imported from, if it runs from one."""
    corpus_manifest: Path | None = None
    """The corpus manifest to use instead of the one ``run.json`` points at."""
    adapters_dir: Path | None = None
    """The adapters of the harness. Default: the ``adapters`` directory of ``repo``."""
    fixtures_dir: Path | None = None
    """The declared scorer fixtures. Default: those of ``repo``."""
    producers_dir: Path | None = None
    """The producers of the harness, whose images it pins. Default: those of ``repo``."""
    core_dir: Path | None = None
    """The source of the core package. Default: the package that is running."""
    runtime: ContainerRuntime | None = None
    """A container runtime, for the check that converts documents again."""
    sample_seed: int | None = None
    """A seed of the verifier's own for the sample of attempts that are converted
    again. Without one the sample follows from the run alone."""
    jobs: int = 1
    """How many processes may score the outputs again (V4, V6). It changes how long the
    checks take and nothing they find (:mod:`docularity.scoring.pool`)."""
    _cache: dict[str, object] = field(default_factory=dict[str, object], repr=False)

    @property
    def layout(self) -> RunLayout:
        """The run directory's layout; a path that cannot be resolved is used as given."""
        try:
            return RunLayout(self.run_dir.resolve())
        except (OSError, ValueError, RuntimeError):
            return RunLayout(self.run_dir)

    def within_run(self, text: str) -> str:
        """``text`` with the run directory's own path left out of the paths it names.

        Findings are stored in ``verify.json``, which should read the same wherever
        the run directory lies. A path inside the run directory becomes relative
        to it, and the run directory named by itself becomes "the run directory".
        """
        root = str(self.layout.root)
        return text.replace(f"{root}{os.sep}", "").replace(root, "the run directory")

    def _once[T](self, name: str, load: Callable[[], T]) -> T:
        if name not in self._cache:
            try:
                self._cache[name] = _available(load)
            except UnavailableError as exc:
                self._cache[name] = exc
        cached = self._cache[name]
        if isinstance(cached, UnavailableError):
            raise cached
        return cached  # type: ignore[return-value]

    # ------------------------------------------------------------ artifacts

    def state(self) -> RunState:
        return self._once("state", lambda: read_state(self.layout))

    def spec(self) -> LoadedRunSpec:
        return self._once("spec", lambda: read_run_spec(self.layout.spec))

    def manifest(self) -> LoadedManifest:
        """The corpus manifest, which must carry the hash pinned in the run spec."""

        def load() -> LoadedManifest:
            path = self.corpus_manifest or manifest_location(self.layout, self.state())
            return load_pinned_manifest(path, self.spec().spec.corpus.sha256)

        return self._once("manifest", load)

    def attempts(self) -> list[AttemptRecord]:
        return self._once("attempts", lambda: _jsonl(self.layout.attempts, read_attempts))

    def evidence(self) -> list[ContainerEvidence]:
        return self._once("evidence", lambda: _jsonl(self.layout.evidence, read_evidence))

    def scores(self) -> list[ScoreRecord]:
        hint = "run `docularity score`"
        return self._once("scores", lambda: _jsonl(self.layout.scores, read_scores, hint))

    def oracle_bytes(self) -> bytes:
        """``oracle.jsonl`` as it is written: the oracle row (decision D3, question Q119)."""
        missing = f"{self.layout.oracle.name} is missing: run `docularity score`"
        return self._once(
            "oracle_bytes", lambda: read_run_file(self.layout.oracle, missing=missing)
        )

    def oracle(self) -> list[ScoreRecord]:
        """The oracle row's records, read strictly (decision D3, question Q119)."""
        hint = "run `docularity score`"
        return self._once(
            "oracle",
            lambda: _jsonl(self.layout.oracle, lambda path: read_records(path, ScoreRecord), hint),
        )

    def receipt(self) -> Receipt:
        hint = "the run did not complete"
        return self._once("receipt", lambda: _json(self.layout.receipt, Receipt, hint))

    def report(self) -> Report:
        hint = "run `docularity report`"
        return self._once("report", lambda: _json(self.layout.report_json, Report, hint))

    def report_bytes(self) -> bytes:
        """``report.json`` as it is written, for checks that judge its form."""
        missing = f"{self.layout.report_json.name} is missing: run `docularity report`"
        return self._once(
            "report_bytes", lambda: read_run_file(self.layout.report_json, missing=missing)
        )

    def run(self) -> RunContext:
        """The run as the scoring and reporting steps load it, pins checked."""
        return self._once(
            "run", lambda: load_run(self.run_dir, corpus_manifest=self.corpus_manifest)
        )

    # ---------------------------------------------------------- the harness

    def adapters(self) -> Path:
        """The directory that holds the adapters of the harness."""
        if self.adapters_dir is not None:
            return self.adapters_dir
        if self.repo is not None:
            return adapters_of(self.repo)
        raise UnavailableError(
            "the adapters of the harness are unknown: it does not run from a checkout "
            "and no adapters directory was given"
        )

    def scorer_fixtures(self) -> Path:
        """The directory that holds the declared scorer fixtures."""
        if self.fixtures_dir is not None:
            return self.fixtures_dir
        if self.repo is not None:
            return scorer_fixtures_of(self.repo)
        raise UnavailableError(
            "the scorer fixtures are unknown: the harness does not run from a checkout "
            "and no fixtures directory was given"
        )

    def producers(self) -> Path:
        """The directory that pins the producer images of the harness (``producers``).

        Never the checkout the working directory is in or ``DOCULARITY_ROOT`` names:
        whoever can plant a directory there would choose the image a document has to
        come from (WP10 audit, finding F03).
        """
        if self.producers_dir is not None:
            return self.producers_dir
        if self.repo is not None:
            return producers_of(self.repo)
        raise UnavailableError(
            "the producer images of the harness are unknown: it does not run from a "
            "checkout and no producers directory was given"
        )

    def core(self) -> Path:
        """The directory that holds the source of the core package."""
        return self.core_dir if self.core_dir is not None else core_package()

    def container_runtime(self) -> ContainerRuntime:
        if self.runtime is None:
            raise UnavailableError("no container runtime is available")
        return self.runtime

    # -------------------------------------------------------------- derived

    def docs(self) -> tuple[DocRef, ...]:
        return document_refs(self.manifest().manifest.documents)

    def engines(self) -> tuple[EngineKey, ...]:
        return tuple(
            EngineKey(engine.adapter, engine.config) for engine in self.spec().spec.engines
        )


def describe(key: AttemptKey) -> str:
    return f"{key.engine}/{key.config}/{key.doc_id}#{key.repetition}"
