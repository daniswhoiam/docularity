"""Mutation tests for V9: each one breaks a healthy run and expects V9 to fire.

V9: "The receipt is complete. The report regenerates byte-identically from
receipt + attempts + scores."

A run passes V9 only if a harness pinned to a commit executed and scored it, so
the healthy runs here record a small clean checkout of their own
(:mod:`support.checkouts`) as their harness. Most tests break a copy of one
healthy run, which is executed, scored, reported and verified once per module.
"""

from __future__ import annotations

import dataclasses
import json
import os
import platform
import shutil
import time
import tracemalloc
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.corpus.manifest import MANIFEST_FILENAME, load_manifest
from docularity.report.build import report_run
from docularity.runner.execute import RunError
from docularity.runner.host import host_info
from docularity.runner.layout import RunLayout
from docularity.runner.receipt import EngineReceipt, HostInfo
from docularity.scoring.run import score_run
from docularity.verify.checks import all_checks
from docularity.verify.checks.v09_receipt import REPORT_SECTIONS, UNKNOWN
from docularity.verify.context import VerifyContext
from docularity.verify.model import CheckResult, VerifyReport
from docularity.verify.run import run_check
from support.checkouts import git, make_checkout, make_dirty, needs_git
from support.factories import FIXED_START, fixed_clock, make_run_env
from support.fake_runtime import (
    FAKE_RUNTIME_INFO,
    FakeBehavior,
    FakeRuntime,
    doc_of,
    error_result,
    garbage_bytes,
    markdown_for,
    no_result,
    ok_by_doc,
    ok_markdown,
    runtime_failure,
    timeout,
    unsupported_result,
)
from support.pipeline import (
    ALL_METRICS,
    DOCS,
    ENGINES,
    WITH_BASELINES,
    Json,
    ScoredRun,
    assert_passes,
    baseline_behavior,
    edit_json,
    edit_jsonl,
    is_attempt,
    make_scored_run,
    mixed_behavior,
    one_repetition_fails,
    rewrite_run_spec,
)

pytestmark = needs_git

SENTINEL = "SENTINEL-1c2d3e4f5a6b"

REBUILT = "the report rebuilt from the receipt, the attempts and the scores"
FORM = "receipt.json is not written the way the runner writes it"


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> ScoredRun:
    """A healthy run with every outcome, pinned to a clean commit; V9 passes on it."""
    root = tmp_path_factory.mktemp("v09")
    healthy = make_scored_run(root / "work", repo=make_checkout(root / "checkout"))
    assert_passes(healthy.verify(), "V9")
    return healthy


def copy_of(healthy: ScoredRun, root: Path) -> ScoredRun:
    """``healthy`` with its corpus, adapters and run spec, copied under ``root``.

    The run directory keeps its place relative to the corpus, so the copy is
    the same run, moved. The checkout it is pinned to is shared: a test that
    changes the checkout builds a run of its own.
    """
    origin = healthy.env.root.resolve()
    work = root / "work"
    shutil.copytree(origin, work, symlinks=True)
    env = dataclasses.replace(
        healthy.env,
        root=work,
        corpus=load_manifest(work / "corpus" / MANIFEST_FILENAME),
        adapters_dir=work / "adapters",
        spec_path=work / "run.yaml",
        runs_root=work / "runs",
    )
    layout = RunLayout((work / healthy.run_dir.relative_to(origin)).resolve())
    return dataclasses.replace(healthy, env=env, layout=layout)


@pytest.fixture
def run(template: ScoredRun, tmp_path: Path) -> ScoredRun:
    return copy_of(template, tmp_path)


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    return make_checkout(tmp_path / "checkout")


def v9(report: VerifyReport) -> CheckResult:
    return next(result for result in report.results if result.id == "V9")


def findings(run: ScoredRun) -> str:
    result = run.verify()
    assert "V9" in result.failed_ids, f"V9 did not fire; failed: {result.failed_ids}"
    return " ".join(v9(result).findings)


def receipt_of(run: ScoredRun) -> Json:
    receipt: Json = json.loads(run.layout.receipt.read_text(encoding="utf-8"))
    return receipt


def edit_receipt(run: ScoredRun, edit: Callable[[Json], None]) -> None:
    """Change values of receipt.json and write it back in its canonical form."""
    edit_json(run.layout.receipt, edit)


def edit_text(path: Path, old: str, new: str) -> None:
    """Change the text of a file in exactly one place, leaving the rest as it is."""
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{old!r} occurs {text.count(old)} times"
    path.write_text(text.replace(old, new), encoding="utf-8")


def v9_alone(run: ScoredRun) -> CheckResult:
    """V9 run on its own, for what must hold of V9 whatever the other checks do."""
    (check,) = (check for check in all_checks() if check.id == "V9")
    return run_check(check, VerifyContext(run_dir=run.run_dir, repo=run.repo))


def snapshot(directory: Path) -> dict[str, bytes]:
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


# ---------------------------------------------------------------------------
# Healthy runs V9 must accept
# ---------------------------------------------------------------------------


def test_a_copy_of_the_healthy_run_passes_and_says_what_it_compared(run: ScoredRun) -> None:
    result = v9(run.verify())
    assert result.status == "pass", result.findings
    assert "receipt.json (2 engine(s), scoring part present) against run.json" in result.checked
    assert "rebuilt from 12 attempt record(s) and 12 score record(s)" in result.checked


def test_a_run_directory_that_was_moved_passes(run: ScoredRun) -> None:
    moved = run.run_dir.with_name("moved")
    run.run_dir.rename(moved)
    assert_passes(dataclasses.replace(run, layout=RunLayout(moved)).verify(), "V9")


