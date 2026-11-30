"""Mutation tests for V3: each one breaks a healthy run and expects V3 to fire.

V3: "Attempt completeness: exactly engines x docs x repetitions attempt
records, no duplicates, none missing."
"""

from __future__ import annotations

from pathlib import Path

import pytest

from support.pipeline import Json, ScoredRun, edit_jsonl, is_attempt, make_scored_run


@pytest.fixture
def run(tmp_path: Path) -> ScoredRun:
    healthy = make_scored_run(tmp_path)
    assert healthy.verify().failed == ()
    return healthy


def findings(run: ScoredRun) -> str:
    result = run.verify()
    assert "V3" in result.failed_ids, f"V3 did not fire; failed: {result.failed_ids}"
    return " ".join(next(check for check in result.results if check.id == "V3").findings)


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
    lines = spec.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if "adapter: shaky" in line)
    end = start + 1
    while end < len(lines) and lines[end].startswith("    "):
        end += 1
    run.layout.spec.write_text("".join(lines[:start] + lines[end:]), encoding="utf-8")
    assert "not in the run" in findings(run)
