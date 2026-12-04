"""V4 without the links that read stored outputs (ADR 0033).

``check_without_outputs`` is V4's entry point for a run whose stored outputs are not at hand,
such as a golden run without its archive: the scorer and component versions, the form of the
report and the logs (link 5), what the report says about its numbers (link 4), and every
aggregate recomputed from the attempts and the scores (link 3). Links 1 and 2, which read the
stored outputs, are left out. It is V4's own code, so its findings are worded exactly as the
full check words them, and the full check is unchanged (its tests are in
``tests/mutation/test_v04_denominator_integrity.py``).
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from docularity.runner.attempts import AttemptKey
from docularity.verify.checks import v04_denominators as v04
from docularity.verify.context import VerifyContext
from support.pipeline import Json, ScoredRun, edit_json, make_scored_run, read_jsonl


@pytest.fixture
def run(tmp_path: Path) -> ScoredRun:
    healthy = make_scored_run(tmp_path)
    assert v04.check(VerifyContext(run_dir=healthy.run_dir)).findings == []
    return healthy


def without_outputs(run: ScoredRun) -> list[str]:
    return v04.check_without_outputs(VerifyContext(run_dir=run.run_dir)).findings


def full(run: ScoredRun) -> list[str]:
    return v04.check(VerifyContext(run_dir=run.run_dir)).findings


def test_a_healthy_run_passes_without_its_stored_outputs(run: ScoredRun) -> None:
    shutil.rmtree(run.layout.outputs)
    assert without_outputs(run) == []
    assert full(run), "the full check reads the stored outputs and fails without them"


def test_it_says_what_it_did_not_read(run: ScoredRun) -> None:
    outcome = v04.check_without_outputs(VerifyContext(run_dir=run.run_dir))
    assert "stored outputs not read" in outcome.checked


def test_a_report_that_does_not_follow_from_the_scores_is_found(run: ScoredRun) -> None:
    """The dropped-failure report: the same scores, a smaller denominator."""

    def exclude_failures(report: Json) -> None:
        group = next(e for e in report["engines"] if e["adapter"] == "shaky")["overall"]
        ok = group["n_attempts"] - group["n_failed"]
        group["metrics"]["text_f1"]["mean"] *= group["n_attempts"] / ok
        group["metrics"]["text_f1"]["n_docs"] = ok

    edit_json(run.layout.report_json, exclude_failures)
    partial = without_outputs(run)
    assert any("recomputation does not reproduce" in finding for finding in partial)
    assert set(partial) <= set(full(run)), "the same findings, worded as the full check words them"


def test_the_links_that_read_stored_outputs_are_left_out(run: ScoredRun) -> None:
    """A stored output that no longer matches its attempt record: links 1 and 2 only."""
    record = next(r for r in read_jsonl(run.layout.attempts) if r["status"] == "ok")
    key = AttemptKey(record["engine"], record["config"], record["doc_id"], record["repetition"])
    path = run.layout.result_file(key)
    path.write_bytes(path.read_bytes().replace(b'"content": "', b'"content": "Changed. ', 1))
    assert any("contradicting the stored result.json" in finding for finding in full(run))
    assert without_outputs(run) == []
