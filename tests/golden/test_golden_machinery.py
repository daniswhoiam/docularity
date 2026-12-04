"""Freezing a run and checking it again, on the small run of every outcome (WP9; ADR 0033).

The run (:mod:`support.golden_outcomes`) is generated, executed by pretend engines that show
every outcome an attempt can have, in two repetitions, next to the two baselines, then scored,
reported and verified with all twelve checks; ``verify.json`` is written by ``verify``. Its
golden form is re-scored in seconds.

What these tests show:

- freezing writes byte copies of the run's files, the corpus manifest, one archive and its hash,
  and nothing else, and refuses a run that is not scored, reported, verified and current, or
  on which a check of ``verify`` that needs no container fails now (audit finding G2);
- the committed files are checked against each other without the archive, and the checks of
  ``verify`` that need neither a container nor the archive pass on the reconstituted
  directory, and fail where the committed report does not follow from the committed scores;
- re-scoring a frozen run passes the checks and reproduces its files byte for byte; a success
  relabelled as a failure (audit finding G1), a nudged score, oracle record or report line
  is refused and named;
- other versions in the receipt make the golden run stale, and stale is refused before any
  comparison; only nothing at the archive's path is absent (audit finding G7), and an
  absent archive is a skip unless it is required.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest

import support.golden as golden_module
from docularity.canonical import pretty_json, sha256_bytes, sha256_file
from docularity.corpus.manifest import Manifest
from docularity.runner.context import load_run
from docularity.runner.layout import RunLayout
from docularity.verify.checks import all_checks
from docularity.verify.model import CheckResult, VerifyReport
from support.checkouts import make_checkout, needs_git
from support.generated_run import copy_run
from support.golden import (
    ARCHIVE,
    ARCHIVE_HASH,
    COMMITTED,
    COPIED,
    MANIFEST,
    REPOSITORY_ADAPTERS,
    REPRODUCED,
    REQUIRE_ARCHIVE_VARIABLE,
    WITH_ARCHIVE,
    WITHOUT_ARCHIVE,
    Compared,
    GoldenError,
    GoldenRun,
    Refused,
    Skipped,
    archive_required,
    check_without_archive,
    environment_differences,
    failed_checks,
    freeze,
    golden_archive,
    load_golden,
    regenerate_corpus,
    reproduce,
    reproduce_golden,
    version_differences,
)
from support.golden_archive import collect_outputs, pack, read_archive
from support.golden_outcomes import build_outcomes_run
from support.pipeline import ScoredRun, edit_json, read_jsonl, write_jsonl

pytestmark = needs_git


@dataclass(frozen=True)
class Frozen:
    run: ScoredRun
    golden: Path

    @property
    def adapters(self) -> Path:
        return self.run.env.adapters_dir


@pytest.fixture(scope="module")
def frozen(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Frozen]:
    root = tmp_path_factory.mktemp("golden-machinery")
    run = build_outcomes_run(root / "work", repo=make_checkout(root / "repo"))
    golden = root / "golden" / "outcomes"
    freeze(run.run_dir, golden, adapters_dir=run.env.adapters_dir)
    yield Frozen(run=run, golden=golden)
    shutil.rmtree(root, ignore_errors=True)


def copied(frozen: Frozen, tmp_path: Path) -> Path:
    """A copy of the frozen golden directory, to break."""
    return Path(shutil.copytree(frozen.golden, tmp_path / "golden"))


def snapshot(root: Path) -> dict[str, str]:
    return {path.name: sha256_file(path) for path in sorted(root.iterdir()) if path.is_file()}


def rescored(frozen: Frozen, golden: GoldenRun, work: Path, **options: Any) -> object:
    return reproduce_golden(golden, work, adapters_dir=frozen.adapters, **options)


def write_verified(
    layout: RunLayout, *, failing: str | None = None, run_id: str | None = None
) -> None:
    """A ``verify.json`` in which every check passed, except ``failing``: written by hand."""
    state = json.loads(layout.state.read_bytes())
    report = VerifyReport(
        run_id=run_id or state["run_id"],
        results=tuple(
            CheckResult(
                id=check.id,
                title=check.title,
                status="fail" if check.id == failing else "pass",
                checked="written by hand for a test of the golden machinery",
                findings=("written by hand",) if check.id == failing else (),
            )
            for check in all_checks()
        ),
    )
    layout.verify_json.write_text(pretty_json(report), encoding="utf-8")


def first_scored(records: list[dict[str, Any]], engine: str) -> dict[str, Any]:
    """The first record of ``engine`` with a positive text_f1 value."""
    return next(
        record
        for record in records
        if record["engine"] == engine
        and isinstance(record["metrics"]["text_f1"]["value"], float)
        and record["metrics"]["text_f1"]["value"] > 0
    )


# ---------------------------------------------------------------------------
# The run of every outcome
# ---------------------------------------------------------------------------


def test_the_run_shows_every_outcome_in_two_repetitions(frozen: Frozen) -> None:
    attempts = read_jsonl(frozen.golden / "attempts.jsonl")
    scores = read_jsonl(frozen.golden / "scores.jsonl")
    assert {record["status"] for record in attempts} == {
        "ok",
        "error",
        "timeout",
        "malformed",
        "unsupported",
    }
    assert "unscorable" in {record["status"] for record in scores}
    assert {record["repetition"] for record in attempts} == {0, 1}
    assert {"empty", "raw-text"} <= {record["engine"] for record in attempts}


# ---------------------------------------------------------------------------
# Freezing
# ---------------------------------------------------------------------------


def test_freezing_writes_byte_copies_the_manifest_and_one_archive(frozen: Frozen) -> None:
    names = sorted(path.name for path in frozen.golden.iterdir())
    assert names == sorted((*COMMITTED, ARCHIVE))
    for name in COPIED:
        assert (frozen.golden / name).read_bytes() == (frozen.run.run_dir / name).read_bytes()
    assert (frozen.golden / MANIFEST).read_bytes() == frozen.run.env.corpus.path.read_bytes()
    digest = sha256_file(frozen.golden / ARCHIVE)
    assert (frozen.golden / ARCHIVE_HASH).read_bytes() == f"{digest}  {ARCHIVE}\n".encode()


def test_the_archive_holds_every_stored_output(frozen: Frozen) -> None:
    digest = sha256_file(frozen.golden / ARCHIVE)
    stored = sorted(collect_outputs(frozen.run.layout.outputs))
    assert (frozen.golden / ARCHIVE).read_bytes() == pack(stored)
    members = read_archive(frozen.golden / ARCHIVE, digest)
    assert len(members) == len(stored)
    attempts = {attempt.key for attempt in load_golden(frozen.golden).context.attempts}
    assert {key for key, _ in members} <= attempts


def test_freezing_again_gives_the_same_bytes(frozen: Frozen, tmp_path: Path) -> None:
    freeze(frozen.run.run_dir, tmp_path / "again", adapters_dir=frozen.adapters)
    assert snapshot(tmp_path / "again") == snapshot(frozen.golden)


def test_freezing_into_a_directory_that_holds_something_is_refused(
    frozen: Frozen, tmp_path: Path
) -> None:
    target = tmp_path / "golden"
    target.mkdir()
    (target / "keep.txt").write_bytes(b"x")
    with pytest.raises(GoldenError, match="not empty"):
        freeze(frozen.run.run_dir, target, adapters_dir=frozen.adapters)
    assert sorted(path.name for path in target.iterdir()) == ["keep.txt"]


def broken_run(frozen: Frozen, tmp_path: Path, breaking: Callable[[ScoredRun], None]) -> Path:
    run = copy_run(frozen.run, tmp_path / "copy")
    breaking(run)
    return run.run_dir


def unverified(run: ScoredRun) -> None:
    run.layout.verify_json.unlink()


def failed_check(run: ScoredRun) -> None:
    write_verified(run.layout, failing="V7")


def foreign_verify(run: ScoredRun) -> None:
    write_verified(run.layout, run_id="another-run")


def unscored(run: ScoredRun) -> None:
    run.layout.scores.unlink()


def unreported(run: ScoredRun) -> None:
    run.layout.report_md.unlink()


def stray_file(run: ScoredRun) -> None:
    (run.layout.outputs / "notes.txt").write_bytes(b"x")


def score_lowered_after_verify(run: ScoredRun) -> None:
    """Audit finding G2: one score lowered, the report rebuilt, ``verify.json`` left as it was."""
    records = read_jsonl(run.layout.scores)
    first_scored(records, "steady")["metrics"]["text_f1"]["value"] = 0.25
    write_jsonl(run.layout.scores, records)
    run.rereport()


@pytest.mark.parametrize(
    ("breaking", "reason"),
    [
        (unverified, "verify.json"),
        (failed_check, "V7"),
        (foreign_verify, "verify.json"),
        (unscored, "scores.jsonl"),
        (unreported, "report.md"),
        (stray_file, "not a stored output"),
        (score_lowered_after_verify, "V4"),
    ],
    ids=[
        "unverified",
        "failed-check",
        "foreign-verify",
        "unscored",
        "unreported",
        "stray-file",
        "edited-after-verify",
    ],
)
def test_a_run_not_fit_to_be_frozen_is_refused_and_nothing_is_written(
    frozen: Frozen,
    tmp_path: Path,
    breaking: Callable[[ScoredRun], None],
    reason: str,
) -> None:
    run_dir = broken_run(frozen, tmp_path, breaking)
    with pytest.raises(GoldenError, match=reason):
        freeze(run_dir, tmp_path / "golden", adapters_dir=frozen.adapters)
    assert not (tmp_path / "golden").exists()


def test_the_verify_report_of_a_run_edited_after_verify_still_says_passed(
    frozen: Frozen, tmp_path: Path
) -> None:
    """The case above is caught by the checks the freeze runs, not by ``verify.json``."""
    run_dir = broken_run(frozen, tmp_path, score_lowered_after_verify)
    report = VerifyReport.model_validate_json((run_dir / "verify.json").read_bytes())
    assert report.passed


def test_a_run_scored_by_other_versions_is_refused(
    frozen: Frozen, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installed = golden_module.component_versions()
    monkeypatch.setattr(
        golden_module, "component_versions", lambda: {**installed, "normalizer": "999"}
    )
    with pytest.raises(GoldenError, match="normalizer"):
        freeze(frozen.run.run_dir, tmp_path / "golden", adapters_dir=frozen.adapters)
    assert not (tmp_path / "golden").exists()


def test_a_run_judged_against_other_adapters_is_refused(frozen: Frozen, tmp_path: Path) -> None:
    """V2 runs on the freeze: the repository's adapters do not declare the pretend images."""
    with pytest.raises(GoldenError, match="V2"):
        freeze(frozen.run.run_dir, tmp_path / "golden", adapters_dir=REPOSITORY_ADAPTERS)