def test_v9_writes_nothing_into_the_run_directory(run: ScoredRun) -> None:
    before = snapshot(run.run_dir)
    assert v9_alone(run).status == "pass"
    assert snapshot(run.run_dir) == before


def test_scoring_and_reporting_again_changes_nothing(run: ScoredRun) -> None:
    before = snapshot(run.run_dir)
    run.rescore()
    run.rereport()
    assert snapshot(run.run_dir) == before
    assert_passes(run.verify(), "V9")


def test_a_run_with_several_repetitions_passes(tmp_path: Path, checkout: Path) -> None:
    repeated = make_scored_run(
        tmp_path / "work", repetitions=2, behavior=one_repetition_fails, repo=checkout
    )
    assert_passes(repeated.verify(), "V9")


def test_a_run_with_baselines_and_every_metric_passes(tmp_path: Path, checkout: Path) -> None:
    full = make_scored_run(
        tmp_path / "work",
        engines=WITH_BASELINES,
        behavior=baseline_behavior,
        metrics=ALL_METRICS,
        repo=checkout,
    )
    assert_passes(full.verify(), "V9")


def test_a_resumed_run_passes(tmp_path: Path, checkout: Path) -> None:
    """Interrupted after four attempts and completed an hour later.

    The receipt is written by the invocation that completes the run: it starts
    when the run first started, as run.json says, and finishes an hour later.
    """
    env = make_run_env(tmp_path / "work", docs=DOCS, engines=ENGINES)
    run_dir = env.runs_root / "resumed"
    calls = 0

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        nonlocal calls
        calls += 1
        return runtime_failure() if calls == 5 else mixed_behavior(request)

    with pytest.raises(RunError):
        env.execute(FakeRuntime(interrupted), run_dir=run_dir, repo=checkout)
    later = fixed_clock(FIXED_START + timedelta(hours=1))
    outcome = env.execute(FakeRuntime(mixed_behavior), run_dir=run_dir, repo=checkout, now=later)
    assert (outcome.skipped, outcome.executed, outcome.complete) == (4, 8, True)
    score_run(run_dir, repo=checkout)
    report_run(run_dir)
    resumed = ScoredRun(env=env, layout=RunLayout(run_dir.resolve()), repo=checkout)

    receipt = receipt_of(resumed)
    state = json.loads(resumed.layout.state.read_text(encoding="utf-8"))
    assert receipt["started_at"] == state["created_at"] == "2026-11-30T12:00:00.000Z"
    assert receipt["finished_at"] == "2026-11-30T13:00:00.000Z"
    assert_passes(resumed.verify(), "V9")


def test_a_receipt_written_by_a_later_invocation_passes(tmp_path: Path, checkout: Path) -> None:
    """Every attempt ran, but the runtime could not be described; a run two days later writes it."""
    env = make_run_env(tmp_path / "work", docs=DOCS, engines=ENGINES)
    run_dir = env.runs_root / "late"
    with pytest.raises(RunError, match="could not be described for the receipt"):
        env.execute(FakeRuntime(mixed_behavior, info_error="gone"), run_dir=run_dir, repo=checkout)
    later = fixed_clock(FIXED_START + timedelta(days=2))
    outcome = env.execute(FakeRuntime(mixed_behavior), run_dir=run_dir, repo=checkout, now=later)
    assert (outcome.skipped, outcome.executed) == (12, 0)
    score_run(run_dir, repo=checkout)
    report_run(run_dir)
    late = ScoredRun(env=env, layout=RunLayout(run_dir.resolve()), repo=checkout)
    assert receipt_of(late)["finished_at"] == "2026-12-02T12:00:00.000Z"
    assert_passes(late.verify(), "V9")


def test_a_run_of_one_engine_on_one_document_passes(tmp_path: Path, checkout: Path) -> None:
    single = make_scored_run(
        tmp_path / "work",
        docs=[("alpha-doc-0", "prose")],
        engines=("steady",),
        behavior=ok_by_doc,
        repo=checkout,
    )
    assert_passes(single.verify(), "V9")


def every_failure(request: ContainerRequest) -> FakeBehavior:
    """Each document fails in another way; only one converts."""
    doc_id = doc_of(request)
    outcomes: dict[str, FakeBehavior] = {
        "alpha-doc-0": error_result("ConversionError", "could not read the document"),
        "alpha-doc-1": timeout(),
        "alpha-doc-2": garbage_bytes(),
        "beta-doc-0": unsupported_result(),
        "beta-doc-1": no_result(exit_code=3),
        "beta-doc-2": ok_markdown(markdown_for(doc_id)),
    }
    return outcomes[doc_id]


def test_a_run_failing_in_every_way_over_three_repetitions_passes(
    tmp_path: Path, checkout: Path
) -> None:
    failing = make_scored_run(
        tmp_path / "work",
        engines=("shaky",),
        repetitions=3,
        behavior=every_failure,
        metrics=ALL_METRICS,
        repo=checkout,
    )
    assert_passes(failing.verify(), "V9")


def test_a_run_scored_from_the_next_clean_commit_passes(tmp_path: Path, checkout: Path) -> None:
    """The scoring harness need not be the executing one; each must be pinned."""
    scored_later = make_scored_run(tmp_path / "work", repo=checkout)
    (checkout / "tracked.txt").write_text("v2\n", encoding="utf-8")
    git(checkout, "commit", "--quiet", "--no-gpg-sign", "-am", "next")
    scored_later.rescore()
    scored_later.rereport()
    receipt = receipt_of(scored_later)
    assert receipt["scoring"]["harness"]["git_sha"] != receipt["harness"]["git_sha"]
    assert_passes(scored_later.verify(), "V9")


