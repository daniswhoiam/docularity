"""Mutation tests for V11: each one breaks a healthy run and expects V11 to fire.

V11: "Determinism: for adapters declared deterministic, a sampled re-run yields
identical output_sha256."

The runtime ``verify`` gets in these tests is a :class:`FakeRuntime`; its
containers behave as the test says, so "the engine now gives another output" is
a runtime whose behaviour differs from the one the run was executed with.
"""

from __future__ import annotations

import hashlib
import itertools
import os
import threading
import time
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Sequence
from pathlib import Path

import pytest

import docularity.runner.execute as execute
from docularity.adapters.build import build_inputs_revision
from docularity.adapters.contract import ADAPTER_FILENAME
from docularity.adapters.reproducible import REVISION_LABEL
from docularity.adapters.runtime import (
    ContainerOutcome,
    ContainerRequest,
    ContainerRuntimeError,
    ImageInfo,
    adapter_args,
)
from docularity.canonical import sha256_text
from docularity.corpus.manifest import ManifestEntry, Provenance
from docularity.report.build import report_run
from docularity.rng import Rng
from docularity.runner.attempts import AttemptKey
from docularity.runner.execute import RERUN_LABEL, RunError, attempt_labels, container_name
from docularity.runner.layout import RunLayout, RunState
from docularity.runner.receipt import Receipt
from docularity.scoring.aggregate import EngineKey
from docularity.scoring.run import score_run
from docularity.verify.checks.v11_determinism import (
    RERUN_NAME_PREFIX,
    RERUN_PARALLELISM,
    SAMPLE_MINIMUM,
    SAMPLE_STREAM,
    check,
    sample_documents,
)
from docularity.verify.context import VerifyContext
from docularity.verify.model import CheckResult, VerifyReport
from support.factories import EngineSpec, fake_digest, make_run_env, write_adapter
from support.fake_runtime import (
    FAKE_BUILD_INPUTS,
    FAKE_REVISION,
    Behavior,
    FakeBehavior,
    FakeRuntime,
    always,
    doc_of,
    engine_of,
    error_result,
    fake_image,
    garbage_bytes,
    key_of,
    markdown_for,
    ok_by_doc,
    raising,
    runtime_failure,
    timeout,
    unsupported_result,
)
from support.fake_runtime import ok_markdown as ok
from support.pipeline import (
    ALL_METRICS,
    DOCS,
    ENGINES,
    WITH_BASELINES,
    Json,
    ScoredRun,
    assert_passes,
    baseline_behavior,
    edit_attempt,
    edit_json,
    edit_jsonl,
    is_attempt,
    make_scored_run,
    mixed_behavior,
    one_repetition_fails,
    repetition_of,
)
from support.templates import Template

SENTINEL = "SENTINEL-v11-5e4d3c2b1a"

#: Text an engine that is not deterministic adds to a faithful conversion.
EXTRA = "\nA paragraph the run did not write.\n"

#: Every way an attempt can fail, as the pretend container brings it about.
FAILURES: dict[str, FakeBehavior] = {
    "error": error_result("Crash", "the engine crashed"),
    "timeout": timeout(),
    "malformed": garbage_bytes(),
    "unsupported": unsupported_result(),
}


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    """steady converts everything; shaky ends with every outcome there is."""
    healthy = make_scored_run(tmp_path_factory.mktemp("v11"))
    assert_passes(healthy.verify(), "V11")
    return Template.of(healthy)