def test_by_default_the_freeze_judges_the_run_by_the_adapters_it_names(
    frozen: Frozen, tmp_path: Path
) -> None:
    """``run.json`` records where the runner found the adapters."""
    freeze(frozen.run.run_dir, tmp_path / "golden")
    assert snapshot(tmp_path / "golden") == snapshot(frozen.golden)


# ---------------------------------------------------------------------------
# The committed files agree among themselves (no archive needed)
# ---------------------------------------------------------------------------


def test_a_frozen_run_loads_and_is_current(frozen: Frozen) -> None:
    golden = load_golden(frozen.golden)
    assert golden.archive_sha256 == sha256_file(frozen.golden / ARCHIVE)
    assert version_differences(golden.context, golden.report_schema) == []
    assert environment_differences(golden.context) == []
    assert golden_archive(golden) == golden.archive


def drop_last_line(name: str) -> Callable[[Path], None]:
    def edit(root: Path) -> None:
        lines = (root / name).read_bytes().splitlines(keepends=True)
        (root / name).write_bytes(b"".join(lines[:-1]))

    return edit


def swap_first_lines(name: str) -> Callable[[Path], None]:
    def edit(root: Path) -> None:
        lines = (root / name).read_bytes().splitlines(keepends=True)
        (root / name).write_bytes(b"".join([lines[1], lines[0], *lines[2:]]))

    return edit


