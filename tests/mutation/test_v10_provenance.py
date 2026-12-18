"""Mutation tests for V10: each breaks a healthy run on a generated corpus and expects V10 to fire.

V10: "GT provenance: every GT entry names a registered producer. No GT file
equals or derives from any engine output. At minimum, check that no GT hash
equals any output_sha256, and that producers are on an allowlist."

The run comes from :mod:`support.generated_run`. Each test gets its own copy of
the corpus and the run directory and breaks it in exactly one way. Most
forgeries re-pin what they change (the manifest's hashes, the run spec's pin of
the manifest, the receipt), so that hashes alone cannot give them away.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.canonical import pretty_json, sha256_file, sha256_text
from docularity.corpus.producers import get_producer
from docularity.corpus.tree import DocTree
from docularity.corpus.validate import CorpusProblem
from docularity.runner.attempts import AttemptKey
from docularity.runner.execute import RunError
from docularity.runner.layout import RunLayout, input_filename
from docularity.verify.checks import v10_provenance
from docularity.verify.model import VerifyReport
from docularity.versions import GENERATOR_VERSION
from support.fake_runtime import (
    Behavior,
    FakeBehavior,
    FakeRuntime,
    doc_of,
    engine_of,
    ok_markdown,
    result_document,
    runtime_failure,
    unsupported_result,
)
from support.generated_run import (
    ENGINES,
    copy_run,
    edit_entry,
    entry_of,
    faithful_and_failing,
    finish,
    generated_env,
    make_generated_run,
    pin_document,
    pin_ground_truth,
    reference_outputs,
    repin_manifest,
    with_baselines,
)
from support.pipeline import (
    ALL_METRICS,
    WITH_BASELINES,
    ScoredRun,
    assert_passes,
    edit_attempt,
    read_jsonl,
)

SENTINEL = "SENTINEL-6f5e4d3c2b1a"
DOC = "prose-001-python-docx"
OTHER_DOC = "prose-002-python-docx"
STEADY = AttemptKey("steady", "default", DOC, 0)

needs_permissions = pytest.mark.skipif(
    os.geteuid() == 0, reason="permission bits do not stop root from reading"
)


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScoredRun]:
    root = tmp_path_factory.mktemp("v10")
    healthy = make_generated_run(root / "pristine")
    assert_passes(healthy.verify(), "V10")
    yield healthy
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def run(pristine: ScoredRun, tmp_path: Path) -> Iterator[ScoredRun]:
    copy = copy_run(pristine, tmp_path / "run")
    yield copy
    shutil.rmtree(tmp_path / "run", ignore_errors=True)


def v10_of(report: VerifyReport) -> tuple[str, ...]:
    return next(result for result in report.results if result.id == "V10").findings


def findings(run: ScoredRun, **overrides: Any) -> str:
    report = run.verify(**overrides)
    assert "V10" in report.failed_ids, f"V10 did not fire; failed: {report.failed_ids}"
    text = " ".join(v10_of(report))
    assert SENTINEL not in text
    assert f"{run.run_dir}{os.sep}" not in text, "a path inside the run directory is absolute"
    return text


def gt_path(run: ScoredRun, doc_id: str = DOC) -> Path:
    return run.env.corpus.gt_path(entry_of(run, doc_id))


def doc_path(run: ScoredRun, doc_id: str = DOC) -> Path:
    return run.env.corpus.doc_path(entry_of(run, doc_id))


def ground_truth(run: ScoredRun, doc_id: str = DOC) -> dict[str, Any]:
    tree: dict[str, Any] = json.loads(gt_path(run, doc_id).read_text(encoding="utf-8"))
    return tree


def first_paragraph(tree: dict[str, Any]) -> dict[str, Any]:
    paragraph: dict[str, Any] = next(
        block for block in tree["blocks"] if block["type"] == "paragraph"
    )
    return paragraph


def stored_output(run: ScoredRun, key: AttemptKey = STEADY) -> str:
    """The Markdown an engine wrote for an attempt, as stored in the run directory."""
    result = json.loads(run.layout.result_file(key).read_text(encoding="utf-8"))
    content: str = result["output"]["content"]
    return content


def restage(run: ScoredRun, doc_id: str = DOC) -> None:
    """Replace the staged copy of a document with the corpus document as it is now."""
    staged = run.layout.input_dir(doc_id) / input_filename(entry_of(run, doc_id).format)
    staged.chmod(0o644)
    shutil.copyfile(doc_path(run, doc_id), staged)


# ---------------------------------------------------------------------------
# Healthy runs V10 must accept
# ---------------------------------------------------------------------------


def test_a_copy_of_the_healthy_run_with_its_corpus_passes(run: ScoredRun) -> None:
    report = run.verify()
    assert_passes(report, "V10")
    checked = next(result for result in report.results if result.id == "V10").checked
    assert checked.startswith("4 ground truth(s) re-rendered and regenerated")
    assert "of 8 attempt(s)" in checked


def test_verifying_twice_gives_the_same_result(run: ScoredRun) -> None:
    edit_entry(run, DOC, provenance={"seed": 7})
    edit_entry(run, OTHER_DOC, provenance={"producer": "hand-typed"})
    repin_manifest(run)
    first, second = run.verify(), run.verify()
    assert v10_of(first) == v10_of(second)


def test_a_run_moved_away_from_its_corpus_passes_with_the_manifest_given(run: ScoredRun) -> None:
    moved = run.env.root / "elsewhere" / "deeper" / "the-run"
    moved.parent.mkdir(parents=True)
    run.run_dir.rename(moved)
    relocated = dataclasses.replace(run, layout=RunLayout(moved))
    assert "cannot show the provenance" in findings(relocated)
    assert_passes(relocated.verify(corpus_manifest=run.env.corpus.path), "V10")


def test_failed_attempts_and_several_repetitions_pass(tmp_path: Path) -> None:
    root = tmp_path / "repeated"
    repeated = make_generated_run(root, repetitions=2)
    try:
        assert_passes(repeated.verify(), "V10")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_a_one_document_run_with_the_baselines_and_every_metric_passes(tmp_path: Path) -> None:
    root = tmp_path / "baselines"
    small = make_generated_run(
        root,
        engines=WITH_BASELINES,
        repetitions=2,
        size=1,
        metrics=ALL_METRICS,
        behavior=with_baselines,
    )
    try:
        assert_passes(small.verify(), "V10")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def unsupported_by_wobbly(outputs: Mapping[str, str]) -> Behavior:
    """steady and shaky as in the healthy run; wobbly reports every document as unsupported."""
    usual = faithful_and_failing(outputs)

    def behavior(request: ContainerRequest) -> FakeBehavior:
        return unsupported_result() if engine_of(request) == "wobbly" else usual(request)

    return behavior


def test_every_kind_of_outcome_passes(tmp_path: Path) -> None:
    """Results of every status (ok, error, timeout and malformed from shaky, unsupported from
    wobbly) hold no ground truth."""
    root = tmp_path / "outcomes"
    varied = make_generated_run(root, engines=(*ENGINES, "wobbly"), behavior=unsupported_by_wobbly)
    try:
        assert_passes(varied.verify(), "V10")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_a_resumed_run_passes(tmp_path: Path) -> None:
    root = tmp_path / "resumed"
    env = generated_env(root)
    behavior = faithful_and_failing(reference_outputs(env.corpus))
    seen = 0

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        nonlocal seen
        seen += 1
        return runtime_failure() if seen == 5 else behavior(request)

    run_dir = root / "runs" / "resumed"
    try:
        with pytest.raises(RunError):
            env.execute(FakeRuntime(interrupted), run_dir=run_dir)
        assert env.execute(FakeRuntime(behavior), run_dir=run_dir).complete
        assert_passes(finish(env, run_dir, behavior).verify(), "V10")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def echoing(outputs: Mapping[str, str]) -> Behavior:
    """steady converts faithfully; shaky copies its input document into result.json."""
    faithful = faithful_and_failing(outputs)

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if engine_of(request) == "steady":
            return faithful(request)
        document = request.input_dir / input_filename("docx")
        return FakeBehavior(result=document.read_bytes())

    return behavior


def test_an_engine_that_copies_its_input_into_its_result_passes(tmp_path: Path) -> None:
    """A malformed outcome a run must record. The document comes from its ground truth,
    which re-rendering shows; it does not come from the engine."""
    root = tmp_path / "echo"
    echoed = make_generated_run(root, behavior=echoing)
    try:
        stored = echoed.layout.result_file(AttemptKey("shaky", "default", DOC, 0))
        assert sha256_file(stored) == entry_of(echoed, DOC).sha256
        assert_passes(echoed.verify(), "V10")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_a_stored_result_that_is_not_a_file_holds_no_output(run: ScoredRun) -> None:
    """What an engine may leave in place of result.json is an outcome, not an unread output."""
    garbage = run.layout.result_file(AttemptKey("shaky", "default", "prose-003-python-docx", 0))
    garbage.unlink()
    (garbage / "inside").mkdir(parents=True)
    assert_passes(run.verify(), "V10")


# ---------------------------------------------------------------------------
# Point 1: registered producers
# ---------------------------------------------------------------------------


def test_a_producer_not_on_the_allowlist_is_caught(run: ScoredRun) -> None:
    edit_entry(run, DOC, provenance={"producer": "hand-typed"})
    repin_manifest(run)
    text = findings(run)
    assert "(producer-not-registered): " in text
    assert f"{DOC} (names 'hand-typed'; registered: libreoffice, python-docx)" in text


def test_a_producer_name_of_any_length_is_cut_short(run: ScoredRun) -> None:
    edit_entry(run, DOC, provenance={"producer": "x" * 100_000})
    repin_manifest(run)
    text = findings(run)
    assert f"{DOC} (names '{'x' * 40}'...; registered" in text
    assert len(text) < 2000


def test_a_format_the_producer_does_not_write_is_caught(run: ScoredRun) -> None:
    edit_entry(run, DOC, format="odt")
    repin_manifest(run)
    assert f"(format-mismatch): {DOC}" in findings(run)


# ---------------------------------------------------------------------------
# Point 2: the document comes from its ground truth, the ground truth from the generator
# ---------------------------------------------------------------------------


def forge_consistently(run: ScoredRun) -> None:
    """Edit a tree, render its document again, and pin both everywhere.

    Hashes, schema, re-rendering and the staged input all agree afterwards.
    Only the generator knows that it never wrote this tree.
    """
    tree = ground_truth(run)
    first_paragraph(tree)["inlines"].append({"type": "text", "text": " Nobody generated this."})
    validated = DocTree.model_validate(tree)
    gt_path(run).write_text(pretty_json(validated), encoding="utf-8")
    producer = get_producer(entry_of(run, DOC).provenance.producer)
    doc_path(run).write_bytes(producer.render(validated))
    pin_ground_truth(run, DOC)
    pin_document(run, DOC)
    repin_manifest(run)
    restage(run)


def test_a_consistent_forgery_of_the_ground_truth_is_caught_by_regeneration(
    run: ScoredRun,
) -> None:
    forge_consistently(run)
    report = run.verify()
    assert_passes(report, "V1")
    assert "V10" in report.failed_ids
    text = findings(run)
    assert "the registered generator does not write" in text
    assert f"(regenerate-mismatch): {DOC}" in text
    assert "(rerender-mismatch)" not in text


def test_another_seed_than_the_one_that_made_the_ground_truth_is_caught(run: ScoredRun) -> None:
    seed = entry_of(run, DOC).provenance.seed
    edit_entry(run, DOC, provenance={"seed": seed + 1})
    repin_manifest(run)
    assert f"(regenerate-mismatch): {DOC}" in findings(run)


def test_tags_the_generator_does_not_derive_are_caught(run: ScoredRun) -> None:
    edit_entry(run, DOC, tags=[*entry_of(run, DOC).tags, "feature:tables"])
    repin_manifest(run)
    assert f"(regenerate-mismatch): {DOC}" in findings(run)


def test_a_document_that_does_not_come_from_its_ground_truth_is_caught(run: ScoredRun) -> None:
    """Another genuine document pinned in its place: re-rendering tells."""
    shutil.copyfile(doc_path(run, OTHER_DOC), doc_path(run, DOC))
    pin_document(run, DOC)
    repin_manifest(run)
    restage(run)
    text = findings(run)
    assert "they do not come from their ground truth" in text
    assert f"(rerender-mismatch): {DOC}" in text


def test_a_corpus_of_another_generator_version_is_caught(run: ScoredRun) -> None:
    edit_entry(run, DOC, provenance={"generator_version": "0.0.1"})
    repin_manifest(run)
    text = findings(run)
    assert "cannot be regenerated" in text
    assert "it cannot be shown that they come from the generator (regenerate-skipped)" in text
    assert f"{DOC} (made by generator '0.0.1', installed is {GENERATOR_VERSION!r})" in text


def test_a_corpus_of_another_producer_version_is_caught(run: ScoredRun) -> None:
    installed = get_producer("python-docx").version()
    edit_entry(run, DOC, provenance={"producer_version": "0.0.1"})
    repin_manifest(run)
    text = findings(run)
    assert "cannot be re-rendered" in text
    assert "(rerender-skipped)" in text
    assert f"{DOC} (made with 'python-docx' '0.0.1', installed is {installed!r})" in text


def test_ground_truth_that_is_no_valid_tree_is_caught(run: ScoredRun) -> None:
    tree = ground_truth(run)
    tree["blocks"][0][SENTINEL] = SENTINEL
    gt_path(run).write_text(json.dumps(tree), encoding="utf-8")
    pin_ground_truth(run, DOC)
    repin_manifest(run)
    text = findings(run)
    assert "1 ground truth(s) that are not a valid document tree" in text
    assert f"cannot be shown to come from them: {DOC}" in text


def test_ground_truth_python_cannot_parse_fails_v10_without_raising(run: ScoredRun) -> None:
    """An integer of more digits than Python converts is no syntax error to the JSON parser,
    which refuses it with an error of another kind. The corpus validation reports the file as
    it reports any other that is no document tree."""
    path = gt_path(run)
    text = path.read_text(encoding="utf-8")
    assert '"level": 1' in text
    path.write_text(text.replace('"level": 1', '"level": ' + "9" * 5000, 1), encoding="utf-8")
    pin_ground_truth(run, DOC)
    repin_manifest(run)
    text = findings(run)
    assert "1 ground truth(s) that are not a valid document tree" in text
    assert f"cannot be shown to come from them: {DOC}" in text
    assert "stopped with" not in text


def test_a_validation_that_stops_quotes_nothing_and_the_outputs_are_still_compared(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    def validate(
        manifest_path: Path,
        *,
        rerender: bool,
        regenerate: bool,
        runtime: object,
        producers_dir: Path | None,
    ) -> list[CorpusProblem]:
        raise RuntimeError(SENTINEL)

    monkeypatch.setattr(v10_provenance, "validate_corpus", validate)
    edit_attempt(
        run.layout.attempts, "steady", OTHER_DOC, output_sha256=entry_of(run, DOC).gt_sha256
    )
    text = findings(run)
    assert "corpus stopped with RuntimeError" in text
    assert f"{DOC} = steady/default/{OTHER_DOC}#0 (attempts.jsonl)" in text


def test_an_invalid_manifest_is_caught(run: ScoredRun, monkeypatch: pytest.MonkeyPatch) -> None:
    """The pinned manifest parses, so only a manifest that fails its JSON Schema gets here."""

    def validate(
        manifest_path: Path,
        *,
        rerender: bool,
        regenerate: bool,
        runtime: object,
        producers_dir: Path | None,
    ) -> list[CorpusProblem]:
        return [CorpusProblem(None, "manifest-invalid", "error", SENTINEL)]

    monkeypatch.setattr(v10_provenance, "validate_corpus", validate)
    assert "the corpus manifest fails its JSON Schema or the manifest model" in findings(run)


def test_problems_that_are_not_about_provenance_are_left_to_v1(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    def validate(
        manifest_path: Path,
        *,
        rerender: bool,
        regenerate: bool,
        runtime: object,
        producers_dir: Path | None,
    ) -> list[CorpusProblem]:
        return [
            CorpusProblem(DOC, code, "error", SENTINEL)
            for code in ("doc-missing", "doc-hash-mismatch", "gt-hash-mismatch")
        ]

    monkeypatch.setattr(v10_provenance, "validate_corpus", validate)
    assert_passes(run.verify(), "V10")


# ---------------------------------------------------------------------------
# Point 3: no ground truth is an engine output
# ---------------------------------------------------------------------------


def test_a_ground_truth_copied_from_an_engine_output_with_every_pin_updated_is_caught(
    run: ScoredRun,
) -> None:
    """The case the definition of done names."""
    gt_path(run).write_text(stored_output(run), encoding="utf-8")
    pin_ground_truth(run, DOC)
    repin_manifest(run)
    text = findings(run)
    assert "1 ground truth(s) identical to an engine's output" in text
    assert f"{DOC} = steady/default/{DOC}#0 (attempts.jsonl, output.content)" in text


def test_an_output_hash_in_the_attempt_log_equal_to_a_ground_truth_hash_is_caught(
    run: ScoredRun,
) -> None:
    """The plain hash coincidence SPEC 3.8 asks for at minimum."""
    edit_attempt(
        run.layout.attempts, "steady", OTHER_DOC, output_sha256=entry_of(run, DOC).gt_sha256
    )
    assert f"{DOC} = steady/default/{OTHER_DOC}#0 (attempts.jsonl)" in findings(run)


def test_a_ground_truth_copied_from_a_stored_result_file_is_caught(run: ScoredRun) -> None:
    shutil.copyfile(run.layout.result_file(STEADY), gt_path(run))
    pin_ground_truth(run, DOC)
    repin_manifest(run)
    assert f"{DOC} = steady/default/{DOC}#0 (result.json)" in findings(run)


def test_a_ground_truth_file_replaced_by_an_output_is_caught_although_the_pin_is_not(
    run: ScoredRun,
) -> None:
    """The file on disk counts, not only the hash the manifest pins."""
    gt_path(run).write_text(stored_output(run), encoding="utf-8")
    assert f"{DOC} = steady/default/{DOC}#0" in findings(run)


def test_a_pin_of_an_output_is_caught_although_the_file_is_not(run: ScoredRun) -> None:
    """The hash the manifest pins counts, not only the file on disk."""
    edit_entry(run, DOC, gt_sha256=sha256_text(stored_output(run)))
    repin_manifest(run)
    assert f"{DOC} = steady/default/{DOC}#0" in findings(run)


def leaking(ground_truth: Mapping[str, str]) -> Behavior:
    """steady writes the ground-truth file of every document as its output."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        return ok_markdown(ground_truth[doc_of(request)])

    return behavior


