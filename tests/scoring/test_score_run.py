"""Scoring a run: refusals. Scoring never proceeds on inputs that do not match their pins."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.scoring.run import ScoreError, score_run
from support.factories import make_run_env
from support.fake_runtime import FakeBehavior, FakeRuntime, ok_by_doc, ok_markdown, raising
from support.pipeline import Json, ScoredRun, edit_json, edit_jsonl, is_attempt, make_scored_run


@pytest.fixture
def run(tmp_path: Path) -> ScoredRun:
    return make_scored_run(tmp_path)


def test_an_interrupted_run_cannot_be_scored(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    calls = 0

    def interrupted(_request: ContainerRequest) -> FakeBehavior:
        nonlocal calls
        calls += 1
        if calls == 2:
            return raising(KeyboardInterrupt)
        return ok_markdown("text")

    with pytest.raises(KeyboardInterrupt):
        env.execute(FakeRuntime(interrupted))
    with pytest.raises(ScoreError, match="did not complete"):
        score_run(env.only_run_dir())


def test_a_missing_attempt_is_refused(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.attempts,
        lambda records: [r for r in records if not is_attempt(r, "shaky", "beta-doc-0")],
    )
    with pytest.raises(ScoreError, match="1 missing"):
        score_run(run.run_dir)


def test_a_duplicated_attempt_is_refused(run: ScoredRun) -> None:
    edit_jsonl(run.layout.attempts, lambda records: [*records, dict(records[0])])
    with pytest.raises(ScoreError, match="1 duplicated"):
        score_run(run.run_dir)


def test_an_unexpected_attempt_is_refused(run: ScoredRun) -> None:
    edit_jsonl(run.layout.attempts, lambda records: [*records, {**records[0], "doc_id": "ghost"}])
    with pytest.raises(ScoreError, match="1 unexpected"):
        score_run(run.run_dir)


def test_an_output_that_does_not_match_its_hash_is_refused(run: ScoredRun) -> None:
    path = run.layout.outputs / "steady" / "default" / "alpha-doc-0" / "rep-0" / "result.json"
    result: Json = json.loads(path.read_text(encoding="utf-8"))
    result["output"]["content"] = "something else"
    path.write_text(json.dumps(result), encoding="utf-8")
    with pytest.raises(ScoreError, match="does not match the hash"):
        score_run(run.run_dir)


def test_a_missing_output_is_refused(run: ScoredRun) -> None:
    (run.layout.outputs / "steady" / "default" / "alpha-doc-0" / "rep-0" / "result.json").unlink()
    with pytest.raises(ScoreError, match="is missing"):
        score_run(run.run_dir)


def test_ground_truth_that_does_not_match_its_hash_is_refused(run: ScoredRun) -> None:
    path = run.env.corpus.gt_path(run.env.corpus.manifest.documents[0])
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ScoreError, match="does not match its manifest hash"):
        score_run(run.run_dir)


def test_missing_ground_truth_is_refused(run: ScoredRun) -> None:
    run.env.corpus.gt_path(run.env.corpus.manifest.documents[0]).unlink()
    with pytest.raises(ScoreError, match="ground truth of alpha-doc-0 is missing"):
        score_run(run.run_dir)


def test_a_changed_manifest_is_refused(run: ScoredRun) -> None:
    manifest = run.env.corpus.path
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ScoreError, match="differs from the hash pinned"):
        score_run(run.run_dir)


def test_a_receipt_pinning_another_spec_is_refused(run: ScoredRun) -> None:
    edit_json(run.layout.receipt, lambda receipt: receipt.update(run_spec_sha256="0" * 64))
    with pytest.raises(ScoreError, match="pins a different run spec"):
        score_run(run.run_dir)


def test_an_unknown_metric_is_refused(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=1)
    spec = env.spec_path.read_text(encoding="utf-8")
    assert "text_f1" in spec
    env.spec_path.write_text(spec.replace("text_f1", "vibes"), encoding="utf-8")
    outcome = env.execute(FakeRuntime(ok_by_doc))
    with pytest.raises(ScoreError, match="unknown metric"):
        score_run(outcome.run_dir)


def test_output_past_a_published_limit_is_scored_unscorable_not_refused(tmp_path: Path) -> None:
    """Until WP3 such output stopped scoring (question Q24). ADR 0022, decision B4,
    replaced that: the attempt is ``unscorable`` and scores 0 (tests/scoring/test_unscorable.py)."""
    env = make_run_env(tmp_path, docs=1)
    too_deep = "> " * 300 + "text"
    outcome = env.execute(FakeRuntime(lambda _request: ok_markdown(too_deep)))
    scored = score_run(outcome.run_dir)
    assert (scored.n_records, scored.n_failed, scored.n_unscorable) == (1, 0, 1)


def test_not_a_run_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ScoreError, match="not a run directory"):
        score_run(tmp_path)


def test_an_unexpected_scorer_failure_names_the_attempt_instead_of_crashing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from docularity.scoring import pool as scoring_pool

    def broken(_markdown: str) -> object:
        raise RuntimeError("parser exploded")

    env = make_run_env(tmp_path, docs=1)
    outcome = env.execute(FakeRuntime(ok_by_doc))
    monkeypatch.setattr(scoring_pool, "project_markdown", broken)
    with pytest.raises(ScoreError, match="defect in docularity, not in the engine"):
        score_run(outcome.run_dir)


def test_a_frameset_output_is_scored_as_showing_nothing(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=1)
    outcome = env.execute(FakeRuntime(lambda _request: ok_markdown("<frameset>")))
    assert score_run(outcome.run_dir).n_records == 1