def set_json(name: str, field: str, value: object) -> Callable[[Path], None]:
    def edit(root: Path) -> None:
        def change(document: dict[str, object]) -> None:
            document[field] = value

        edit_json(root / name, change)

    return edit


def remove(name: str) -> Callable[[Path], None]:
    def edit(root: Path) -> None:
        (root / name).unlink()

    return edit


def replace_bytes(name: str, data: bytes) -> Callable[[Path], None]:
    def edit(root: Path) -> None:
        (root / name).write_bytes(data)

    return edit


def set_in_first_record(name: str, field: str, value: object) -> Callable[[Path], None]:
    def edit(root: Path) -> None:
        records = read_jsonl(root / name)
        records[0][field] = value
        write_jsonl(root / name, records)

    return edit


def fail_a_check(root: Path) -> None:
    write_verified(RunLayout(root), failing="V3")


@pytest.mark.parametrize(
    ("breaking", "reason"),
    [
        (remove("verify.json"), "verify.json"),
        (remove("evidence.jsonl"), "evidence.jsonl"),
        (remove(ARCHIVE_HASH), ARCHIVE_HASH),
        (replace_bytes(ARCHIVE_HASH, b"0" * 64 + b"\n"), ARCHIVE_HASH),
        (replace_bytes(MANIFEST, b"{}\n"), "corpus manifest"),
        (drop_last_line("attempts.jsonl"), "attempt"),
        (
            set_in_first_record("attempts.jsonl", "run_id", "another-run"),
            "attempts.jsonl holds records of another run",
        ),
        (drop_last_line("scores.jsonl"), "scores.jsonl"),
        (swap_first_lines("scores.jsonl"), "scores.jsonl"),
        (drop_last_line("oracle.jsonl"), "oracle.jsonl"),
        (drop_last_line("evidence.jsonl"), "evidence.jsonl"),
        (set_json("report.json", "run_id", "another-run"), "report.json"),
        (set_json("report.json", "receipt", {}), "report.json"),
        (fail_a_check, "V3"),
    ],
    ids=[
        "no-verify",
        "no-evidence",
        "no-hash",
        "malformed-hash",
        "other-manifest",
        "attempt-missing",
        "attempt-of-another-run",
        "score-missing",
        "scores-reordered",
        "oracle-missing",
        "evidence-missing",
        "report-of-another-run",
        "report-with-another-receipt",
        "failed-check",
    ],
)
def test_committed_files_that_disagree_are_refused(
    frozen: Frozen, tmp_path: Path, breaking: Callable[[Path], None], reason: str
) -> None:
    golden = copied(frozen, tmp_path)
    breaking(golden)
    with pytest.raises(GoldenError, match=reason):
        load_golden(golden)