def run_with(root: Path, behavior: Callable[[Mapping[str, str]], Behavior]) -> ScoredRun:
    """A run whose single engine, steady, behaves as ``behavior`` makes it from the ground truth."""
    env = generated_env(root, engines=("steady",))
    texts = {
        entry.id: env.corpus.gt_path(entry).read_text(encoding="utf-8")
        for entry in env.corpus.manifest.documents
    }
    acting = behavior(texts)
    outcome = env.execute(FakeRuntime(acting))
    return finish(env, outcome.run_dir, acting)


def test_an_engine_output_that_is_a_ground_truth_file_is_caught(tmp_path: Path) -> None:
    """Nothing forged after the run: the engine itself wrote the ground truth."""
    root = tmp_path / "leak"
    leaked = run_with(root, leaking)
    try:
        text = findings(leaked)
        assert "4 ground truth(s) identical to an engine's output" in text
        first = "prose-000-python-docx"
        assert f"{first} = steady/default/{first}#0 (attempts.jsonl, output.content)" in text
    finally:
        shutil.rmtree(root, ignore_errors=True)


def failing_with_ground_truth(ground_truth: Mapping[str, str]) -> Behavior:
    """steady reports an error, and puts the ground truth in its result's output anyway."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        document = result_document(
            "error", content=ground_truth[doc_of(request)], error=("Crash", "gave up")
        )
        return FakeBehavior(result=document)

    return behavior


def test_ground_truth_in_the_output_of_a_failed_attempt_is_caught(tmp_path: Path) -> None:
    """No output hash is logged for a failure; the stored content still counts."""
    root = tmp_path / "failed"
    failed = run_with(root, failing_with_ground_truth)
    try:
        assert f"{DOC} = steady/default/{DOC}#0 (output.content)" in findings(failed)
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# Point 4: what cannot be read is not shown
# ---------------------------------------------------------------------------

#: Eight tebibytes: under the 16 TiB at which ext4 refuses a file. As a sparse file it takes no
#: space and would take hours to read.
HUGE = 1 << 43


def make_huge(path: Path) -> None:
    path.unlink(missing_ok=True)
    with path.open("wb") as handle:
        handle.truncate(HUGE)


def test_a_missing_ground_truth_cannot_be_shown_to_be_no_output(run: ScoredRun) -> None:
    gt_path(run).unlink()
    text = findings(run)
    assert "ground-truth file(s) that cannot be read, so they cannot be shown" in text
    assert f"{DOC} (gt/{DOC}.json does not exist)" in text


def test_a_directory_in_place_of_a_ground_truth_is_caught(run: ScoredRun) -> None:
    gt_path(run).unlink()
    (gt_path(run) / "inside").mkdir(parents=True)
    assert f"{DOC} (gt/{DOC}.json is not a regular file)" in findings(run)


def test_a_huge_ground_truth_is_refused_unread(run: ScoredRun) -> None:
    make_huge(gt_path(run))
    started = time.process_time()
    text = findings(run)
    assert time.process_time() - started < 10.0
    assert f"{DOC} (gt/{DOC}.json is larger than" in text


def test_a_huge_file_in_place_of_a_stored_result_holds_no_output_and_is_not_read(
    run: ScoredRun,
) -> None:
    """Larger than any result the runner reads and than any ground truth that can be read:
    it can equal none, so V10 has nothing to say. V4 fails the run for the missing output."""
    make_huge(run.layout.result_file(STEADY))
    started = time.process_time()
    report = run.verify()
    assert time.process_time() - started < 10.0
    assert_passes(report, "V10")
    assert "V4" in report.failed_ids


def test_a_stored_result_over_the_runners_limit_is_still_compared(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An engine may write more than the runner reads: the attempt is malformed and the run
    stays verifiable. The bytes are hashed all the same, so a ground truth cannot hide there."""
    malformed = AttemptKey("shaky", "default", "prose-003-python-docx", 0)
    path = run.layout.result_file(malformed)
    monkeypatch.setattr(v10_provenance, "MAX_RESULT_BYTES", len(path.read_bytes()))
    assert_passes(run.verify(), "V10")

    path.write_bytes(gt_path(run).read_bytes())
    assert len(path.read_bytes()) > v10_provenance.MAX_RESULT_BYTES
    text = findings(run)
    assert "1 ground truth(s) identical to an engine's output" in text
    assert f"{DOC} = shaky/default/prose-003-python-docx#0 (result.json)" in text


