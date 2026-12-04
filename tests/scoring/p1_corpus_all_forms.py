"""ADR 0028 P1 over the whole corpus in every accepted form (slow, run by hand).

The suite runs each corpus tree in a rotating subset of the forms
(``test_allocation_p1.py``). This script runs every form on every tree and reports each
(tree, form) pair that scores below 1.0 on a metric that applies, grouped by the named limit of
ADR 0028 section 8 that explains it (:func:`support.overlap_trees.in_a_p1_limit`), or as
unexplained. Forms that give the same rendering of a tree are scored once and counted for
each form.

Run from the repository root::

    .venv/bin/python tests/scoring/p1_corpus_all_forms.py [--size 200] [--seed 2026]

The trees are those of the corpus generator (``build_tree``) with the corpus's seed and
size; no producer runs. Exit status 1 if any failure is unexplained.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]

from docularity.corpus.generator import CATEGORY_ORDER, build_tree, plan_corpus  # noqa: E402
from docularity.scoring.candidate import project_markdown  # noqa: E402
from docularity.scoring.reference import build_reference  # noqa: E402
from docularity.scoring.registry import SCORERS  # noqa: E402
from support.forms import all_forms, render_form  # noqa: E402
from support.overlap_trees import in_a_p1_limit  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="ADR 0028 P1 over the whole corpus")
    parser.add_argument("--size", type=int, default=200)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    forms = tuple(all_forms())
    groups: dict[str, list[str]] = defaultdict(list)
    pairs = renderings = clean = 0
    for planned in plan_corpus(args.size, CATEGORY_ORDER):
        tree, _ = build_tree(args.seed, planned.category, planned.index)
        reference = build_reference(tree)
        name = f"{planned.category}-{planned.index:03d}"
        scored: dict[str, dict[str, float | None]] = {}
        for form in forms:
            pairs += 1
            markdown = render_form(tree, form)
            low = scored.get(markdown)
            if low is None:
                renderings += 1
                candidate = project_markdown(markdown)
                low = {}
                for metric, scorer in SCORERS.items():
                    if scorer.applies(reference):
                        value = scorer.score(reference, candidate).value
                        if value != 1.0:
                            low[metric] = value
                scored[markdown] = low
            if not low:
                clean += 1
                continue
            reason = in_a_p1_limit(tree, form) or "unexplained"
            values = ", ".join(
                f"{m} {v:.4f}" if v is not None else f"{m} none" for m, v in sorted(low.items())
            )
            groups[reason].append(f"{name} {form.name}: {values}")
    print(
        f"{args.size} trees x {len(forms)} forms = {pairs} (tree, form) pairs, "
        f"{renderings} distinct renderings; {clean} pairs score 1.0 on every metric that applies"
    )
    for reason in sorted(groups):
        print(f"{reason}: {len(groups[reason])}")
        for line in groups[reason]:
            print(f"  {line}")
    if not groups:
        print("every pair scores 1.0 on every metric that applies")
    return 1 if groups.get("unexplained") else 0


if __name__ == "__main__":
    raise SystemExit(main())