# ---------------------------------------------------------------------------
# The checks of verify without the archive (audit finding G2)
# ---------------------------------------------------------------------------


def test_the_checks_without_the_archive_pass_on_a_frozen_run(
    frozen: Frozen, tmp_path: Path
) -> None:
    (frozen.golden / ARCHIVE).rename(tmp_path / ARCHIVE)
    try:
        results = check_without_archive(
            load_golden(frozen.golden), tmp_path / "work", adapters_dir=frozen.adapters
        )
    finally:
        (tmp_path / ARCHIVE).rename(frozen.golden / ARCHIVE)
    assert [result.id for result in results] == [*WITHOUT_ARCHIVE, "V4"]
    assert failed_checks(results) == []


def nudge_first_score(name: str, engine: str = "steady") -> Callable[[Path], None]:
    """Halve the text_f1 value of ``engine``'s first record that has a positive one."""

    def edit(root: Path) -> None:
        records = read_jsonl(root / name)
        text = first_scored(records, engine)["metrics"]["text_f1"]
        text["value"] = text["value"] / 2
        write_jsonl(root / name, records)

    return edit


def test_a_report_that_does_not_follow_from_the_committed_scores_fails_without_the_archive(
    frozen: Frozen, tmp_path: Path
) -> None:
    golden_dir = copied(frozen, tmp_path)
    (golden_dir / ARCHIVE).unlink()
    nudge_first_score("scores.jsonl")(golden_dir)
    results = check_without_archive(
        load_golden(golden_dir), tmp_path / "work", adapters_dir=frozen.adapters
    )
    failing = {result.id for result in results if result.status != "pass"}
    assert {"V4", "V9"} <= failing


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------


def with_scoring(golden: GoldenRun, **changes: object) -> GoldenRun:
    receipt = golden.context.receipt
    assert receipt.scoring is not None
    scoring = receipt.scoring.model_copy(update=changes)
    context = replace(golden.context, receipt=receipt.model_copy(update={"scoring": scoring}))
    return replace(golden, context=context)


def with_receipt(golden: GoldenRun, **changes: object) -> GoldenRun:
    receipt = golden.context.receipt.model_copy(update=changes)
    return replace(golden, context=replace(golden.context, receipt=receipt))