@needs_permissions
def test_a_result_the_runner_itself_could_not_read_is_no_output(run: ScoredRun) -> None:
    """An adapter that writes its result unreadable for the harness gets a malformed attempt.
    Nothing was read from it when the run was made, so nothing has to be readable now."""
    malformed = AttemptKey("shaky", "default", "prose-003-python-docx", 0)
    statuses = {
        (record["engine"], record["doc_id"]): record["status"]
        for record in read_jsonl(run.layout.attempts)
    }
    assert statuses["shaky", "prose-003-python-docx"] == "malformed"
    path = run.layout.result_file(malformed)
    path.chmod(0)
    try:
        report = run.verify()
    finally:
        path.chmod(0o644)
    assert_passes(report, "V10")


@needs_permissions
def test_an_unreadable_stored_result_is_caught(run: ScoredRun) -> None:
    path = run.layout.result_file(STEADY)
    path.chmod(0)
    try:
        text = findings(run)
    finally:
        path.chmod(0o644)
    assert f"steady/default/{DOC}#0" in text
    assert "Permission denied" in text


@needs_permissions
def test_an_unreadable_ground_truth_is_caught(run: ScoredRun) -> None:
    path = gt_path(run)
    path.chmod(0)
    try:
        text = findings(run)
    finally:
        path.chmod(0o644)
    assert f"{DOC} (gt/{DOC}.json cannot be read" in text
    assert str(run.env.corpus.root) not in text


