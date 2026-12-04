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

from docularity.canonical import sha256_file
from support.checkouts import make_checkout, needs_git
from support.golden import freeze
from support.golden_outcomes import build_outcomes_run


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