@pytest.fixture
def run(template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from template.lend(tmp_path)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def v11(report: VerifyReport) -> CheckResult:
    return next(result for result in report.results if result.id == "V11")


def findings(report: VerifyReport) -> str:
    assert "V11" in report.failed_ids, f"V11 did not fire; failed: {report.failed_ids}"
    text = " ".join(v11(report).findings)
    assert SENTINEL not in text
    return text


def reruns(runtime: FakeRuntime) -> list[ContainerRequest]:
    """The containers V11 asked for: a re-run carries RERUN_LABEL, an attempt of a run never."""
    return [request for request in runtime.requests if RERUN_LABEL in request.labels]


def rerun_keys(runtime: FakeRuntime) -> list[AttemptKey]:
    return [key_of(request) for request in reruns(runtime)]


def state_of(run: ScoredRun) -> RunState:
    return RunState.model_validate_json(run.layout.state.read_bytes())


def receipt_of(run: ScoredRun) -> Receipt:
    return Receipt.model_validate_json(run.layout.receipt.read_bytes())


def sample_of(run: ScoredRun, engine: str) -> list[str]:
    """The documents V11 re-runs for ``engine`` (config ``default``) in this run."""
    chosen = sample_documents(
        state_of(run).run_id, EngineKey(engine, "default"), run.env.corpus.manifest.documents
    )
    return [entry.id for entry in chosen]


def document_path(run: ScoredRun, doc_id: str) -> Path:
    return run.env.corpus.doc_path(run.env.corpus.manifest.by_id()[doc_id])


def other_output_for(
    engine: str, doc_ids: Collection[str], base: Behavior = mixed_behavior
) -> Behavior:
    """``base``, except that ``engine`` now writes something else for ``doc_ids``."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if engine_of(request) == engine and doc_of(request) in doc_ids:
            return ok(markdown_for(doc_of(request)) + EXTRA)
        return base(request)

    return behavior


def failing(engine: str, failure: FakeBehavior, base: Behavior = mixed_behavior) -> Behavior:
    """``base``, except that ``engine`` ends every document with ``failure``."""
    return lambda request: failure if engine_of(request) == engine else base(request)


def counting() -> Behavior:
    """A faithful conversion that also says how many conversions came before it."""
    calls = itertools.count()

    def behavior(request: ContainerRequest) -> FakeBehavior:
        return ok(markdown_for(doc_of(request)) + f"\nConversion number {next(calls)}.\n")

    return behavior


def scored_run(
    root: Path,
    *,
    behavior: Behavior,
    nondeterministic: Sequence[str] = (),
    repetitions: int = 1,
    docs: Sequence[tuple[str, str]] = DOCS,
    timeout_s: float = 60,
) -> ScoredRun:
    """Like ``make_scored_run``, with the adapters ``nondeterministic`` declared so
    before the run starts, as their maintainers would have declared them."""
    env = make_run_env(
        root, docs=docs, engines=ENGINES, repetitions=repetitions, timeout_s=timeout_s
    )
    for name in nondeterministic:
        write_adapter(env.adapters_dir, name, nondeterministic=True)
    outcome = env.execute(FakeRuntime(behavior))
    score_run(outcome.run_dir)
    report_run(outcome.run_dir)
    return ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=behavior)


def snapshot(root: Path) -> dict[str, str]:
    """Every entry under ``root`` by relative path: its mode, and a file's SHA-256."""
    entries: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            entries[relative] = f"link to {path.readlink()}"
        elif path.is_dir():
            entries[relative] = f"directory {path.stat().st_mode:o}"
        else:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            entries[relative] = f"file {path.stat().st_mode:o} {digest}"
    return entries


#: Eight tebibytes: under the 16 TiB at which ext4 refuses a file. As a sparse file it takes no
#: space and would take hours to read.
HUGE = 1 << 43


def _changed(path: Path) -> None:
    path.write_bytes(path.read_bytes() + SENTINEL.encode())


def _missing(path: Path) -> None:
    path.unlink()


def _directory(path: Path) -> None:
    path.unlink()
    (path / "inside").mkdir(parents=True)


def _fifo(path: Path) -> None:
    path.unlink()
    os.mkfifo(path)


def _huge(path: Path) -> None:
    path.unlink()
    with path.open("wb") as handle:
        handle.truncate(HUGE)


def _garbage(path: Path) -> None:
    path.write_bytes(f'{{"api_token": "{SENTINEL}", "{SENTINEL}": [\n'.encode())


DAMAGES: dict[str, Callable[[Path], None]] = {
    "missing": _missing,
    "directory": _directory,
    "garbage": _garbage,
    "fifo": _fifo,
    "huge": _huge,
}


# ---------------------------------------------------------------------------
# Healthy runs: nothing fires
# ---------------------------------------------------------------------------


def test_a_run_with_failed_attempts_passes_and_its_sample_is_rerun(run: ScoredRun) -> None:
    """shaky's failures (error, timeout, malformed, unsupported) re-run to the same failures."""
    runtime = FakeRuntime(run.behavior)
    report = run.verify(runtime=runtime)
    assert_passes(report, "V11")
    assert rerun_keys(runtime) == [
        AttemptKey(engine, "default", doc_id, 0)
        for engine in ENGINES
        for doc_id in sample_of(run, engine)
    ]
    assert v11(report).checked == (
        "10 of 10 sampled attempt(s) re-run for 2 engine(s) declared deterministic; "
        "0 engine(s) declared nondeterministic, not re-run; "
        "12 attempt record(s) compared across repetitions; "
        "2 of 2 engine image(s) compared with their adapter's files; "
        "sample drawn from the run alone"
    )


def test_several_repetitions_pass_and_only_repetition_0_is_rerun(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, repetitions=3, behavior=ok_by_doc)
    runtime = FakeRuntime(run.behavior)
    report = run.verify(runtime=runtime)
    assert_passes(report, "V11")
    assert len(reruns(runtime)) == 10
    assert {key.repetition for key in rerun_keys(runtime)} == {0}
    assert "36 attempt record(s) compared across repetitions" in v11(report).checked


def test_a_resumed_run_passes(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=DOCS, engines=ENGINES)
    calls = itertools.count(1)

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        return runtime_failure() if next(calls) == 4 else mixed_behavior(request)

    run_dir = tmp_path / "runs" / "resumed"
    with pytest.raises(RunError):
        env.execute(FakeRuntime(interrupted), run_dir=run_dir)
    outcome = env.execute(FakeRuntime(mixed_behavior), run_dir=run_dir)
    assert (outcome.executed, outcome.skipped) == (9, 3)
    score_run(run_dir)
    report_run(run_dir)
    resumed = ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=mixed_behavior)
    assert_passes(resumed.verify(), "V11")


def test_a_run_directory_that_was_moved_passes(run: ScoredRun) -> None:
    moved = run.run_dir.with_name("moved")
    run.run_dir.rename(moved)
    elsewhere = ScoredRun(env=run.env, layout=RunLayout(moved), behavior=run.behavior)
    runtime = FakeRuntime(run.behavior)
    assert_passes(elsewhere.verify(runtime=runtime), "V11")
    assert len(reruns(runtime)) == 10


@pytest.mark.parametrize(
    ("docs", "engines", "behavior", "metrics", "rerun"),
    [
        ([("only-doc", "prose")], ENGINES, ok_by_doc, ("text_f1",), 2),
        (DOCS, (("steady", "default"), ("steady", "fast")), ok_by_doc, ("text_f1",), 10),
        (DOCS, WITH_BASELINES, baseline_behavior, ALL_METRICS, 15),
    ],
    ids=["one-document", "one-adapter-two-configs", "baselines-and-every-metric"],
)
def test_healthy_runs_of_other_shapes_pass(
    tmp_path: Path,
    docs: Sequence[tuple[str, str]],
    engines: Sequence[EngineSpec],
    behavior: Behavior,
    metrics: Sequence[str],
    rerun: int,
) -> None:
    run = make_scored_run(tmp_path, docs=docs, engines=engines, behavior=behavior, metrics=metrics)
    runtime = FakeRuntime(run.behavior)
    assert_passes(run.verify(runtime=runtime), "V11")
    assert len(reruns(runtime)) == rerun


def test_an_engine_declared_nondeterministic_is_not_rerun(tmp_path: Path) -> None:
    """Even a runtime in which it now writes something else everywhere makes nothing fire."""
    run = scored_run(tmp_path, behavior=mixed_behavior, nondeterministic=["shaky"])
    assert receipt_of(run).engines[1].nondeterministic
    runtime = FakeRuntime(other_output_for("shaky", [doc_id for doc_id, _ in DOCS]))
    report = run.verify(runtime=runtime)
    assert_passes(report, "V11")
    assert {key.engine for key in rerun_keys(runtime)} == {"steady"}
    assert v11(report).checked.startswith(
        "5 of 5 sampled attempt(s) re-run for 1 engine(s) declared deterministic; "
        "1 engine(s) declared nondeterministic, not re-run"
    )


def test_repetitions_of_an_engine_declared_nondeterministic_may_differ(tmp_path: Path) -> None:
    run = scored_run(
        tmp_path, behavior=one_repetition_fails, nondeterministic=["shaky"], repetitions=2
    )
    assert_passes(run.verify(), "V11")


