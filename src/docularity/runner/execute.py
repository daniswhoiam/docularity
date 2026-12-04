"""``docularity run``: execute every engine x document x repetition (SPEC 3.4).

Each attempt runs in a fresh container with a fresh output directory, and gets
exactly one attempt record whatever happened (SPEC principle 2). Before
anything runs, the runner refuses every condition under which the results would
not mean what they claim: a corpus that differs from the pinned one, an image
that is not pinned by digest or does not resolve to its pin, a pinned image not
built from its adapter's current files (question Q104), an adapter or config
the spec names but nobody declared.

A run directory belongs to exactly one run spec. Running the same spec against
an existing run directory resumes it: attempts that already have a record are
skipped, everything else is executed, and nothing that was recorded is ever
rewritten or deleted. An attempt whose container finished is never executed
again: its evidence record is appended before its attempt record, and if an
interruption came between the two, the resumed run *adopts* the attempt, writing
the attempt record from the evidence and the stored result exactly as the
interrupted run would have. The one thing the runner removes is a torn last
line, the record an interrupted append left incomplete. A run with a receipt is
never repaired.

Nothing is retried (SPEC 3.3; ADR 0022, addition D2). Each attempt identity runs
once, whatever its outcome. An infrastructure failure stops the run without a
record for that attempt, and only an explicit re-run, running the same spec on
the run directory again, executes it (``tests/runner/test_no_retries.py``).

The runner never reads ground-truth files; scoring does.
"""

from __future__ import annotations

import errno
import fcntl
import os
import secrets
import shutil
import stat
import threading
from collections.abc import Callable, Generator, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from docularity.adapters.build import stale_pin_problem
from docularity.adapters.contract import (
    OK_STATUS,
    AdapterError,
    AdapterSpec,
    AttemptStatus,
    parse_result,
)
from docularity.adapters.limits import MAX_RESULT_BYTES as OUTPUT_MAX_RESULT_BYTES
from docularity.adapters.registry import get_adapter
from docularity.adapters.runtime import (
    ContainerRequest,
    ContainerRuntime,
    ContainerRuntimeError,
    ImageInfo,
    adapter_args,
)
from docularity.canonical import (
    pretty_json,
    sha256_file,
    sha256_text,
    write_bytes_atomic,
    write_text_atomic,
)
from docularity.corpus.manifest import LoadedManifest, ManifestEntry, load_manifest
from docularity.jsonl import JsonlError, append_record, drop_torn_tail
from docularity.runner.attempts import (
    AttemptKey,
    AttemptRecord,
    ContainerEvidence,
    MountEvidence,
    read_attempts,
    read_evidence,
)
from docularity.runner.host import harness_version, host_info
from docularity.runner.layout import RESULT_FILENAME, RunLayout, RunState, input_filename
from docularity.runner.receipt import EngineReceipt, HarnessVersion, Receipt, write_receipt
from docularity.runner.spec import LoadedRunSpec, RunSpecError, load_run_spec
from docularity.versions import POLICY_VERSION, RECEIPT_SCHEMA_VERSION

#: Largest ``result.json`` the harness reads. Anything bigger is ``malformed``. An
#: output limit of the adapter contract (:mod:`docularity.adapters.limits`), held
#: here as a module attribute so that tests can lower it for this module alone.
MAX_RESULT_BYTES = OUTPUT_MAX_RESULT_BYTES

#: Entries a run directory may hold before its ``run.json`` exists: what an
#: interrupted start of the same run leaves behind.
_STARTUP_ENTRIES = frozenset({".lock", "run.yaml"})


class RunError(Exception):
    """The runner refused to start or had to stop.

    Attempt records appended before the error stay in place, no receipt is
    written, and running the same spec on the same run directory resumes.
    """


@dataclass(frozen=True)
class RunOutcome:
    run_dir: Path
    run_id: str
    total: int
    """Attempts the run spec calls for (engines x documents x repetitions)."""
    executed: int
    """Attempts executed by this invocation."""
    skipped: int
    """Attempts that were not executed because their outcome was already recorded
    when this invocation started (adopted ones included)."""
    adopted: int
    """Of the skipped attempts, those whose attempt record this invocation wrote from
    their evidence because an interruption came between the two appends."""
    complete: bool
    """Every attempt has a record and the receipt exists."""