def test_a_missing_attempt_log_is_caught(run: ScoredRun) -> None:
    run.layout.attempts.unlink()
    text = findings(run)
    assert "cannot show that no ground truth is an engine output: attempts.jsonl is missing" in text


def test_a_missing_manifest_is_caught(run: ScoredRun) -> None:
    run.env.corpus.path.unlink()
    assert "cannot show the provenance of the ground truth: corpus manifest not found" in (
        findings(run)
    )


# ---------------------------------------------------------------------------
# Every file V10 reads: missing, a directory, or garbage
# ---------------------------------------------------------------------------


def _run_json(run: ScoredRun) -> Path:
    return run.layout.state


def _run_yaml(run: ScoredRun) -> Path:
    return run.layout.spec


def _manifest(run: ScoredRun) -> Path:
    return run.env.corpus.path


def _ground_truth(run: ScoredRun) -> Path:
    return gt_path(run)


def _attempt_log(run: ScoredRun) -> Path:
    return run.layout.attempts


def _stored_result(run: ScoredRun) -> Path:
    return run.layout.result_file(STEADY)


TARGETS: dict[str, Callable[[ScoredRun], Path]] = {
    "run.json": _run_json,
    "run.yaml": _run_yaml,
    "manifest": _manifest,
    "ground truth": _ground_truth,
    "attempts.jsonl": _attempt_log,
}