def test_the_container_of_a_rerun_is_asked_for_as_the_attempt_was(run: ScoredRun) -> None:
    runtime = FakeRuntime(run.behavior)
    assert_passes(run.verify(runtime=runtime), "V11")
    state = state_of(run)
    images = {entry.adapter: entry.image_declared for entry in receipt_of(run).engines}
    assert reruns(runtime)
    for request in reruns(runtime):
        key = key_of(request)
        assert key.repetition == 0
        assert request.labels == {**attempt_labels(state.run_id, key), RERUN_LABEL: "1"}
        assert request.image_ref == images[key.engine]
        assert request.args == adapter_args("default", "input.docx")
        assert request.timeout_s == 60
        assert request.name == RERUN_NAME_PREFIX + container_name(state.run_id, state.token, key)
        assert run.run_dir not in request.input_dir.parents
        assert run.run_dir not in request.output_dir.parents
        assert not request.input_dir.exists(), "the work directory was not removed"


def test_verify_leaves_the_run_directory_and_the_corpus_as_they_were(run: ScoredRun) -> None:
    """Nothing is written into the run directory, and no attempt or evidence record is added."""
    before = snapshot(run.run_dir), snapshot(run.env.corpus.root)
    for behavior in (run.behavior, other_output_for("steady", sample_of(run, "steady"))):
        runtime = FakeRuntime(behavior)
        context = VerifyContext(
            run_dir=run.run_dir, adapters_dir=run.env.adapters_dir, runtime=runtime
        )
        outcome = check(context)
        assert len(reruns(runtime)) == 10
        assert bool(outcome.findings) == (behavior is not run.behavior)
    assert (snapshot(run.run_dir), snapshot(run.env.corpus.root)) == before


def test_the_same_run_gives_the_same_findings(run: ScoredRun) -> None:
    """Even a failure message that names the temporary work directory reads the same,
    whether it names the directory as given or resolved, as the docker runtime does."""

    def lost(request: ContainerRequest) -> FakeBehavior:
        if engine_of(request) == "shaky":
            message = (
                f"cannot mount {request.input_dir} ({request.input_dir.resolve()}): "
                "the device is gone"
            )
            return FakeBehavior(raises=lambda: ContainerRuntimeError(message))
        return other_output_for("steady", sample_of(run, "steady"))(request)

    first, second = (v11(run.verify(runtime=FakeRuntime(lost))) for _ in range(2))
    assert first.status == "fail"
    assert first.findings == second.findings
    assert (
        "cannot mount <work directory>/work/in (<work directory>/work/in): the device is gone"
    ) in " ".join(first.findings)


# ---------------------------------------------------------------------------
# A re-run that gives something else
# ---------------------------------------------------------------------------


def test_another_output_for_a_sampled_document_is_caught(run: ScoredRun) -> None:
    doc_id = sample_of(run, "steady")[0]
    text = findings(run.verify(runtime=FakeRuntime(other_output_for("steady", [doc_id]))))
    assert (
        "1 sampled attempt(s) whose re-run differs from the attempt record: "
        f"steady/default/{doc_id}#0 (attempt log: ok, re-run: ok with another output)"
    ) in text


def test_an_engine_that_gives_another_output_on_every_call_is_caught(tmp_path: Path) -> None:
    """It was never deterministic: run and verify use one behaviour, and it counts its calls."""
    run = make_scored_run(tmp_path, engines=("steady",), behavior=counting())
    text = findings(run.verify())
    sampled = sample_of(run, "steady")
    assert f"{len(sampled)} sampled attempt(s) whose re-run differs" in text
    for doc_id in sampled:
        assert f"steady/default/{doc_id}#0 (attempt log: ok, re-run: ok with another output)" in (
            text
        )


@pytest.mark.parametrize("status", sorted(FAILURES))
def test_a_recorded_success_that_now_fails_is_caught(run: ScoredRun, status: str) -> None:
    text = findings(run.verify(runtime=FakeRuntime(failing("steady", FAILURES[status]))))
    assert "5 sampled attempt(s) whose re-run differs from the attempt record" in text
    doc_id = sample_of(run, "steady")[0]
    assert f"steady/default/{doc_id}#0 (attempt log: ok, re-run: {status})" in text


@pytest.mark.parametrize("status", sorted(FAILURES))
def test_a_recorded_failure_that_now_succeeds_is_caught(tmp_path: Path, status: str) -> None:
    run = make_scored_run(tmp_path, behavior=failing("shaky", FAILURES[status], base=ok_by_doc))
    assert_passes(run.verify(), "V11")
    text = findings(run.verify(runtime=FakeRuntime(ok_by_doc)))
    doc_id = sample_of(run, "shaky")[0]
    assert f"shaky/default/{doc_id}#0 (attempt log: {status}, re-run: ok)" in text


def test_a_recorded_failure_that_now_fails_otherwise_is_caught(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, behavior=failing("shaky", FAILURES["error"], base=ok_by_doc))
    assert_passes(run.verify(), "V11")
    now = failing("shaky", FAILURES["timeout"], base=ok_by_doc)
    text = findings(run.verify(runtime=FakeRuntime(now)))
    doc_id = sample_of(run, "shaky")[0]
    assert f"shaky/default/{doc_id}#0 (attempt log: error, re-run: timeout)" in text


# ---------------------------------------------------------------------------
# A re-run that cannot be made
# ---------------------------------------------------------------------------


def test_no_container_runtime_is_caught(run: ScoredRun) -> None:
    report = run.verify(runtime=None)
    text = findings(report)
    assert "cannot re-run the sampled attempts: no container runtime is available" in text
    assert (
        "cannot compare the engines' images with their adapters' files: no container runtime "
        "is available"
    ) in text
    assert v11(report).checked.startswith("0 of 10 sampled attempt(s) re-run")
    assert "0 of 2 engine image(s) compared with their adapter's files" in v11(report).checked


def test_a_failing_container_runtime_is_caught(run: ScoredRun) -> None:
    text = findings(run.verify(runtime=FakeRuntime(always(runtime_failure()))))
    assert "10 sampled attempt(s) that could not be re-run" in text
    doc_id = sample_of(run, "steady")[0]
    assert (
        f"steady/default/{doc_id}#0 (the container runtime failed: the container runtime is gone)"
    ) in text


class _Unresolving(FakeRuntime):
    """A runtime that fails whenever an image is looked up."""

    def resolve_image(self, reference: str) -> ImageInfo | None:
        raise ContainerRuntimeError("the registry cannot be reached")


