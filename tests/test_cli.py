"""The command line: wiring and exit codes. Commands that need Docker are not run here."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from docularity import __version__, cli
from docularity.cli import EXIT_CANNOT_RUN, EXIT_NOT_OK, app
from docularity.corpus.manifest import Manifest, write_manifest
from docularity.paths import harness_checkout
from docularity.runner.host import harness_version
from docularity.runner.receipt import Receipt
from docularity.verify import checks
from docularity.verify.model import VerifyReport
from support.conformance_fakes import FakeAdapter, Flaw
from support.factories import write_adapter, write_corpus
from support.fake_runtime import FakeRuntime, runtime_failure
from support.pipeline import ALL_METRICS, make_scored_run

runner = CliRunner()


@pytest.fixture
def two_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only V3 and V4, which a run built by ``support.factories`` can pass.

    These tests are about the command line: exit codes and what is printed.
    Each check has its own tests.
    """
    monkeypatch.setattr(
        checks,
        "_CHECKS",
        (
            ("V3", "Attempt completeness", "v03_attempts"),
            ("V4", "Denominator integrity", "v04_denominators"),
        ),
    )


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"docularity {__version__}"


def test_the_commands_of_the_spec_exist() -> None:
    top = runner.invoke(app, ["--help"]).output
    for command in ("corpus", "adapter", "run", "score", "verify", "report"):
        assert command in top
    assert "generate" in runner.invoke(app, ["corpus", "--help"]).output
    assert "validate" in runner.invoke(app, ["corpus", "--help"]).output
    assert "build" in runner.invoke(app, ["adapter", "--help"]).output
    assert "test" in runner.invoke(app, ["adapter", "--help"]).output


