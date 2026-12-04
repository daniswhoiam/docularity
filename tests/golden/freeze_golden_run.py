"""Freeze a scored, reported and verified run as a golden run (WP9; ADR 0033).

Run from the repository root::

    .venv/bin/python tests/golden/freeze_golden_run.py runs/<run_id> golden/<name> \\
        [--corpus corpus/corpus.json]

The run directory is only read. It must load with its pins (``--corpus`` points at the corpus
manifest when ``run.json`` no longer leads to it), its files must agree among themselves,
``verify.json`` must say every check passed, and it must have been scored and reported with
the versions this harness has. The golden directory must be absent or empty.

It receives byte copies of the run's files, the corpus manifest (``corpus.json``), the engine
outputs as one deterministic archive (``outputs.tar``) and the archive's SHA-256
(``outputs.tar.sha256``). Commit everything but ``outputs.tar``: git ignores it, and it stays
where it is, where the golden test looks for it (decision D7). Then run the golden test::

    .venv/bin/python -m pytest tests/golden/test_golden_run.py

Nothing here is part of the test suite.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]

from support.golden import ARCHIVE, GoldenError, freeze  # noqa: E402


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Freeze a run as a golden run (ADR 0033)")
    parser.add_argument("run_dir", type=Path, help="a scored, reported and verified run")
    parser.add_argument("golden_dir", type=Path, help="where to freeze it, absent or empty")
    parser.add_argument(
        "--corpus",
        type=Path,
        default=None,
        help="the corpus manifest, if run.json does not lead to it",
    )
    options = parser.parse_args(arguments)
    try:
        frozen = freeze(options.run_dir, options.golden_dir, corpus_manifest=options.corpus)
    except GoldenError as exc:
        print(f"not frozen: {exc}", file=sys.stderr)
        return 1
    print(f"frozen into {frozen.root}")
    print(f"  {frozen.members} stored output(s) in {frozen.root / ARCHIVE}")
    print(f"  {frozen.archive_bytes} bytes, sha256 {frozen.archive_sha256}")
    print(f"commit {frozen.root} without {ARCHIVE} (git ignores it); keep the archive in place")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