def test_a_runtime_that_fails_to_resolve_the_pinned_image_is_caught(run: ScoredRun) -> None:
    runtime = _Unresolving(run.behavior)
    text = findings(run.verify(runtime=runtime))
    assert (
        "engine steady/default cannot be re-run, so its determinism cannot be checked: the "
        "container runtime failed to resolve its pinned image: the registry cannot be reached"
    ) in text
    assert not reruns(runtime)


def test_a_pinned_image_that_no_longer_resolves_is_caught(run: ScoredRun) -> None:
    runtime = FakeRuntime(run.behavior, images={})
    text = findings(run.verify(runtime=runtime))
    for engine in ENGINES:
        assert (
            f"engine {engine}/default cannot be re-run, so its determinism cannot be checked: "
            "its pinned image cannot be found by the container runtime here"
        ) in text
        assert (
            f"the image of engine {engine}/default cannot be compared with its adapter's files: "
            "its pinned image cannot be found by the container runtime here"
        ) in text
    assert not reruns(runtime)


def test_a_pinned_image_that_resolves_to_another_image_is_caught(run: ScoredRun) -> None:
    other = "sha256:" + "0" * 64
    pinned = {entry.adapter: entry.image_declared for entry in receipt_of(run).engines}
    images = {
        reference: ImageInfo(reference=reference, image_id=other, repo_digests=(reference,))
        for reference in pinned.values()
    }
    # shaky's image is the run's own: its ID, and the revision label of its adapter's files.
    images[pinned["shaky"]] = ImageInfo(
        pinned["shaky"],
        receipt_of(run).engines[1].image_id,
        (),
        labels={REVISION_LABEL: FAKE_REVISION},
    )
    runtime = FakeRuntime(run.behavior, images=images)
    text = findings(run.verify(runtime=runtime))
    assert (
        f"engine steady/default cannot be re-run, so its determinism cannot be checked: its "
        f"pinned image resolves to {other} here, not to the image ID receipt.json records"
    ) in text
    assert (
        f"the image of engine steady/default cannot be compared with its adapter's files: its "
        f"pinned image resolves to {other} here, not to the image ID receipt.json records"
    ) in text
    assert "engine shaky/default" not in text
    assert {key.engine for key in rerun_keys(runtime)} == {"shaky"}


def test_a_receipt_repinned_to_an_image_that_vouches_for_an_edited_record_is_caught(
    run: ScoredRun,
) -> None:
    """An image that only the run directory names is never resolved, pulled or run.

    The attempt record of a sampled document is edited to another output, and the
    receipt is re-pinned, image ID included, to an image that gives exactly that
    output. Re-running the receipt's image would confirm the edited record.
    """
    doc_id = sample_of(run, "steady")[0]
    forged = "# A conversion the engine never wrote\n"
    edit_attempt(run.layout.attempts, "steady", doc_id, output_sha256=sha256_text(forged))
    elsewhere = "docularity-test/elsewhere@" + fake_digest("elsewhere")

    def repin(receipt: Json) -> None:
        receipt["engines"][0].update(
            image_declared=elsewhere, image_id=fake_image(elsewhere).image_id
        )

    edit_json(run.layout.receipt, repin)

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if request.image_ref == elsewhere:
            return ok(forged if doc_of(request) == doc_id else markdown_for(doc_of(request)))
        return run.behavior(request)

    runtime = FakeRuntime(behavior)
    text = findings(run.verify(runtime=runtime))
    assert (
        "engine steady/default cannot be re-run, so its determinism cannot be checked: "
        "receipt.json pins it to another image than its adapter description declares"
    ) in text
    assert elsewhere not in runtime.resolved
    assert all(request.image_ref != elsewhere for request in runtime.requests)
    assert {key.engine for key in rerun_keys(runtime)} == {"shaky"}


class _RefusingResolve(FakeRuntime):
    """A runtime that refuses an image reference as malformed instead of failing."""

    def resolve_image(self, reference: str) -> ImageInfo | None:
        raise ValueError("embedded null byte")


def test_a_runtime_that_refuses_to_resolve_the_image_fails_without_raising(
    run: ScoredRun,
) -> None:
    text = findings(run.verify(runtime=_RefusingResolve(run.behavior)))
    assert (
        "engine steady/default cannot be re-run, so its determinism cannot be checked: the "
        "container runtime failed to resolve its pinned image: embedded null byte"
    ) in text


def test_a_runtime_that_refuses_the_request_fails_without_raising(run: ScoredRun) -> None:
    """The docker runtime raises ValueError for an argument that holds a NUL byte, and the
    labels and the container name of a re-run carry the run id that run.json holds."""
    edit_json(run.layout.state, lambda state: state.update(run_id="20261130T120000Z\x00-x"))

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if "\x00" in request.name or any("\x00" in value for value in request.labels.values()):
            return raising(lambda: ValueError("embedded null byte"))
        return run.behavior(request)

    runtime = FakeRuntime(behavior)
    text = findings(run.verify(runtime=runtime))
    assert "10 sampled attempt(s) that could not be re-run" in text
    assert "(the re-run could not be made: embedded null byte)" in text
    assert len(reruns(runtime)) == 10


def test_the_run_specs_timeout_bounds_each_rerun(tmp_path: Path) -> None:
    run = scored_run(tmp_path, behavior=mixed_behavior, timeout_s=7)
    runtime = FakeRuntime(run.behavior)
    assert_passes(run.verify(runtime=runtime), "V11")
    assert {request.timeout_s for request in reruns(runtime)} == {7}


def test_a_sampled_attempt_without_a_record_is_caught(run: ScoredRun) -> None:
    doc_id = sample_of(run, "steady")[0]
    edit_jsonl(
        run.layout.attempts,
        lambda records: [r for r in records if not is_attempt(r, "steady", doc_id)],
    )
    text = findings(run.verify())
    assert (
        "1 sampled attempt(s) that could not be re-run: "
        f"steady/default/{doc_id}#0 (no attempt record to compare with)"
    ) in text


