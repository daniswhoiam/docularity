"""Mutation tests for V1: each breaks a healthy run on a generated corpus and expects V1 to fire.

V1: "Every manifest file hash matches. Every GT file validates against the
schema and matches its hash."

The run comes from :mod:`support.generated_run`. Each test gets its own copy of
the corpus and the run directory and breaks it in exactly one way.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.corpus.manifest import Manifest, write_manifest
from docularity.corpus.validate import CorpusProblem
from docularity.runner.execute import RunError
from docularity.runner.layout import RunLayout, input_filename
from docularity.verify.checks import v01_corpus
from docularity.verify.model import VerifyReport
from support.fake_runtime import FakeBehavior, FakeRuntime, runtime_failure
from support.generated_run import (
    copy_run,
    edit_entry,
    entry_of,
    faithful_and_failing,
    finish,
    generated_env,
    make_generated_run,
    pin_ground_truth,
    reference_outputs,
    repin_manifest,
    with_baselines,
)
from support.pipeline import ALL_METRICS, WITH_BASELINES, ScoredRun, assert_passes, edit_json

SENTINEL = "SENTINEL-1a2b3c4d5e6f"
DOC = "prose-001-python-docx"
OTHER_DOC = "prose-002-python-docx"

needs_permissions = pytest.mark.skipif(
    os.geteuid() == 0, reason="permission bits do not stop root from reading"
)


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScoredRun]:
    root = tmp_path_factory.mktemp("v01")
    healthy = make_generated_run(root / "pristine")
    assert_passes(healthy.verify(), "V1")
    yield healthy
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def run(pristine: ScoredRun, tmp_path: Path) -> Iterator[ScoredRun]:
    copy = copy_run(pristine, tmp_path / "run")
    yield copy
    shutil.rmtree(tmp_path / "run", ignore_errors=True)


def v1_of(report: VerifyReport) -> tuple[str, ...]:
    return next(result for result in report.results if result.id == "V1").findings


def findings(run: ScoredRun, **overrides: Any) -> str:
    report = run.verify(**overrides)
    assert "V1" in report.failed_ids, f"V1 did not fire; failed: {report.failed_ids}"
    text = " ".join(v1_of(report))
    assert SENTINEL not in text
    assert f"{run.run_dir}{os.sep}" not in text, "a path inside the run directory is absolute"
    return text


def ground_truth(run: ScoredRun, doc_id: str = DOC) -> dict[str, Any]:
    tree: dict[str, Any] = json.loads(gt_path(run, doc_id).read_text(encoding="utf-8"))
    return tree


def gt_path(run: ScoredRun, doc_id: str = DOC) -> Path:
    return run.env.corpus.gt_path(entry_of(run, doc_id))


def doc_path(run: ScoredRun, doc_id: str = DOC) -> Path:
    return run.env.corpus.doc_path(entry_of(run, doc_id))


def write_ground_truth(run: ScoredRun, tree: dict[str, Any], doc_id: str = DOC) -> None:
    gt_path(run, doc_id).write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")


def staged(run: ScoredRun, doc_id: str = DOC) -> Path:
    return run.layout.input_dir(doc_id) / input_filename(entry_of(run, doc_id).format)


def first_paragraph(tree: dict[str, Any]) -> dict[str, Any]:
    paragraph: dict[str, Any] = next(
        block for block in tree["blocks"] if block["type"] == "paragraph"
    )
    return paragraph


# ---------------------------------------------------------------------------
# Healthy runs V1 must accept
# ---------------------------------------------------------------------------


def test_a_copy_of_the_healthy_run_with_its_corpus_passes(run: ScoredRun) -> None:
    """The run and its corpus moved together: every relative path still leads home."""
    assert_passes(run.verify(), "V1")


def test_a_run_moved_away_from_its_corpus_passes_with_the_manifest_given(run: ScoredRun) -> None:
    moved = run.env.root / "elsewhere" / "deeper" / "the-run"
    moved.parent.mkdir(parents=True)
    run.run_dir.rename(moved)
    relocated = dataclasses.replace(run, layout=RunLayout(moved))
    assert "V1" in relocated.verify().failed_ids, "run.json no longer leads to the corpus"
    assert_passes(relocated.verify(corpus_manifest=run.env.corpus.path), "V1")


def test_failed_attempts_and_several_repetitions_pass(tmp_path: Path) -> None:
    root = tmp_path / "repeated"
    repeated = make_generated_run(root, repetitions=2)
    try:
        assert_passes(repeated.verify(), "V1")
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
        assert_passes(small.verify(), "V1")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_a_resumed_run_passes(tmp_path: Path) -> None:
    """The documents are staged again when a run resumes; the copies still match."""
    root = tmp_path / "resumed"
    env = generated_env(root)
    behavior = faithful_and_failing(reference_outputs(env.corpus))
    seen = 0

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        nonlocal seen
        seen += 1
        return runtime_failure() if seen == 3 else behavior(request)

    run_dir = root / "runs" / "resumed"
    try:
        with pytest.raises(RunError):
            env.execute(FakeRuntime(interrupted), run_dir=run_dir)
        outcome = env.execute(FakeRuntime(behavior), run_dir=run_dir)
        assert outcome.complete
        assert outcome.skipped == 2
        assert_passes(finish(env, run_dir, behavior).verify(), "V1")
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# Rule 1: the corpus manifest in use is the one the run spec pins
# ---------------------------------------------------------------------------


def trimmed_manifest(run: ScoredRun) -> Path:
    """A valid manifest of the same corpus without one document, next to the real one."""
    corpus = run.env.corpus
    path = corpus.path.with_name("corpus-trimmed.json")
    documents = tuple(entry for entry in corpus.manifest.documents if entry.id != DOC)
    write_manifest(path, Manifest(schema_version="1", documents=documents))
    return path


def test_run_json_pointing_at_another_manifest_is_caught(run: ScoredRun) -> None:
    other = trimmed_manifest(run)
    edit_json(
        run.layout.state,
        lambda state: state.update(
            corpus_manifest=state["corpus_manifest"].replace("corpus.json", other.name)
        ),
    )
    text = findings(run)
    assert "cannot check the corpus" in text
    assert "differs from the hash pinned in the run spec" in text


def test_another_manifest_given_on_the_command_line_is_caught(run: ScoredRun) -> None:
    text = findings(run, corpus_manifest=trimmed_manifest(run))
    assert "differs from the hash pinned in the run spec" in text


def test_a_manifest_that_pins_an_edited_ground_truth_but_not_the_run_spec_is_caught(
    run: ScoredRun,
) -> None:
    tree = ground_truth(run)
    first_paragraph(tree)["inlines"].append({"type": "text", "text": " Added later."})
    write_ground_truth(run, tree)
    pin_ground_truth(run, DOC)
    assert "differs from the hash pinned in the run spec" in findings(run)


def test_a_missing_manifest_is_caught(run: ScoredRun) -> None:
    run.env.corpus.path.unlink()
    assert "cannot check the corpus: corpus manifest not found" in findings(run)


# ---------------------------------------------------------------------------
# Rule 2: every document and ground-truth file matches its hash and the schema
# ---------------------------------------------------------------------------


def test_a_document_changed_after_the_run_is_caught(run: ScoredRun) -> None:
    path = doc_path(run)
    path.write_bytes(path.read_bytes() + b"\x00")
    text = findings(run)
    assert "SHA-256 differs from the manifest" in text
    assert f"(doc-hash-mismatch): {DOC}" in text


def test_a_ground_truth_changed_with_its_hash_left_alone_is_caught(run: ScoredRun) -> None:
    """The same tree written another way: only the hash can tell."""
    write_ground_truth(run, ground_truth(run))
    text = findings(run)
    assert f"(gt-hash-mismatch): {DOC}" in text
    assert "SHA-256 differs from the manifest" in text


def test_a_ground_truth_against_the_schema_is_caught_with_every_hash_re_pinned(
    run: ScoredRun,
) -> None:
    tree = ground_truth(run)
    tree["blocks"][0]["unexpected"] = True
    write_ground_truth(run, tree)
    pin_ground_truth(run, DOC)
    repin_manifest(run)
    text = findings(run)
    assert "fail the document tree JSON Schema" in text
    assert f"(gt-schema-invalid): {DOC}" in text


def test_a_ground_truth_the_tree_model_rejects_is_caught_with_every_hash_re_pinned(
    run: ScoredRun,
) -> None:
    """A dangling footnote reference passes the schema, not the model."""
    tree = ground_truth(run)
    first_paragraph(tree)["inlines"].append({"type": "footnote_ref", "id": "nowhere"})
    write_ground_truth(run, tree)
    pin_ground_truth(run, DOC)
    repin_manifest(run)
    text = findings(run)
    assert f"(gt-invalid): {DOC}" in text
    assert "(gt-schema-invalid)" not in text


def test_ground_truth_that_is_not_json_is_caught_with_every_hash_re_pinned(
    run: ScoredRun,
) -> None:
    gt_path(run).write_bytes(b"\xff\xfe" + SENTINEL.encode())
    pin_ground_truth(run, DOC)
    repin_manifest(run)
    assert f"(gt-schema-invalid): {DOC}" in findings(run)


def test_ground_truth_python_cannot_parse_fails_v1_without_raising(run: ScoredRun) -> None:
    """An integer of more digits than Python converts makes validate_corpus raise."""
    path = gt_path(run)
    text = path.read_text(encoding="utf-8")
    assert '"level": 1' in text
    path.write_text(text.replace('"level": 1', '"level": ' + "9" * 5000, 1), encoding="utf-8")
    pin_ground_truth(run, DOC)
    repin_manifest(run)
    text = findings(run)
    assert "1 ground-truth file(s) that are not JSON or fail the document tree JSON Schema" in text
    assert f"(gt-schema-invalid): {DOC}" in text
    assert "stopped with" not in text


def test_a_validation_that_stops_quotes_nothing_and_the_staged_inputs_are_still_checked(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    def validate(manifest_path: Path, *, rerender: bool, regenerate: bool) -> list[CorpusProblem]:
        raise RuntimeError(SENTINEL)

    monkeypatch.setattr(v01_corpus, "validate_corpus", validate)
    staged(run).unlink()
    text = findings(run)
    assert "validating it stopped with RuntimeError" in text
    assert f"cannot be confirmed: {DOC}" in text


def test_schema_errors_are_not_quoted(run: ScoredRun) -> None:
    """A JSON Schema error names the offending key and value; V1 names the document."""
    tree = ground_truth(run)
    tree["blocks"][0][SENTINEL] = SENTINEL
    tree["blocks"][0]["level"] = SENTINEL
    write_ground_truth(run, tree)
    pin_ground_truth(run, DOC)
    repin_manifest(run)
    assert f"(gt-schema-invalid): {DOC}" in findings(run)


def test_a_missing_document_is_caught(run: ScoredRun) -> None:
    doc_path(run).unlink()
    text = findings(run)
    assert f"(doc-missing): {DOC}" in text
    assert "does not exist" in text


def test_a_missing_ground_truth_is_caught(run: ScoredRun) -> None:
    gt_path(run).unlink()
    assert f"(gt-missing): {DOC}" in findings(run)


@needs_permissions
def test_an_unreadable_document_is_named_relative_to_the_corpus(run: ScoredRun) -> None:
    """The reason validate_corpus gives names the file; V1 keeps where the corpus lies out."""
    path = doc_path(run)
    path.chmod(0)
    try:
        text = findings(run)
    finally:
        path.chmod(0o644)
    assert f"(doc-unreadable): {DOC} (docs/{DOC}.docx cannot be read" in text
    assert f"Permission denied: 'docs/{DOC}.docx'" in text
    assert str(run.env.corpus.root) not in text


def test_a_directory_in_place_of_a_document_is_caught(run: ScoredRun) -> None:
    path = doc_path(run)
    path.unlink()
    (path / "inside").mkdir(parents=True)
    text = findings(run)
    assert f"(doc-unreadable): {DOC}" in text
    assert "is not a regular file" in text


#: Eight tebibytes: under the 16 TiB at which ext4 refuses a file. As a sparse file it takes no
#: space and would take hours to read.
HUGE = 1 << 43


def make_huge(path: Path) -> None:
    path.unlink(missing_ok=True)
    with path.open("wb") as handle:
        handle.truncate(HUGE)


def test_a_huge_ground_truth_is_refused_unread(run: ScoredRun) -> None:
    make_huge(gt_path(run))
    started = time.process_time()
    text = findings(run)
    assert time.process_time() - started < 10.0
    assert f"(gt-unreadable): {DOC}" in text
    assert "is larger than" in text


def test_another_policy_version_is_caught_with_the_manifest_re_pinned(run: ScoredRun) -> None:
    edit_entry(run, DOC, provenance={"policy_version": "9.9"})
    repin_manifest(run)
    text = findings(run)
    assert f"(policy-version-mismatch): {DOC}" in text
    assert "another policy version" in text


def test_provenance_is_left_to_v10(run: ScoredRun) -> None:
    """An unregistered producer is V10's finding; V1 judges hashes and schema only."""
    edit_entry(run, DOC, provenance={"producer": "hand-typed"})
    repin_manifest(run)
    report = run.verify()
    assert_passes(report, "V1")
    assert "V10" in report.failed_ids


