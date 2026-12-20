"""Mutation tests for V5: each one breaks a healthy run, or the scorers that scored it, and
expects V5 to fire.

V5: "Scorer fixtures pass for the scorer versions recorded in the receipt."

Among them is the definition of done's "lenient scorer": a scorer made to give
full marks, without a new version, is caught by the known-bad fixtures.
"""

from __future__ import annotations

import os
import shutil
import time
from collections.abc import Callable, Iterator, Sequence
from importlib import metadata
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.report.build import report_run
from docularity.runner.execute import RunError
from docularity.runner.layout import RunLayout
from docularity.scoring.metrics import (
    footnote_recall,
    heading_f1,
    region_recall,
    table_cell_f1,
    teds_policy,
    text_f1,
)
from docularity.scoring.records import MetricScore
from docularity.scoring.registry import SCORERS
from docularity.scoring.run import score_run
from docularity.verify.checks import v05_fixtures
from docularity.verify.model import CheckResult, VerifyReport
from support.factories import make_run_env
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    doc_of,
    markdown_for,
    ok_by_doc,
    runtime_failure,
)
from support.fake_runtime import ok_markdown as ok
from support.pipeline import (
    ALL_METRICS,
    SCORER_FIXTURES,
    WITH_BASELINES,
    Json,
    ScoredRun,
    assert_passes,
    baseline_behavior,
    edit_json,
    make_scored_run,
    one_repetition_fails,
    read_jsonl,
    rewrite_run_spec,
)
from support.templates import Template

SENTINEL = "SENTINEL-5c0re5-f1xture"

#: What every difference between the receipt and the installed scorers ends with.
CONSEQUENCE = "the fixtures run here say nothing about the scores of this run"

#: Two declared fixture files that together validate text_f1 completely.
TEXT_F1_FILES = ("text_f1/prose.yaml", "text_f1/reviewer-combined.yaml")


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    """One perfect engine and one that fails in every way, scored on text_f1."""
    healthy = make_scored_run(tmp_path_factory.mktemp("v05") / "work")
    assert_passes(healthy.verify(), "V5")
    return Template.of(healthy)


@pytest.fixture
def run(template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from template.lend(tmp_path / "work")


def v5(report: VerifyReport) -> CheckResult:
    return next(result for result in report.results if result.id == "V5")


def findings(run: ScoredRun, **overrides: Any) -> str:
    report = run.verify(**overrides)
    assert "V5" in report.failed_ids, f"V5 did not fire; failed: {report.failed_ids}"
    text = " ".join(v5(report).findings)
    assert SENTINEL not in text
    return text


def copied_fixtures(root: Path, names: Sequence[str] = TEXT_F1_FILES) -> Path:
    """A fixtures directory holding copies of some of the declared fixture files."""
    for name in names:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SCORER_FIXTURES / name, target)
    return root


@pytest.fixture
def fixtures(tmp_path: Path, run: ScoredRun) -> Path:
    """Copies of two declared fixture files, which on their own validate text_f1."""
    copy = copied_fixtures(tmp_path / "fixtures")
    assert_passes(run.verify(fixtures_dir=copy), "V5")
    return copy


# ---------------------------------------------------------------------------
# Rule 3: a lenient scorer fails the fixtures (definition of done)
# ---------------------------------------------------------------------------

#: Every scorer of slice 1, the two of policy 0.2 and ``teds_policy`` among them (S1
#: remainder spec, section 4: V5 covers them).
METRIC_MODULES: dict[str, ModuleType] = {
    "text_f1": text_f1,
    "region_recall": region_recall,
    "footnote_recall": footnote_recall,
    "heading_f1": heading_f1,
    "table_cell_f1": table_cell_f1,
    "teds_policy": teds_policy,
}


def full_marks(*_args: object) -> MetricScore:
    return MetricScore(value=1.0, precision=1.0, recall=1.0)


def lenient(module: ModuleType) -> Callable[[Any, Any], MetricScore]:
    """A scorer that still decides where its metric applies, and gives full marks there."""
    applies = module.applies_to_body if module is text_f1 else module.applies

    def score(reference: Any, _output: Any) -> MetricScore:
        if not applies(reference):
            return MetricScore(value=None)
        return full_marks()

    return score