#: Called on the calling thread after each attempt record is appended, with the
#: record, the number of attempts now recorded and the total.
type Progress = Callable[[AttemptRecord, int, int], None]


def utc_now() -> datetime:
    return datetime.now(UTC)


def format_timestamp(moment: datetime) -> str:
    """UTC ISO 8601 with millisecond precision and a trailing ``Z``."""
    if moment.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware")
    value = moment.astimezone(UTC)
    return value.strftime("%Y-%m-%dT%H:%M:%S.") + f"{value.microsecond // 1000:03d}Z"


def new_run_id(moment: datetime, run_spec_sha256: str) -> str:
    """``<UTC start time>-<first 8 hex of the run spec hash>``."""
    if moment.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware")
    return f"{moment.astimezone(UTC):%Y%m%dT%H%M%SZ}-{run_spec_sha256[:8]}"


#: Random bytes in a run token: eight hexadecimal characters, the form ``run.json`` gives it.
RUN_TOKEN_BYTES = 4


def new_run_token() -> str:
    """A token that tells one execution from every other: random, drawn when a run starts.

    Two executions of one spec started within the same second share a run id,
    and two started in the same directory at the same clock reading (a fake
    clock, a virtual machine's) share where and when they started too. The
    token keeps their container names apart: neither can remove the other's
    containers, and a record of one is recognizable in the other (verify check
    V3). It used to be derived from the run directory and the start time, which
    whoever executes a run controls (WP10 audit, finding F14). It is drawn once,
    stored in ``run.json``, and kept on resume and when the directory moves.
    Nothing a run computes depends on it.
    """
    return secrets.token_hex(RUN_TOKEN_BYTES)


def attempt_labels(run_id: str, key: AttemptKey) -> dict[str, str]:
    """The labels that say which attempt a container belongs to."""
    return {
        "docularity.run_id": run_id,
        "docularity.engine": key.engine,
        "docularity.config": key.config,
        "docularity.doc_id": key.doc_id,
        "docularity.repetition": str(key.repetition),
    }


#: Label of a container that converts a document again for ``verify``. It is not
#: an attempt of the run and leaves no record there.
RERUN_LABEL = "docularity.rerun"


def container_name(run_id: str, token: str, key: AttemptKey) -> str:
    """The name of the container that runs ``key``: unique per attempt.

    The parts are joined with ``.``, which cannot occur in a run id, an adapter
    name, a config name or a document id, so two different attempts never get
    the same name. That matters because the runtime removes any container that
    already carries an attempt's name before it creates one.
    """
    return ".".join(
        ("docularity", run_id, token, key.engine, key.config, key.doc_id, f"r{key.repetition}")
    )