# ---------------------------------------------------------------------------
# Rule 3: the staged inputs are the corpus documents, alone in their directories
# ---------------------------------------------------------------------------


def writable(path: Path) -> Path:
    """The runner stages inputs read-only; a forger makes them writable first."""
    path.chmod(0o644)
    return path


def test_a_staged_input_changed_after_the_run_is_caught(run: ScoredRun) -> None:
    path = writable(staged(run))
    path.write_bytes(path.read_bytes() + b"\x00")
    text = findings(run)
    assert "1 staged input(s) whose SHA-256 differs from the manifest's" in text
    assert f"given the pinned document: {DOC}" in text


def test_staged_inputs_swapped_between_documents_are_caught(run: ScoredRun) -> None:
    """Each copy is a genuine corpus document, just not the one the attempts were for."""
    first, second = staged(run, DOC), staged(run, OTHER_DOC)
    swap = first.with_name("swap")
    first.rename(swap)
    second.rename(first)
    swap.rename(second)
    text = findings(run)
    assert "2 staged input(s) whose SHA-256 differs from the manifest's" in text
    assert f"given the pinned document: {DOC}, {OTHER_DOC}" in text


def test_a_missing_staged_input_is_caught(run: ScoredRun) -> None:
    staged(run).unlink()
    text = findings(run)
    assert "1 staged input(s) missing, so what the engines were given cannot be confirmed" in text
    assert f"cannot be confirmed: {DOC}" in text


