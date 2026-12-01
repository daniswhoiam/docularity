"""Run reviewer-written fixtures that are not yet agreed, and list the cases not met.

These files are kept apart from ``tests/fixtures/scorers/`` (which ``docularity
verify`` and the fixture test run) until each case is agreed or decided. Run them
with the scorers of whichever checkout the interpreter imports::

    .venv/bin/python tests/fixtures/scorer-review/run_review_fixtures.py wp1/text_f1

The exit status is 1 if any expectation is not met.
"""

from __future__ import annotations

import sys
from pathlib import Path

import docularity
from docularity.scoring.fixtures import load_fixture, run_fixture

HERE = Path(__file__).parent


def main(arguments: list[str]) -> int:
    roots = [HERE / argument for argument in arguments] or [HERE]
    print(f"scorers from {Path(docularity.__file__).parent}")
    total = 0
    not_met: list[str] = []
    for root in roots:
        for path in sorted(root.rglob("*.yaml")):
            fixture = load_fixture(path, path.parent)
            for result in run_fixture(fixture):
                total += 1
                if not result.passed:
                    not_met.append(f"{path.relative_to(HERE)}: {result.case} [{result.metric}]")
    for line in not_met:
        print(f"  not met  {line}")
    print(f"{total} expectations, {total - len(not_met)} met, {len(not_met)} not met")
    return 1 if not_met else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