def execute_run(
    spec_path: Path,
    *,
    adapters_dir: Path,
    runtime: ContainerRuntime,
    run_dir: Path | None = None,
    runs_root: Path | None = None,
    jobs: int = 1,
    repo: Path | None = None,
    now: Callable[[], datetime] = utc_now,
    token: Callable[[], str] = new_run_token,
    progress: Progress | None = None,
) -> RunOutcome:
    """Execute (or resume) the run described by ``spec_path``.

    Without ``run_dir`` a new run directory is created under ``runs_root``
    (default: ``runs/`` next to the spec). With ``run_dir``, an existing run is
    resumed, or a new run is started there if the directory is new or empty.
    ``repo`` is the harness checkout whose commit the receipt records. ``now``
    is the clock and ``token`` draws the run token of a run that starts (see
    :func:`new_run_token`); tests give their own.
    """
    if jobs < 1:
        raise RunError(f"jobs must be at least 1, got {jobs}")
    plan = _plan(spec_path, adapters_dir.resolve(), runtime)
    # Read before the run directory exists: files this run writes must not be
    # what makes the checkout look modified.
    harness = harness_version(repo)

    started = now()
    if run_dir is not None:
        root = run_dir.resolve()
    else:
        base = runs_root if runs_root is not None else plan.loaded.path.parent / "runs"
        root = (base / new_run_id(started, plan.loaded.sha256)).resolve()
        if root.exists():
            raise RunError(f"{root} already exists; pass it as the run directory to resume it")
    layout = RunLayout(root)

    with _exclusive_lock(layout):
        state = _open_run(layout, plan, started, harness, token)
        recorded, adopted = _reconcile(layout, plan, state.run_id)
        pending = [key for key in plan.expected if key not in recorded]
        attempts = _Attempts(layout, plan, state, runtime)
        done = len(recorded)
        executed = 0
        if adopted is not None and progress is not None:
            progress(adopted, done, len(plan.expected))

        def record(evidence: ContainerEvidence, attempt: AttemptRecord) -> None:
            nonlocal done, executed
            append_record(layout.evidence, evidence)
            append_record(layout.attempts, attempt)
            done += 1
            executed += 1
            if progress is not None:
                progress(attempt, done, len(plan.expected))

        _run_pending(attempts, pending, jobs, record)

        if not layout.receipt.exists():
            try:
                runtime_info = runtime.info()
            except ContainerRuntimeError as exc:
                raise RunError(
                    f"every attempt is recorded, but the container runtime could not be "
                    f"described for the receipt: {exc}; run again to write the receipt"
                ) from exc
            write_receipt(
                layout.receipt,
                Receipt(
                    schema_version=RECEIPT_SCHEMA_VERSION,
                    run_id=state.run_id,
                    spec_version=plan.loaded.spec.spec_version,
                    run_spec_sha256=plan.loaded.sha256,
                    corpus_manifest_sha256=plan.corpus.sha256,
                    engines=plan.engines,
                    harness=state.harness,
                    policy_version=POLICY_VERSION,
                    host=host_info(runtime_info),
                    started_at=state.created_at,
                    finished_at=format_timestamp(now()),
                    scoring=None,
                ),
            )
    return RunOutcome(
        run_dir=root,
        run_id=state.run_id,
        total=len(plan.expected),
        executed=executed,
        skipped=len(recorded),
        adopted=0 if adopted is None else 1,
        complete=True,
    )


# --------------------------------------------------------------------------
# Preflight: everything is checked before anything runs
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Plan:
    loaded: LoadedRunSpec
    corpus: LoadedManifest
    adapters_dir: Path
    adapters: dict[str, AdapterSpec]
    images: dict[str, ImageInfo]
    engines: tuple[EngineReceipt, ...]
    expected: tuple[AttemptKey, ...]
    """Every attempt of the run, in execution order."""