def with_generator(golden: GoldenRun, version: str) -> GoldenRun:
    loaded = golden.context.manifest
    documents = tuple(
        entry.model_copy(
            update={
                "provenance": entry.provenance.model_copy(update={"generator_version": version})
            }
        )
        for entry in loaded.manifest.documents
    )
    manifest = loaded.model_copy(
        update={"manifest": Manifest(schema_version="1", documents=documents)}
    )
    return replace(golden, context=replace(golden.context, manifest=manifest))


def scorer_changed(golden: GoldenRun) -> GoldenRun:
    assert golden.context.receipt.scoring is not None
    versions = golden.context.receipt.scoring.scorer_versions
    return with_scoring(golden, scorer_versions={**versions, "text_f1": "0.0.1"})


def component_changed(golden: GoldenRun) -> GoldenRun:
    assert golden.context.receipt.scoring is not None
    versions = golden.context.receipt.scoring.component_versions
    return with_scoring(golden, component_versions={**versions, "tokenizer": "0"})


def scoring_policy_changed(golden: GoldenRun) -> GoldenRun:
    return with_scoring(golden, policy_version="0.1")


def policy_changed(golden: GoldenRun) -> GoldenRun:
    return with_receipt(golden, policy_version="0.1")


def spec_changed(golden: GoldenRun) -> GoldenRun:
    return with_receipt(golden, spec_version="0.1")


def report_schema_changed(golden: GoldenRun) -> GoldenRun:
    return replace(golden, report_schema="3")


def generator_changed(golden: GoldenRun) -> GoldenRun:
    return with_generator(golden, "0.2.0")


@pytest.mark.parametrize(
    ("changing", "named"),
    [
        (scorer_changed, "scorer text_f1"),
        (component_changed, "scoring component tokenizer"),
        (scoring_policy_changed, "policy version of the scoring"),
        (policy_changed, "policy version: frozen with 0.1"),
        (spec_changed, "spec version"),
        (report_schema_changed, "report schema"),
        (generator_changed, "generator"),
    ],
    ids=["scorer", "component", "scoring-policy", "policy", "spec", "report-schema", "generator"],
)
def test_other_versions_make_the_golden_run_stale(
    frozen: Frozen, changing: Callable[[GoldenRun], GoldenRun], named: str
) -> None:
    golden = changing(load_golden(frozen.golden))
    differences = version_differences(golden.context, golden.report_schema)
    assert any(named in difference for difference in differences), differences


def test_another_scoring_environment_is_named(frozen: Frozen) -> None:
    golden = load_golden(frozen.golden)
    assert golden.context.receipt.scoring is not None
    environment = golden.context.receipt.scoring.environment
    changed = with_scoring(golden, environment=environment.model_copy(update={"python": "2.7.18"}))
    assert any("python" in difference for difference in environment_differences(changed.context))


# ---------------------------------------------------------------------------
# Re-scoring the archived outputs
# ---------------------------------------------------------------------------


def test_rescoring_a_frozen_run_passes_the_checks_and_reproduces_every_file(
    frozen: Frozen, tmp_path: Path
) -> None:
    golden = load_golden(frozen.golden)
    before = snapshot(frozen.golden)
    outcome = rescored(frozen, golden, tmp_path / "work")
    assert outcome == Compared(differences={}, environment=())
    assert snapshot(frozen.golden) == before
    assert "V4" in WITH_ARCHIVE