def test_corpus_generate_then_validate(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    generated = runner.invoke(
        app,
        [
            "corpus",
            "generate",
            "--seed",
            "7",
            "--size",
            "2",
            "--categories",
            "prose",
            "--producers",
            "python-docx",
            "--out",
            str(out),
        ],
    )
    assert generated.exit_code == 0, generated.output
    assert "wrote 2 documents" in generated.output
    assert (out / "corpus.json").is_file()

    valid = runner.invoke(app, ["corpus", "validate", str(out)])
    assert valid.exit_code == 0, valid.output
    assert "corpus is valid" in valid.output

    (out / "docs" / "prose-000-python-docx.docx").write_bytes(b"tampered")
    invalid = runner.invoke(app, ["corpus", "validate", str(out / "corpus.json")])
    assert invalid.exit_code == EXIT_NOT_OK
    assert "doc-hash-mismatch" in invalid.output


def test_corpus_validate_reports_a_manifest_that_is_not_the_generators_corpus(
    tmp_path: Path,
) -> None:
    """The entries of a generated corpus in another order (question Q122)."""
    out = tmp_path / "corpus"
    arguments = ["--seed", "7", "--size", "2", "--categories", "prose"]
    arguments += ["--producers", "python-docx", "--out", str(out)]
    assert runner.invoke(app, ["corpus", "generate", *arguments]).exit_code == 0
    manifest = Manifest.model_validate_json((out / "corpus.json").read_bytes())
    reversed_entries = tuple(reversed(manifest.documents))
    write_manifest(out / "corpus.json", manifest.model_copy(update={"documents": reversed_entries}))
    result = runner.invoke(app, ["corpus", "validate", str(out)])
    assert result.exit_code == EXIT_NOT_OK
    assert "error: corpus: corpus-order: the entries are not in the generator's order" in (
        result.output
    )
    assert "entry 1 is prose-001-python-docx" in result.output


def test_corpus_generate_refuses_to_overwrite_without_force(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    args = [
        "corpus",
        "generate",
        "--seed",
        "7",
        "--size",
        "1",
        "--categories",
        "prose",
        "--producers",
        "python-docx",
        "--out",
        str(out),
    ]
    assert runner.invoke(app, args).exit_code == 0
    again = runner.invoke(app, args)
    assert again.exit_code == EXIT_CANNOT_RUN
    assert runner.invoke(app, [*args, "--force"]).exit_code == 0


def test_corpus_generate_refuses_a_category_that_does_not_exist(tmp_path: Path) -> None:
    out = tmp_path / "c"
    args = ["corpus", "generate", "--seed", "7", "--size", "8", "--out", str(out)]
    result = runner.invoke(app, [*args, "--categories", "prose,poetry"])
    assert result.exit_code == EXIT_CANNOT_RUN
    assert "poetry" in result.output
    assert not out.exists()


def test_corpus_generate_spreads_documents_over_every_category(tmp_path: Path) -> None:
    out = tmp_path / "c"
    result = runner.invoke(
        app,
        [
            "corpus",
            "generate",
            "--seed",
            "7",
            "--size",
            "8",
            "--producers",
            "python-docx",
            "--out",
            str(out),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "wrote 8 documents" in result.output
    assert runner.invoke(app, ["corpus", "validate", str(out)]).exit_code == 0


def test_corpus_generate_refuses_a_producer_that_is_not_registered(tmp_path: Path) -> None:
    out = tmp_path / "c"
    args = ["corpus", "generate", "--seed", "7", "--size", "1", "--out", str(out)]
    result = runner.invoke(app, [*args, "--producers", "python-docx,typewriter"])
    assert result.exit_code == EXIT_CANNOT_RUN
    assert "typewriter" in result.output
    assert not out.exists()


@pytest.mark.usefixtures("two_checks")
def test_score_report_verify_on_a_run_directory(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    scored = runner.invoke(app, ["score", str(run.run_dir)])
    assert scored.exit_code == 0, scored.output
    assert (
        "scored 12 attempt(s), 4 of them failed and score the worst value of every metric"
        in scored.output
    )

    reported = runner.invoke(app, ["report", str(run.run_dir)])
    assert reported.exit_code == 0, reported.output

    verified = runner.invoke(app, ["verify", str(run.run_dir)])
    assert verified.exit_code == 0, verified.output
    assert "verify passed" in verified.output


def test_score_judges_the_oracle_by_each_metrics_best_value(tmp_path: Path) -> None:
    """``ned`` is a distance: the oracle's 0.0 is its best value, not a score "below 1.0"
    (question S15-Q4). Seen on the first run of slice 1.5, where the message listed every
    document."""
    run = make_scored_run(tmp_path, metrics=ALL_METRICS)
    scored = runner.invoke(app, ["score", str(run.run_dir)])
    assert scored.exit_code == 0, scored.output
    assert "oracle: the reference rendering of all 6 document(s) scores the best value" in (
        scored.output
    )
    assert "below" not in scored.output
    assert "short of" not in scored.output


def test_verify_exits_non_zero_when_a_check_fails(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    run.layout.attempts.write_text("", encoding="utf-8")
    result = runner.invoke(app, ["verify", str(run.run_dir)])
    assert result.exit_code == EXIT_NOT_OK
    assert "verify FAILED" in result.output


@pytest.mark.usefixtures("two_checks")
def test_a_run_moved_away_from_its_corpus_is_scored_reported_and_verified_with_the_manifest_given(
    tmp_path: Path,
) -> None:
    """A run directory stores where its corpus was, relative to itself. Moved alone, it
    has lost it: every step refuses, and every step accepts the pinned manifest."""
    run = make_scored_run(tmp_path / "work")
    moved = tmp_path / "elsewhere" / "deeper" / "run"
    moved.parent.mkdir(parents=True)
    run.run_dir.rename(moved)
    manifest = ["--corpus-manifest", str(run.env.corpus.path)]
    for command in ("score", "report", "verify"):
        lost = runner.invoke(app, [command, str(moved)])
        assert lost.exit_code != 0, command
        found = runner.invoke(app, [command, str(moved), *manifest])
        assert found.exit_code == 0, f"{command}: {found.output}"


def test_verify_hands_the_verifiers_seed_to_the_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, object] = {}

    def recording(run_dir: Path, **arguments: object) -> VerifyReport:
        seen.update(arguments)
        return VerifyReport(run_id=None, results=())

    monkeypatch.setattr(cli, "verify_run", recording)
    result = runner.invoke(app, ["verify", str(tmp_path), "--sample-seed", "4711"])
    assert result.exit_code == 0, result.output
    assert seen["sample_seed"] == 4711
    assert seen["contain_crashes"] is True
    refused = runner.invoke(app, ["verify", str(tmp_path), "--sample-seed", "-1"])
    assert refused.exit_code == EXIT_CANNOT_RUN


@pytest.mark.usefixtures("two_checks")
def test_verify_can_be_pointed_at_the_corpus_manifest_and_the_adapters(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path / "run")
    arguments = ["verify", str(run.run_dir), "--adapters-dir", str(run.env.adapters_dir)]
    pinned = runner.invoke(app, [*arguments, "--corpus-manifest", str(run.env.corpus.path)])
    assert pinned.exit_code == 0, pinned.output

    another = write_corpus(tmp_path / "another-corpus", 2)
    refused = runner.invoke(app, [*arguments, "--corpus-manifest", str(another.path)])
    assert refused.exit_code == EXIT_NOT_OK
    assert "verify FAILED" in refused.output


@pytest.mark.parametrize("command", ["score", "report", "verify"])
def test_commands_fail_cleanly_on_a_directory_that_is_not_a_run(
    tmp_path: Path, command: str
) -> None:
    result = runner.invoke(app, [command, str(tmp_path)])
    assert result.exit_code in (EXIT_NOT_OK, EXIT_CANNOT_RUN)
    assert "Traceback" not in result.output


# ---------------------------------------------------------------------------
# adapter test: the conformance suite (SPEC 3.3)
# ---------------------------------------------------------------------------

ADAPTER = "alpha"


def _scripted_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flaw: Flaw = "none"
) -> tuple[Path, FakeRuntime]:
    """An adapter directory, and a runtime that plays its image in place of Docker."""
    adapters_dir = tmp_path / "adapters"
    write_adapter(adapters_dir, ADAPTER)
    runtime = FakeRuntime(FakeAdapter(f"{ADAPTER}-engine", flaw=flaw))
    monkeypatch.setattr(cli, "DockerRuntime", lambda: runtime)
    return adapters_dir, runtime


def test_adapter_test_runs_the_conformance_suite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapters_dir, runtime = _scripted_adapter(tmp_path, monkeypatch)
    result = runner.invoke(app, ["adapter", "test", ADAPTER, "--adapters-dir", str(adapters_dir)])
    assert result.exit_code == 0, result.output
    assert "C1   PASS" in result.output
    assert "C10  PASS" in result.output
    assert "conformance passed: 10 of 10 checks passed" in result.output
    assert runtime.requests, "the suite ran no container"


def test_adapter_test_exits_non_zero_when_a_check_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapters_dir, _ = _scripted_adapter(tmp_path, monkeypatch, flaw="stray-file")
    result = runner.invoke(app, ["adapter", "test", ADAPTER, "--adapters-dir", str(adapters_dir)])
    assert result.exit_code == EXIT_NOT_OK
    assert "C4   FAIL" in result.output
    assert "conformance FAILED" in result.output


def test_adapter_test_fails_an_adapter_that_does_not_exist_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapters_dir, runtime = _scripted_adapter(tmp_path, monkeypatch)
    result = runner.invoke(app, ["adapter", "test", "nowhere", "--adapters-dir", str(adapters_dir)])
    assert result.exit_code == EXIT_NOT_OK
    assert "C1   FAIL" in result.output
    assert "Traceback" not in result.output
    assert runtime.requests == []


def test_adapter_test_cannot_run_without_a_container_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapters_dir = tmp_path / "adapters"
    write_adapter(adapters_dir, ADAPTER)
    runtime = FakeRuntime(lambda _request: runtime_failure("daemon gone"))
    monkeypatch.setattr(cli, "DockerRuntime", lambda: runtime)
    result = runner.invoke(app, ["adapter", "test", ADAPTER, "--adapters-dir", str(adapters_dir)])
    assert result.exit_code == EXIT_CANNOT_RUN
    assert "daemon gone" in result.output


def test_adapter_test_refuses_a_timeout_that_cannot_expire(tmp_path: Path) -> None:
    result = runner.invoke(
        app, ["adapter", "test", ADAPTER, "--adapters-dir", str(tmp_path), "--timeout", "0"]
    )
    assert result.exit_code == EXIT_CANNOT_RUN


# ---------------------------------------------------------------------------
# The receipt pins the code that ran, wherever the command was started
# ---------------------------------------------------------------------------


def _decoy_checkout(root: Path) -> Path:
    """Something that looks like a docularity checkout to a search from the working directory."""
    (root / "adapters").mkdir(parents=True)
    (root / "SPEC.md").write_text("decoy\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname = 'decoy'\n", encoding="utf-8")
    return root


def test_score_pins_the_running_code_not_the_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M0 review, finding 1: the receipt named the commit of whatever checkout the
    working directory or DOCULARITY_ROOT pointed at."""
    run = make_scored_run(tmp_path / "run")
    scored = runner.invoke(app, ["score", str(run.run_dir)])
    assert scored.exit_code == 0, scored.output
    here = run.layout.receipt.read_bytes()
    expected = harness_version(harness_checkout())
    assert Receipt.model_validate_json(here).scoring is not None

    decoy = _decoy_checkout(tmp_path / "decoy")
    monkeypatch.chdir(decoy)
    monkeypatch.setenv("DOCULARITY_ROOT", str(decoy))
    again = runner.invoke(app, ["score", str(run.run_dir)])
    assert again.exit_code == 0, again.output
    assert run.layout.receipt.read_bytes() == here

    scoring = Receipt.model_validate_json(here).scoring
    assert scoring is not None
    assert scoring.harness == expected


@pytest.mark.usefixtures("two_checks")
def test_verify_shows_its_results_even_when_they_cannot_be_stored(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    run.layout.verify_json.unlink(missing_ok=True)
    run.layout.verify_json.mkdir()
    result = runner.invoke(app, ["verify", str(run.run_dir)])
    assert result.exit_code == EXIT_CANNOT_RUN
    assert "verify passed" in result.output
    assert "could not write verify.json" in result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize(
    ("command", "blocked"),
    [("score", "scores.jsonl"), ("report", "report.md")],
)
def test_an_output_that_cannot_be_written_is_an_error_not_a_traceback(
    tmp_path: Path, command: str, blocked: str
) -> None:
    run = make_scored_run(tmp_path)
    target = run.run_dir / blocked
    target.unlink()
    target.mkdir()
    (target / "occupied").write_text("x", encoding="utf-8")
    result = runner.invoke(app, [command, str(run.run_dir)])
    assert result.exit_code == EXIT_CANNOT_RUN
    assert "Traceback" not in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)