def test_a_run_whose_corpus_moved_passes_with_the_corpus_named(run: ScoredRun) -> None:
    moved = run.env.corpus.path.parent.with_name("corpus-elsewhere")
    run.env.corpus.path.parent.rename(moved)
    assert_passes(run.verify(corpus_manifest=moved / MANIFEST_FILENAME), "V9")


# ---------------------------------------------------------------------------
# 1. Form: receipt.json is written in its canonical form
# ---------------------------------------------------------------------------


def test_a_number_written_as_text_is_caught(run: ScoredRun) -> None:
    """The receipt still parses (lax validation reads "10" as 10); its text is not canonical."""
    count = receipt_of(run)["host"]["cpu_count"]
    edit_text(run.layout.receipt, f'"cpu_count": {count}', f'"cpu_count": "{count}"')
    assert FORM in findings(run)


def test_a_repeated_key_is_caught(run: ScoredRun) -> None:
    """Of two entries with one key, this harness reads the last and some readers the first."""
    edit_text(run.layout.receipt, '"cpu_count": ', '"cpu_count": 512, "cpu_count": ')
    assert FORM in findings(run)


def test_an_escape_in_place_of_a_character_is_caught(run: ScoredRun) -> None:
    backslash = chr(92)
    edit_text(run.layout.receipt, '"schema_version": "1"', f'"schema_version": "{backslash}u0031"')
    assert FORM in findings(run)


def test_a_receipt_in_another_layout_is_caught_for_its_form_alone(run: ScoredRun) -> None:
    run.layout.receipt.write_text(json.dumps(receipt_of(run)), encoding="utf-8")
    result = v9(run.verify())
    assert result.status == "fail"
    assert [finding for finding in result.findings if FORM not in finding] == []


# ---------------------------------------------------------------------------
# 2. Pins: run id, run spec, corpus manifest, spec version, policy version
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        (
            "run_id",
            "20200101T000000Z-deadbeef",
            "receipt.json carries another run id than run.json",
        ),
        ("run_spec_sha256", "0" * 64, "receipt.json pins another run spec than run.yaml"),
        (
            "corpus_manifest_sha256",
            "0" * 64,
            "receipt.json pins another corpus manifest than the one in use",
        ),
        (
            "spec_version",
            "0.1",
            "receipt.json records another spec version than run.yaml, which has 0.3",
        ),
    ],
    ids=["run-id", "run-spec", "corpus-manifest", "spec-version"],
)
def test_a_receipt_pinning_something_else_is_caught(
    run: ScoredRun, field: str, value: str, expected: str
) -> None:
    edit_receipt(run, lambda receipt: receipt.update({field: value}))
    assert expected in findings(run)


def test_a_run_spec_changed_after_the_run_is_caught(run: ScoredRun) -> None:
    with run.layout.spec.open("a", encoding="utf-8") as handle:
        handle.write("# edited afterwards\n")
    text = findings(run)
    assert "receipt.json pins another run spec than run.yaml, which hashes to" in text


def test_a_scoring_part_under_another_policy_version_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["scoring"].update(policy_version="9.9"))
    text = findings(run)
    assert "the scoring part of receipt.json records another policy version than the run" in text
    assert "corpus document(s)" not in text


def test_a_policy_version_the_corpus_was_not_generated_under_is_caught(run: ScoredRun) -> None:
    def other_policy(receipt: Json) -> None:
        receipt["policy_version"] = "9.9"
        receipt["scoring"]["policy_version"] = "9.9"

    edit_receipt(run, other_policy)
    text = findings(run)
    assert (
        "6 corpus document(s) generated under another policy version than receipt.json records: "
        "alpha-doc-0, alpha-doc-1" in text
    )
    assert "the scoring part of receipt.json records another policy version" not in text


def test_a_blank_policy_version_is_caught(run: ScoredRun) -> None:
    def blank_policy(receipt: Json) -> None:
        receipt["policy_version"] = " "
        receipt["scoring"]["policy_version"] = " "

    edit_receipt(run, blank_policy)
    assert "receipt.json records no policy version" in findings(run)


# ---------------------------------------------------------------------------
# 3. Harness: both harnesses pinned to a commit, the executing one run.json's
# ---------------------------------------------------------------------------


def test_a_run_made_without_a_checkout_is_caught(tmp_path: Path) -> None:
    """The commit is unknown, so nothing says which code produced the result."""
    unpinned = make_scored_run(tmp_path / "work")
    text = findings(unpinned)
    assert "receipt.json records no commit for the harness that executed the run" in text
    assert "receipt.json records no commit for the harness that scored the run" in text


def test_a_run_executed_from_a_dirty_checkout_is_caught(tmp_path: Path, checkout: Path) -> None:
    make_dirty(checkout)
    dirty = make_scored_run(tmp_path / "work", repo=checkout)
    assert "the harness that executed the run had uncommitted changes" in findings(dirty)


def test_a_run_scored_from_a_dirty_checkout_is_caught(tmp_path: Path, checkout: Path) -> None:
    clean = make_scored_run(tmp_path / "work", repo=checkout)
    assert_passes(clean.verify(), "V9")
    make_dirty(checkout)
    clean.rescore()
    clean.rereport()
    text = findings(clean)
    assert "the harness that scored the run had uncommitted changes" in text
    assert "the harness that executed the run had uncommitted changes" not in text


def test_a_receipt_edited_to_look_clean_is_caught(tmp_path: Path, checkout: Path) -> None:
    """run.json still records the dirty harness the run started with."""
    make_dirty(checkout)
    dirty = make_scored_run(tmp_path / "work", repo=checkout)

    def look_clean(receipt: Json) -> None:
        receipt["harness"]["dirty"] = False
        receipt["scoring"]["harness"]["dirty"] = False

    edit_receipt(dirty, look_clean)
    dirty.rereport()
    text = findings(dirty)
    assert "receipt.json records another harness than run.json" in text
    assert "uncommitted changes" not in text
    assert REBUILT not in text


