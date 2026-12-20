"""Mutation tests for V3: each one breaks a healthy run and expects V3 to fire.

V3: "Attempt completeness: exactly engines x docs x repetitions attempt
records, no duplicates, none missing."
"""

from __future__ import annotations

import shutil
import tracemalloc
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.corpus.manifest import Manifest, write_manifest
from docularity.report.build import report_run
from docularity.runner.attempts import AttemptKey
from docularity.runner.execute import RunError
from docularity.runner.layout import RunLayout, RunState
from docularity.scoring.run import score_run
from docularity.verify import checks
from docularity.verify.run import verify_run
from support.factories import fixed_clock, make_run_env
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    doc_of,
    engine_of,
    error_result,
    markdown_for,
    runtime_failure,
)
from support.fake_runtime import ok_markdown as ok
from support.pipeline import (
    DOCS,
    ENGINES,
    Json,
    ScoredRun,
    assert_passes,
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
from support.templates import Template, alone


@pytest.fixture(autouse=True)
def v3_and_v4_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """verify runs V3 and V4 alone, found through the registry as always.

    The two are tested together because each reports what the other also
    notices from its side. The other checks have tests of their own; here they
    would only cost time and make these tests depend on code they do not test.
    """
    monkeypatch.setattr(
        checks,
        "_CHECKS",
        (
            ("V3", "Attempt completeness", "v03_attempts"),
            ("V4", "Denominator integrity", "v04_denominators"),
        ),
    )


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    healthy = make_scored_run(tmp_path_factory.mktemp("v03"))
    with alone("V3", "V4"):
        assert_passes(healthy.verify(), "V3", "V4")
    return Template.of(healthy)


@pytest.fixture
def run(template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from template.lend(tmp_path)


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
    assert_passes(run.verify(), "V3", "V4")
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


# ---------------------------------------------------------------------------
# Containers: every record belongs to this execution
# ---------------------------------------------------------------------------

FOREIGN = "naming a container that this execution did not create for that attempt"
FLAKY_DOCS = ("beta-doc-0", "beta-doc-1")


def crashing_on_two(request: ContainerRequest) -> FakeBehavior:
    """shaky crashes on two documents; everything else converts."""
    if engine_of(request) == "shaky" and doc_of(request) in FLAKY_DOCS:
        return error_result("Crash", "the parser gave up")
    return ok(markdown_for(doc_of(request)))


def converting_everything(request: ContainerRequest) -> FakeBehavior:
    return ok(markdown_for(doc_of(request)))


def sibling_executions(root: Path) -> tuple[RunLayout, RunLayout]:
    """Two executions of one run spec started within the same second: one run id.

    In the first, shaky crashes on two documents. In the second it does not.
    """
    env = make_run_env(root, docs=DOCS, engines=ENGINES)
    layouts: list[RunLayout] = []
    for name, behavior, microsecond in (
        ("first", crashing_on_two, 100_000),
        ("second", converting_everything, 900_000),
    ):
        started = datetime(2026, 11, 30, 12, 0, 0, microsecond, tzinfo=UTC)
        outcome = env.execute(
            FakeRuntime(behavior), run_dir=root / "runs" / name, now=fixed_clock(started)
        )
        score_run(outcome.run_dir)
        report_run(outcome.run_dir)
        layouts.append(RunLayout(outcome.run_dir))
    first, second = layouts
    return first, second


def v3_findings(run_dir: Path) -> str:
    result = verify_run(run_dir, write=False)
    assert "V3" in result.failed_ids, f"V3 did not fire; failed: {result.failed_ids}"
    return " ".join(next(check for check in result.results if check.id == "V3").findings)


def test_records_copied_in_from_a_sibling_execution_are_caught(tmp_path: Path) -> None:
    """Best of two executions: nothing is edited, whole records and outputs are copied.

    The two executions share a run id, because a run id says only when a run
    started and with which spec. The copied records are genuine in every field.
    What gives them away is the container they name, which the other execution
    created.
    """
    both = sibling_executions(tmp_path)
    first, second = both
    run_ids = {RunState.model_validate_json(layout.state.read_bytes()).run_id for layout in both}
    assert len(run_ids) == 1
    for layout in both:
        assert_passes(verify_run(layout.root, write=False), "V3", "V4")

    def copied(record: Json) -> bool:
        return record["engine"] == "shaky" and record["doc_id"] in FLAKY_DOCS

    for log in ("attempts.jsonl", "evidence.jsonl"):
        theirs = {
            (record["engine"], record["doc_id"]): record for record in read_jsonl(second.root / log)
        }
        edit_jsonl(
            first.root / log,
            lambda ours, theirs=theirs: [
                theirs[record["engine"], record["doc_id"]] if copied(record) else record
                for record in ours
            ],
        )
    for doc_id in FLAKY_DOCS:
        key = AttemptKey("shaky", "default", doc_id, 0)
        shutil.copyfile(second.result_file(key), first.result_file(key))
    score_run(first.root)
    report_run(first.root)

    text = v3_findings(first.root)
    assert f"2 evidence record(s) {FOREIGN}" in text
    assert "shaky/default/beta-doc-0#0, shaky/default/beta-doc-1#0" in text


def test_records_of_an_execution_in_the_same_place_at_the_same_moment_are_caught(
    tmp_path: Path,
) -> None:
    """Best of two executions with nothing edited (WP10 audit, finding F14).

    The token used to come from where and when a run started. An execution
    started again in the same directory at the same clock reading (a fake clock,
    a virtual machine's, two machines started together) got the same run id and
    the same token, and whole records of one could be copied into the other.
    The token is random now, so the copied records name containers this
    execution never created.
    """
    env = make_run_env(tmp_path, docs=DOCS, engines=ENGINES)
    place, aside = tmp_path / "runs" / "the-run", tmp_path / "runs" / "first-execution"
    env.execute(FakeRuntime(converting_everything), run_dir=place)
    place.rename(aside)
    env.execute(FakeRuntime(crashing_on_two), run_dir=place)
    first, second = RunLayout(aside), RunLayout(place)
    states = [RunState.model_validate_json(layout.state.read_bytes()) for layout in (first, second)]
    assert states[0].run_id == states[1].run_id
    assert states[0].created_at == states[1].created_at
    assert states[0].token != states[1].token

    def copied(record: Json) -> bool:
        return record["engine"] == "shaky" and record["doc_id"] in FLAKY_DOCS

    for log in ("attempts.jsonl", "evidence.jsonl"):
        better = {
            (record["engine"], record["doc_id"]): record for record in read_jsonl(first.root / log)
        }
        edit_jsonl(
            second.root / log,
            lambda ours, better=better: [
                better[record["engine"], record["doc_id"]] if copied(record) else record
                for record in ours
            ],
        )
    for doc_id in FLAKY_DOCS:
        key = AttemptKey("shaky", "default", doc_id, 0)
        shutil.rmtree(second.output_dir(key))
        shutil.copytree(first.output_dir(key), second.output_dir(key))
    score_run(second.root)
    report_run(second.root)

    text = v3_findings(second.root)
    assert f"2 evidence record(s) {FOREIGN}" in text
    assert "shaky/default/beta-doc-0#0, shaky/default/beta-doc-1#0" in text


def test_an_evidence_record_naming_another_container_is_caught(run: ScoredRun) -> None:
    record = next(
        item
        for item in read_jsonl(run.layout.evidence)
        if is_attempt(item, "steady", "alpha-doc-0")
    )
    other = record["container_name"].replace(".alpha-doc-0.", ".alpha-doc-1.")
    assert other != record["container_name"]
    edit_attempt(run.layout.evidence, "steady", "alpha-doc-0", container_name=other)
    assert f"1 evidence record(s) {FOREIGN}: steady/default/alpha-doc-0#0" in findings(run)


def test_a_run_token_that_is_not_the_one_in_the_container_names_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.state, lambda state: state.update(token="0" * 8))
    assert f"12 evidence record(s) {FOREIGN}" in findings(run)


def test_one_container_standing_behind_two_attempts_is_caught(run: ScoredRun) -> None:
    """A fresh container per attempt: two records cannot name the same one."""
    container = next(
        item
        for item in read_jsonl(run.layout.evidence)
        if is_attempt(item, "steady", "alpha-doc-0")
    )["container_id"]
    edit_attempt(run.layout.evidence, "steady", "alpha-doc-1", container_id=container)
    text = findings(run)
    assert "2 evidence record(s) sharing a container with another" in text
    assert "steady/default/alpha-doc-0#0, steady/default/alpha-doc-1#0" in text


def test_a_run_moved_before_it_is_resumed_keeps_its_token(tmp_path: Path) -> None:
    """The token is fixed at the start and stored, not derived from where the run lies now."""
    env = make_run_env(tmp_path, docs=DOCS, engines=ENGINES)
    seen = 0

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        nonlocal seen
        seen += 1
        if seen == 4:
            return runtime_failure()
        return ok(markdown_for(doc_of(request)))

    with pytest.raises(RunError):
        env.execute(FakeRuntime(interrupted), run_dir=tmp_path / "runs" / "here")
    moved = tmp_path / "runs" / "there"
    (tmp_path / "runs" / "here").rename(moved)
    outcome = env.execute(FakeRuntime(converting_everything), run_dir=moved)
    assert (outcome.executed, outcome.skipped, outcome.complete) == (9, 3, True)
    score_run(moved)
    report_run(moved)
    assert_passes(verify_run(moved, write=False), "V3", "V4")