def test_another_python_patch_release_still_reproduces(
    frozen: Frozen, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Written from the audit's healthy variants (its script g09, not a finding): V5, which
    judges the interpreter's patch release, is not among the golden test's checks (ADR 0033);
    the difference is named."""
    monkeypatch.setattr(platform, "python_version", lambda: "3.12.99")
    outcome = rescored(frozen, load_golden(frozen.golden), tmp_path / "work")
    assert isinstance(outcome, Compared)
    assert outcome.differences == {}
    assert any(difference.startswith("python") for difference in outcome.environment)
    assert "V5" not in WITH_ARCHIVE
    assert "V5" not in WITHOUT_ARCHIVE


def test_a_success_relabelled_as_a_failure_is_refused(frozen: Frozen, tmp_path: Path) -> None:
    """Audit finding G1: an ``ok`` attempt relabelled ``error``, scores, oracle and report
    derived again to match; the archive still holds the engine's faithful output."""
    golden_dir = copied(frozen, tmp_path)
    records = read_jsonl(golden_dir / "attempts.jsonl")
    target = next(r for r in records if r["engine"] == "steady" and r["status"] == "ok")
    target["status"] = "error"
    target["output_sha256"] = None
    write_jsonl(golden_dir / "attempts.jsonl", records)
    stand_in = replace(
        load_golden(frozen.golden),
        root=golden_dir,
        context=load_run(golden_dir, corpus_manifest=golden_dir / MANIFEST),
    )
    files = reproduce(stand_in, golden_dir / ARCHIVE, tmp_path / "rewrite")
    for name in REPRODUCED:
        (golden_dir / name).write_bytes(files[name])

    golden = load_golden(golden_dir)  # the committed files agree among themselves
    outcome = rescored(frozen, golden, tmp_path / "work")
    assert isinstance(outcome, Refused)
    assert "V4" in outcome.message
    assert "contradicting the stored result.json" in outcome.message


def edit_bytes(name: str, old: bytes, new: bytes) -> Callable[[Path], None]:
    def edit(root: Path) -> None:
        data = (root / name).read_bytes()
        assert old in data
        (root / name).write_bytes(data.replace(old, new, 1))

    return edit


@pytest.mark.parametrize(
    ("breaking", "name", "check"),
    [
        (nudge_first_score("scores.jsonl"), "scores.jsonl", "V4"),
        (nudge_first_score("oracle.jsonl", "oracle"), "oracle.jsonl", "V6"),
        (
            edit_bytes("report.md", b"## Known limitations", b"## Known  limitations"),
            "report.md",
            "V9",
        ),
        (edit_bytes("report.json", b'"timeout_s": ', b'"timeout_s": 1'), "report.json", "V9"),
    ],
    ids=["score", "oracle", "report-md", "report-json"],
)
def test_a_committed_file_that_differs_from_the_rescoring_is_refused_and_named(
    frozen: Frozen,
    tmp_path: Path,
    breaking: Callable[[Path], None],
    name: str,
    check: str,
) -> None:
    golden_dir = copied(frozen, tmp_path)
    breaking(golden_dir)
    outcome = rescored(frozen, load_golden(golden_dir), tmp_path / "work")
    assert isinstance(outcome, Refused)
    assert f"{check} (" in outcome.message
    assert f"{name} first at line" in outcome.message


def test_stale_versions_are_refused_before_anything_is_compared(
    frozen: Frozen, tmp_path: Path
) -> None:
    golden_dir = copied(frozen, tmp_path)
    nudge_first_score("scores.jsonl")(golden_dir)
    golden = scorer_changed(load_golden(golden_dir))
    outcome = rescored(frozen, golden, tmp_path / "work")
    assert isinstance(outcome, Refused)
    assert "scorer text_f1" in outcome.message
    assert "freeze" in outcome.message.lower()
    assert not (tmp_path / "work").exists()


def test_an_absent_archive_is_a_skip_with_a_reason(frozen: Frozen, tmp_path: Path) -> None:
    golden_dir = copied(frozen, tmp_path)
    (golden_dir / ARCHIVE).unlink()
    golden = load_golden(golden_dir)
    assert golden_archive(golden) is None
    outcome = rescored(frozen, golden, tmp_path / "work")
    assert isinstance(outcome, Skipped)
    assert ARCHIVE in outcome.reason
    assert "D7" in outcome.reason
    assert f"{REQUIRE_ARCHIVE_VARIABLE}=1" in outcome.reason


def test_an_absent_archive_that_is_required_is_a_failure(frozen: Frozen, tmp_path: Path) -> None:
    golden_dir = copied(frozen, tmp_path)
    (golden_dir / ARCHIVE).unlink()
    outcome = rescored(frozen, load_golden(golden_dir), tmp_path / "work", require_archive=True)
    assert isinstance(outcome, Refused)
    assert "absent" in outcome.message


@pytest.mark.parametrize(
    ("value", "required"), [(None, False), ("", False), ("0", False), ("1", True)]
)
def test_the_environment_switch_requires_the_archive(
    monkeypatch: pytest.MonkeyPatch, value: str | None, required: bool
) -> None:
    if value is None:
        monkeypatch.delenv(REQUIRE_ARCHIVE_VARIABLE, raising=False)
    else:
        monkeypatch.setenv(REQUIRE_ARCHIVE_VARIABLE, value)
    assert archive_required() is required


def test_a_mistyped_environment_switch_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(REQUIRE_ARCHIVE_VARIABLE, "yes")
    with pytest.raises(GoldenError, match=REQUIRE_ARCHIVE_VARIABLE):
        archive_required()


def dangling_link(path: Path, real: Path) -> None:
    path.symlink_to(path.parent / "nowhere.tar")


def link_to_the_archive(path: Path, real: Path) -> None:
    path.symlink_to(real)


def directory(path: Path, real: Path) -> None:
    path.mkdir()


def fifo(path: Path, real: Path) -> None:
    os.mkfifo(path)


@pytest.mark.parametrize(
    "making",
    [dangling_link, link_to_the_archive, directory, fifo],
    ids=["dangling-link", "link-to-the-archive", "directory", "fifo"],
)
def test_anything_but_a_regular_file_at_the_archive_path_is_a_failure(
    frozen: Frozen, tmp_path: Path, making: Callable[[Path, Path], None]
) -> None:
    """Audit finding G7: only nothing at the path is absent."""
    golden_dir = copied(frozen, tmp_path)
    real = tmp_path / "real.tar"
    (golden_dir / ARCHIVE).rename(real)
    making(golden_dir / ARCHIVE, real)
    golden = load_golden(golden_dir)
    with pytest.raises(GoldenError, match="not a regular file"):
        golden_archive(golden)
    outcome = rescored(frozen, golden, tmp_path / "work")
    assert isinstance(outcome, Refused)
    assert "not a regular file" in outcome.message


def test_a_tampered_archive_is_a_failure(frozen: Frozen, tmp_path: Path) -> None:
    golden_dir = copied(frozen, tmp_path)
    data = bytearray((golden_dir / ARCHIVE).read_bytes())
    data[700] ^= 0x01
    (golden_dir / ARCHIVE).write_bytes(bytes(data))
    golden = load_golden(golden_dir)
    with pytest.raises(GoldenError, match=f"hashes to {sha256_bytes(bytes(data))}"):
        golden_archive(golden)
    outcome = rescored(frozen, golden, tmp_path / "work")
    assert isinstance(outcome, Refused)
    assert "hashes to" in outcome.message


def test_an_archive_with_outputs_of_unknown_attempts_is_refused(
    frozen: Frozen, tmp_path: Path
) -> None:
    golden_dir = copied(frozen, tmp_path)
    stored = collect_outputs(frozen.run.layout.outputs)
    extra = "outputs/steady/default/prose-099-python-docx/rep-0/result.json"
    archive = pack([*stored, (extra, b"{}\n")])
    (golden_dir / ARCHIVE).write_bytes(archive)
    (golden_dir / ARCHIVE_HASH).write_bytes(f"{sha256_bytes(archive)}  {ARCHIVE}\n".encode())
    outcome = rescored(frozen, load_golden(golden_dir), tmp_path / "work")
    assert isinstance(outcome, Refused)
    assert "attempts the golden run does not have" in outcome.message


def test_ground_truth_the_generator_no_longer_builds_is_refused(
    frozen: Frozen, tmp_path: Path
) -> None:
    loaded = load_golden(frozen.golden).context.manifest
    first, *rest = loaded.manifest.documents
    changed = first.model_copy(update={"gt_sha256": "0" * 64})
    manifest = loaded.model_copy(
        update={"manifest": Manifest(schema_version="1", documents=(changed, *rest))}
    )
    with pytest.raises(GoldenError, match=first.id):
        regenerate_corpus(manifest, tmp_path / "corpus")


def test_regenerated_ground_truth_equals_the_corpus(frozen: Frozen, tmp_path: Path) -> None:
    loaded = load_golden(frozen.golden).context.manifest
    manifest_path = regenerate_corpus(loaded, tmp_path / "corpus")
    assert manifest_path.read_bytes() == frozen.run.env.corpus.path.read_bytes()
    for entry in loaded.manifest.documents:
        regenerated = (tmp_path / "corpus" / entry.gt_path).read_bytes()
        assert regenerated == frozen.run.env.corpus.gt_path(entry).read_bytes()


def test_the_reproduced_files_are_the_ones_compared() -> None:
    assert REPRODUCED == ("scores.jsonl", "oracle.jsonl", "report.json", "report.md")
