"""Mutation tests for V3: each one breaks a healthy run and expects V3 to fire.

V3: "Attempt completeness: exactly engines x docs x repetitions attempt
records, no duplicates, none missing."
"""

from __future__ import annotations

import shutil
import tracemalloc
from collections.abc import Callable
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.corpus.manifest import Manifest, write_manifest
from support.fake_runtime import FakeBehavior, doc_of, engine_of, error_result, markdown_for
from support.fake_runtime import ok_markdown as ok
from support.pipeline import (
    Json,
    ScoredRun,
    edit_attempt,
    edit_json,
    edit_jsonl,
    half_markdown,
    is_attempt,
    make_scored_run,
    read_jsonl,
    repetition_of,
    rewrite_run_spec,
)


@pytest.fixture
def run(tmp_path: Path) -> ScoredRun:
    healthy = make_scored_run(tmp_path)
    assert healthy.verify().failed == ()
    return healthy


def findings(run: ScoredRun) -> str:
    result = run.verify()
    assert "V3" in result.failed_ids, f"V3 did not fire; failed: {result.failed_ids}"
    return " ".join(next(check for check in result.results if check.id == "V3").findings)


def without_engine(spec: str, adapter: str) -> str:
    """The run spec text with one engine entry removed."""
    lines = spec.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if f"adapter: {adapter}" in line)
    end = start + 1
    while end < len(lines) and lines[end].startswith("    "):
        end += 1
    return "".join(lines[:start] + lines[end:])


def test_a_dropped_failure_is_caught(run: ScoredRun) -> None:
    """The classic: a failed attempt quietly leaves the log."""

    def drop(records: list[Json]) -> list[Json]:
        kept = [r for r in records if not is_attempt(r, "shaky", "beta-doc-0")]
        assert len(kept) == len(records) - 1
        return kept

    edit_jsonl(run.layout.attempts, drop)
    assert "1 attempt(s) missing: shaky/default/beta-doc-0#0" in findings(run)


def test_dropping_every_failure_of_an_engine_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.attempts, lambda records: [r for r in records if r["status"] == "ok"])
    assert "4 attempt(s) missing" in findings(run)


def test_a_dropped_successful_attempt_is_caught(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.attempts,
        lambda records: [r for r in records if not is_attempt(r, "steady", "alpha-doc-1")],
    )
    assert "steady/default/alpha-doc-1#0" in findings(run)


def test_a_duplicated_attempt_is_caught(run: ScoredRun) -> None:
    """Retrying until it works and keeping both records is not allowed either."""

    def duplicate(records: list[Json]) -> list[Json]:
        again = next(r for r in records if is_attempt(r, "shaky", "alpha-doc-2"))
        return [*records, dict(again)]

    edit_jsonl(run.layout.attempts, duplicate)
    assert "recorded more than once: shaky/default/alpha-doc-2#0" in findings(run)


def test_a_failure_replaced_by_a_retry_is_caught_as_a_duplicate_key(run: ScoredRun) -> None:
    def retry(records: list[Json]) -> list[Json]:
        failed = next(r for r in records if is_attempt(r, "shaky", "beta-doc-1"))
        ok = next(r for r in records if is_attempt(r, "steady", "beta-doc-1"))
        return [*records, {**ok, "engine": failed["engine"]}]

    edit_jsonl(run.layout.attempts, retry)
    assert "recorded more than once" in findings(run)


def test_an_attempt_for_an_unknown_document_is_caught(run: ScoredRun) -> None:
    def add(records: list[Json]) -> list[Json]:
        return [*records, {**records[0], "doc_id": "not-in-the-corpus"}]

    edit_jsonl(run.layout.attempts, add)
    assert "not in the run: steady/default/not-in-the-corpus#0" in findings(run)


def test_an_attempt_for_an_unknown_engine_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.attempts, lambda records: [*records, {**records[0], "engine": "ghost"}])
    assert "ghost/default" in findings(run)


def test_an_extra_repetition_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.attempts, lambda records: [*records, {**records[0], "repetition": 1}])
    assert "not in the run" in findings(run)


def test_a_swapped_in_attempt_from_another_run_is_caught(run: ScoredRun) -> None:
    def foreign(records: list[Json]) -> list[Json]:
        records[3]["run_id"] = "20200101T000000Z-deadbeef"
        return records

    edit_jsonl(run.layout.attempts, foreign)
    assert "carrying another run id" in findings(run)


def test_an_empty_attempt_log_is_caught(run: ScoredRun) -> None:
    run.layout.attempts.write_text("", encoding="utf-8")
    assert "12 attempt(s) missing" in findings(run)


def test_a_missing_attempt_log_is_caught(run: ScoredRun) -> None:
    run.layout.attempts.unlink()
    assert "cannot check attempt completeness" in findings(run)


def test_a_corrupt_attempt_log_is_caught(run: ScoredRun) -> None:
    with run.layout.attempts.open("ab") as handle:
        handle.write(b'{"run_id": "torn')
    assert "cannot check attempt completeness" in findings(run)