#: What V10's finding names when a target is damaged, whichever way.
NAMED: dict[str, str] = {
    "run.json": "cannot show the provenance of the ground truth",
    "run.yaml": "cannot show the provenance of the ground truth",
    "manifest": "cannot show the provenance of the ground truth",
    "ground truth": f": {DOC}",
    "attempts.jsonl": "cannot show that no ground truth is an engine output: attempts.jsonl",
}


def _missing(run: ScoredRun, path: Path) -> None:
    path.unlink()


def _directory(run: ScoredRun, path: Path) -> None:
    path.unlink()
    (path / "inside").mkdir(parents=True)
    (path / "inside" / "secret.txt").write_text(SENTINEL, encoding="utf-8")


def _garbage(run: ScoredRun, path: Path) -> None:
    path.chmod(0o644)
    path.write_bytes(b"\xff\x00{" + SENTINEL.encode() + b'": [' + SENTINEL.encode() + b"\n")


def _fifo(run: ScoredRun, path: Path) -> None:
    path.unlink()
    os.mkfifo(path)


def _link_to_a_secret(run: ScoredRun, path: Path) -> None:
    secret = run.env.root / "outside" / "secret.json"
    secret.parent.mkdir(exist_ok=True)
    secret.write_text(json.dumps({"token": SENTINEL, "documents": [SENTINEL]}), encoding="utf-8")
    path.unlink()
    path.symlink_to(secret)