def test_a_sampled_attempt_recorded_twice_is_caught(run: ScoredRun) -> None:
    doc_id = sample_of(run, "steady")[0]

    def twice(records: list[Json]) -> list[Json]:
        return [*records, next(r for r in records if is_attempt(r, "steady", doc_id))]

    edit_jsonl(run.layout.attempts, twice)
    text = findings(run.verify())
    assert f"steady/default/{doc_id}#0 (2 attempt records to compare with)" in text


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        (_changed, "no longer has its manifest SHA-256"),
        (_missing, "is missing"),
        (_directory, "is not a regular file"),
        (_fifo, "is not a regular file"),
        (_huge, "is larger than"),
    ],
    ids=["changed", "missing", "directory", "fifo", "huge"],
)
def test_a_corpus_document_that_cannot_be_converted_again_is_caught(
    run: ScoredRun, damage: Callable[[Path], None], reason: str
) -> None:
    doc_id = sample_of(run, "steady")[0]
    damage(document_path(run, doc_id))
    runtime = FakeRuntime(run.behavior)
    text = findings(run.verify(runtime=runtime))
    assert "sampled attempt(s) that could not be re-run" in text
    assert f"steady/default/{doc_id}#0 (the corpus document" in text
    assert reason in text
    assert f"documents/{doc_id}.docx" in text
    for root in (run.env.root, run.env.root.resolve()):
        assert str(root) not in text, "the finding depends on where the corpus lies"
    assert all(doc_of(request) != doc_id for request in reruns(runtime))


# ---------------------------------------------------------------------------
# The image's origin: its revision label against the adapter's files (Q104, d2)
# ---------------------------------------------------------------------------

#: The build input of every fake adapter, edited away from what every fake image was built from.
TUNED = FAKE_BUILD_INPUTS["Dockerfile"] + b"# tuned\n"

#: How the finding about an image that does not come from its adapter's files begins.
NOT_BUILT_FROM = "the image it ran on is not shown to be built from its adapter's files here"


def edit_build_input(adapters_dir: Path, adapter: str) -> str:
    """Edit ``adapter``'s one build input; returns the revision its files are at afterwards."""
    (adapters_dir / adapter / "Dockerfile").write_bytes(TUNED)
    revision = build_inputs_revision(adapters_dir / adapter)
    assert revision != FAKE_REVISION
    return revision


def stale(engine: str, revision: str) -> str:
    """The finding for ``engine`` (config ``default``) when its files are at ``revision``."""
    return (
        f"engine {engine}/default: {NOT_BUILT_FROM}: adapter {engine!r}: the pinned image was "
        f"built from build inputs at revision {FAKE_REVISION}, but the adapter's files are now "
        f"at revision {revision}"
    )


def test_every_engines_image_is_compared_with_its_adapters_files(run: ScoredRun) -> None:
    """The fake images carry the revision of the fake adapters' files, so a healthy run passes
    because the two agree, and the next tests show that it fails when they do not."""
    for engine in ENGINES:
        assert build_inputs_revision(run.env.adapters_dir / engine) == FAKE_REVISION
    runtime = FakeRuntime(run.behavior)
    report = run.verify(runtime=runtime)
    assert_passes(report, "V11")
    assert "2 of 2 engine image(s) compared with their adapter's files" in v11(report).checked
    assert set(runtime.resolved) == {entry.image_declared for entry in receipt_of(run).engines}


def test_an_adapter_edited_after_the_run_is_caught(run: ScoredRun) -> None:
    """Audit finding 6, case A: a build input is edited once the run is made (a tuned
    entrypoint put back to the documented default, say), so the checkout no longer shows
    what ran."""
    revision = edit_build_input(run.env.adapters_dir, "steady")
    runtime = FakeRuntime(run.behavior)
    text = findings(run.verify(runtime=runtime))
    assert stale("steady", revision) in text
    assert "engine shaky/default" not in text
    assert "docularity adapter build" not in text, "a rebuilt image is not the one that ran"
    assert {key.engine for key in rerun_keys(runtime)} == set(ENGINES), "it is still re-run"


def test_a_run_made_on_a_stale_pin_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Audit finding 6, case B: the runner's refusal (ADR 0029, section 6) is patched out and
    the run is made with adapter files that differ from the label of the pinned image."""
    env = make_run_env(tmp_path, docs=DOCS, engines=ENGINES)
    revision = edit_build_input(env.adapters_dir, "shaky")
    with pytest.raises(RunError, match="not built from the adapters' current files"):
        env.execute(FakeRuntime(mixed_behavior))

    def no_refusal(name: str, adapter_dir: Path, image: ImageInfo) -> str | None:
        return None  # an older or patched runner

    with monkeypatch.context() as patched:
        patched.setattr(execute, "stale_pin_problem", no_refusal)
        outcome = env.execute(FakeRuntime(mixed_behavior))
    assert outcome.complete
    score_run(outcome.run_dir)
    report_run(outcome.run_dir)
    run = ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=mixed_behavior)
    text = findings(run.verify())
    assert stale("shaky", revision) in text
    assert "engine steady/default" not in text


@pytest.mark.parametrize("label", [None, ""], ids=["no-label", "empty-label"])
def test_an_image_without_a_revision_label_is_caught(run: ScoredRun, label: str | None) -> None:
    """Nothing shows what such an image was built from: the runner refuses it, and so does V11."""
    pinned = {entry.adapter: entry.image_declared for entry in receipt_of(run).engines}
    images = {
        reference: fake_image(reference, revision=label if adapter == "steady" else FAKE_REVISION)
        for adapter, reference in pinned.items()
    }
    runtime = FakeRuntime(run.behavior, images=images)
    text = findings(run.verify(runtime=runtime))
    assert (
        f"engine steady/default: {NOT_BUILT_FROM}: adapter 'steady': the pinned image carries no "
        f"{REVISION_LABEL} label, so nothing shows it was built from the adapter's files (their "
        f"revision is {FAKE_REVISION})"
    ) in text
    assert "engine shaky/default" not in text


def test_an_engine_declared_nondeterministic_with_a_stale_pin_is_caught(tmp_path: Path) -> None:
    """It is never re-run, and its image is compared with its adapter's files all the same."""
    run = scored_run(tmp_path, behavior=mixed_behavior, nondeterministic=["shaky"])
    assert_passes(run.verify(), "V11")
    revision = edit_build_input(run.env.adapters_dir, "shaky")
    runtime = FakeRuntime(run.behavior)
    report = run.verify(runtime=runtime)
    assert stale("shaky", revision) in findings(report)
    assert {key.engine for key in rerun_keys(runtime)} == {"steady"}
    assert "2 of 2 engine image(s) compared with their adapter's files" in v11(report).checked


