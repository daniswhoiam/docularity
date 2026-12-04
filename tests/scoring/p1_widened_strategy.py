"""ADR 0028 P1 over the widened overlap strategy (slow, run by hand).

The suite runs :func:`support.overlap_trees.overlap_trees` without the shapes of versions 4.5
to 4.7: under Q118 (b), P1 is guaranteed for the suite's fixed property test, and everything
else is a named limit of ADR 0028 section 8. This script draws trees from the widened
strategy, renders each in a sample of the accepted forms, counts the pairs under each named
limit, and lists every (tree, form) pair that scores below 1.0 on a metric that applies
outside every named limit (:func:`support.overlap_trees.in_a_p1_limit`). Each such pair is minimised
(blocks, regions, notes and words are deleted while the pair still fails the same way) and
printed with its smallest tree.

Run from the repository root::

    .venv/bin/python tests/scoring/p1_widened_strategy.py [--examples 300] [--forms 12]
        [--restricted]

The run is repeatable: Hypothesis draws derandomized (``derandomize=True``, no database), and
the forms are sampled with ``random.Random(7)``. Exit status 1 while any pair fails outside every
named limit.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]

from hypothesis import HealthCheck, Phase, given, settings  # noqa: E402

from docularity.corpus.tree import DocTree  # noqa: E402
from docularity.scoring.candidate import project_markdown  # noqa: E402
from docularity.scoring.reference import build_reference  # noqa: E402
from docularity.scoring.registry import SCORERS  # noqa: E402
from support.forms import Form, all_forms, render_form  # noqa: E402
from support.overlap_trees import in_a_p1_limit, overlap_trees  # noqa: E402

type Json = dict[str, Any]


def below_one(tree: DocTree, markdown: str) -> dict[str, float | None]:
    """The metrics that apply and score below 1.0 (as in ``test_allocation_p1``)."""
    reference = build_reference(tree)
    candidate = project_markdown(markdown)
    return {
        metric: value
        for metric, scorer in SCORERS.items()
        if scorer.applies(reference) and (value := scorer.score(reference, candidate).value) != 1.0
    }


def _fails(payload: Json, form: Form, signature: tuple[str, ...]) -> bool:
    try:
        tree = DocTree.model_validate(payload)
    except ValueError:
        return False
    if in_a_p1_limit(tree, form) is not None:
        return False
    low = below_one(tree, render_form(tree, form))
    return tuple(sorted(low)) == signature


def _references(node: object) -> set[str]:
    """The footnote ids a JSON tree fragment references."""
    text = json.dumps(node)
    found: set[str] = set()
    marker = '{"type": "footnote_ref", "id": "'
    start = text.find(marker)
    while start >= 0:
        start += len(marker)
        found.add(text[start : text.find('"', start)])
        start = text.find(marker, start)
    return found


def _candidates(payload: Json) -> list[Json]:
    """Smaller trees: one block, region, region paragraph or footnote fewer, or one word
    fewer in one text."""
    out: list[Json] = []
    for key in ("blocks", "regions", "footnotes"):
        for index in range(len(payload.get(key, []))):
            smaller = copy.deepcopy(payload)
            del smaller[key][index]
            if key == "footnotes":
                ident = payload["footnotes"][index]["id"]
                smaller = json.loads(
                    json.dumps(smaller).replace(
                        json.dumps({"type": "footnote_ref", "id": ident}) + ", ", ""
                    )
                )
            used = _references(smaller.get("blocks", []))
            smaller["footnotes"] = [n for n in smaller.get("footnotes", []) if n["id"] in used]
            out.append(smaller)
    for r, region in enumerate(payload.get("regions", [])):
        for b in range(len(region["blocks"])):
            if len(region["blocks"]) > 1:
                smaller = copy.deepcopy(payload)
                del smaller["regions"][r]["blocks"][b]
                out.append(smaller)
    text = json.dumps(payload, ensure_ascii=False)
    position = 0
    while True:
        start = text.find('"text": "', position)
        if start < 0:
            break
        start += len('"text": "')
        end = text.find('"', start)
        words = text[start:end].split(" ")
        if len(words) > 1:
            for w in range(len(words)):
                shorter = " ".join(words[:w] + words[w + 1 :])
                if shorter.strip():
                    out.append(json.loads(text[:start] + shorter + text[end:]))
        position = end + 1
    return out


def minimise(payload: Json, form: Form, signature: tuple[str, ...]) -> Json:
    current = payload
    progress = True
    while progress:
        progress = False
        for smaller in _candidates(current):
            if _fails(smaller, form, signature):
                current = smaller
                progress = True
                break
    return current


def main() -> int:
    parser = argparse.ArgumentParser(description="ADR 0028 P1 over the widened strategy")
    parser.add_argument("--examples", type=int, default=300)
    parser.add_argument("--forms", type=int, default=12)
    parser.add_argument("--restricted", action="store_true", help="the suite's strategy")
    args = parser.parse_args()

    forms = list(all_forms())
    rng = random.Random(7)
    trees: list[DocTree] = []

    @settings(
        max_examples=args.examples,
        derandomize=True,
        database=None,
        deadline=None,
        phases=(Phase.generate,),
        suppress_health_check=list(HealthCheck),  # pyright: ignore[reportArgumentType]
    )
    @given(overlap_trees(widened=not args.restricted))
    def collect(tree: DocTree) -> None:
        trees.append(tree)

    collect()
    excluded: Counter[str] = Counter()
    failures: list[tuple[str, Form, dict[str, float | None], Json]] = []
    pairs = 0
    for tree in trees:
        for form in rng.sample(forms, args.forms):
            pairs += 1
            name = in_a_p1_limit(tree, form)
            if name is not None:
                excluded[name] += 1
                continue
            low = below_one(tree, render_form(tree, form))
            if low:
                failures.append(
                    (form.name, form, low, tree.model_dump(mode="json", exclude_defaults=True))
                )
    print(f"{len(trees)} trees, {pairs} (tree, form) pairs")
    print("excluded by name: " + ", ".join(f"{k} {v}" for k, v in sorted(excluded.items())))
    print(f"under a named limit: {sum(excluded.values())}")
    print(f"failing outside every named limit: {len(failures)}")
    smallest: dict[str, tuple[int, str, Json]] = {}
    for form_name, form, low, payload in failures:
        signature = tuple(sorted(low))
        small = minimise(payload, form, signature)
        text = json.dumps(small, ensure_ascii=False)
        values = ", ".join(f"{m} {v:.4f}" if v is not None else m for m, v in sorted(low.items()))
        print(f"  {form_name}: {values}")
        print(f"    smallest: {text}")
        key = text
        if key not in smallest or len(text) < smallest[key][0]:
            smallest[key] = (len(text), form_name, small)
    print(f"distinct smallest trees: {len(smallest)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
