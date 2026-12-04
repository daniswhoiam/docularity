"""V3's completeness judgement on its own: right counts, and a cost independent of repetitions."""

from __future__ import annotations

import tracemalloc

from docularity.runner.attempts import AttemptRecord
from docularity.scoring.aggregate import DocRef, EngineKey
from docularity.verify.checks.v03_attempts import completeness
from docularity.verify.model import summarize

ENGINES = (EngineKey("alpha", "default"), EngineKey("beta", "default"))
DOCS = tuple(DocRef(f"doc-{n}", "prose", "p") for n in range(6))


def attempt(engine: str, doc_id: str, repetition: int = 0) -> AttemptRecord:
    return AttemptRecord(
        run_id="20261130T120000Z-0123abcd",
        engine=engine,
        config="default",
        doc_id=doc_id,
        repetition=repetition,
        status="error",
        output_sha256=None,
        wall_ms=1.0,
        exit_code=1,
        stderr_tail="",
        started_at="2026-11-30T12:00:00.000Z",
        finished_at="2026-11-30T12:00:00.001Z",
    )


def complete_log(repetitions: int = 1) -> list[AttemptRecord]:
    return [
        attempt(engine.engine, doc.doc_id, repetition)
        for engine in ENGINES
        for doc in DOCS
        for repetition in range(repetitions)
    ]


def test_a_complete_log_has_nothing_to_report() -> None:
    assert completeness(complete_log(2), ENGINES, DOCS, 2) == []


def test_missing_attempts_are_counted_and_the_first_ones_named() -> None:
    log = complete_log()[:5]
    found = completeness(log, ENGINES, DOCS, 1)
    assert found == [
        "the attempt log holds 5 records; 2 engine(s) x 6 document(s) x 1 repetition(s) call "
        "for 12",
        "7 attempt(s) missing: alpha/default/doc-5#0, beta/default/doc-0#0, "
        "beta/default/doc-1#0, beta/default/doc-2#0, beta/default/doc-3#0, and 2 more",
    ]


def test_duplicates_and_strangers_are_named() -> None:
    log = [*complete_log(), attempt("alpha", "doc-0"), attempt("gamma", "doc-0")]
    found = completeness(log, ENGINES, DOCS, 1)
    assert "1 attempt(s) recorded more than once: alpha/default/doc-0#0" in found
    assert (
        "1 attempt(s) for an engine, document or repetition not in the run: gamma/default/doc-0#0"
        in found
    )


def test_a_repetition_outside_the_run_is_a_stranger() -> None:
    log = [*complete_log(), attempt("alpha", "doc-0", 1)]
    found = completeness(log, ENGINES, DOCS, 1)
    assert any("not in the run: alpha/default/doc-0#1" in finding for finding in found)


def test_the_cost_does_not_grow_with_the_repetition_count() -> None:
    """1.2 million expected attempts, judged without enumerating them (about 350 MB)."""
    tracemalloc.start()
    try:
        found = completeness(complete_log(), ENGINES, DOCS, 100_000)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert found[0].endswith("x 100000 repetition(s) call for 1200000")
    assert found[1].startswith(
        "1199988 attempt(s) missing: alpha/default/doc-0#1, alpha/default/doc-0#2,"
    )
    assert found[1].endswith(", and 1199983 more")
    assert peak < 4 * 1024**2, f"peaked at {peak} bytes"


def test_a_summary_can_count_more_offenders_than_it_lists() -> None:
    assert summarize("thing(s) wrong", ["a", "b"], total=9) == "9 thing(s) wrong: a, b, and 7 more"
    assert summarize("thing(s) wrong", ["a", "b"]) == "2 thing(s) wrong: a, b"