def test_a_run_spec_edited_after_the_fact_is_caught(run: ScoredRun) -> None:
    """Removing an engine from the spec does not make its failures disappear."""
    spec = run.layout.spec.read_text(encoding="utf-8")
    assert "- adapter: shaky" in spec
    run.layout.spec.write_text(without_engine(spec, "shaky"), encoding="utf-8")
    assert "not in the run" in findings(run)


# ---------------------------------------------------------------------------
# Forgeries that rewrite the denominators and re-pin the receipt
#
# Each one is consistent enough that scoring, reporting and V4 accept it. What
# gives it away is what the run directory still holds about the real run.
# ---------------------------------------------------------------------------


def flaky(request: ContainerRequest) -> FakeBehavior:
    """steady is perfect; shaky crashes, then converts perfectly, then half, per document."""
    doc_id = doc_of(request)
    if engine_of(request) == "steady":
        return ok(markdown_for(doc_id))
    outcomes = (
        error_result("Crash", "the engine crashed"),
        ok(markdown_for(doc_id)),
        ok(half_markdown(doc_id)),
    )
    return outcomes[repetition_of(request)]


def _keep_best_repetition(run: ScoredRun, best: int, *, evidence_too: bool) -> None:
    """Pretend shaky ran once, with the outcome of its best repetition."""
    rewrite_run_spec(run, lambda spec: spec.replace("repetitions: 3", "repetitions: 1"))

    def keep_best(records: list[Json]) -> list[Json]:
        wanted = {"steady": 0, "shaky": best}
        return [
            {**record, "repetition": 0}
            for record in records
            if record["repetition"] == wanted[record["engine"]]
        ]

    edit_jsonl(run.layout.attempts, keep_best)
    if evidence_too:
        edit_jsonl(run.layout.evidence, keep_best)
    for doc_dir in (run.layout.outputs / "shaky" / "default").iterdir():
        shutil.rmtree(doc_dir / "rep-0")
        (doc_dir / f"rep-{best}").rename(doc_dir / "rep-0")
    run.rescore()
    run.rereport()


def test_keeping_the_best_repetition_with_a_re_pinned_spec_is_caught(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, repetitions=3, behavior=flaky)
    assert run.verify().failed == ()
    _keep_best_repetition(run, best=1, evidence_too=False)

    text = findings(run)
    assert "24 evidence record(s) without an attempt record" in text
    assert "does not end with the first 8 hex characters of the SHA-256 of run.yaml" in text
    # V4 objects as well: the kept records no longer follow from the evidence of
    # the repetition they claim to be.
    assert "V4" in run.verify().failed_ids


def test_the_same_forgery_with_the_evidence_rewritten_too_is_still_caught(tmp_path: Path) -> None:
    """Every log agrees with the forged spec, so V4 has nothing to object to.
    What gives the forgery away is the run id, which was derived from the real spec."""
    run = make_scored_run(tmp_path, repetitions=3, behavior=flaky)
    _keep_best_repetition(run, best=1, evidence_too=True)
    assert "V4" not in run.verify().failed_ids, "the forgery is meant to satisfy V4"

    text = findings(run)
    assert "evidence record(s) without an attempt record" not in text
    assert "does not end with the first 8 hex characters of the SHA-256 of run.yaml" in text


def test_an_engine_dropped_with_a_re_pinned_spec_is_caught(run: ScoredRun) -> None:
    rewrite_run_spec(run, lambda spec: without_engine(spec, "shaky"))
    edit_jsonl(run.layout.attempts, lambda records: [r for r in records if r["engine"] != "shaky"])
    run.rescore()
    run.rereport()

    text = findings(run)
    assert "receipt.json lists the engines steady/default, shaky/default" in text
    assert "6 evidence record(s) without an attempt record" in text
    assert "does not end with the first 8 hex characters of the SHA-256 of run.yaml" in text


def test_a_failed_document_dropped_with_a_re_pinned_manifest_is_caught(run: ScoredRun) -> None:
    corpus = run.env.corpus
    trimmed = corpus.path.with_name("corpus-trimmed.json")
    digest = write_manifest(
        trimmed,
        Manifest(
            schema_version="1",
            documents=tuple(d for d in corpus.manifest.documents if d.id != "beta-doc-0"),
        ),
    )
    edit_json(
        run.layout.state,
        lambda state: state.update(
            corpus_manifest=state["corpus_manifest"].replace("corpus.json", trimmed.name)
        ),
    )
    rewrite_run_spec(run, lambda spec: spec.replace(corpus.sha256, digest))
    edit_json(run.layout.receipt, lambda receipt: receipt.update(corpus_manifest_sha256=digest))
    edit_jsonl(
        run.layout.attempts, lambda records: [r for r in records if r["doc_id"] != "beta-doc-0"]
    )
    run.rescore()
    run.rereport()

    text = findings(run)
    assert "2 evidence record(s) without an attempt record" in text
    assert "does not end with the first 8 hex characters of the SHA-256 of run.yaml" in text