def test_the_image_of_an_engine_declared_nondeterministic_must_be_found(tmp_path: Path) -> None:
    """An image that cannot be compared with its adapter's files is a finding, not a pass,
    also for an engine that is not re-run."""
    run = scored_run(tmp_path, behavior=mixed_behavior, nondeterministic=["shaky"])
    steady = receipt_of(run).engines[0].image_declared
    runtime = FakeRuntime(run.behavior, images={steady: fake_image(steady)})
    report = run.verify(runtime=runtime)
    text = findings(report)
    assert (
        "the image of engine shaky/default cannot be compared with its adapter's files: its "
        "pinned image cannot be found by the container runtime here"
    ) in text
    assert "steady/default" not in text
    assert "1 of 2 engine image(s) compared with their adapter's files" in v11(report).checked


def test_every_config_of_an_edited_adapter_is_named(tmp_path: Path) -> None:
    run = make_scored_run(
        tmp_path, engines=(("steady", "default"), ("steady", "fast")), behavior=ok_by_doc
    )
    assert_passes(run.verify(), "V11")
    revision = edit_build_input(run.env.adapters_dir, "steady")
    text = findings(run.verify())
    assert stale("steady", revision) in text
    assert stale("steady", revision).replace("steady/default", "steady/fast") in text


def test_adapter_files_whose_revision_cannot_be_computed_are_caught(run: ScoredRun) -> None:
    """A build input the runner would refuse to stage, named without where the checkout lies."""
    adapter = run.env.adapters_dir / "steady"
    (adapter / "entrypoint.sh").symlink_to(adapter / "Dockerfile")
    text = findings(run.verify())
    assert (
        f"engine steady/default: {NOT_BUILT_FROM}: adapter 'steady': the revision of its build "
        "inputs cannot be computed: steady/entrypoint.sh is a symbolic link; build inputs are "
        "files"
    ) in text
    for root in (run.env.root, run.env.root.resolve()):
        assert str(root) not in text, "the finding depends on where the adapters lie"


def test_adapter_files_that_cannot_be_read_fail_the_check_without_raising(run: ScoredRun) -> None:
    dockerfile = run.env.adapters_dir / "steady" / "Dockerfile"
    dockerfile.chmod(0)
    try:
        if os.access(dockerfile, os.R_OK):
            pytest.skip("this account reads files whatever their mode")
        text = findings(run.verify())
    finally:
        dockerfile.chmod(0o644)
    assert (
        f"engine steady/default: {NOT_BUILT_FROM}: adapter 'steady': its files cannot be read: "
    ) in text
    for root in (run.env.root, run.env.root.resolve()):
        assert str(root) not in text, "the finding depends on where the adapters lie"


# ---------------------------------------------------------------------------
# Declarations: the adapter description decides, the receipt must agree
# ---------------------------------------------------------------------------


def test_a_receipt_calling_a_deterministic_engine_nondeterministic_is_caught(
    run: ScoredRun,
) -> None:
    """An edited receipt does not excuse an engine: it is still re-run, and the edit fires."""
    edit_json(
        run.layout.receipt, lambda receipt: receipt["engines"][0].update(nondeterministic=True)
    )
    runtime = FakeRuntime(run.behavior)
    text = findings(run.verify(runtime=runtime))
    assert (
        "receipt.json records engine steady/default as nondeterministic, but its adapter "
        "description declares it deterministic"
    ) in text
    assert "steady" in {key.engine for key in rerun_keys(runtime)}


def test_a_receipt_calling_a_nondeterministic_engine_deterministic_is_caught(
    tmp_path: Path,
) -> None:
    run = scored_run(tmp_path, behavior=mixed_behavior, nondeterministic=["shaky"])
    assert_passes(run.verify(), "V11")
    edit_json(
        run.layout.receipt, lambda receipt: receipt["engines"][1].update(nondeterministic=False)
    )
    text = findings(run.verify())
    assert (
        "receipt.json records engine shaky/default as deterministic, but its adapter "
        "description declares it nondeterministic"
    ) in text


def test_an_adapter_declared_nondeterministic_after_the_run_is_caught(run: ScoredRun) -> None:
    """Declaring an engine nondeterministic once its run is done does not excuse it either."""
    write_adapter(run.env.adapters_dir, "steady", nondeterministic=True)
    runtime = FakeRuntime(other_output_for("steady", [doc_id for doc_id, _ in DOCS]))
    text = findings(run.verify(runtime=runtime))
    assert (
        "receipt.json records engine steady/default as deterministic, but its adapter "
        "description declares it nondeterministic"
    ) in text
    assert {key.engine for key in rerun_keys(runtime)} == {"shaky"}


def _without_steady(engines: list[Json]) -> None:
    del engines[0]


def _steady_twice(engines: list[Json]) -> None:
    engines.append(dict(engines[0]))


@pytest.mark.parametrize(
    ("edit", "times"), [(_without_steady, 0), (_steady_twice, 2)], ids=["dropped", "twice"]
)
def test_a_receipt_that_does_not_list_an_engine_once_is_caught(
    run: ScoredRun, edit: Callable[[list[Json]], None], times: int
) -> None:
    edit_json(run.layout.receipt, lambda receipt: edit(receipt["engines"]))
    runtime = FakeRuntime(run.behavior)
    text = findings(run.verify(runtime=runtime))
    assert f"receipt.json lists engine steady/default {times} time(s), not once" in text
    assert {key.engine for key in rerun_keys(runtime)} == {"shaky"}


def test_unknown_adapters_are_caught(run: ScoredRun) -> None:
    text = findings(run.verify(adapters_dir=None))
    assert "cannot check determinism: the adapters of the harness are unknown" in text


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        ("missing", "no adapter.yaml in"),
        ("directory", "adapter.yaml is not a regular file"),
        ("garbage", "is not a valid adapter description: not valid YAML"),
        ("fifo", "adapter.yaml is not a regular file"),
        ("huge", "adapter.yaml is larger than"),
    ],
)
def test_an_unreadable_adapter_description_is_caught(
    run: ScoredRun, damage: str, reason: str
) -> None:
    """An engine whose declaration cannot be read is not treated as exempt."""
    DAMAGES[damage](run.env.adapters_dir / "steady" / ADAPTER_FILENAME)
    runtime = FakeRuntime(run.behavior)
    report = run.verify(runtime=runtime)
    text = findings(report)
    assert "cannot tell whether adapter 'steady' is declared deterministic" in text
    assert reason in text
    assert "1 engine(s) whose declaration cannot be read" in v11(report).checked
    assert {key.engine for key in rerun_keys(runtime)} == {"shaky"}


