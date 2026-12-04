"""A run that passes all twelve checks, end to end, and what the command line says about it.

Every check has mutation tests of its own, which start from a run on which
that one check passes. This is the other half of the definition of done: one
run on which nothing fails, built the way a real run is built. The corpus comes
from the generator, the harness is pinned to a clean commit, both baselines are
in the run with every metric, and verify gets the adapters, the scorer fixtures
of this checkout, this checkout's own core to lint, and a container runtime
that converts as the run's containers did.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator

import pytest

from docularity.report.build import report_run
from docularity.runner.layout import RunLayout
from docularity.scoring.run import score_run
from docularity.verify.model import VerifyReport
from docularity.verify.run import render_text
from support.checkouts import make_checkout, needs_git
from support.fake_runtime import FakeRuntime
from support.generated_run import generated_env, reference_outputs, with_baselines
from support.pipeline import ALL_METRICS, WITH_BASELINES, ScoredRun

ALL_IDS = [f"V{n}" for n in range(1, 13)]


@pytest.fixture(scope="module")
def healthy(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScoredRun]:
    root = tmp_path_factory.mktemp("all-checks")
    checkout = make_checkout(root / "checkout")
    env = generated_env(root / "work", engines=WITH_BASELINES, metrics=ALL_METRICS, size=6)
    behavior = with_baselines(reference_outputs(env.corpus))
    outcome = env.execute(FakeRuntime(behavior), repo=checkout)
    assert outcome.complete
    score_run(outcome.run_dir, repo=checkout)
    report_run(outcome.run_dir)
    yield ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=behavior, repo=checkout)
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(scope="module")
def verdict(healthy: ScoredRun) -> VerifyReport:
    return healthy.verify()


@needs_git
def test_every_check_is_implemented_and_passes(verdict: VerifyReport) -> None:
    assert [result.id for result in verdict.results] == ALL_IDS
    assert verdict.not_implemented == ()
    failed = {result.id: list(result.findings) for result in verdict.failed}
    assert failed == {}
    assert verdict.passed
    assert all(result.status == "pass" and result.checked for result in verdict.results)


@needs_git
def test_the_summary_says_twelve_of_twelve(verdict: VerifyReport) -> None:
    text = render_text(verdict)
    for check_id in ALL_IDS:
        assert f"{check_id:<4} PASS" in text
    assert "verify passed: 12 of 12 checks ran, none failed" in text
    assert "NOT IMPLEMENTED" not in text
    assert "not implemented yet" not in text


@needs_git
def test_every_check_says_what_it_looked_at(verdict: VerifyReport) -> None:
    """A pass that cannot say what was compared would be a pass on nothing."""
    looked_at = {result.id: result.checked for result in verdict.results}
    assert "6 document(s)" in looked_at["V1"]
    assert "3 engine(s)" in looked_at["V2"]
    assert "18 attempt records" in looked_at["V3"]
    assert "18 score records" in looked_at["V4"]
    assert "fixture case(s)" in looked_at["V5"]
    assert "empty" in looked_at["V6"]
    assert "18 container(s)" in looked_at["V7"]
    assert "18 container(s)" in looked_at["V8"]
    assert "report" in looked_at["V9"]
    assert "6 ground truth(s) re-rendered and regenerated" in looked_at["V10"]
    assert "3 engine(s) declared deterministic" in looked_at["V11"]
    assert "name(s)" in looked_at["V12"]


@needs_git
def test_the_same_run_verifies_the_same_way_twice(healthy: ScoredRun) -> None:
    assert healthy.verify() == healthy.verify()


@needs_git
def test_verify_leaves_nothing_behind_but_its_own_report(healthy: ScoredRun) -> None:
    def listing() -> dict[str, int]:
        return {
            str(path.relative_to(healthy.run_dir)): path.stat().st_size
            for path in sorted(healthy.run_dir.rglob("*"))
            if path.is_file()
        }

    before = listing()
    healthy.verify()
    assert listing() == before
    healthy.verify(write=True)
    after = listing()
    assert set(after) - set(before) <= {"verify.json"}
    assert {name: size for name, size in after.items() if name != "verify.json"} == {
        name: size for name, size in before.items() if name != "verify.json"
    }
    healthy.layout.verify_json.unlink(missing_ok=True)