def test_a_run_json_naming_another_harness_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.state, lambda state: state["harness"].update(git_sha="0" * 40))
    assert "receipt.json records another harness than run.json" in findings(run)


@pytest.mark.parametrize(
    ("part", "which"),
    [("execution", "executed"), ("scoring", "scored")],
)
def test_something_other_than_a_commit_id_is_caught(run: ScoredRun, part: str, which: str) -> None:
    def short_commit(receipt: Json) -> None:
        harness = receipt["harness"] if part == "execution" else receipt["scoring"]["harness"]
        harness["git_sha"] = harness["git_sha"][:7]

    edit_receipt(run, short_commit)
    assert (
        f"receipt.json records something other than a full commit id for the harness that "
        f"{which} the run" in findings(run)
    )


def test_a_receipt_silent_on_uncommitted_changes_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["scoring"]["harness"].update(dirty=None))
    assert (
        "receipt.json does not say whether the harness that scored the run had uncommitted "
        "changes" in findings(run)
    )


def test_a_blank_harness_version_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["scoring"]["harness"].update(version=""))
    assert "receipt.json records no version for the harness that scored the run" in findings(run)


# ---------------------------------------------------------------------------
# 4. Scoring: scorers, components and the scoring environment
# ---------------------------------------------------------------------------


def test_a_receipt_without_scoring_part_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt.update(scoring=None))
    text = findings(run)
    assert "receipt.json has no scoring part" in text
    assert "cannot rebuild the report: the run has not been scored" in text


def test_a_metric_missing_from_the_scorer_versions_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["scoring"]["scorer_versions"].pop("text_f1"))
    assert (
        "1 metric(s) of the run spec without a scorer version in receipt.json: text_f1"
        in findings(run)
    )


def test_a_blank_scorer_version_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["scoring"]["scorer_versions"].update(text_f1=" "))
    assert (
        "1 metric(s) of the run spec whose scorer version in receipt.json is blank: text_f1"
        in findings(run)
    )


def test_a_scorer_version_for_a_metric_the_run_does_not_have_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["scoring"]["scorer_versions"].update({SENTINEL: "1"}))
    text = findings(run)
    assert "receipt.json records scorer versions for 1 metric(s) the run spec does not name" in text
    assert SENTINEL not in text


def test_a_metric_name_read_from_the_run_spec_is_never_quoted(run: ScoredRun) -> None:
    """A metric only the (re-pinned) run spec names is counted, not quoted."""
    rewrite_run_spec(run, lambda spec: spec + f"  - {SENTINEL}\n")
    text = findings(run)
    assert (
        "1 metric(s) of the run spec without a scorer version in receipt.json: "
        "an unregistered name" in text
    )
    assert "score record(s) for other metrics than those of the run spec" in text
    assert SENTINEL not in text


def set_or_delete(versions: Json, name: str, value: str | None) -> None:
    """Set ``versions[name]`` to ``value``, or remove it when ``value`` is None."""
    if value is None:
        del versions[name]
    else:
        versions[name] = value


@pytest.mark.parametrize(
    ("name", "value", "expected"),
    [
        ("tokenizer", None, "1 scoring component(s) without a version in receipt.json: tokenizer"),
        (
            "normalizer",
            "",
            "1 scoring component(s) with a blank version in receipt.json: normalizer",
        ),
        (
            SENTINEL,
            "1",
            "receipt.json records versions for 1 scoring component(s) this harness does not have",
        ),
    ],
    ids=["missing", "blank", "surplus"],
)
def test_incomplete_component_versions_are_caught(
    run: ScoredRun, name: str, value: str | None, expected: str
) -> None:
    edit_receipt(
        run,
        lambda receipt: set_or_delete(receipt["scoring"]["component_versions"], name, value),
    )
    text = findings(run)
    assert expected in text
    assert SENTINEL not in text


@pytest.mark.parametrize("field", ["python", "unicode_data"])
def test_a_blank_scoring_interpreter_is_caught(run: ScoredRun, field: str) -> None:
    edit_receipt(run, lambda receipt: receipt["scoring"]["environment"].update({field: ""}))
    assert f"the scoring environment in receipt.json does not record {field}" in findings(run)


@pytest.mark.parametrize(
    ("name", "value", "expected"),
    [
        (
            "html5lib",
            None,
            "1 parser(s) the scorers use without a version in the scoring environment of "
            "receipt.json: html5lib",
        ),
        (
            "markdown-it-py",
            " ",
            "1 parser(s) the scorers use with a blank version in the scoring environment of "
            "receipt.json: markdown-it-py",
        ),
        (
            SENTINEL,
            "1",
            "the scoring environment in receipt.json records 1 package(s) the scorers do not use",
        ),
    ],
    ids=["missing", "blank", "surplus"],
)
def test_incomplete_parser_versions_are_caught(
    run: ScoredRun, name: str, value: str | None, expected: str
) -> None:
    edit_receipt(
        run,
        lambda receipt: set_or_delete(receipt["scoring"]["environment"]["packages"], name, value),
    )
    text = findings(run)
    assert expected in text
    assert SENTINEL not in text


# ---------------------------------------------------------------------------
# 5. Engines: pinned image and identity
# ---------------------------------------------------------------------------