def test_a_missing_input_directory_is_caught(run: ScoredRun) -> None:
    shutil.rmtree(run.layout.input_dir(DOC))
    assert f"cannot be confirmed: {DOC}" in findings(run)


def test_a_staged_input_joined_by_a_second_file_is_caught(run: ScoredRun) -> None:
    (run.layout.input_dir(DOC) / "notes.txt").write_text(SENTINEL, encoding="utf-8")
    text = findings(run)
    assert "1 input directory(ies) holding another entry besides the staged document" in text
    assert f"which the engine could see: {DOC}" in text


def test_a_staged_input_replaced_by_a_link_to_its_document_is_caught(run: ScoredRun) -> None:
    """The link resolves to the right bytes on the host, but a container sees a dangling link."""
    path = staged(run)
    path.unlink()
    path.symlink_to(doc_path(run))
    assert f"staged input(s) that are not a regular file in a directory of their own: {DOC}" in (
        findings(run)
    )


def test_an_input_directory_replaced_by_a_link_is_caught(run: ScoredRun, tmp_path: Path) -> None:
    directory = run.layout.input_dir(DOC)
    elsewhere = tmp_path / "elsewhere"
    shutil.copytree(directory, elsewhere)
    shutil.rmtree(directory)
    directory.symlink_to(elsewhere, target_is_directory=True)
    assert f"not a regular file in a directory of their own: {DOC}" in findings(run)


