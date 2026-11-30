"""verify on damaged run directories: every implemented check fails, nothing crashes or hangs,
and no finding quotes a file's content (ADR 0008, point 2)."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path

import pytest

from docularity.verify.model import VerifyReport
from docularity.verify.run import verify_run
from support.pipeline import ScoredRun, edit_json, make_scored_run

SENTINEL = "SENTINEL-9f8e7d6c5b4a"

needs_permissions = pytest.mark.skipif(
    os.geteuid() == 0, reason="permission bits do not stop root from reading"
)


@pytest.fixture
def run(tmp_path: Path) -> ScoredRun:
    return make_scored_run(tmp_path / "work")


def findings_of(report: VerifyReport) -> str:
    return " ".join(finding for result in report.results for finding in result.findings)


def assert_fails_without_echo(run: ScoredRun, *ids: str) -> VerifyReport:
    report = verify_run(run.run_dir)
    for check_id in ids:
        assert check_id in report.failed_ids, f"{check_id} did not fire: {report.failed_ids}"
    stored = run.layout.verify_json.read_text(encoding="utf-8")
    assert SENTINEL not in findings_of(report)
    assert SENTINEL not in stored
    assert str(run.run_dir) not in stored, "verify.json depends on where the run lies"
    return report


def outside_file(run: ScoredRun, content: bytes) -> Path:
    path = run.env.root.parent / "outside" / "creds.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


SECRETS = {
    "json": json.dumps({"api_token": SENTINEL, "k1": SENTINEL, "k2": [SENTINEL]}).encode(),
    "pem": f"-----BEGIN FAKE KEY-----\n{SENTINEL}\n-----END FAKE KEY-----\n".encode(),
    "yaml": f"api_token: {SENTINEL}\nengines: [{SENTINEL}]\n".encode(),
}


@pytest.mark.parametrize("kind", sorted(SECRETS))
def test_a_manifest_pointing_outside_the_corpus_is_refused_unread(
    run: ScoredRun, kind: str
) -> None:
    secret = outside_file(run, SECRETS[kind])
    edit_json(run.layout.state, lambda state: state.update(corpus_manifest=str(secret)))
    report = assert_fails_without_echo(run, "V3", "V4")
    assert "differs from the hash pinned in the run spec" in findings_of(report)


@pytest.mark.parametrize("kind", sorted(SECRETS))
@pytest.mark.parametrize(
    "name", ["run.json", "run.yaml", "receipt.json", "report.json", "attempts.jsonl"]
)
def test_a_run_file_replaced_by_a_link_to_a_secret_is_not_quoted(
    run: ScoredRun, name: str, kind: str
) -> None:
    secret = outside_file(run, SECRETS[kind])
    target = run.run_dir / name
    target.unlink()
    target.symlink_to(secret)
    assert_fails_without_echo(run, "V4")


@pytest.mark.parametrize(
    "name", ["run.json", "run.yaml", "receipt.json", "attempts.jsonl", "evidence.jsonl"]
)
def test_a_directory_in_place_of_a_run_file_fails_v3_and_v4(run: ScoredRun, name: str) -> None:
    target = run.run_dir / name
    target.unlink()
    (target / "inside").mkdir(parents=True)
    report = assert_fails_without_echo(run, "V3", "V4")
    assert f"{name} is not a regular file" in findings_of(report)


@pytest.mark.parametrize("name", ["scores.jsonl", "report.json"])
def test_a_directory_in_place_of_a_scoring_file_fails_v4(run: ScoredRun, name: str) -> None:
    target = run.run_dir / name
    target.unlink()
    target.mkdir()
    report = assert_fails_without_echo(run, "V4")
    assert f"{name} is not a regular file" in findings_of(report)


@pytest.mark.parametrize("name", ["attempts.jsonl", "evidence.jsonl", "receipt.json"])
def test_a_fifo_in_place_of_a_run_file_does_not_hang(run: ScoredRun, name: str) -> None:
    target = run.run_dir / name
    target.unlink()
    os.mkfifo(target)
    report = assert_fails_without_echo(run, "V3", "V4")
    assert f"{name} is not a regular file" in findings_of(report)


@needs_permissions
@pytest.mark.parametrize(
    ("name", "ids"),
    [
        ("run.json", ("V3", "V4")),
        ("run.yaml", ("V3", "V4")),
        ("receipt.json", ("V3", "V4")),
        ("attempts.jsonl", ("V3", "V4")),
        ("evidence.jsonl", ("V3", "V4")),
        ("scores.jsonl", ("V4",)),
        ("report.json", ("V4",)),
    ],
)
def test_an_unreadable_run_file_fails_instead_of_crashing(
    run: ScoredRun, name: str, ids: tuple[str, ...]
) -> None:
    target = run.run_dir / name
    target.chmod(0)
    try:
        report = assert_fails_without_echo(run, *ids)
    finally:
        target.chmod(0o644)
    assert "Permission denied" in findings_of(report)


@needs_permissions
def test_unreadable_ground_truth_fails_v4_instead_of_crashing(run: ScoredRun) -> None:
    entry = run.env.corpus.manifest.documents[0]
    path = run.env.corpus.gt_path(entry)
    path.chmod(0)
    try:
        report = assert_fails_without_echo(run, "V4")
    finally:
        path.chmod(0o644)
    assert "scores cannot be recomputed" in findings_of(report)


def test_a_nul_byte_in_the_manifest_location_fails_instead_of_crashing(run: ScoredRun) -> None:
    edit_json(
        run.layout.state,
        lambda state: state.update(corpus_manifest=state["corpus_manifest"] + chr(0)),
    )
    report = assert_fails_without_echo(run, "V3", "V4")
    assert "corpus_manifest cannot be resolved" in findings_of(report)


def _not_utf8(path: Path) -> None:
    path.write_bytes(b"\xff\xfe" + path.read_bytes())


def _not_yaml(path: Path) -> None:
    path.write_bytes(path.read_bytes().replace(b"repetitions: 1", b"rep: ["))


@pytest.mark.parametrize("damage", [_not_utf8, _not_yaml], ids=["not-utf8", "not-yaml"])
def test_an_undecodable_run_spec_fails_instead_of_crashing(
    run: ScoredRun, damage: Callable[[Path], None]
) -> None:
    damage(run.layout.spec)
    report = assert_fails_without_echo(run, "V3", "V4")
    assert "run.yaml is not a valid run spec" in findings_of(report)


def test_an_undecodable_attempt_log_fails_instead_of_crashing(run: ScoredRun) -> None:
    with run.layout.attempts.open("ab") as handle:
        handle.write(b'{"run_id": "\xff' + SENTINEL.encode() + b'"}\n')
    report = assert_fails_without_echo(run, "V3", "V4")
    assert "attempts.jsonl:13: invalid record" in findings_of(report)