#: The text fields of an engine entry that must not be blank. The adapter and
#: config names cannot be: their patterns refuse it.
ENGINE_FACTS = sorted(
    name
    for name, info in EngineReceipt.model_fields.items()
    if info.annotation is str and name not in ("adapter", "config")
)


def test_every_text_field_of_an_engine_entry_is_judged() -> None:
    assert ENGINE_FACTS == ["engine", "engine_version", "image_declared", "image_id", "license"]


def test_an_engine_without_image_digest_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["engines"][1].update(image_digest=None))
    assert (
        "1 engine(s) recorded incompletely in receipt.json: shaky/default (no image digest)"
        in findings(run)
    )


def test_an_image_digest_that_is_not_a_digest_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["engines"][0].update(image_digest="sha256:abc"))
    assert "steady/default (an image digest that is not a sha256 digest)" in findings(run)


@pytest.mark.parametrize("field", ENGINE_FACTS)
def test_a_blank_engine_fact_is_caught(run: ScoredRun, field: str) -> None:
    edit_receipt(run, lambda receipt: receipt["engines"][0].update({field: " "}))
    assert f"steady/default (blank {field})" in findings(run)


# ---------------------------------------------------------------------------
# 6. Host facts
# ---------------------------------------------------------------------------

HOST_FACTS = [name for name, info in HostInfo.model_fields.items() if info.annotation is str]
HOST_COUNTS = [name for name, info in HostInfo.model_fields.items() if info.annotation is int]


def test_every_host_fact_is_judged() -> None:
    """Every field is a fact or a count, so the parametrized tests below cover each one."""
    assert sorted(HOST_FACTS + HOST_COUNTS) == sorted(HostInfo.model_fields)
    assert len(HOST_FACTS) == 10
    assert len(HOST_COUNTS) == 4


def test_unknown_is_what_the_runner_records_for_a_hidden_fact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(platform, "machine", lambda: "")
    assert host_info(FAKE_RUNTIME_INFO).machine == UNKNOWN


@pytest.mark.parametrize("field", HOST_FACTS)
def test_a_host_fact_recorded_as_unknown_is_caught(run: ScoredRun, field: str) -> None:
    edit_receipt(run, lambda receipt: receipt["host"].update({field: UNKNOWN}))
    assert f"receipt.json does not record these host facts (blank or unknown): {field}" in findings(
        run
    )


@pytest.mark.parametrize("value", ["", "  ", "Unknown"])
def test_a_blank_host_fact_is_caught(run: ScoredRun, value: str) -> None:
    edit_receipt(run, lambda receipt: receipt["host"].update(cpu=value))
    assert "receipt.json does not record these host facts (blank or unknown): cpu" in findings(run)


@pytest.mark.parametrize("field", HOST_COUNTS)
def test_a_host_count_of_zero_is_caught(run: ScoredRun, field: str) -> None:
    edit_receipt(run, lambda receipt: receipt["host"].update({field: 0}))
    assert f"receipt.json records these host counts as zero or less: {field}" in findings(run)


#: Host facts that show nothing or "unknown", written so that a plain comparison misses them.
#: A value is judged by its first thousand characters, so a name after a page of nothing is not
#: read.
DISGUISED = {
    "zero-width-space": chr(0x200B),
    "byte-order-mark": chr(0xFEFF),
    "nul": chr(0),
    "unknown-and-a-zero-width-space": UNKNOWN + chr(0x200B),
    "full-width-unknown": "".join(chr(ord(letter) + 0xFEE0) for letter in UNKNOWN),
    "a-name-after-a-page-of-nothing": chr(0x200B) * 2000 + "Model 9",
}


@pytest.mark.parametrize("value", DISGUISED.values(), ids=DISGUISED.keys())
def test_a_host_fact_disguised_as_one_is_caught(run: ScoredRun, value: str) -> None:
    """The report is written again from the edited receipt, so only the host rule is left."""
    edit_receipt(run, lambda receipt: receipt["host"].update(cpu=value))
    run.rereport()
    text = findings(run)
    assert "receipt.json does not record these host facts (blank or unknown): cpu" in text
    assert REBUILT not in text


def test_a_host_fact_that_merely_contains_unknown_passes(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["host"].update(cpu="Unknown Systems X1"))
    run.rereport()
    assert_passes(run.verify(), "V9")


INVISIBLE = {
    "zero-width-space": chr(0x200B),
    "soft-hyphen": chr(0xAD),
    "word-joiner": chr(0x2060),
}


@pytest.mark.parametrize("value", INVISIBLE.values(), ids=INVISIBLE.keys())
def test_an_invisible_engine_fact_is_caught(run: ScoredRun, value: str) -> None:
    edit_receipt(run, lambda receipt: receipt["engines"][0].update(license=value))
    run.rereport()
    assert "steady/default (blank license)" in findings(run)


def test_an_invisible_version_is_caught(run: ScoredRun) -> None:
    def invisible(receipt: Json) -> None:
        receipt["scoring"]["scorer_versions"]["text_f1"] = chr(0xFEFF)
        receipt["scoring"]["environment"]["python"] = chr(0x200B)
        receipt["scoring"]["harness"]["version"] = chr(0x2060)

    edit_receipt(run, invisible)
    run.rereport()
    text = findings(run)
    assert "whose scorer version in receipt.json is blank: text_f1" in text
    assert "the scoring environment in receipt.json does not record python" in text
    assert "receipt.json records no version for the harness that scored the run" in text


def test_a_negative_host_count_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt["host"].update(container_cpus=-1))
    assert "zero or less: container_cpus" in findings(run)