def _plan(spec_path: Path, adapters_dir: Path, runtime: ContainerRuntime) -> _Plan:
    try:
        loaded = load_run_spec(spec_path)
    except RunSpecError as exc:
        raise RunError(str(exc)) from exc
    spec = loaded.spec

    manifest_path = loaded.manifest_path()
    try:
        corpus = load_manifest(manifest_path)
    except (OSError, ValueError) as exc:
        raise RunError(f"cannot read the corpus manifest {manifest_path}: {exc}") from exc
    if corpus.sha256 != spec.corpus.sha256:
        raise RunError(
            f"corpus manifest {manifest_path} has SHA-256 {corpus.sha256}, but the run spec "
            f"pins {spec.corpus.sha256}"
        )

    adapters: dict[str, AdapterSpec] = {}
    problems: list[str] = []
    for engine in spec.engines:
        adapter = adapters.get(engine.adapter)
        if adapter is None:
            try:
                adapter = get_adapter(adapters_dir, engine.adapter)
            except AdapterError as exc:
                problems.append(str(exc))
                continue
            adapters[engine.adapter] = adapter
        if engine.config not in adapter.configs:
            problems.append(
                f"adapter {engine.adapter!r} declares no config {engine.config!r} "
                f"(declared: {', '.join(sorted(adapter.configs))})"
            )
    for name, adapter in adapters.items():
        if adapter.image_digest is None:
            problems.append(
                f"adapter {name!r} is not pinned by digest (image: {adapter.image!r}); "
                "run 'docularity adapter build' to pin it"
            )
    _refuse_if(problems, "the run spec cannot be executed")

    images: dict[str, ImageInfo] = {}
    for name, adapter in adapters.items():
        try:
            image = runtime.resolve_image(adapter.image)
        except ContainerRuntimeError as exc:
            raise RunError(f"cannot resolve the image of adapter {name!r}: {exc}") from exc
        if image is None:
            problems.append(f"the image of adapter {name!r} ({adapter.image}) cannot be found")
        elif adapter.image not in image.repo_digests and image.image_id != adapter.image_digest:
            problems.append(
                f"the image of adapter {name!r} resolved to {image.image_id} "
                f"(known as {', '.join(image.repo_digests) or 'no digest'}), "
                f"which is not the pinned {adapter.image}"
            )
        else:
            images[name] = image
    _refuse_if(problems, "adapter images do not match their pins")

    # Question Q104 (decided 2026-12-03): the pinned image must have been built
    # from the adapter's files as they are now. Its revision label is compared
    # with the revision of the adapter's current build inputs, before any
    # attempt runs, as the corpus is compared with its pin above.
    for name, image in images.items():
        problem = stale_pin_problem(name, adapters_dir / name, image)
        if problem is not None:
            problems.append(problem)
    _refuse_if(problems, "adapter images were not built from the adapters' current files")

    engines = tuple(
        EngineReceipt(
            adapter=engine.adapter,
            config=engine.config,
            engine=adapters[engine.adapter].engine,
            engine_version=adapters[engine.adapter].engine_version,
            license=adapters[engine.adapter].license,
            nondeterministic=adapters[engine.adapter].nondeterministic,
            image_declared=adapters[engine.adapter].image,
            image_digest=adapters[engine.adapter].image_digest,
            image_repo_digests=tuple(sorted(images[engine.adapter].repo_digests)),
            image_id=images[engine.adapter].image_id,
        )
        for engine in spec.engines
    )

    for entry in corpus.manifest.documents:
        path = corpus.doc_path(entry)
        if not path.is_file():
            problems.append(f"{entry.id}: {path} is missing")
        elif sha256_file(path) != entry.sha256:
            problems.append(f"{entry.id}: {path} does not match its manifest SHA-256")
    _refuse_if(problems, "corpus documents do not match the manifest")

    expected = tuple(
        AttemptKey(engine.adapter, engine.config, entry.id, repetition)
        for engine in spec.engines
        for entry in corpus.manifest.documents
        for repetition in range(spec.repetitions)
    )
    return _Plan(loaded, corpus, adapters_dir, adapters, images, engines, expected)


def _refuse_if(problems: Sequence[str], headline: str) -> None:
    if problems:
        raise RunError(headline + ":\n" + "\n".join(f"  - {problem}" for problem in problems))


# --------------------------------------------------------------------------
# Run directory: identity, lock, resume bookkeeping
# --------------------------------------------------------------------------


@contextmanager
def _exclusive_lock(layout: RunLayout) -> Generator[None]:
    """Hold an exclusive lock on the run directory; refuse if another process holds it."""
    layout.root.mkdir(parents=True, exist_ok=True)
    with layout.lock.open("ab") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES):
                raise RunError(
                    f"{layout.root} is in use by another docularity process (its lock is held)"
                ) from exc
            raise
        yield  # closing the handle releases the lock


