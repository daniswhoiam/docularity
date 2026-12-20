"""A copy of a template run is the run a mutation test would otherwise build, and no test can
change the template (``support.templates``)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from docularity.verify import checks
from support.generated_run import make_paired_run
from support.pipeline import (
    ALL_METRICS,
    WITH_BASELINES,
    ScoredRun,
    baseline_behavior,
    make_scored_run,
)
from support.templates import Template, alone, tree_digest

#: The healthy runs the templates of the mutation tests are: every outcome, the baselines, and
#: a generated corpus whose trees both producers render.
KINDS: dict[str, Callable[[Path], ScoredRun]] = {
    "outcomes": make_scored_run,
    "baselines": lambda root: make_scored_run(
        root, engines=WITH_BASELINES, behavior=baseline_behavior, metrics=ALL_METRICS
    ),
    "paired": lambda root: make_paired_run(root / "work", size=4),
}


def entries(root: Path) -> dict[str, tuple[int, bytes]]:
    """Every entry under ``root`` by relative path: its mode, and a file's content."""
    return {
        path.relative_to(root).as_posix(): (
            path.lstat().st_mode,
            path.read_bytes() if path.is_file() else b"",
        )
        for path in sorted(root.rglob("*"))
    }


def shared(run: ScoredRun) -> tuple[Any, list[Any]]:
    """``run.json`` and ``evidence.jsonl`` without what differs between any two builds: the
    random token, the container names and ids that carry it, and where the run was executed."""
    state = json.loads(run.layout.state.read_bytes())
    del state["token"]
    evidence = [json.loads(line) for line in run.layout.evidence.read_bytes().splitlines()]
    for record in evidence:
        del record["container_name"], record["container_id"]
        for mount in record["mounts"]:
            mount["source"] = mount["source"].split(f"/{run.run_dir.name}/")[1]
    return state, evidence


@pytest.mark.parametrize("kind", KINDS)
def test_a_copy_verifies_as_its_template_and_as_a_fresh_build(tmp_path: Path, kind: str) -> None:
    built = KINDS[kind](tmp_path / "template")
    copy = next(Template.of(built).lend(tmp_path / "copy"))
    fresh = KINDS[kind](tmp_path / "fresh")

    assert copy.verify() == built.verify() == fresh.verify()
    ours, theirs = entries(copy.env.root), entries(fresh.env.root)
    run_dir = copy.run_dir.relative_to(copy.env.root).as_posix()
    assert {name for name in ours.keys() | theirs.keys() if ours.get(name) != theirs.get(name)} == {
        f"{run_dir}/run.json",
        f"{run_dir}/evidence.jsonl",
    }
    assert shared(copy) == shared(fresh)


DAMAGES: dict[str, Callable[[ScoredRun], object]] = {
    "content": lambda run: run.layout.report_md.write_text("changed\n", encoding="utf-8"),
    "mode": lambda run: run.layout.attempts.chmod(0o600),
    "added": lambda run: (run.run_dir / "extra").mkdir(),
    "removed": lambda run: run.layout.scores.unlink(),
}


@pytest.mark.parametrize("damage", DAMAGES)
def test_a_test_that_changes_the_template_fails_and_the_next_gets_no_copy(
    tmp_path: Path, damage: str
) -> None:
    template = Template.of(make_scored_run(tmp_path / "template"))
    lending = template.lend(tmp_path / "copy")
    next(lending)
    DAMAGES[damage](template.run)
    with pytest.raises(AssertionError, match="changed while this test ran"):
        next(lending)
    with pytest.raises(AssertionError, match="changed before this test got its copy"):
        next(template.lend(tmp_path / "next"))
    assert not (tmp_path / "next").exists()


def test_breaking_every_file_of_a_copy_leaves_the_template_as_built(tmp_path: Path) -> None:
    template = Template.of(make_scored_run(tmp_path / "template"))
    lending = template.lend(tmp_path / "copy")
    copy = next(lending)
    for path in copy.env.root.rglob("*"):
        if path.is_file():
            path.chmod(0o600)
            path.write_bytes(b"broken")
    with pytest.raises(StopIteration):
        next(lending)
    assert tree_digest(template.run.env.root) == template.digest


def test_alone_verifies_as_the_autouse_fixtures_of_one_checks_tests_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = make_scored_run(tmp_path)
    with alone("V3", "V4"):
        report = run.verify()
    assert [result.id for result in report.results] == ["V3", "V4"]
    monkeypatch.setattr(
        checks,
        "_CHECKS",
        (
            ("V3", "Attempt completeness", "v03_attempts"),
            ("V4", "Denominator integrity", "v04_denominators"),
        ),
    )
    assert run.verify() == report