# ---------------------------------------------------------------------------
# Within the run: the repetitions of a deterministic engine agree
# ---------------------------------------------------------------------------


def second_repetition_differs(request: ContainerRequest) -> FakeBehavior:
    """Everything converts faithfully, except steady's second conversion of alpha-doc-0."""
    doc_id = doc_of(request)
    if engine_of(request) == "steady" and doc_id == "alpha-doc-0" and repetition_of(request) == 1:
        return ok(markdown_for(doc_id) + EXTRA)
    return ok_by_doc(request)


def test_healthy_repetitions_pass(tmp_path: Path) -> None:
    assert_passes(make_scored_run(tmp_path, repetitions=2, behavior=ok_by_doc).verify(), "V11")


def test_repetitions_with_different_outputs_are_caught(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, repetitions=2, behavior=second_repetition_differs)
    expected = (
        "1 document(s) whose repetitions by an engine declared deterministic ended differently "
        "within the run: steady/default/alpha-doc-0 (#0 ok; #1 ok with another output)"
    )
    text = findings(run.verify())
    assert expected in text
    assert "re-run differs" not in text, "repetition 0 re-runs as it was recorded"
    assert expected in findings(run.verify(runtime=None)), "this part needs no runtime"


def fails_differently(request: ContainerRequest) -> FakeBehavior:
    """shaky crashes on alpha-doc-2 in repetition 0 and times out on it in repetition 1."""
    if engine_of(request) == "shaky" and doc_of(request) == "alpha-doc-2":
        return FAILURES["error" if repetition_of(request) == 0 else "timeout"]
    return ok_by_doc(request)


@pytest.mark.parametrize(
    ("behavior", "expected"),
    [
        (one_repetition_fails, "shaky/default/alpha-doc-1 (#0 ok; #1 timeout)"),
        (fails_differently, "shaky/default/alpha-doc-2 (#0 error; #1 timeout)"),
    ],
    ids=["ok-then-timeout", "error-then-timeout"],
)
def test_repetitions_with_different_statuses_are_caught(
    tmp_path: Path, behavior: Behavior, expected: str
) -> None:
    run = make_scored_run(tmp_path, repetitions=2, behavior=behavior)
    assert expected in findings(run.verify())


# ---------------------------------------------------------------------------
# Files the check reads: damaged, they fail it without a crash, hang or echo
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("damage", ["missing", "directory", "garbage"])
@pytest.mark.parametrize(
    "name", ["run.json", "run.yaml", "receipt.json", "attempts.jsonl", "corpus.json"]
)
def test_a_damaged_file_of_the_run_fails_the_check(run: ScoredRun, name: str, damage: str) -> None:
    """These are read through the shared accessors, which tests/verify/test_damaged_runs.py
    also gives FIFOs and huge files; V11 reads adapter.yaml and the corpus documents itself."""
    path = run.env.corpus.path if name == "corpus.json" else run.run_dir / name
    DAMAGES[damage](path)
    assert "cannot check determinism" in findings(run.verify())


# ---------------------------------------------------------------------------
# The sample
# ---------------------------------------------------------------------------


def manifest_entries(*documents: tuple[str, str]) -> list[ManifestEntry]:
    """Manifest entries for ``(doc_id, category)`` pairs, in the order given."""
    return [
        ManifestEntry(
            id=doc_id,
            path=f"documents/{doc_id}.docx",
            sha256="0" * 64,
            format="docx",
            license="MIT",
            category=category,
            tags=(),
            gt_path=f"ground-truth/{doc_id}.json",
            gt_sha256="0" * 64,
            provenance=Provenance(
                producer="test-factory",
                producer_version="1",
                generator_version="1",
                seed=0,
                policy_version="1",
            ),
        )
        for doc_id, category in documents
    ]


def grouped(*sizes: tuple[str, int]) -> list[ManifestEntry]:
    """``count`` documents of each category, category after category."""
    return manifest_entries(
        *((f"{category}-{index}", category) for category, count in sizes for index in range(count))
    )


ENGINE = EngineKey("steady", "default")
RUN_ID = "20261130T120000Z-0123abcd"


def categories_of(sample: Sequence[ManifestEntry]) -> Counter[str]:
    return Counter(entry.category for entry in sample)


def test_the_sample_holds_every_category_and_at_least_the_minimum() -> None:
    documents = grouped(("prose", 4), ("tables", 4), ("notes", 1))
    sample = sample_documents(RUN_ID, ENGINE, documents)
    assert SAMPLE_MINIMUM == 5
    assert categories_of(sample) == {"prose": 2, "tables": 2, "notes": 1}


def test_the_sample_is_filled_category_by_category_in_manifest_order() -> None:
    documents = grouped(("prose", 3), ("tables", 3), ("notes", 3), ("lists", 3))
    assert categories_of(sample_documents(RUN_ID, ENGINE, documents)) == {
        "prose": 2,
        "tables": 1,
        "notes": 1,
        "lists": 1,
    }
    interleaved = manifest_entries(
        *(
            (f"{category}-{index}", category)
            for index in range(3)
            for category in ("tables", "prose", "notes", "lists")
        )
    )
    assert categories_of(sample_documents(RUN_ID, ENGINE, interleaved)) == {
        "tables": 2,
        "prose": 1,
        "notes": 1,
        "lists": 1,
    }


def test_a_category_that_runs_out_is_passed_over() -> None:
    documents = grouped(("notes", 1), ("prose", 3))
    assert categories_of(sample_documents(RUN_ID, ENGINE, documents)) == {"notes": 1, "prose": 3}


def test_more_categories_than_the_minimum_give_one_document_each() -> None:
    names = ("a", "b", "c", "d", "e", "f", "g")
    documents = grouped(*((name, 3) for name in names))
    assert categories_of(sample_documents(RUN_ID, ENGINE, documents)) == dict.fromkeys(names, 1)


def test_a_corpus_smaller_than_the_minimum_is_sampled_whole() -> None:
    documents = grouped(("prose", 2), ("tables", 1))
    assert sample_documents(RUN_ID, ENGINE, documents) == documents