def _open_run(
    layout: RunLayout,
    plan: _Plan,
    started: datetime,
    harness: HarnessVersion,
    token: Callable[[], str],
) -> RunState:
    """Start a new run in ``layout`` or read the identity of the run already there.

    ``token`` is asked for the run token only when a new run starts; a run that is
    resumed keeps the one its ``run.json`` holds.
    """
    if layout.state.exists():
        if not layout.spec.is_file() or layout.spec.read_bytes() != plan.loaded.raw:
            raise RunError(
                f"{layout.root} belongs to a different run spec: its run.yaml differs from "
                f"{plan.loaded.path}"
            )
        try:
            state = RunState.model_validate_json(layout.state.read_bytes())
        except ValidationError as exc:
            raise RunError(f"{layout.state} is not a valid run state: {exc}") from exc
        if state.harness != harness:
            raise RunError(
                f"{layout.root} was started by another version of the harness "
                f"({_describe_harness(state.harness)}); this is {_describe_harness(harness)}. "
                "A run is executed by exactly one version: start a new run instead of resuming."
            )
        return state

    unexpected = sorted(
        entry.name
        for entry in layout.root.iterdir()
        if entry.name not in _STARTUP_ENTRIES and not entry.name.startswith(".run.")
    )
    if unexpected:
        raise RunError(
            f"{layout.root} is not a run directory (no run.json) and is not empty: "
            f"{', '.join(unexpected)}"
        )
    if layout.spec.exists() and layout.spec.read_bytes() != plan.loaded.raw:
        raise RunError(f"{layout.root} was started with a different run spec")

    created_at = format_timestamp(started)
    state = RunState(
        run_id=new_run_id(started, plan.loaded.sha256),
        token=token(),
        corpus_manifest=layout.relative(plan.corpus.path),
        adapters_dir=layout.relative(plan.adapters_dir),
        created_at=created_at,
        harness=harness,
    )
    write_bytes_atomic(layout.spec, plan.loaded.raw)
    write_text_atomic(layout.state, pretty_json(state))
    return state


def _describe_harness(harness: HarnessVersion) -> str:
    commit = harness.git_sha or "no commit"
    state = {True: ", uncommitted changes", False: "", None: ""}[harness.dirty]
    return f"docularity {harness.version}, {commit}{state}"


def _reconcile(
    layout: RunLayout, plan: _Plan, run_id: str
) -> tuple[dict[AttemptKey, AttemptRecord], AttemptRecord | None]:
    """Validate what earlier invocations recorded; return the recorded attempts.

    The second value is the attempt adopted by this call, if any. Records are
    appended one at a time on one thread, evidence first. An interruption can
    therefore leave a torn last line, which is dropped, and at most one attempt
    whose container finished but whose attempt record was never written: its
    evidence is then the last evidence record. That attempt is adopted, after
    every check has passed: its attempt record is written from the evidence and
    the stored result, and it is not executed again, so a recorded outcome can
    never be replaced by a retry. Evidence without an attempt record anywhere
    else means a recorded attempt was removed from the log, and the runner
    refuses. A run with a receipt is sealed: nothing is appended after the
    receipt, so nothing in it is half-done and nothing is repaired. Anything else
    that does not fit the run spec is a refusal: the runner never repairs the
    logs by deleting records.
    """
    sealed = layout.receipt.exists()
    if not sealed:
        drop_torn_tail(layout.attempts)
        drop_torn_tail(layout.evidence)
    try:
        attempts = read_attempts(layout.attempts)
        evidence = read_evidence(layout.evidence)
    except JsonlError as exc:
        raise RunError(str(exc)) from exc

    expected = set(plan.expected)
    recorded: dict[AttemptKey, AttemptRecord] = {}
    for line, attempt in enumerate(attempts, start=1):
        where = f"{layout.attempts}:{line}"
        if attempt.run_id != run_id:
            raise RunError(f"{where}: record of run {attempt.run_id!r}, not of {run_id!r}")
        if attempt.key not in expected:
            raise RunError(f"{where}: attempt {_describe(attempt.key)} is not part of the run spec")
        if attempt.key in recorded:
            raise RunError(f"{where}: attempt {_describe(attempt.key)} is recorded twice")
        recorded[attempt.key] = attempt
    if sealed and len(recorded) != len(plan.expected):
        raise RunError(
            f"{layout.receipt} exists but only {len(recorded)} of {len(plan.expected)} "
            "attempts are recorded; the run directory is inconsistent"
        )

    seen: set[AttemptKey] = set()
    unrecorded: ContainerEvidence | None = None
    for line, item in enumerate(evidence, start=1):
        where = f"{layout.evidence}:{line}"
        if item.run_id != run_id:
            raise RunError(f"{where}: record of run {item.run_id!r}, not of {run_id!r}")
        if item.key not in expected:
            raise RunError(f"{where}: attempt {_describe(item.key)} is not part of the run spec")
        if item.key in seen:
            raise RunError(f"{where}: evidence for {_describe(item.key)} is recorded twice")
        seen.add(item.key)
        if item.key not in recorded:
            if line != len(evidence):
                raise RunError(
                    f"{where}: evidence for {_describe(item.key)} has no attempt record and is "
                    "not the last record, so no interrupted append left it: a recorded attempt "
                    "is missing from the attempt log. The runner does not re-run it."
                )
            unrecorded = item
    missing = [key for key in recorded if key not in seen]
    if missing:
        raise RunError(
            f"{layout.evidence}: no evidence for {len(missing)} recorded attempt(s), "
            f"first {_describe(missing[0])}"
        )

    for item in evidence:
        image = plan.images[item.engine]
        if item.image_id != image.image_id:
            raise RunError(
                f"the image of adapter {item.engine!r} changed during the run: earlier attempts "
                f"ran on {item.image_id}, it now resolves to {image.image_id}"
            )

    if unrecorded is None:
        return recorded, None
    adopted = attempt_from_evidence(unrecorded, layout.result_file(unrecorded.key))
    append_record(layout.attempts, adopted)
    recorded[adopted.key] = adopted
    return recorded, adopted


