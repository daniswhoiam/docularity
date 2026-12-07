"""Write ``docs/rules.md`` and ``docs/decisions/README.md`` from ``docs/rules.yaml`` (Q130).

Run from the repository root after changing the index::

    .venv/bin/python tests/rules/write_rules_index.py

The pages are written from the index alone, the same bytes every time. Then every check of
``tests/rules/test_rules_index.py`` runs on the index, and each problem is printed; the exit
status is 1 if there is any. Nothing here is part of the test suite.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]

from docularity.adapters.limits import OUTPUT_LIMITS  # noqa: E402
from docularity.scoring.registry import SCORERS  # noqa: E402
from support.rules_index import (  # noqa: E402
    RulesIndexError,
    coverage_problems,
    load_index,
    pointer_problems,
    record_problems,
    write_pages,
)


def main() -> int:
    try:
        index = load_index(ROOT)
        changed = write_pages(ROOT)
    except RulesIndexError as exc:
        print(f"not written: {exc}", file=sys.stderr)
        return 1
    for page in changed:
        print(f"wrote {page}")
    problems = [
        *pointer_problems(index, ROOT),
        *coverage_problems(
            index,
            metrics=SCORERS,
            limits=[limit.name for limit in OUTPUT_LIMITS],
            root=ROOT,
        ),
        *record_problems(index, ROOT),
    ]
    for problem in problems:
        print(problem, file=sys.stderr)
    print(
        f"{len(index.rules)} rules, {len(index.records)} decision records, {len(problems)} problems"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