# ---------------------------------------------------------------------------
# Each anchor on its own
# ---------------------------------------------------------------------------


def test_an_attempt_without_evidence_is_caught(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.evidence,
        lambda records: [r for r in records if not is_attempt(r, "shaky", "beta-doc-0")],
    )
    assert "1 attempt record(s) without an evidence record: shaky/default/beta-doc-0#0" in (
        findings(run)
    )


def test_evidence_recorded_twice_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.evidence, lambda records: [*records, dict(records[4])])
    assert "more than one evidence record" in findings(run)


def test_evidence_of_an_attempt_the_log_does_not_have_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.evidence, lambda records: [*records, {**records[0], "repetition": 1}])
    assert "1 evidence record(s) without an attempt record: steady/default/alpha-doc-0#1" in (
        findings(run)
    )


def test_a_missing_evidence_log_is_caught(run: ScoredRun) -> None:
    run.layout.evidence.unlink()
    assert "evidence.jsonl is missing" in findings(run)


def _reordered(engines: list[Json]) -> None:
    engines.reverse()


def _dropped(engines: list[Json]) -> None:
    del engines[-1]


def _other_config(engines: list[Json]) -> None:
    engines[1]["config"] = "fast"


@pytest.mark.parametrize(
    "edit", [_reordered, _dropped, _other_config], ids=["reordered", "dropped", "other-config"]
)
def test_receipt_engines_that_differ_from_the_run_spec_are_caught(
    run: ScoredRun, edit: Callable[[list[Json]], None]
) -> None:
    edit_json(run.layout.receipt, lambda receipt: edit(receipt["engines"]))
    assert "receipt.json lists the engines" in findings(run)


def rename_run(run: ScoredRun, run_id: str) -> None:
    """Give the run another id everywhere the harness wrote it."""
    for path in (run.layout.attempts, run.layout.evidence, run.layout.scores):
        edit_jsonl(path, lambda records: [{**record, "run_id": run_id} for record in records])
    for path in (run.layout.state, run.layout.receipt):
        edit_json(path, lambda document: document.update(run_id=run_id))
    edit_json(run.layout.report_json, lambda report: report.update(run_id=run_id))
    edit_json(run.layout.report_json, lambda report: report["receipt"].update(run_id=run_id))


def test_a_run_id_that_does_not_name_the_run_spec_is_caught(run: ScoredRun) -> None:
    run_id = read_jsonl(run.layout.attempts)[0]["run_id"]
    prefix, _, suffix = run_id.rpartition("-")
    assert suffix != "deadbeef"
    rename_run(run, f"{prefix}-deadbeef")
    assert "does not end with the first 8 hex characters of the SHA-256 of run.yaml" in (
        findings(run)
    )


def test_a_receipt_pinning_another_run_spec_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.receipt, lambda receipt: receipt.update(run_spec_sha256="0" * 64))
    assert f"receipt.json pins run spec {'0' * 64}" in findings(run)


def test_a_receipt_pinning_another_corpus_manifest_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.receipt, lambda receipt: receipt.update(corpus_manifest_sha256="0" * 64))
    assert f"receipt.json pins corpus manifest {'0' * 64}" in findings(run)


def test_a_missing_receipt_is_caught(run: ScoredRun) -> None:
    run.layout.receipt.unlink()
    assert "receipt.json is missing" in findings(run)


def test_evidence_of_another_run_is_caught(run: ScoredRun) -> None:
    edit_attempt(run.layout.evidence, "shaky", "beta-doc-1", run_id="20200101T000000Z-deadbeef")
    assert "1 evidence record(s) carrying another run id: shaky/default/beta-doc-1#0" in (
        findings(run)
    )


def test_a_receipt_of_another_run_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.receipt, lambda receipt: receipt.update(run_id="20200101T000000Z-deadbeef")
    )
    assert "receipt.json carries run id '20200101T000000Z-deadbeef'" in findings(run)


# ---------------------------------------------------------------------------
# Cost: judging completeness never enumerates engines x documents x repetitions
# ---------------------------------------------------------------------------


def test_a_huge_repetition_count_costs_no_memory(run: ScoredRun) -> None:
    """A one-number edit of run.yaml must not make verify allocate per expected attempt.

    Whether the spec refuses the number or V3 counts against it, V3 fails
    without enumerating 1.2 million expected attempts (about 350 MB).
    """
    spec = run.layout.spec.read_text(encoding="utf-8")
    run.layout.spec.write_text(
        spec.replace("repetitions: 1", "repetitions: 100000"), encoding="utf-8"
    )
    tracemalloc.start()
    try:
        result = run.verify()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert "V3" in result.failed_ids
    assert peak < 32 * 1024**2, f"verify peaked at {peak} bytes"