def _describe(key: AttemptKey) -> str:
    return f"{key.engine}/{key.config}/{key.doc_id}/rep-{key.repetition}"


# --------------------------------------------------------------------------
# Attempts
# --------------------------------------------------------------------------


class _Attempts:
    """Prepares and executes single attempts. Safe to call from several threads."""

    def __init__(
        self, layout: RunLayout, plan: _Plan, state: RunState, runtime: ContainerRuntime
    ) -> None:
        self._layout = layout
        self._plan = plan
        self._run_id = state.run_id
        self._token = state.token
        self._runtime = runtime
        self._documents = plan.corpus.manifest.by_id()
        self._stage_locks = {doc_id: threading.Lock() for doc_id in self._documents}
        self._staged: set[str] = set()

    def execute(self, key: AttemptKey) -> tuple[ContainerEvidence, AttemptRecord]:
        entry = self._documents[key.doc_id]
        input_dir = self._stage(entry)
        output_dir = self._fresh_output_dir(key)
        request = ContainerRequest(
            image_ref=self._plan.adapters[key.engine].image,
            args=adapter_args(key.config, input_filename(entry.format)),
            input_dir=input_dir,
            output_dir=output_dir,
            timeout_s=self._plan.loaded.spec.timeout_s,
            name=container_name(self._run_id, self._token, key),
            labels=attempt_labels(self._run_id, key),
        )
        try:
            outcome = self._runtime.run(request)
        except ContainerRuntimeError as exc:
            raise RunError(
                f"the container runtime failed on attempt {_describe(key)}: {exc}. Nothing was "
                "recorded for this attempt; run again to resume."
            ) from exc

        result_file = self._layout.result_file(key)
        if outcome.timed_out:
            note: str | None = (
                f"no result within the {self._plan.loaded.spec.timeout_s:g} s timeout; "
                "the harness killed the container"
            )
        else:
            note = classify_result(result_file)[2]

        facts = outcome.facts
        evidence = ContainerEvidence(
            run_id=self._run_id,
            engine=key.engine,
            config=key.config,
            doc_id=key.doc_id,
            repetition=key.repetition,
            container_id=facts.container_id,
            container_name=facts.container_name,
            image_ref=request.image_ref,
            image_id=facts.image_id,
            argv=facts.args,
            network_mode=facts.network_mode,
            networks=facts.networks,
            readonly_rootfs=facts.readonly_rootfs,
            mounts=tuple(
                MountEvidence(
                    source=mount.source,
                    destination=mount.destination,
                    read_write=mount.read_write,
                    type=mount.type,
                )
                for mount in facts.mounts
            ),
            tmpfs=facts.tmpfs,
            input_dir=self._layout.relative(input_dir),
            output_dir=self._layout.relative(output_dir),
            output_dir_fresh=True,
            removed=facts.removed,
            oom_killed=facts.oom_killed,
            timed_out=outcome.timed_out,
            exit_code=outcome.exit_code,
            wall_ms=outcome.wall_ms,
            stderr_tail=outcome.stderr_tail,
            started_at=outcome.started_at,
            finished_at=outcome.finished_at,
            harness_note=note,
        )
        return evidence, attempt_from_evidence(evidence, result_file)

    def _stage(self, entry: ManifestEntry) -> Path:
        """Copy the document into its own input directory, once per invocation.

        The copy is assembled in a staging directory and renamed into place, so
        an input directory either holds exactly the verified document or does
        not exist.
        """
        target = self._layout.input_dir(entry.id)
        with self._stage_locks[entry.id]:
            if entry.id in self._staged:
                return target
            staging = self._layout.inputs / f".staging-{entry.id}"
            _remove(staging)
            staging.mkdir(parents=True)
            copy = staging / input_filename(entry.format)
            shutil.copyfile(self._plan.corpus.doc_path(entry), copy)
            if sha256_file(copy) != entry.sha256:
                raise RunError(f"{entry.id}: the staged copy does not match its manifest SHA-256")
            copy.chmod(0o444)
            staging.chmod(0o755)
            _remove(target)
            staging.rename(target)
            self._staged.add(entry.id)
        return target

    def _fresh_output_dir(self, key: AttemptKey) -> Path:
        """Create the attempt's output directory; the final ``mkdir`` is exclusive.

        A directory that already exists can only be left over from an attempt
        that was interrupted before its record was written, so it is removed.
        The directory is world-writable so that an adapter image running as a
        non-root user can still write ``/out/result.json``.
        """
        output_dir = self._layout.output_dir(key)
        _remove(output_dir)
        output_dir.parent.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(exist_ok=False)
        output_dir.chmod(0o777)
        return output_dir