DAMAGE: dict[str, Callable[[ScoredRun, Path], None]] = {
    "missing": _missing,
    "directory": _directory,
    "garbage": _garbage,
    "fifo": _fifo,
    "link to a secret": _link_to_a_secret,
}


@pytest.mark.parametrize("damage", sorted(DAMAGE))
@pytest.mark.parametrize("target", sorted(TARGETS))
def test_a_damaged_file_fails_v10_without_quoting_it(
    run: ScoredRun, target: str, damage: str
) -> None:
    DAMAGE[damage](run, TARGETS[target](run))
    assert NAMED[target] in findings(run)


def _link_to_its_ground_truth(run: ScoredRun, path: Path) -> None:
    path.unlink()
    path.symlink_to(gt_path(run))


def _link_to_a_huge_file(run: ScoredRun, path: Path) -> None:
    huge = run.env.root / "outside" / "huge.bin"
    huge.parent.mkdir(exist_ok=True)
    make_huge(huge)
    path.unlink()
    path.symlink_to(huge)


#: What an engine may leave in place of its result.json, besides a regular file.
LEFT_BEHIND: dict[str, Callable[[ScoredRun, Path], None]] = {
    **DAMAGE,
    "link to its ground truth": _link_to_its_ground_truth,
    "link to a huge file": _link_to_a_huge_file,
}


@pytest.mark.parametrize("damage", sorted(LEFT_BEHIND))
def test_a_damaged_stored_result_is_an_outcome_not_an_unread_output(
    run: ScoredRun, damage: str
) -> None:
    """An engine may leave nothing, a directory, garbage or a link as its result: V4's to judge.

    The runner does not follow a link in place of result.json, so neither does
    V10: what it points at is no engine's output.
    """
    LEFT_BEHIND[damage](run, _stored_result(run))
    assert_passes(run.verify(), "V10")
