"""Breaking what a run says about its containers, for the mutation tests of V2, V7 and V8.

A run can be broken in two ways. After the fact, by editing what the runner
recorded (``evidence.jsonl``, ``receipt.json``, an ``adapter.yaml``). Or while it
runs, with a fake runtime that reports a broken container, so that the runner
itself records what the runtime said: that is the case the checks exist for,
because the runner trusts the runtime's report and lets it through.
"""

from __future__ import annotations

import dataclasses
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from docularity.adapters.runtime import ContainerFacts, ContainerRequest, MountFact
from docularity.report.build import report_run
from docularity.runner.execute import RunError
from docularity.runner.layout import RunLayout
from docularity.scoring.run import score_run
from docularity.verify.model import VerifyReport
from support.factories import make_run_env
from support.fake_runtime import FakeBehavior, FakeRuntime, key_of, runtime_failure
from support.pipeline import (
    DOCS,
    ENGINES,
    Json,
    ScoredRun,
    edit_jsonl,
    is_attempt,
    mixed_behavior,
    read_jsonl,
)

#: Planted in files a check reads; no finding may ever contain it.
SENTINEL = "SENTINEL-c0ntainer-3v1dence"

type FactsEdit = Callable[[ContainerRequest, ContainerFacts], ContainerFacts]


def fired(report: VerifyReport, check_id: str) -> str:
    """The findings of ``check_id``, which must have failed, as one string."""
    assert check_id in report.failed_ids, f"{check_id} did not fire; failed: {report.failed_ids}"
    return " ".join(next(result for result in report.results if result.id == check_id).findings)


def checked(report: VerifyReport, check_id: str) -> str:
    return next(result for result in report.results if result.id == check_id).checked


# ---------------------------------------------------------------------------
# Broken while the run runs: the runtime reports it, the runner records it
# ---------------------------------------------------------------------------


def for_attempt(
    engine: str,
    doc_id: str,
    change: Callable[[ContainerFacts], ContainerFacts],
    repetition: int = 0,
) -> FactsEdit:
    """A facts override that changes what the runtime reports for one attempt only."""

    def edit(request: ContainerRequest, facts: ContainerFacts) -> ContainerFacts:
        key = key_of(request)
        if (key.engine, key.doc_id, key.repetition) == (engine, doc_id, repetition):
            return change(facts)
        return facts

    return edit


def for_every_attempt(change: Callable[[ContainerFacts], ContainerFacts]) -> FactsEdit:
    return lambda _request, facts: change(facts)


def chained(*edits: FactsEdit) -> FactsEdit:
    """The facts overrides applied one after the other."""

    def edit(request: ContainerRequest, facts: ContainerFacts) -> ContainerFacts:
        for each in edits:
            facts = each(request, facts)
        return facts

    return edit


def replaced(**fields: Any) -> Callable[[ContainerFacts], ContainerFacts]:
    """Facts with ``fields`` replaced."""
    return lambda facts: dataclasses.replace(facts, **fields)


def mount_replaced(at: str, **fields: Any) -> Callable[[ContainerFacts], ContainerFacts]:
    """Facts with ``fields`` of the mount at destination ``at`` replaced."""

    def change(facts: ContainerFacts) -> ContainerFacts:
        mounts = tuple(
            dataclasses.replace(mount, **fields) if mount.destination == at else mount
            for mount in facts.mounts
        )
        return dataclasses.replace(facts, mounts=mounts)

    return change


def source_renamed(
    destination: str, old: str, new: str
) -> Callable[[ContainerFacts], ContainerFacts]:
    """Facts whose mount at ``destination`` has ``old`` replaced by ``new`` in its source."""

    def change(facts: ContainerFacts) -> ContainerFacts:
        (mount,) = [mount for mount in facts.mounts if mount.destination == destination]
        assert old in mount.source
        return mount_replaced(destination, source=mount.source.replace(old, new))(facts)

    return change


def mount_added(mount: MountFact) -> Callable[[ContainerFacts], ContainerFacts]:
    return lambda facts: dataclasses.replace(facts, mounts=(*facts.mounts, mount))