def test_an_input_directory_replaced_by_a_file_is_caught(run: ScoredRun) -> None:
    directory = run.layout.input_dir(DOC)
    shutil.rmtree(directory)
    directory.write_bytes(doc_path(run).read_bytes())
    assert f"not a regular file in a directory of their own: {DOC}" in findings(run)


def test_a_fifo_in_place_of_a_staged_input_does_not_hang(run: ScoredRun) -> None:
    path = staged(run)
    path.unlink()
    os.mkfifo(path)
    assert f"not a regular file in a directory of their own: {DOC}" in findings(run)


def test_a_huge_staged_input_is_refused_unread(run: ScoredRun) -> None:
    make_huge(staged(run))
    started = time.process_time()
    text = findings(run)
    assert time.process_time() - started < 10.0
    assert f"staged input(s) that cannot be read: {DOC}" in text
    assert "is larger than" in text


@needs_permissions
def test_an_unreadable_staged_input_is_caught(run: ScoredRun) -> None:
    path = staged(run)
    path.chmod(0)
    try:
        text = findings(run)
    finally:
        path.chmod(0o444)
    assert f"staged input(s) that cannot be read: {DOC}" in text
    assert "Permission denied" in text


# ---------------------------------------------------------------------------
# Every file V1 reads: missing, a directory, or garbage
# ---------------------------------------------------------------------------


