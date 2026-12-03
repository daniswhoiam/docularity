"""The whole pipeline on a fake runtime: run, score, report, verify.

These tests cover the definition-of-done properties that do not need Docker:
every attempt counts, failures score 0 and stay in the mean, and re-scoring and
re-reporting reproduce their outputs byte for byte.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docularity.report.model import Report
from docularity.runner.receipt import read_receipt
from docularity.scoring.metrics import text_f1
from docularity.scoring.records import read_scores
from support.fake_runtime import FakeRuntime
from support.pipeline import (
    DOCS,
    ENGINES,
    assert_passes,
    make_scored_run,
    mixed_behavior,
    read_jsonl,
)


def test_a_healthy_run_passes_attempt_completeness_and_denominator_integrity(
    tmp_path: Path,
) -> None:
    """The two checks a run on the hand-written test corpus can pass.

    Its ground truth names no registered producer and it has no baselines, so
    several other checks fail on it by design. A run that passes all twelve is
    built in ``tests/verify/test_all_checks.py``.
    """
    run = make_scored_run(tmp_path)
    result = run.verify()
    assert [check.id for check in result.results] == [f"V{n}" for n in range(1, 13)]
    assert_passes(result, "V3", "V4")
    # Every check is implemented: none is reported as missing.
    assert result.not_implemented == ()


def test_every_attempt_is_recorded_and_scored(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    attempts = read_jsonl(run.layout.attempts)
    scores = read_scores(run.layout.scores)
    assert len(attempts) == len(scores) == len(ENGINES) * len(DOCS)

    statuses = {(a["engine"], a["doc_id"]): a["status"] for a in attempts}
    assert {status for (engine, _), status in statuses.items() if engine == "steady"} == {"ok"}
    assert statuses[("shaky", "alpha-doc-2")] == "error"
    assert statuses[("shaky", "beta-doc-0")] == "timeout"
    assert statuses[("shaky", "beta-doc-1")] == "malformed"
    assert statuses[("shaky", "beta-doc-2")] == "unsupported"

    for record in scores:
        value = record.metrics[text_f1.NAME].value
        if record.status != "ok":
            assert value == 0.0
        elif record.engine == "steady":
            assert value == 1.0


def test_failures_stay_in_the_denominators(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    report = Report.model_validate_json(run.layout.report_json.read_bytes())
    steady, shaky = report.engines
    assert (steady.adapter, shaky.adapter) == ENGINES  # run-spec order, not ranked

    assert steady.overall.n_attempts == 6
    assert steady.overall.n_failed == 0
    assert steady.overall.metrics["text_f1"].mean == 1.0

    # shaky: one perfect, one partial, four failures. Six documents in the mean.
    assert shaky.overall.n_attempts == 6
    assert shaky.overall.n_failed == 4
    assert shaky.overall.failure_rate == pytest.approx(4 / 6)
    assert shaky.overall.status_counts == {
        "ok": 2, "error": 1, "unsupported": 1, "timeout": 1, "malformed": 1, "unscorable": 0,
    }  # fmt: skip
    partial = next(
        record.metrics["text_f1"].value
        for record in read_scores(run.layout.scores)
        if record.engine == "shaky" and record.doc_id == "alpha-doc-1"
    )
    assert partial is not None
    assert 0.0 < partial < 1.0
    assert shaky.overall.metrics["text_f1"].n_docs == 6
    assert shaky.overall.metrics["text_f1"].mean == pytest.approx((1.0 + partial) / 6)

    # Per category: all three tables-simple attempts of shaky failed.
    tables = shaky.by_category["tables-simple"]
    assert (tables.n_docs, tables.n_failed, tables.metrics["text_f1"].mean) == (3, 3, 0.0)
    prose = shaky.by_category["prose"]
    assert (prose.n_docs, prose.n_failed) == (3, 1)
    assert prose.metrics["text_f1"].mean == pytest.approx((1.0 + partial) / 3)


def test_rescoring_and_rereporting_are_byte_identical(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    files = (
        run.layout.scores,
        run.layout.receipt,
        run.layout.report_json,
        run.layout.report_md,
    )
    before = [path.read_bytes() for path in files]
    run.rescore()
    run.rereport()
    assert [path.read_bytes() for path in files] == before


def test_a_second_run_produces_identical_attempt_outcomes(tmp_path: Path) -> None:
    first = make_scored_run(tmp_path / "one")
    second = make_scored_run(tmp_path / "two")

    def outcomes(path: Path) -> list[tuple[str, str, int, str, str | None]]:
        return [
            (a["engine"], a["doc_id"], a["repetition"], a["status"], a["output_sha256"])
            for a in read_jsonl(path)
        ]

    assert outcomes(first.layout.attempts) == outcomes(second.layout.attempts)
    assert first.layout.report_md.read_text().replace(
        read_receipt(first.layout.receipt).run_id, "RUN"
    ) == second.layout.report_md.read_text().replace(
        read_receipt(second.layout.receipt).run_id, "RUN"
    )


def test_repetitions_are_averaged_per_document(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, repetitions=3)
    report = Report.model_validate_json(run.layout.report_json.read_bytes())
    shaky = report.engines[1]
    assert shaky.overall.n_attempts == 18
    assert shaky.overall.n_failed == 12
    assert shaky.overall.metrics["text_f1"].n_docs == 6
    assert_passes(run.verify(), "V3", "V4")


def test_the_receipt_records_what_scored_the_run(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    receipt = read_receipt(run.layout.receipt)
    assert receipt.scoring is not None
    assert receipt.scoring.scorer_versions == {"text_f1": text_f1.VERSION}
    assert set(receipt.scoring.component_versions) == {
        "bootstrap", "list_labels", "markdown_projection", "normalizer", "output_limits",
        "reference_projection", "table_projection", "tokenizer",
    }  # fmt: skip


def test_the_fake_runtime_was_asked_for_isolated_containers(tmp_path: Path) -> None:
    from support.factories import make_run_env

    env = make_run_env(tmp_path, docs=DOCS, engines=ENGINES)
    runtime = FakeRuntime(mixed_behavior)
    env.execute(runtime)
    names = [request.name for request in runtime.requests]
    outputs = [request.output_dir for request in runtime.requests]
    assert len(set(names)) == len(names) == 12
    assert len(set(outputs)) == len(outputs)