def entry_point(module: ModuleType) -> str:
    """The function the registry calls: ``text_f1`` scores the body from the allocation of
    ADR 0028 (``score_body``); the others score as before."""
    return "score_body" if module is text_f1 else "score"


@pytest.mark.parametrize("metric", sorted(METRIC_MODULES))
def test_a_scorer_made_lenient_without_a_new_version_fails_the_fixtures(
    run: ScoredRun, metric: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The receipt's versions are the installed ones; only the scorer's behaviour changed."""
    module = METRIC_MODULES[metric]
    monkeypatch.setattr(module, entry_point(module), lenient(module))
    text = findings(run)
    assert "fixture expectation(s) that the installed scorers do not meet" in text
    assert f"[{metric}] (value = 1.0 is outside" in text
    assert CONSEQUENCE not in text


def test_a_scorer_that_gives_empty_output_full_marks_fails_the_fixtures(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = text_f1.score_body

    def lenient_on_nothing(reference: Any, allocation: Any) -> MetricScore:
        nothing = not sum(allocation.running.values())
        return full_marks() if nothing else original(reference, allocation)

    monkeypatch.setattr(text_f1, "score_body", lenient_on_nothing)
    assert "empty-output[text_f1] (value = 1.0 is outside [0.0, 0.0])" in findings(run)


def test_a_scorer_that_stops_on_the_fixtures_fails(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object) -> MetricScore:
        raise RuntimeError(SENTINEL)

    monkeypatch.setattr(heading_f1, "score", broken)
    text = findings(run)
    assert "fixture file(s) on whose cases the installed scorers stopped" in text
    assert "heading_f1/headings.yaml (RuntimeError)" in text


# ---------------------------------------------------------------------------
# Rule 3: the declared fixtures themselves
# ---------------------------------------------------------------------------


def test_a_declared_expectation_that_fails_is_caught(run: ScoredRun, fixtures: Path) -> None:
    prose = fixtures / "text_f1" / "prose.yaml"
    text = prose.read_text(encoding="utf-8")
    start = text.index("  - id: empty-output")
    old = "text_f1: {value: [0.0, 0.0]"
    at = text.index(old, start)
    prose.write_text(
        text[:at] + "text_f1: {value: [0.5, 0.5]" + text[at + len(old) :], encoding="utf-8"
    )
    assert (
        "1 fixture expectation(s) that the installed scorers do not meet: "
        "text_f1/prose/empty-output[text_f1] (value = 0.0 is outside [0.5, 0.5])"
    ) in findings(run, fixtures_dir=fixtures)


def test_one_broken_fixture_file_is_caught_and_the_others_still_run(
    run: ScoredRun, fixtures: Path
) -> None:
    (fixtures / "text_f1" / "broken.yaml").write_text(f"cases: [{SENTINEL}\n", encoding="utf-8")
    report = run.verify(fixtures_dir=fixtures)
    assert "V5" in report.failed_ids
    text = " ".join(v5(report).findings)
    assert "1 fixture file(s) that cannot be loaded, so their cases did not run: " in text
    assert "text_f1/broken.yaml (not valid YAML (line 2, column 1))" in text
    assert SENTINEL not in text
    assert "in 3 file(s)" in v5(report).checked
    assert "no fixture written by" not in text, "the other files' cases did not run"


def test_a_fixture_file_that_breaks_the_fixture_rules_is_caught(
    run: ScoredRun, fixtures: Path
) -> None:
    """A perfect case must expect exactly 1.0; such a file does not load."""
    prose = fixtures / "text_f1" / "prose.yaml"
    text = prose.read_text(encoding="utf-8")
    perfect = text.index("kind: perfect")
    old = "text_f1: {value: [1.0, 1.0]"
    at = text.index(old, perfect)
    prose.write_text(
        text[:at] + "text_f1: {value: [0.5, 0.5]" + text[at + len(old) :], encoding="utf-8"
    )
    text = findings(run, fixtures_dir=fixtures)
    assert "fixture file(s) that cannot be loaded" in text
    assert "text_f1/prose.yaml (cases." in text
    assert "must expect text_f1 value [1.0, 1.0]" in text


def test_a_missing_fixtures_directory_is_caught(run: ScoredRun, tmp_path: Path) -> None:
    nowhere = tmp_path / "nowhere"
    text = findings(run, fixtures_dir=nowhere)
    assert f"the scorer fixtures directory {nowhere} is missing or not a directory" in text
    assert "gap(s)" not in text, "a missing directory is not restated as a gap per metric"


def test_a_file_in_place_of_the_fixtures_directory_is_caught(
    run: ScoredRun, tmp_path: Path
) -> None:
    impostor = tmp_path / "fixtures.yaml"
    impostor.write_text(SENTINEL, encoding="utf-8")
    assert "is missing or not a directory" in findings(run, fixtures_dir=impostor)


def test_an_empty_fixtures_directory_is_caught(run: ScoredRun, tmp_path: Path) -> None:
    empty = tmp_path / "fixtures"
    (empty / "text_f1").mkdir(parents=True)
    (empty / "README.md").write_text("Nothing here.\n", encoding="utf-8")
    text = findings(run, fixtures_dir=empty)
    assert "holds no fixture file (.yaml, .yml): nothing validates the scorers" in text


def test_unknown_fixtures_are_caught(run: ScoredRun) -> None:
    """Neither a checkout nor a fixtures directory: V5 has nothing to run, which is no pass."""
    text = findings(run, fixtures_dir=None, repo=None)
    assert "cannot check the scorer fixtures: the scorer fixtures are unknown" in text


# ---------------------------------------------------------------------------
# Rule 4: coverage
# ---------------------------------------------------------------------------

TREE = """\
tree:
  schema_version: "1"
  blocks:
    - {type: paragraph, inlines: [{type: text, text: "alpha beta gamma"}]}
"""

PERFECT = """\
  - id: perfect
    kind: perfect
    policy: "5"
    description: The text itself.
    output: "alpha beta gamma"
    expect:
      text_f1: {value: [1.0, 1.0]}
"""

EQUIVALENT = """\
  - id: extra-blank-lines
    kind: equivalence
    policy: "5"
    description: Blank lines around the text change nothing.
    output: "\\n\\nalpha beta gamma\\n\\n"
    expect:
      text_f1: {value: [1.0, 1.0]}
"""

KNOWN_BAD = """\
  - id: empty-output
    kind: known-bad
    policy: "1"
    description: Nothing at all.
    output: ""
    expect:
      text_f1: {value: [0.0, 0.0]}
"""


def write_fixture(path: Path, author: str, *cases: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = f"schema_version: 1\nauthor: {author}\ndescription: Three words.\n"
    path.write_text(header + TREE + "cases:\n" + "".join(cases), encoding="utf-8")


def hand_written(root: Path, *cases: str) -> Path:
    """The same cases, once by the implementer and once by the reviewer."""
    write_fixture(root / "text_f1" / "words.yaml", "implementer", *cases)
    write_fixture(root / "text_f1" / "reviewer-words.yaml", "reviewer", *cases)
    return root


def test_hand_written_fixtures_of_every_kind_and_author_validate_text_f1(
    run: ScoredRun, tmp_path: Path
) -> None:
    """The control for the coverage tests below."""
    complete = hand_written(tmp_path / "fixtures", PERFECT, EQUIVALENT, KNOWN_BAD)
    assert_passes(run.verify(fixtures_dir=complete), "V5")


@pytest.mark.parametrize(
    ("cases", "gap"),
    [
        ((EQUIVALENT, KNOWN_BAD), "text_f1: no perfect fixture"),
        ((PERFECT, KNOWN_BAD), "text_f1: no equivalence fixture"),
        ((PERFECT, EQUIVALENT), "text_f1: no known-bad fixture"),
    ],
    ids=["no-perfect", "no-equivalence", "no-known-bad"],
)
def test_a_metric_without_fixtures_of_every_kind_is_caught(
    run: ScoredRun, tmp_path: Path, cases: tuple[str, ...], gap: str
) -> None:
    lacking = hand_written(tmp_path / "fixtures", *cases)
    text = findings(run, fixtures_dir=lacking)
    assert "gap(s) in the fixtures of the run's metrics, which leave them unvalidated" in text
    assert gap in text


@pytest.mark.parametrize("author", ["implementer", "reviewer"])
def test_a_metric_whose_fixtures_have_one_author_only_is_caught(
    run: ScoredRun, tmp_path: Path, author: str
) -> None:
    """SPEC 3.6: the implementer of a scorer must not be the only author of its fixtures."""
    root = tmp_path / "fixtures"
    write_fixture(root / "text_f1" / "words.yaml", author, PERFECT, EQUIVALENT, KNOWN_BAD)
    other = "reviewer" if author == "implementer" else "implementer"
    assert f"text_f1: no fixture written by the {other}" in findings(run, fixtures_dir=root)


def test_a_metric_of_the_run_without_any_fixture_is_caught(tmp_path: Path) -> None:
    """Fixtures that validate text_f1 say nothing about the other metrics of a run."""
    full = make_scored_run(
        tmp_path / "work", engines=WITH_BASELINES, behavior=baseline_behavior, metrics=ALL_METRICS
    )
    only_text = copied_fixtures(tmp_path / "fixtures")
    text = findings(full, fixtures_dir=only_text)
    assert "gap(s) in the fixtures of the run's metrics, which leave them unvalidated: " in text
    # the first metric listed (run-spec order) is region_recall, which these fixtures leave
    # without any fixture; the finding names the rest after it
    assert "region_recall: no perfect fixture" in text
    assert "text_f1: no" not in text


@pytest.mark.parametrize("metric", ["region_recall", "footnote_recall", "teds_policy"])
def test_a_new_or_renamed_metric_without_fixtures_is_caught(tmp_path: Path, metric: str) -> None:
    """S1 remainder spec, section 4: V5 covers the two new metrics and ``teds_policy``."""
    two = make_scored_run(tmp_path / "work", metrics=("text_f1", metric))
    only_text = copied_fixtures(tmp_path / "fixtures")
    text = findings(two, fixtures_dir=only_text)
    assert "gap(s) in the fixtures of the run's metrics, which leave them unvalidated" in text
    assert f"{metric}: no perfect fixture" in text
    assert f"{metric}: no fixture written by the implementer" in text
    assert "text_f1: no" not in text


def test_a_receipt_naming_a_metric_without_fixtures_is_caught(
    run: ScoredRun, fixtures: Path
) -> None:
    """S1 remainder spec, section 4: fixtures exist for every scorer the receipt names.

    The run computes text_f1 only, and its fixtures cover text_f1 only. The receipt is made
    to name region_recall as well: a scorer recorded without fixtures is not validated.
    """
    edit_json(
        run.layout.receipt,
        lambda receipt: scoring(receipt)["scorer_versions"].update(
            region_recall=SCORERS["region_recall"].version
        ),
    )
    text = findings(run, fixtures_dir=fixtures)
    assert "region_recall: no perfect fixture" in text
    assert "region_recall: no fixture written by the reviewer" in text


# ---------------------------------------------------------------------------
# Rules 1 and 2: the receipt names the scorers that are installed
# ---------------------------------------------------------------------------


def scoring(receipt: Json) -> Json:
    part: Json = receipt["scoring"]
    return part


def test_an_unscored_run_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.receipt, lambda receipt: receipt.update(scoring=None))
    assert "the receipt has no scoring part: the run was not scored" in findings(run)


def test_a_missing_receipt_is_caught(run: ScoredRun) -> None:
    run.layout.receipt.unlink()
    assert "cannot check the scorer fixtures: receipt.json is missing" in findings(run)


def test_a_scorer_version_that_is_not_the_installed_one_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.receipt,
        lambda receipt: scoring(receipt)["scorer_versions"].update(text_f1="0.0.1"),
    )
    installed = SCORERS["text_f1"].version
    assert (
        f"text_f1 was scored by scorer version '0.0.1', the installed scorer is version "
        f"'{installed}': {CONSEQUENCE}"
    ) in findings(run)


def test_a_metric_without_a_recorded_scorer_version_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.receipt, lambda receipt: scoring(receipt)["scorer_versions"].clear())
    text = findings(run)
    assert "the receipt records no scorer version for text_f1, a metric of the run: " in text
    assert text.endswith(CONSEQUENCE)


def test_a_scorer_version_recorded_for_a_metric_outside_the_run_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.receipt,
        lambda receipt: scoring(receipt)["scorer_versions"].update(
            teds_policy=SCORERS["teds_policy"].version
        ),
    )
    assert (
        "1 scorer version(s) recorded in the receipt for metrics the run spec does not name: "
        "'teds_policy'"
    ) in findings(run)


def test_a_long_recorded_version_is_described_not_repeated(run: ScoredRun) -> None:
    edit_json(
        run.layout.receipt,
        lambda receipt: scoring(receipt)["scorer_versions"].update(text_f1=SENTINEL * 10),
    )
    assert f"scorer version a value of {len(SENTINEL) * 10} characters" in findings(run)


def _changed(versions: Json) -> None:
    versions["bootstrap"] = "0"


def _removed(versions: Json) -> None:
    del versions["tokenizer"]


def _added(versions: Json) -> None:
    versions["spell_checker"] = "1"


@pytest.mark.parametrize(
    ("edit", "shown"),
    [
        (_changed, "'bootstrap' (receipt '0', installed '"),
        (_removed, "'tokenizer' (receipt none, installed '"),
        (_added, "'spell_checker' (receipt '1', installed none)"),
    ],
    ids=["changed", "removed", "added"],
)
def test_a_component_version_that_differs_is_caught(
    run: ScoredRun, edit: Callable[[Json], None], shown: str
) -> None:
    edit_json(run.layout.receipt, lambda receipt: edit(scoring(receipt)["component_versions"]))
    text = findings(run)
    assert "1 scoring component version(s) differing from this harness's: " in text
    assert shown in text
    assert text.endswith(CONSEQUENCE)


def test_a_run_scored_under_another_policy_version_is_caught(run: ScoredRun) -> None:
    """The fixtures state what this harness's policy sanctions. Scores made under another
    policy are not vouched for by them, whatever the scorer versions say."""
    edit_json(run.layout.receipt, lambda receipt: scoring(receipt).update(policy_version="0.0"))
    text = findings(run)
    assert "the run was scored under representation policy '0.0', this harness implements" in text
    assert text.endswith(CONSEQUENCE)


def _other_python(environment: Json) -> None:
    environment["python"] = "3.11.0"


def _other_unicode(environment: Json) -> None:
    environment["unicode_data"] = "13.0.0"


def _other_parser(environment: Json) -> None:
    environment["packages"]["html5lib"] = "0.9"


def _parser_missing(environment: Json) -> None:
    del environment["packages"]["markdown-it-py"]


def _parser_added(environment: Json) -> None:
    environment["packages"]["another-parser"] = "2.0"


@pytest.mark.parametrize(
    ("edit", "shown"),
    [
        (_other_python, "'python' (receipt '3.11.0', installed '"),
        (_other_unicode, "'unicode_data' (receipt '13.0.0', installed '"),
        (_other_parser, "package 'html5lib' (receipt '0.9', installed '"),
        (_parser_missing, "package 'markdown-it-py' (receipt none, installed '"),
        (_parser_added, "package 'another-parser' (receipt '2.0', installed none)"),
    ],
    ids=["python", "unicode", "parser", "parser-missing", "parser-added"],
)
def test_a_scoring_environment_that_differs_is_caught(
    run: ScoredRun, edit: Callable[[Json], None], shown: str
) -> None:
    edit_json(run.layout.receipt, lambda receipt: edit(scoring(receipt)["environment"]))
    text = findings(run)
    assert "difference(s) between the scoring environment in the receipt and this harness's" in text
    assert shown in text
    assert text.endswith(CONSEQUENCE)


def test_a_metric_of_the_run_spec_without_a_scorer_is_caught_unquoted(run: ScoredRun) -> None:
    rewrite_run_spec(
        run, lambda spec: spec.replace("  - text_f1\n", f"  - text_f1\n  - {SENTINEL.lower()}\n")
    )
    text = findings(run)
    assert (
        "1 metric(s) of the run spec (number 2 of its metric list) have no scorer in this "
        "harness: no fixture can validate them"
    ) in text
    assert SENTINEL.lower() not in text


# ---------------------------------------------------------------------------
# Healthy runs that must not fire
# ---------------------------------------------------------------------------


def test_a_run_with_every_metric_and_the_baselines_passes(tmp_path: Path) -> None:
    full = make_scored_run(
        tmp_path, engines=WITH_BASELINES, behavior=baseline_behavior, metrics=ALL_METRICS
    )
    report = full.verify()
    assert_passes(report, "V5")
    checked = v5(report).checked
    assert (
        "metrics of the run: text_f1, region_recall, footnote_recall, heading_f1, "
        "table_cell_f1, teds_policy"
    ) in checked


def test_a_run_with_failed_attempts_passes(run: ScoredRun) -> None:
    """Failures score 0 without a scorer; the fixtures speak for the scorers all the same."""
    statuses = {record["status"] for record in read_jsonl(run.layout.attempts)}
    assert statuses == {"ok", "error", "timeout", "malformed", "unsupported"}
    assert_passes(run.verify(), "V5")


def test_a_run_with_several_repetitions_passes(tmp_path: Path) -> None:
    repeated = make_scored_run(tmp_path, repetitions=2, behavior=one_repetition_fails)
    assert_passes(repeated.verify(), "V5")


def test_a_moved_run_directory_passes(run: ScoredRun, tmp_path: Path) -> None:
    moved = tmp_path / "elsewhere" / "run"
    moved.parent.mkdir()
    run.run_dir.rename(moved)
    relocated = ScoredRun(env=run.env, layout=RunLayout(moved), behavior=run.behavior)
    assert_passes(relocated.verify(corpus_manifest=run.env.corpus.path), "V5")


def test_a_resumed_run_passes(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=4, engines=("alpha", "beta"))
    seen = 0

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        nonlocal seen
        seen += 1
        if seen == 3:
            return runtime_failure()
        return ok(markdown_for(doc_of(request)))

    run_dir = tmp_path / "runs" / "resumed"
    with pytest.raises(RunError):
        env.execute(FakeRuntime(interrupted), run_dir=run_dir)
    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=run_dir)
    assert outcome.complete
    assert outcome.skipped > 0
    score_run(run_dir)
    report_run(run_dir)
    resumed = ScoredRun(env=env, layout=RunLayout(run_dir), behavior=ok_by_doc)
    assert_passes(resumed.verify(), "V5")


def test_the_fixtures_of_the_checkout_are_found_through_the_repository(run: ScoredRun) -> None:
    checkout = SCORER_FIXTURES.parents[2]
    assert_passes(run.verify(fixtures_dir=None, repo=checkout), "V5")


# ---------------------------------------------------------------------------
# Damaged files: V5 fails, never raises, never hangs, never quotes
# ---------------------------------------------------------------------------

#: Eight tebibytes: under the 16 TiB at which ext4 refuses a file. As a sparse file it takes no
#: space and would take hours to read.
HUGE = 1 << 43

SECONDS = 10.0


def make_huge(path: Path) -> None:
    path.unlink(missing_ok=True)
    with path.open("wb") as handle:
        handle.truncate(HUGE)


def _missing(path: Path) -> None:
    path.unlink()


def _directory(path: Path) -> None:
    path.unlink()
    (path / "inside").mkdir(parents=True)


def _garbage(path: Path) -> None:
    path.write_bytes(b"\xff\xfe{" + SENTINEL.encode() + b": [" + SENTINEL.encode())


def _wrong_shape(path: Path) -> None:
    path.write_text(f'{{"api_token": ["{SENTINEL}"]}}\n', encoding="utf-8")


def _fifo(path: Path) -> None:
    path.unlink()
    os.mkfifo(path)


DAMAGE: dict[str, Callable[[Path], None]] = {
    "missing": _missing,
    "directory": _directory,
    "garbage": _garbage,
    "wrong-shape": _wrong_shape,
    "fifo": _fifo,
    "huge": make_huge,
}


def fails_quickly(run: ScoredRun, **overrides: Any) -> str:
    started = time.process_time()
    text = findings(run, **overrides)
    elapsed = time.process_time() - started
    assert elapsed < SECONDS, f"verify took {elapsed:.1f} s"
    return text


@pytest.mark.parametrize("damage", sorted(DAMAGE))
@pytest.mark.parametrize("name", ["receipt.json", "run.yaml"])
def test_a_damaged_run_file_fails_without_echo(run: ScoredRun, name: str, damage: str) -> None:
    DAMAGE[damage](run.run_dir / name)
    assert "cannot check the scorer fixtures" in fails_quickly(run)


#: Why V5 says a damaged fixture file did not load.
UNLOADABLE = {
    "directory": "is not a regular file",
    "fifo": "is not a regular file",
    "garbage": "not valid UTF-8 (byte 0)",
    "huge": "is larger than",
    "wrong-shape": "schema_version: Field required",
}


@pytest.mark.parametrize("damage", sorted(UNLOADABLE))
def test_a_damaged_fixture_file_fails_without_echo(
    run: ScoredRun, fixtures: Path, damage: str
) -> None:
    DAMAGE[damage](fixtures / "text_f1" / "reviewer-combined.yaml")
    text = fails_quickly(run, fixtures_dir=fixtures)
    assert "1 fixture file(s) that cannot be loaded, so their cases did not run: " in text
    assert f"text_f1/reviewer-combined.yaml ({UNLOADABLE[damage]}" in text


def test_a_fixture_file_gone_missing_leaves_a_gap(run: ScoredRun, fixtures: Path) -> None:
    (fixtures / "text_f1" / "reviewer-combined.yaml").unlink()
    assert "text_f1: no fixture written by the reviewer" in findings(run, fixtures_dir=fixtures)


def test_a_fixture_linked_to_a_secret_is_not_quoted(
    run: ScoredRun, fixtures: Path, tmp_path: Path
) -> None:
    secret = tmp_path / "outside" / "creds.yaml"
    secret.parent.mkdir()
    secret.write_text(f"api_token: {SENTINEL}\nkey: [{SENTINEL}\n", encoding="utf-8")
    (fixtures / "text_f1" / "creds.yaml").symlink_to(secret)
    assert "text_f1/creds.yaml (not valid YAML" in fails_quickly(run, fixtures_dir=fixtures)


def test_a_fixture_that_is_not_utf8_is_caught(run: ScoredRun, fixtures: Path) -> None:
    (fixtures / "text_f1" / "latin.yaml").write_bytes(b"description: caf\xe9 " + SENTINEL.encode())
    assert "text_f1/latin.yaml (not valid UTF-8 (byte" in fails_quickly(run, fixtures_dir=fixtures)


def test_a_fixtures_directory_given_as_a_fifo_does_not_hang(run: ScoredRun, tmp_path: Path) -> None:
    fifo = tmp_path / "fixtures"
    os.mkfifo(fifo)
    assert "is missing or not a directory" in fails_quickly(run, fixtures_dir=fifo)


def test_a_dangling_fixture_link_is_caught(run: ScoredRun, fixtures: Path, tmp_path: Path) -> None:
    (fixtures / "text_f1" / "gone.yaml").symlink_to(tmp_path / "nowhere.yaml")
    assert "text_f1/gone.yaml (does not exist)" in fails_quickly(run, fixtures_dir=fixtures)


def test_a_fixture_nested_too_deeply_is_caught(run: ScoredRun, fixtures: Path) -> None:
    deep = "[" * 5000 + "]" * 5000
    (fixtures / "text_f1" / "deep.yaml").write_text(f"{SENTINEL}: {deep}\n", encoding="utf-8")
    assert "text_f1/deep.yaml (nested too deeply)" in fails_quickly(run, fixtures_dir=fixtures)


@pytest.mark.parametrize(
    "value",
    ["2026-13-45", "9" * 5000],
    ids=["date-that-does-not-exist", "integer-of-5000-digits"],
)
def test_a_value_the_yaml_constructors_refuse_is_caught(
    run: ScoredRun, fixtures: Path, value: str
) -> None:
    """The YAML library raises ValueError for these, which is no YAMLError: V5 must not stop."""
    (fixtures / "text_f1" / "odd.yaml").write_text(f"{SENTINEL}: {value}\n", encoding="utf-8")
    text = fails_quickly(run, fixtures_dir=fixtures)
    assert "text_f1/odd.yaml (the loader stopped with ValueError)" in text


def alias_bomb(levels: int) -> str:
    """A few hundred bytes of YAML whose aliases stand for 10 ** ``levels`` strings."""
    lines = [f"l0: &l0 [{', '.join([repr(SENTINEL)] * 10)}]"]
    lines += [
        f"l{level}: &l{level} [{', '.join([f'*l{level - 1}'] * 10)}]" for level in range(1, levels)
    ]
    return "\n".join(lines) + "\n"


def test_a_fixture_whose_aliases_expand_without_bound_is_refused(
    run: ScoredRun, fixtures: Path
) -> None:
    """A million strings from 300 bytes, which the loader would build into one message."""
    (fixtures / "text_f1" / "bomb.yaml").write_text(alias_bomb(6), encoding="utf-8")
    text = fails_quickly(run, fixtures_dir=fixtures)
    assert (
        "text_f1/bomb.yaml (its YAML aliases expand it beyond 1000000 nodes or into itself)"
    ) in text


def test_a_fixture_that_contains_itself_is_refused(run: ScoredRun, fixtures: Path) -> None:
    (fixtures / "text_f1" / "loop.yaml").write_text("tree: &tree [*tree]\n", encoding="utf-8")
    text = fails_quickly(run, fixtures_dir=fixtures)
    assert "text_f1/loop.yaml (its YAML aliases expand it beyond" in text


PERFECT_ANCHORED = PERFECT.replace('output: "alpha', 'output: &words "alpha')

SAME_AGAIN = """\
  - id: same-again
    kind: equivalence
    policy: "5"
    description: The same text once more, written as an alias.
    output: *words
    expect:
      text_f1: {value: [1.0, 1.0]}
"""


def test_a_fixture_with_ordinary_aliases_passes(run: ScoredRun, tmp_path: Path) -> None:
    """The bound on aliases refuses only what expands beyond it."""
    anchored = hand_written(tmp_path / "fixtures", PERFECT_ANCHORED, SAME_AGAIN, KNOWN_BAD)
    report = run.verify(fixtures_dir=anchored)
    assert_passes(report, "V5")
    assert "6 fixture case(s) with 6 expectation(s) in 2 file(s)" in v5(report).checked


@pytest.fixture
def locked(fixtures: Path) -> Iterator[Path]:
    """A subdirectory of the fixtures directory that holds a broken fixture and cannot be listed."""
    hidden = fixtures / "hidden"
    hidden.mkdir()
    (hidden / "broken.yaml").write_text(f"cases: [{SENTINEL}\n", encoding="utf-8")
    hidden.chmod(0)
    try:
        yield hidden
    finally:
        hidden.chmod(0o755)


@pytest.mark.skipif(os.geteuid() == 0, reason="permissions do not bind the superuser")
def test_a_fixtures_subdirectory_that_cannot_be_listed_is_caught(
    run: ScoredRun, fixtures: Path, locked: Path
) -> None:
    """Listing the files would pass over it in silence, and its broken fixture with it."""
    text = fails_quickly(run, fixtures_dir=fixtures)
    assert (
        f"1 directory in the scorer fixtures directory {fixtures} that cannot be listed, so no "
        f"fixture file in it ran: {locked.name} (Permission denied)"
    ) in text


@pytest.mark.skipif(os.geteuid() == 0, reason="permissions do not bind the superuser")
def test_a_fixtures_directory_that_cannot_be_listed_is_caught(
    run: ScoredRun, fixtures: Path
) -> None:
    fixtures.chmod(0)
    try:
        text = fails_quickly(run, fixtures_dir=fixtures)
    finally:
        fixtures.chmod(0o755)
    assert f"the scorer fixtures directory {fixtures} cannot be read: " in text
    assert "holds no fixture file" not in text


def test_a_recorded_version_that_is_not_printable_is_described_not_repeated(
    run: ScoredRun,
) -> None:
    unprintable = "1.0" + chr(7)
    edit_json(
        run.layout.receipt,
        lambda receipt: scoring(receipt)["scorer_versions"].update(text_f1=unprintable),
    )
    text = findings(run)
    assert "text_f1 was scored by scorer version a value of 4 characters" in text
    assert unprintable not in text


def test_a_scoring_environment_that_cannot_be_determined_is_caught(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unknown() -> object:
        raise metadata.PackageNotFoundError("a-parser-that-is-gone")

    monkeypatch.setattr(v05_fixtures, "scoring_environment", unknown)
    assert (
        "the scoring environment of this harness cannot be determined: No package metadata was "
        "found for a-parser-that-is-gone"
    ) in findings(run)