def _run_json(run: ScoredRun) -> Path:
    return run.layout.state


def _run_yaml(run: ScoredRun) -> Path:
    return run.layout.spec


def _manifest(run: ScoredRun) -> Path:
    return run.env.corpus.path


def _document(run: ScoredRun) -> Path:
    return doc_path(run)


def _ground_truth(run: ScoredRun) -> Path:
    return gt_path(run)


def _staged_input(run: ScoredRun) -> Path:
    return staged(run)


TARGETS: dict[str, Callable[[ScoredRun], Path]] = {
    "run.json": _run_json,
    "run.yaml": _run_yaml,
    "manifest": _manifest,
    "document": _document,
    "ground truth": _ground_truth,
    "staged input": _staged_input,
}

#: What V1's finding names when a target is damaged, whichever way.
NAMED: dict[str, str] = {
    "run.json": "cannot check the corpus",
    "run.yaml": "cannot check the corpus",
    "manifest": "cannot check the corpus",
    "document": "(doc-",
    "ground truth": "(gt-",
    "staged input": "staged input(s)",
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
def test_a_damaged_file_fails_v1_without_quoting_it(
    run: ScoredRun, target: str, damage: str
) -> None:
    DAMAGE[damage](run, TARGETS[target](run))
    assert NAMED[target] in findings(run)


# ---------------------------------------------------------------------------
# Which problems of validate_corpus are V1's
# ---------------------------------------------------------------------------


def test_an_error_v1_has_no_words_for_is_still_a_finding(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every error that is not about provenance is V1's, including a kind added later."""

    def validate(manifest_path: Path, *, rerender: bool, regenerate: bool) -> list[CorpusProblem]:
        return [CorpusProblem(DOC, "gt-something-new", "error", SENTINEL)]

    monkeypatch.setattr(v01_corpus, "validate_corpus", validate)
    assert f"1 document(s) with the corpus problem gt-something-new: {DOC}" in findings(run)


def test_a_warning_is_not_a_finding(run: ScoredRun, monkeypatch: pytest.MonkeyPatch) -> None:
    def validate(manifest_path: Path, *, rerender: bool, regenerate: bool) -> list[CorpusProblem]:
        return [CorpusProblem(DOC, "something-noted", "warning", SENTINEL)]

    monkeypatch.setattr(v01_corpus, "validate_corpus", validate)
    assert_passes(run.verify(), "V1")


def test_a_problem_of_the_manifest_itself_is_a_finding(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pinned manifest parses, so only one that fails its JSON Schema gets here."""

    def validate(manifest_path: Path, *, rerender: bool, regenerate: bool) -> list[CorpusProblem]:
        return [CorpusProblem(None, "manifest-invalid", "error", SENTINEL)]

    monkeypatch.setattr(v01_corpus, "validate_corpus", validate)
    assert "the corpus manifest fails its JSON Schema or the manifest model (manifest-invalid)" in (
        findings(run)
    )