def attempt_from_evidence(evidence: ContainerEvidence, result_file: Path) -> AttemptRecord:
    """The attempt record of a container that finished: its evidence plus its result.

    Every attempt record is built here, right after its container ran and again
    when a resumed run adopts an attempt whose record an interruption kept from
    being written, so an adopted record is the one the interrupted run would
    have written. A timeout is a timeout whatever the output directory holds;
    otherwise the stored ``result.json`` decides (:func:`classify_result`).
    """
    if evidence.timed_out:
        status: AttemptStatus = "timeout"
        output_sha256 = None
    else:
        status, output_sha256, _ = classify_result(result_file)
    return AttemptRecord(
        run_id=evidence.run_id,
        engine=evidence.engine,
        config=evidence.config,
        doc_id=evidence.doc_id,
        repetition=evidence.repetition,
        status=status,
        output_sha256=output_sha256,
        wall_ms=evidence.wall_ms,
        exit_code=evidence.exit_code,
        stderr_tail=evidence.stderr_tail,
        started_at=evidence.started_at,
        finished_at=evidence.finished_at,
    )


def rerun_attempt(
    *,
    run_id: str,
    key: AttemptKey,
    image_ref: str,
    document: Path,
    sha256: str,
    fmt: str,
    timeout_s: float,
    runtime: ContainerRuntime,
    work_dir: Path,
    name: str,
) -> tuple[AttemptStatus, str | None]:
    """Convert the document of attempt ``key`` again, outside the run.

    The container is asked for exactly as the attempt asked for it: the
    document alone in its own input directory under the neutral file name, a
    fresh output directory, the shared command line, the labels of the attempt
    (plus :data:`RERUN_LABEL`), and the same outcome rules (timeout first, then
    the result file). ``verify`` uses this to re-run a sample of a run's
    attempts (check V11). Returns the status and the output hash an attempt
    record would carry. Nothing is written to the run directory.

    ``work_dir`` must not exist yet or be empty; the input copy and the output
    directory are created inside it. Raises :class:`RunError` if the document
    does not have the hash ``sha256``, and lets
    :class:`ContainerRuntimeError` through.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    if any(work_dir.iterdir()):
        raise ValueError(f"{work_dir} is not empty")
    input_dir = work_dir / "in"
    input_dir.mkdir()
    copy = input_dir / input_filename(fmt)
    shutil.copyfile(document, copy)
    if sha256_file(copy) != sha256:
        raise RunError(f"{document.name}: the document does not match its manifest SHA-256")
    copy.chmod(0o444)
    input_dir.chmod(0o755)
    output_dir = work_dir / "out"
    output_dir.mkdir()
    output_dir.chmod(0o777)
    outcome = runtime.run(
        ContainerRequest(
            image_ref=image_ref,
            args=adapter_args(key.config, input_filename(fmt)),
            input_dir=input_dir,
            output_dir=output_dir,
            timeout_s=timeout_s,
            name=name,
            labels={**attempt_labels(run_id, key), RERUN_LABEL: "1"},
        )
    )
    if outcome.timed_out:
        return "timeout", None
    status, output_sha256, _ = classify_result(output_dir / RESULT_FILENAME)
    return status, output_sha256


def classify_result(path: Path) -> tuple[AttemptStatus, str | None, str | None]:
    """Status, output hash and harness note for a container that finished in time.

    A result.json that is missing, not a regular file, larger than
    :data:`MAX_RESULT_BYTES` or invalid makes the attempt ``malformed``;
    otherwise the status is the one the adapter reported.
    """
    try:
        data = _read_result(path)
    except _MalformedError as exc:
        return "malformed", None, str(exc)
    try:
        result = parse_result(data)
    except ValueError as exc:
        return "malformed", None, _one_line(f"result.json is invalid: {exc}")
    if result.status == OK_STATUS and result.output is not None:
        return "ok", sha256_text(result.output.content), None
    return result.status, None, None


class _MalformedError(Exception):
    pass


def _read_result(path: Path) -> bytes:
    """Read result.json without following links or blocking on special files."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError as exc:
        raise _MalformedError("the container exited without writing result.json") from exc
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise _MalformedError("result.json is a symbolic link") from exc
        raise _MalformedError(_one_line(f"result.json cannot be opened: {exc}")) from exc
    limit = MAX_RESULT_BYTES
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise _MalformedError("result.json is not a regular file")
        if info.st_size > limit:
            raise _MalformedError(
                f"result.json is {info.st_size} bytes, more than the {limit}-byte limit"
            )
        data = bytearray()
        while len(data) <= limit:
            chunk = os.read(fd, min(1 << 20, limit + 1 - len(data)))
            if not chunk:
                break
            data += chunk
    finally:
        os.close(fd)
    if len(data) > limit:
        raise _MalformedError(f"result.json is more than the {limit}-byte limit")
    return bytes(data)


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def _run_pending(
    attempts: _Attempts,
    pending: Sequence[AttemptKey],
    jobs: int,
    record: Callable[[ContainerEvidence, AttemptRecord], None],
) -> None:
    """Execute ``pending``; every append happens on the calling thread.

    With several jobs, records are appended in completion order. After the
    first failure no new attempt starts; attempts already running finish and
    are recorded, then the failure is raised.
    """
    if jobs == 1:
        for key in pending:
            record(*attempts.execute(key))
        return
    pool = ThreadPoolExecutor(max_workers=jobs, thread_name_prefix="docularity-attempt")
    try:
        futures = [pool.submit(attempts.execute, key) for key in pending]
        failure: BaseException | None = None
        for future in as_completed(futures):
            if future.cancelled():
                continue
            error = future.exception()
            if error is not None:
                if failure is None:
                    failure = error
                    for other in futures:
                        other.cancel()
                continue
            record(*future.result())
        if failure is not None:
            raise failure
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
