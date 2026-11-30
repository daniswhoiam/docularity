"""Loading a run for score, report and verify: pins first, clean refusals, no echoed content."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from docularity.runner.context import RunLoadError, load_pinned_manifest, load_run
from support.pipeline import ScoredRun, edit_json, make_scored_run

SENTINEL = "SENTINEL-1a2b3c4d5e6f"

needs_permissions = pytest.mark.skipif(
    os.geteuid() == 0, reason="permission bits do not stop root from reading"
)


@pytest.fixture
def run(tmp_path: Path) -> ScoredRun:
    return make_scored_run(tmp_path / "work")


def refusal(run: ScoredRun, *, corpus_manifest: Path | None = None) -> str:
    with pytest.raises(RunLoadError) as caught:
        load_run(run.run_dir, corpus_manifest=corpus_manifest)
    message = str(caught.value)
    assert SENTINEL not in message
    return message


def test_a_healthy_run_loads(run: ScoredRun) -> None:
    context = load_run(run.run_dir)
    assert len(context.attempts) == 12
    assert context.manifest.sha256 == run.env.corpus.sha256


def test_the_manifest_hash_is_compared_before_the_file_is_parsed(tmp_path: Path) -> None:
    """A file that is not a manifest at all is refused for its hash, not for its content."""
    other = tmp_path / "not-a-manifest.json"
    other.write_text(json.dumps({"api_token": SENTINEL}), encoding="utf-8")
    with pytest.raises(RunLoadError, match="differs from the hash pinned") as caught:
        load_pinned_manifest(other, "0" * 64)
    assert SENTINEL not in str(caught.value)


def test_a_manifest_outside_the_corpus_is_refused_unread(run: ScoredRun, tmp_path: Path) -> None:
    secret = tmp_path / "creds.json"
    secret.write_text(json.dumps({"api_token": SENTINEL}), encoding="utf-8")
    edit_json(run.layout.state, lambda state: state.update(corpus_manifest=str(secret)))
    assert "differs from the hash pinned in the run spec" in refusal(run)
    assert "differs from the hash pinned" in refusal(run, corpus_manifest=secret)


def test_a_valid_manifest_with_the_pinned_hash_is_parsed(run: ScoredRun) -> None:
    loaded = load_pinned_manifest(run.env.corpus.path, run.env.corpus.sha256)
    assert loaded.manifest == run.env.corpus.manifest


@pytest.mark.parametrize("name", ["run.json", "receipt.json", "run.yaml"])
def test_a_run_file_linked_to_a_secret_is_refused_without_quoting_it(
    run: ScoredRun, tmp_path: Path, name: str
) -> None:
    secret = tmp_path / "creds.json"
    secret.write_text(json.dumps({"api_token": SENTINEL, "k": [SENTINEL]}), encoding="utf-8")
    target = run.run_dir / name
    target.unlink()
    target.symlink_to(secret)
    assert f"{name} is" in refusal(run)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("run.json", "is not a regular file"),
        ("run.yaml", "is not a regular file"),
        ("receipt.json", "is not a regular file"),
        ("attempts.jsonl", "is not a regular file"),
    ],
)
def test_a_directory_in_place_of_a_run_file_is_refused(
    run: ScoredRun, name: str, expected: str
) -> None:
    target = run.run_dir / name
    target.unlink()
    target.mkdir()
    assert expected in refusal(run)


@needs_permissions
@pytest.mark.parametrize("name", ["run.json", "run.yaml", "receipt.json", "attempts.jsonl"])
def test_an_unreadable_run_file_is_refused(run: ScoredRun, name: str) -> None:
    target = run.run_dir / name
    target.chmod(0)
    try:
        assert "Permission denied" in refusal(run)
    finally:
        target.chmod(0o644)


@needs_permissions
def test_an_unreadable_manifest_is_refused(run: ScoredRun) -> None:
    run.env.corpus.path.chmod(0)
    try:
        assert "Permission denied" in refusal(run)
    finally:
        run.env.corpus.path.chmod(0o644)


def test_a_nul_byte_in_the_manifest_location_is_refused(run: ScoredRun) -> None:
    edit_json(
        run.layout.state,
        lambda state: state.update(corpus_manifest=state["corpus_manifest"] + chr(0)),
    )
    assert "corpus_manifest cannot be resolved" in refusal(run)


def test_a_nul_byte_in_the_run_directory_is_refused(run: ScoredRun) -> None:
    with pytest.raises(RunLoadError, match="cannot be resolved"):
        load_run(Path(str(run.run_dir) + chr(0)))


def test_undecodable_bytes_are_refused(run: ScoredRun) -> None:
    run.layout.receipt.write_bytes(b"\xff\xfe" + SENTINEL.encode())
    assert "receipt.json is invalid" in refusal(run)
    run.layout.spec.write_bytes(b"\xff" + SENTINEL.encode())
    assert "not valid UTF-8 (byte 0)" in refusal(run)


def test_a_run_spec_that_is_not_yaml_is_refused_by_position(run: ScoredRun) -> None:
    run.layout.spec.write_text(f"engines: [{SENTINEL}\n", encoding="utf-8")
    assert "run.yaml is not a valid run spec: not valid YAML (line" in refusal(run)


def test_an_invalid_run_spec_is_refused_by_location(run: ScoredRun) -> None:
    text = run.layout.spec.read_text(encoding="utf-8")
    run.layout.spec.write_text(
        text.replace("timeout_s: 60", f"timeout_s: {SENTINEL}"), encoding="utf-8"
    )
    assert "timeout_s: Input should be a valid number" in refusal(run)
