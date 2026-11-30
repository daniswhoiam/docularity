"""The command line: wiring and exit codes. Commands that need Docker are not run here."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from docularity import __version__
from docularity.cli import EXIT_CANNOT_RUN, EXIT_NOT_OK, app
from support.pipeline import make_scored_run

runner = CliRunner()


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

    (out / "docs" / "prose-000.docx").write_bytes(b"tampered")
    invalid = runner.invoke(app, ["corpus", "validate", str(out / "corpus.json")])
    assert invalid.exit_code == EXIT_NOT_OK
    assert "doc-hash-mismatch" in invalid.output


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
        "--out",
        str(out),
    ]
    assert runner.invoke(app, args).exit_code == 0
    again = runner.invoke(app, args)
    assert again.exit_code == EXIT_CANNOT_RUN
    assert runner.invoke(app, [*args, "--force"]).exit_code == 0


def test_corpus_generate_names_categories_that_are_not_built_yet(tmp_path: Path) -> None:
    result = runner.invoke(
        app, ["corpus", "generate", "--seed", "7", "--size", "8", "--out", str(tmp_path / "c")]
    )
    assert result.exit_code == EXIT_CANNOT_RUN
    assert "M2" in result.output


def test_score_report_verify_on_a_run_directory(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    scored = runner.invoke(app, ["score", str(run.run_dir)])
    assert scored.exit_code == 0, scored.output
    assert "scored 12 attempt(s), 4 of them failed and score 0" in scored.output

    reported = runner.invoke(app, ["report", str(run.run_dir)])
    assert reported.exit_code == 0, reported.output

    verified = runner.invoke(app, ["verify", str(run.run_dir)])
    assert verified.exit_code == 0, verified.output
    assert "verify passed" in verified.output


def test_verify_exits_non_zero_when_a_check_fails(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    run.layout.attempts.write_text("", encoding="utf-8")
    result = runner.invoke(app, ["verify", str(run.run_dir)])
    assert result.exit_code == EXIT_NOT_OK
    assert "verify FAILED" in result.output


@pytest.mark.parametrize("command", ["score", "report", "verify"])
def test_commands_fail_cleanly_on_a_directory_that_is_not_a_run(
    tmp_path: Path, command: str
) -> None:
    result = runner.invoke(app, [command, str(tmp_path)])
    assert result.exit_code in (EXIT_NOT_OK, EXIT_CANNOT_RUN)
    assert "Traceback" not in result.output


def test_adapter_test_says_plainly_that_it_is_not_there_yet() -> None:
    result = runner.invoke(app, ["adapter", "test", "anything"])
    assert result.exit_code == EXIT_CANNOT_RUN
    assert "not implemented yet" in result.output