def make_run_reporting(root: Path, facts: FactsEdit, *, repetitions: int = 1) -> ScoredRun:
    """Execute, score and report a run whose runtime reports ``facts`` for its containers."""
    env = make_run_env(root, docs=DOCS, engines=ENGINES, repetitions=repetitions)
    outcome = env.execute(FakeRuntime(mixed_behavior, facts_override=facts))
    assert outcome.complete
    score_run(outcome.run_dir)
    report_run(outcome.run_dir)
    return ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=mixed_behavior)


# ---------------------------------------------------------------------------
# Broken after the fact
# ---------------------------------------------------------------------------


def evidence_of(run: ScoredRun, engine: str, doc_id: str, repetition: int = 0) -> Json:
    (record,) = [
        record
        for record in read_jsonl(run.layout.evidence)
        if is_attempt(record, engine, doc_id, repetition)
    ]
    return record


def edit_evidence(
    run: ScoredRun, engine: str, doc_id: str, edit: Callable[[Json], None], repetition: int = 0
) -> None:
    """Change the evidence record of one attempt in place."""

    def apply(records: list[Json]) -> list[Json]:
        targets = [record for record in records if is_attempt(record, engine, doc_id, repetition)]
        assert len(targets) == 1, f"expected one record of {engine}/{doc_id}, found {targets}"
        edit(targets[0])
        return records

    edit_jsonl(run.layout.evidence, apply)


def mount_at(record: Json, destination: str) -> Json:
    (mount,) = [mount for mount in record["mounts"] if mount["destination"] == destination]
    return mount


# ---------------------------------------------------------------------------
# Healthy variations: runs whose containers did nothing wrong
# ---------------------------------------------------------------------------


def moved(run: ScoredRun, name: str = "moved-run") -> ScoredRun:
    """The run directory renamed after the run: mount sources now name a place that is gone."""
    target = run.run_dir.with_name(name)
    run.run_dir.rename(target)
    return dataclasses.replace(run, layout=RunLayout(target))


def copied(run: ScoredRun, name: str = "copied-run") -> ScoredRun:
    """A copy of the run directory next to it; the original stays where the sources name it."""
    target = run.run_dir.with_name(name)
    shutil.copytree(run.run_dir, target, symlinks=True)
    return dataclasses.replace(run, layout=RunLayout(target))


def make_resumed_run(root: Path, *, move_before_resume: bool) -> ScoredRun:
    """A run interrupted by the runtime after three attempts and resumed, possibly elsewhere.

    Moved before it resumed, the first attempts mounted directories under one
    path and the others under another.
    """
    env = make_run_env(root, docs=DOCS, engines=ENGINES)
    calls = 0

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        nonlocal calls
        calls += 1
        return runtime_failure() if calls == 4 else mixed_behavior(request)

    first = env.runs_root / "first"
    with pytest.raises(RunError):
        env.execute(FakeRuntime(interrupted), run_dir=first)
    run_dir = first
    if move_before_resume:
        run_dir = env.runs_root / "second"
        first.rename(run_dir)
    outcome = env.execute(FakeRuntime(mixed_behavior), run_dir=run_dir)
    assert (outcome.executed, outcome.skipped, outcome.complete) == (9, 3, True)
    score_run(run_dir)
    report_run(run_dir)
    return ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=mixed_behavior)


# ---------------------------------------------------------------------------
# Damaged files
# ---------------------------------------------------------------------------


def remove(path: Path) -> None:
    path.unlink()


def make_directory(path: Path) -> None:
    path.unlink()
    (path / "inside").mkdir(parents=True)


def fill_with_garbage(path: Path) -> None:
    """Content that parses as nothing the harness writes, with the sentinel in every value."""
    if path.suffix == ".jsonl":
        path.write_text(f'{{"run_id": "{SENTINEL}", "{SENTINEL}": 1}}\n', encoding="utf-8")
    else:
        path.write_text(f"{SENTINEL}: [{SENTINEL}, {{{SENTINEL}: 0}}]\n", encoding="utf-8")


DAMAGES: dict[str, Callable[[Path], None]] = {
    "missing": remove,
    "directory": make_directory,
    "garbage": fill_with_garbage,
}
