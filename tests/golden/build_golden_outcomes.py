"""Build the small run of every outcome and freeze it as ``golden/outcomes`` (WP9; ADR 0033).

Run from the repository root, from a checkout without uncommitted changes (the receipt pins
the harness to its commit, and V9 refuses a dirty one)::

    .venv/bin/python tests/golden/build_golden_outcomes.py [--work <dir>] [--out golden/outcomes]

The run (:mod:`support.golden_outcomes`) is generated, executed on pretend containers with a
fixed clock, scored, reported and verified with all twelve checks in the work directory
(default: ``docularity-golden-outcomes`` in the system's temporary directory, emptied first).
Then the golden directory is replaced: the files a golden directory holds are removed from it
and the run is frozen there, with every check that needs no container run once more.

Commit every file of the golden directory, ``outputs.tar`` too: it is a few hundred
kilobytes, and the golden test requires it. Built twice from one commit into one work
directory, the run gives the same bytes; the work directory's path enters them (the run
token, the container names and the mount sources of ``evidence.jsonl``), so build into the
default one.

Nothing here is part of the test suite.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]

from docularity.runner.host import harness_version  # noqa: E402
from support.golden import ARCHIVE, COMMITTED, GoldenError, freeze  # noqa: E402
from support.golden_outcomes import build_outcomes_run  # noqa: E402

DEFAULT_WORK = Path(tempfile.gettempdir()) / "docularity-golden-outcomes"
DEFAULT_OUT = ROOT / "golden" / "outcomes"


def remove_golden(directory: Path) -> None:
    """Remove the files a golden directory holds, and the directory if that empties it."""
    for name in (*COMMITTED, ARCHIVE):
        (directory / name).unlink(missing_ok=True)
    if directory.is_dir() and not any(directory.iterdir()):
        directory.rmdir()


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build and freeze golden/outcomes (ADR 0033)")
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK, help="where to build the run")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="the golden directory")
    options = parser.parse_args(arguments)

    harness = harness_version(ROOT)
    if harness.git_sha is None or harness.dirty is not False:
        print(
            f"not built: {ROOT} must be a checkout without uncommitted changes, so that the "
            "receipt pins the harness to a commit",
            file=sys.stderr,
        )
        return 1
    shutil.rmtree(options.work, ignore_errors=True)
    try:
        run = build_outcomes_run(options.work, repo=ROOT)
    except RuntimeError as exc:
        print(f"not built: {exc}", file=sys.stderr)
        return 1
    remove_golden(options.out)
    try:
        frozen = freeze(run.run_dir, options.out, adapters_dir=run.env.adapters_dir)
    except GoldenError as exc:
        print(f"not frozen: {exc}", file=sys.stderr)
        return 1
    print(f"built in {options.work} at commit {harness.git_sha}")
    print(f"frozen into {frozen.root}")
    print(f"  {frozen.members} stored output(s) in {frozen.root / ARCHIVE}")
    print(f"  {frozen.archive_bytes} bytes, sha256 {frozen.archive_sha256}")
    print(f"commit every file of {frozen.root}, {ARCHIVE} included")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