def test_a_run_on_a_machine_that_hides_a_fact_is_caught(
    tmp_path: Path, checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not edited afterwards: the runner itself recorded the fact as unknown."""
    monkeypatch.setattr(platform, "machine", lambda: "")
    hidden = make_scored_run(tmp_path / "work", repo=checkout)
    assert "host facts (blank or unknown): machine" in findings(hidden)


# ---------------------------------------------------------------------------
# 7. Timestamps
# ---------------------------------------------------------------------------


def arabic_indic(digits: str) -> str:
    return "".join(chr(0x0660 + int(digit)) for digit in digits)


UNPARSABLE = {
    "no-milliseconds": "2026-11-30T12:00:00Z",
    "microseconds": "2026-11-30T12:00:00.000000Z",
    "offset": "2026-11-30T12:00:00.000+00:00",
    "space": "2026-11-30 12:00:00.000Z",
    "month-13": "2026-13-30T12:00:00.000Z",
    "other-digits": arabic_indic("2026") + "-11-30T12:00:00.000Z",
    "blank": "",
    "words": "a little after noon",
}


@pytest.mark.parametrize("value", UNPARSABLE.values(), ids=UNPARSABLE.keys())
def test_a_finished_at_not_written_as_the_runner_writes_it_is_caught(
    run: ScoredRun, value: str
) -> None:
    edit_receipt(run, lambda receipt: receipt.update(finished_at=value))
    text = findings(run)
    assert "receipt.json does not write finished_at the way the runner writes timestamps" in text


def test_a_started_at_not_written_as_the_runner_writes_it_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt.update(started_at="2026-11-30T12:00:00Z"))
    text = findings(run)
    assert "receipt.json does not write started_at the way the runner writes timestamps" in text
    assert "the started_at of receipt.json is not the created_at of run.json" in text


def test_a_run_that_finished_before_it_started_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt.update(finished_at="2026-11-30T11:59:59.999Z"))
    text = findings(run)
    assert "receipt.json says the run finished before it started" in text
    assert "created_at" not in text


def test_timestamps_reversed_are_caught(run: ScoredRun) -> None:
    def reverse(receipt: Json) -> None:
        receipt["finished_at"] = receipt["started_at"]
        receipt["started_at"] = "2026-11-30T12:00:00.001Z"

    edit_receipt(run, reverse)
    text = findings(run)
    assert "receipt.json says the run finished before it started" in text
    assert "the started_at of receipt.json is not the created_at of run.json" in text


def test_a_start_other_than_the_one_run_json_recorded_is_caught(run: ScoredRun) -> None:
    edit_receipt(run, lambda receipt: receipt.update(started_at="2026-11-30T11:00:00.000Z"))
    text = findings(run)
    assert "the started_at of receipt.json is not the created_at of run.json" in text
    assert "finished before it started" not in text


def test_a_start_moved_in_run_json_and_receipt_alike_is_caught(run: ScoredRun) -> None:
    """The run id still names the second the run really started."""
    earlier = "2026-11-30T11:00:00.000Z"
    edit_receipt(run, lambda receipt: receipt.update(started_at=earlier))
    edit_json(run.layout.state, lambda state: state.update(created_at=earlier))
    run.rereport()
    text = findings(run)
    assert "the run id of receipt.json does not begin with the second its started_at names" in text
    assert "created_at" not in text
    assert REBUILT not in text


def test_a_start_later_within_the_same_second_passes(run: ScoredRun) -> None:
    """The run id names the second; the timestamps name the millisecond."""
    within = "2026-11-30T12:00:00.999Z"

    def later(receipt: Json) -> None:
        receipt["started_at"] = within
        receipt["finished_at"] = within

    edit_receipt(run, later)
    edit_json(run.layout.state, lambda state: state.update(created_at=within))
    run.rereport()
    assert_passes(run.verify(), "V9")


# ---------------------------------------------------------------------------
# 8. The report regenerates byte for byte
# ---------------------------------------------------------------------------


def test_report_md_edited_by_one_character_is_caught(run: ScoredRun) -> None:
    edit_text(run.layout.report_md, "No engine was tuned.", "No engine was tuned!")
    text = findings(run)
    assert f"report.md differs from {REBUILT}, first on line" in text
    assert "(section Known limitations)" in text
    assert "report.json" not in text


def line_of(path: Path, text: str) -> int:
    """The number of the one line of ``path`` that holds ``text``."""
    (number,) = (
        number
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if text in line
    )
    return number


def test_the_line_a_finding_names_is_the_line_edited(run: ScoredRun) -> None:
    number = line_of(run.layout.report_md, "Repetitions: 1, timeout:")
    edit_text(run.layout.report_md, "Repetitions: 1, timeout:", "Repetitions: 1, time-out:")
    assert f"first on line {number} (section Receipt)" in findings(run)


def test_a_line_added_at_the_end_is_named_after_the_last(run: ScoredRun) -> None:
    count = len(run.layout.report_md.read_text(encoding="utf-8").splitlines())
    with run.layout.report_md.open("a", encoding="utf-8") as handle:
        handle.write("- One limitation more.\n")
    assert f"first on line {count + 1} (section Known limitations)" in findings(run)


def test_a_missing_final_line_break_is_named_on_the_last_line(run: ScoredRun) -> None:
    written = run.layout.report_md.read_bytes()
    count = len(written.splitlines())
    run.layout.report_md.write_bytes(written.removesuffix(b"\n"))
    assert f"first on line {count} (section Known limitations)" in findings(run)


def test_report_json_edited_and_report_md_left_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.report_json,
        lambda report: report["engines"][1]["overall"].update(failure_rate=0.0),
    )
    text = findings(run)
    assert f"report.json differs from {REBUILT}: in engines" in text
    assert "report.md" not in text


def test_known_limitations_changed_in_report_json_are_caught(run: ScoredRun) -> None:
    """V4 does not compare the limitations; the rebuilt report does."""
    edit_json(
        run.layout.report_json,
        lambda report: report.update(known_limitations=report["known_limitations"][1:]),
    )
    text = findings(run)
    assert f"report.json differs from {REBUILT}: in known_limitations" in text
    assert "report.md" not in text


def test_a_limitation_removed_from_both_files_is_caught(run: ScoredRun) -> None:
    limitation = "Reading order is not scored. Text is compared as a multiset of tokens."
    edit_json(
        run.layout.report_json,
        lambda report: report.update(
            known_limitations=[item for item in report["known_limitations"] if item != limitation]
        ),
    )
    edit_text(run.layout.report_md, f"- {limitation}\n", "")
    text = findings(run)
    assert f"report.json differs from {REBUILT}: in known_limitations" in text
    assert "(section Known limitations)" in text


def test_a_missing_report_md_is_caught(run: ScoredRun) -> None:
    run.layout.report_md.unlink()
    assert (
        "cannot compare report.md with the rebuilt report: report.md is missing: run "
        "`docularity report`" in findings(run)
    )


def test_a_missing_report_json_is_caught(run: ScoredRun) -> None:
    run.layout.report_json.unlink()
    assert "cannot compare report.json with the rebuilt report: report.json is missing" in (
        findings(run)
    )


def test_scores_edited_without_regenerating_the_report_are_caught(run: ScoredRun) -> None:
    """The stored report is no longer what the receipt, attempts and scores give."""

    def lower(records: list[Json]) -> list[Json]:
        for record in records:
            if is_attempt(record, "steady", "alpha-doc-0"):
                record["metrics"]["text_f1"]["value"] = 0.5
        return records

    edit_jsonl(run.layout.scores, lower)
    text = findings(run)
    assert f"report.json differs from {REBUILT}: in engines, pairwise" in text
    assert f"report.md differs from {REBUILT}, first on line" in text


def test_a_receipt_changed_after_the_report_was_written_is_caught(run: ScoredRun) -> None:
    """A complete, canonical receipt: only the report it embeds and renders gives it away."""
    edit_receipt(run, lambda receipt: receipt["host"].update(os="Another-OS-1.0"))
    text = findings(run)
    assert f"report.json differs from {REBUILT}: in receipt" in text
    assert "(section Receipt)" in text
    assert "host facts" not in text


def test_a_missing_score_record_is_caught(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.scores,
        lambda records: [r for r in records if not is_attempt(r, "shaky", "beta-doc-0")],
    )
    assert (
        "cannot rebuild the report: attempt ('shaky', 'default', 'beta-doc-0', 0) has 0 score "
        "records" in findings(run)
    )


def test_an_attempt_log_of_the_wrong_size_is_caught(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.attempts,
        lambda records: [r for r in records if not is_attempt(r, "shaky", "beta-doc-0")],
    )
    assert (
        "cannot rebuild the report: the attempt log holds 11 attempt records, the run calls for 12"
        in findings(run)
    )


def test_score_records_for_other_metrics_are_caught_without_quoting_them(run: ScoredRun) -> None:
    def rename(records: list[Json]) -> list[Json]:
        for record in records:
            if is_attempt(record, "steady", "alpha-doc-0"):
                record["metrics"] = {SENTINEL: record["metrics"]["text_f1"]}
        return records

    edit_jsonl(run.layout.scores, rename)
    text = findings(run)
    assert (
        "cannot rebuild the report: 1 score record(s) for other metrics than those of the run "
        "spec: steady/default/alpha-doc-0#0" in text
    )
    assert SENTINEL not in text


def test_a_metric_no_scorer_computes_is_never_quoted(run: ScoredRun) -> None:
    """The run spec, the receipt and the scores all carry it; the report step would quote it."""
    rewrite_run_spec(run, lambda spec: spec + f"  - {SENTINEL}\n")

    def add_metric(records: list[Json]) -> list[Json]:
        for record in records:
            value = None if record["engine"] == "steady" else 0.0
            record["metrics"][SENTINEL] = {"value": value, "counts": {}}
        return records

    edit_jsonl(run.layout.scores, add_metric)
    edit_receipt(run, lambda receipt: receipt["scoring"]["scorer_versions"].update({SENTINEL: "1"}))
    text = findings(run)
    assert (
        "cannot rebuild the report: the run spec names 1 metric(s) this harness has no scorer for"
        in text
    )
    assert SENTINEL not in text


def test_every_section_of_report_md_is_one_v9_can_name(template: ScoredRun) -> None:
    text = template.layout.report_md.read_text(encoding="utf-8")
    headings = [line.removeprefix("## ") for line in text.splitlines() if line.startswith("## ")]
    assert headings == list(REPORT_SECTIONS)


def test_a_heading_smuggled_in_through_the_receipt_is_never_quoted(run: ScoredRun) -> None:
    """A host fact holding a line break and "## ..." makes a line of the report look like one."""
    edit_receipt(run, lambda receipt: receipt["host"].update(os=f"Linux\n## {SENTINEL}"))
    run.rereport()
    edit_text(run.layout.report_md, "- Container runtime: ", "- Container runtime:  ")
    text = findings(run)
    assert f"report.md differs from {REBUILT}, first on line" in text
    assert "(section Receipt)" in text
    assert SENTINEL not in text


def test_missing_scores_are_caught(run: ScoredRun) -> None:
    run.layout.scores.unlink()
    assert "cannot rebuild the report: scores.jsonl is missing: run `docularity score`" in (
        findings(run)
    )


def test_a_report_json_in_another_layout_is_caught(run: ScoredRun) -> None:
    document = json.loads(run.layout.report_json.read_text(encoding="utf-8"))
    run.layout.report_json.write_text(json.dumps(document), encoding="utf-8")
    text = findings(run)
    assert f"report.json holds the values of {REBUILT}, but it is not written the way" in text


def test_a_report_json_with_a_repeated_key_is_caught(run: ScoredRun) -> None:
    edit_text(run.layout.report_json, '"repetitions": 1', '"repetitions": 7, "repetitions": 1')
    assert f"report.json holds the values of {REBUILT}" in findings(run)


def test_a_number_turned_into_a_flag_in_report_json_is_caught(run: ScoredRun) -> None:
    """``true`` equals 1 in Python; written out, the two differ, and so does the report."""
    edit_text(run.layout.report_json, '"repetitions": 1', '"repetitions": true')
    assert f"report.json differs from {REBUILT}: in repetitions" in findings(run)


def test_a_report_json_with_a_field_of_its_own_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.report_json, lambda report: report.update({SENTINEL: SENTINEL}))
    text = findings(run)
    assert f"report.json differs from {REBUILT}: with 1 field(s) the rebuilt report does not" in (
        text
    )
    assert SENTINEL not in text


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"[1, 2, 3]\n", "it does not hold a JSON object"),
        (b"\xff\xfe" + SENTINEL.encode() + b"{", "it is not valid JSON"),
        (b"[" * 5_000, "it is not valid JSON"),
    ],
    ids=["array", "garbage", "deeply-nested"],
)
def test_a_report_json_that_is_no_report_is_caught(
    run: ScoredRun, content: bytes, expected: str
) -> None:
    run.layout.report_json.write_bytes(content)
    text = findings(run)
    assert f"report.json differs from {REBUILT}: {expected}" in text
    assert SENTINEL not in text


def test_a_report_json_many_times_the_size_of_a_report_is_not_parsed(run: ScoredRun) -> None:
    """Parsing a file of hundreds of megabytes would take minutes and gigabytes."""
    size = len(run.layout.report_json.read_bytes())
    run.layout.report_json.write_bytes(b'{"x": "' + SENTINEL.encode() * (size // 5) + b'"}')
    text = findings(run)
    assert f"report.json differs from {REBUILT}: it holds" in text
    assert f"bytes, more than 2 times the {size} of the rebuilt report" in text
    assert SENTINEL not in text


def test_a_report_md_padded_with_millions_of_lines_costs_little(run: ScoredRun) -> None:
    """report.md is compared byte by byte, never split into its (here two million) lines."""
    padding = b"a\n" * 2_000_000
    with run.layout.report_md.open("ab") as handle:
        handle.write(padding)
    tracemalloc.start()
    try:
        result = v9_alone(run)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    text = " ".join(result.findings)
    assert f"report.md differs from {REBUILT}, first on line" in text
    assert "(section Known limitations)" in text
    assert peak < 8 * len(padding), f"V9 allocated {peak} bytes at its peak"


# ---------------------------------------------------------------------------
# Damaged run directories: V9 fails, never raises or hangs, never quotes
# ---------------------------------------------------------------------------

#: Eight tebibytes: under the 16 TiB at which ext4 refuses a file. As a sparse file it takes no
#: space and would take hours to read.
HUGE = 1 << 43

SECRET = json.dumps({"api_token": SENTINEL, "engines": [SENTINEL]}).encode()


def _missing(path: Path) -> None:
    path.unlink()


def _directory(path: Path) -> None:
    path.unlink()
    (path / "inside").mkdir(parents=True)


def _garbage(path: Path) -> None:
    path.write_bytes(b"\xff\xfe" + SENTINEL.encode() + b"\n{[\n")


def _link_to_a_secret(path: Path) -> None:
    secret = path.parents[3] / "outside" / "creds.json"
    secret.parent.mkdir(parents=True, exist_ok=True)
    secret.write_bytes(SECRET)
    path.unlink()
    path.symlink_to(secret)


def _fifo(path: Path) -> None:
    path.unlink()
    os.mkfifo(path)


def _huge(path: Path) -> None:
    path.unlink()
    with path.open("wb") as handle:
        handle.truncate(HUGE)


DAMAGES: dict[str, Callable[[Path], None]] = {
    "missing": _missing,
    "directory": _directory,
    "garbage": _garbage,
    "link-to-a-secret": _link_to_a_secret,
    "fifo": _fifo,
    "huge": _huge,
}

#: Every file of the run directory V9 reads.
READ_BY_V9 = (
    "receipt.json",
    "run.json",
    "run.yaml",
    "attempts.jsonl",
    "scores.jsonl",
    "report.json",
    "report.md",
)


@pytest.mark.parametrize("damage", DAMAGES.values(), ids=DAMAGES.keys())
@pytest.mark.parametrize("name", READ_BY_V9)
def test_a_damaged_run_file_fails_v9_without_echo(
    run: ScoredRun, name: str, damage: Callable[[Path], None]
) -> None:
    damage(run.run_dir / name)
    result = v9(run.verify())
    assert result.status == "fail"
    text = " ".join(result.findings)
    assert SENTINEL not in text
    assert str(run.run_dir) not in text

    started = time.process_time()
    alone = v9_alone(run)
    elapsed = time.process_time() - started
    assert alone.findings == result.findings
    assert elapsed < 10.0, f"V9 took {elapsed:.1f} s"


def test_a_corpus_that_moved_away_fails_v9(run: ScoredRun) -> None:
    run.env.corpus.path.rename(run.env.corpus.path.with_name("elsewhere.json"))
    text = findings(run)
    assert "cannot check the receipt: corpus manifest not found" in text
    assert "cannot rebuild the report: corpus manifest not found" in text