def test_the_sample_is_drawn_from_the_stated_streams_and_kept_in_manifest_order() -> None:
    documents = grouped(("prose", 6), ("tables", 6))
    stream = Rng.from_labels(SAMPLE_STREAM, RUN_ID, ENGINE.engine, ENGINE.config)
    prose = stream.derive("prose").shuffled(documents[:6])
    tables = stream.derive("tables").shuffled(documents[6:])
    expected = {entry.id for entry in (prose[0], tables[0], prose[1], tables[1], prose[2])}
    sample = sample_documents(RUN_ID, ENGINE, documents)
    assert [entry.id for entry in sample] == [d.id for d in documents if d.id in expected]


def test_the_sample_depends_on_the_run_and_the_engine_and_nothing_else() -> None:
    documents = grouped(("prose", 6), ("tables", 6))

    def ids(run_id: str, engine: EngineKey) -> tuple[str, ...]:
        return tuple(entry.id for entry in sample_documents(run_id, engine, documents))

    assert ids(RUN_ID, ENGINE) == ids(RUN_ID, ENGINE)
    run_ids = [f"20261130T12{minute:02d}00Z-0123abcd" for minute in range(20)]
    assert len({ids(run_id, ENGINE) for run_id in run_ids}) > 1
    engines = [EngineKey(f"engine-{n}", config) for n in range(10) for config in ("a", "b")]
    assert len({ids(RUN_ID, engine) for engine in engines}) > 1


def test_every_category_is_rerun_once_per_engine(tmp_path: Path) -> None:
    categories = ("prose", "deep-headings", "nested-lists", "tables-simple", "footnotes", "mixed")
    docs = [(f"{category}-{index}", category) for category in categories for index in range(2)]
    run = make_scored_run(tmp_path, docs=docs, behavior=ok_by_doc)
    runtime = FakeRuntime(run.behavior)
    assert_passes(run.verify(runtime=runtime), "V11")
    category = dict(docs)
    for engine in ENGINES:
        sampled = [key.doc_id for key in rerun_keys(runtime) if key.engine == engine]
        assert Counter(category[doc_id] for doc_id in sampled) == dict.fromkeys(categories, 1)


def test_the_sample_is_the_same_on_every_verify(run: ScoredRun) -> None:
    first, second = FakeRuntime(run.behavior), FakeRuntime(run.behavior)
    run.verify(runtime=first)
    run.verify(runtime=second)
    assert rerun_keys(first) == rerun_keys(second)
    assert len(rerun_keys(first)) == 10


# ---------------------------------------------------------------------------
# A seed of the verifier's own
# ---------------------------------------------------------------------------


def test_a_verifiers_seed_gives_a_sample_the_run_alone_does_not_determine() -> None:
    """Whoever made the run can compute the default sample. They cannot compute this one."""
    documents = grouped(("prose", 20), ("tables", 20), ("notes", 20), ("lists", 20))
    default = [item.id for item in sample_documents(RUN_ID, ENGINE, documents)]
    seeded = {
        seed: [item.id for item in sample_documents(RUN_ID, ENGINE, documents, seed=seed)]
        for seed in range(20)
    }
    assert len({tuple(sample) for sample in seeded.values()}) > 10
    assert any(sample != default for sample in seeded.values())
    # Still a function of its inputs, and still one document of every category.
    again = [item.id for item in sample_documents(RUN_ID, ENGINE, documents, seed=7)]
    assert again == seeded[7]
    assert categories_of(sample_documents(RUN_ID, ENGINE, documents, seed=7)) == {
        "prose": 2,
        "tables": 1,
        "notes": 1,
        "lists": 1,
    }


def test_the_check_says_which_seed_drew_the_sample(run: ScoredRun) -> None:
    default = v11(run.verify())
    seeded = v11(run.verify(sample_seed=20261130))
    assert default.status == seeded.status == "pass"
    assert default.checked.endswith("sample drawn from the run alone")
    assert seeded.checked.endswith("sample drawn with the verifier's seed 20261130")


# ---------------------------------------------------------------------------
# Several re-runs at once (ADR 0036)
# ---------------------------------------------------------------------------


class _Crowded(FakeRuntime):
    """A runtime that takes a moment per container and notes how many it ran at once."""

    def __post_init__(self) -> None:
        super().__post_init__()
        self.running = 0
        self.peak = 0
        self.gate = threading.Lock()

    def run(self, request: ContainerRequest) -> ContainerOutcome:
        with self.gate:
            self.running += 1
            self.peak = max(self.peak, self.running)
        try:
            time.sleep(0.05)
            return super().run(request)
        finally:
            with self.gate:
                self.running -= 1


def test_one_job_reruns_one_attempt_after_the_other(run: ScoredRun) -> None:
    runtime = _Crowded(run.behavior)
    assert_passes(run.verify(runtime=runtime), "V11")
    assert runtime.peak == 1


def test_several_jobs_rerun_at_most_four_attempts_at_once(run: ScoredRun) -> None:
    """More would start more engines at once than the run may have, and a re-run that hits
    the timeout for that reason would be reported as a difference."""
    runtime = _Crowded(run.behavior)
    assert_passes(run.verify(runtime=runtime, jobs=16), "V11")
    assert 1 < runtime.peak <= RERUN_PARALLELISM == 4
    one_by_one = FakeRuntime(run.behavior)
    run.verify(runtime=one_by_one)
    assert sorted(rerun_keys(runtime)) == sorted(rerun_keys(one_by_one))


@pytest.mark.parametrize("jobs", [2, 4, 16])
def test_the_findings_do_not_depend_on_the_number_of_jobs(run: ScoredRun, jobs: int) -> None:
    """A run in which a re-run differs, one cannot be made and one has no record to compare
    with: the same findings in the same order, however many re-runs are made at once."""
    steady = sample_of(run, "steady")
    shaky = sample_of(run, "shaky")
    edit_jsonl(
        run.layout.attempts,
        lambda records: [r for r in records if not is_attempt(r, "steady", steady[-1])],
    )

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if engine_of(request) == "shaky" and doc_of(request) == shaky[0]:
            return FakeBehavior(raises=lambda: ContainerRuntimeError("the daemon went away"))
        return other_output_for("steady", steady[:2])(request)

    one = v11(run.verify(runtime=FakeRuntime(behavior), jobs=1))
    several = v11(run.verify(runtime=_Crowded(behavior), jobs=jobs))
    assert one.status == "fail"
    assert several.findings == one.findings
    assert several.checked == one.checked
    text = " ".join(one.findings)
    assert "whose re-run differs from the attempt record" in text
    assert "that could not be re-run" in text
    assert "no attempt record to compare with" in text
