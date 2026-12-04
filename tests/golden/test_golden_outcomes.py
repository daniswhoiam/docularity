"""The small golden run of every outcome (audit finding G3; ADR 0033).

The S1 golden run has no failure, no ``unscorable`` output and one repetition, so re-scoring
it cannot show a regression in how failures are scored or counted. ``golden/outcomes`` can:
it is built from :mod:`support.golden_outcomes` by ``tests/golden/build_golden_outcomes.py``
and committed with its archive, and the golden test runs on it in every checkout
(``tests/golden/test_golden_run.py``).
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

import docularity.report.build as report_build
from docularity.canonical import sha256_file
from docularity.scoring.aggregate import EngineAggregate, GroupAggregate, aggregate
from support.checkouts import make_checkout, needs_git
from support.golden import REPOSITORY, Compared, Refused, freeze, load_golden, reproduce_golden
from support.golden_outcomes import build_outcomes_run, write_adapters

GOLDEN_OUTCOMES = REPOSITORY / "golden" / "outcomes"


def snapshot(root: Path) -> dict[str, str]:
    return {path.name: sha256_file(path) for path in sorted(root.iterdir()) if path.is_file()}


@needs_git
def test_building_the_run_of_every_outcome_twice_gives_the_same_bytes(tmp_path: Path) -> None:
    """From one checkout into one work directory: nothing depends on chance or the clock."""
    repo = make_checkout(tmp_path / "repo")
    first = build_outcomes_run(tmp_path / "build", repo=repo)
    freeze(first.run_dir, tmp_path / "first", adapters_dir=first.env.adapters_dir)
    shutil.rmtree(tmp_path / "build")
    second = build_outcomes_run(tmp_path / "build", repo=repo)
    freeze(second.run_dir, tmp_path / "second", adapters_dir=second.env.adapters_dir)
    assert snapshot(tmp_path / "first") == snapshot(tmp_path / "second")


def successes_only(group: GroupAggregate) -> GroupAggregate:
    """The group as a report that leaves failed attempts out of its means and counts shows it."""
    succeeded = group.n_attempts - group.n_failed - group.n_unscorable
    scale = group.n_attempts / succeeded if succeeded else 1.0
    metrics = {
        name: metric
        if metric.mean is None
        else metric.model_copy(update={"mean": min(1.0, metric.mean * scale)})
        for name, metric in group.metrics.items()
    }
    return group.model_copy(update={"metrics": metrics, "n_failed": 0, "failure_rate": 0.0})


def failures_left_out(*args: Any, **kwargs: Any) -> tuple[EngineAggregate, ...]:
    """The report step's aggregation with a regression in how failures are counted."""
    return tuple(
        item.model_copy(
            update={
                "overall": successes_only(item.overall),
                "by_category": {k: successes_only(g) for k, g in item.by_category.items()},
                "by_producer": {k: successes_only(g) for k, g in item.by_producer.items()},
            }
        )
        for item in aggregate(*args, **kwargs)
    )


def test_a_regression_in_counting_failures_fails_the_golden_run_of_every_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Written from audit finding G3: the report step leaves failed attempts out of its
    failure counts and means, as a code change would. The S1 golden run, all of whose
    attempts are ``ok``, reproduces under it (the audit showed that); this one does not."""
    golden = load_golden(GOLDEN_OUTCOMES)
    adapters = write_adapters(tmp_path / "adapters")
    control = reproduce_golden(
        golden, tmp_path / "control", adapters_dir=adapters, require_archive=True
    )
    assert isinstance(control, Compared)
    assert control.differences == {}

    monkeypatch.setattr(report_build, "aggregate", failures_left_out)
    outcome = reproduce_golden(
        golden, tmp_path / "regressed", adapters_dir=adapters, require_archive=True
    )
    assert isinstance(outcome, Refused)
    assert "V9 (" in outcome.message
    assert "report.json first at line" in outcome.message
