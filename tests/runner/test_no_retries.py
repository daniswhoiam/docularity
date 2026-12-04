"""No retries: the runner never runs one attempt identity twice, except by an explicit re-run.

SPEC 3.3 ("No retries. docularity never retries an attempt. An infrastructure
failure is fixed and the attempt is re-run."); ADR 0022, addition D2; ADR 0004,
rules 7 (an infrastructure failure records nothing and stops the run) and 11 (a
finished attempt is never run again). An attempt identity is engine, config,
document and repetition. The one way to run an identity a second time is an
explicit re-run: the operator invokes ``docularity run`` again on the run
directory after the run stopped without recording that attempt.
"""

from __future__ import annotations

import itertools
from collections import Counter
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.runner.attempts import AttemptKey, read_attempts
from docularity.runner.execute import RunError
from docularity.runner.layout import RunLayout
from support.factories import RunEnv, make_run_env
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    always,
    doc_of,
    engine_of,
    error_result,
    garbage_bytes,
    key_of,
    markdown_for,
    no_result,
    ok_by_doc,
    ok_markdown,
    runtime_failure,
    timeout,
    unsupported_result,
)
from support.pipeline import repetition_of

ENGINES = ("alpha", "beta")
DOCS = 3
REPETITIONS = 2


def every_outcome(request: ContainerRequest) -> FakeBehavior:
    """alpha converts everything; beta ends each document and repetition differently."""
    doc_id = doc_of(request)
    if engine_of(request) == "alpha":
        return ok_markdown(markdown_for(doc_id))
    outcomes = {
        ("doc-000", 0): error_result("ConversionError", "could not read the document"),
        ("doc-000", 1): unsupported_result(),
        ("doc-001", 0): timeout(),
        ("doc-001", 1): garbage_bytes(),
        ("doc-002", 0): no_result(exit_code=139),
        ("doc-002", 1): ok_markdown(markdown_for(doc_id)),
    }
    return outcomes[(doc_id, repetition_of(request))]


def _env(tmp_path: Path) -> RunEnv:
    return make_run_env(tmp_path, docs=DOCS, engines=ENGINES, repetitions=REPETITIONS)


def _expected(env: RunEnv) -> set[AttemptKey]:
    return {
        AttemptKey(engine, "default", doc.id, repetition)
        for engine in ENGINES
        for doc in env.corpus.manifest.documents
        for repetition in range(REPETITIONS)
    }


def _identities(*runtimes: FakeRuntime) -> Counter[AttemptKey]:
    return Counter(key_of(request) for runtime in runtimes for request in runtime.requests)


@pytest.mark.parametrize("jobs", [1, 4])
def test_every_attempt_identity_runs_exactly_once_whatever_its_outcome(
    tmp_path: Path, jobs: int
) -> None:
    """Failures of every kind are recorded as they are, never tried again."""
    env = _env(tmp_path)
    runtime = FakeRuntime(every_outcome)

    outcome = env.execute(runtime, jobs=jobs)

    identities = _identities(runtime)
    assert set(identities) == _expected(env)
    assert set(identities.values()) == {1}
    assert len({request.name for request in runtime.requests}) == len(runtime.requests)
    statuses = Counter(a.status for a in read_attempts(RunLayout(outcome.run_dir).attempts))
    assert statuses == {"ok": 7, "error": 1, "unsupported": 1, "timeout": 1, "malformed": 2}


def test_running_a_finished_run_again_runs_nothing_and_changes_nothing(tmp_path: Path) -> None:
    """A recorded failure is not a reason to run its attempt again."""
    env = _env(tmp_path)
    first = env.execute(FakeRuntime(every_outcome))
    layout = RunLayout(first.run_dir)
    recorded = layout.attempts.read_bytes()
    would_succeed = FakeRuntime(ok_by_doc)

    again = env.execute(would_succeed, run_dir=first.run_dir)

    assert would_succeed.requests == []
    assert (again.executed, again.skipped) == (0, 12)
    assert layout.attempts.read_bytes() == recorded


def test_an_infrastructure_failure_is_not_retried_and_only_an_explicit_rerun_runs_it(
    tmp_path: Path,
) -> None:
    """ADR 0004, rule 7: the run stops, records nothing for that attempt, and goes on only
    when it is run again; the run again executes exactly the attempts without a record."""
    env = _env(tmp_path)
    counter = itertools.count(1)

    def fails_on_the_fifth(request: ContainerRequest) -> FakeBehavior:
        return runtime_failure("daemon went away") if next(counter) == 5 else ok_by_doc(request)

    interrupted = FakeRuntime(fails_on_the_fifth)
    with pytest.raises(RunError, match="container runtime failed"):
        env.execute(interrupted)
    failed = key_of(interrupted.requests[-1])
    layout = RunLayout(env.only_run_dir())
    assert len(interrupted.requests) == 5
    assert failed not in {attempt.key for attempt in read_attempts(layout.attempts)}

    rerun = FakeRuntime(ok_by_doc)
    env.execute(rerun, run_dir=layout.root)

    identities = _identities(interrupted, rerun)
    assert set(identities) == _expected(env)
    assert {key for key, count in identities.items() if count != 1} == {failed}
    assert identities[failed] == 2
    assert key_of(rerun.requests[0]) == failed
    assert sorted(a.key for a in read_attempts(layout.attempts)) == sorted(_expected(env))


def test_an_attempt_the_runner_cannot_finish_is_never_retried_by_the_runner(
    tmp_path: Path,
) -> None:
    """The runtime failing on every container stops the run at the first one."""
    env = _env(tmp_path)
    runtime = FakeRuntime(always(runtime_failure("no daemon")))
    with pytest.raises(RunError):
        env.execute(runtime)
    assert len(runtime.requests) == 1
