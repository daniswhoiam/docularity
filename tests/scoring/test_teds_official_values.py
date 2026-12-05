"""Layer 1 of ``teds`` against the values the official TEDS code published (ADR 0039).

PubTabNet's demo notebook (github.com/ibm-aur-nlp/PubTabNet at 8ffde90, ``src/demo.ipynb``)
keeps its output: the TEDS of 20 sample pairs and of one example pair. Each pair is read
here the way the official code reads HTML (:mod:`support.pubtabnet_samples`) and scored
by docularity's engine (:mod:`docularity.scoring.teds_core`); the values must agree to
1e-9. The sample files are not committed; ``tests/scoring/fetch_pubtabnet_samples.py``
puts them into a git-ignored cache.
"""

from __future__ import annotations

import pytest

from docularity.scoring.teds_core import CELL, TedsNode, size
from support.pubtabnet_samples import (
    CACHE,
    PUBLISHED,
    PUBLISHED_SINGLE,
    Samples,
    load_samples,
    missing_files,
    official_tree,
    official_value,
)

TOLERANCE = 1e-9

_MISSING = missing_files()
pytestmark = pytest.mark.skipif(
    bool(_MISSING),
    reason=(
        f"PubTabNet's sample files are not in {CACHE} ({', '.join(_MISSING)}); they are not "
        "committed (PubMed Central content under mixed terms). Run "
        "tests/scoring/fetch_pubtabnet_samples.py to fetch them at the pinned commit."
    ),
)


@pytest.fixture(scope="module")
def samples() -> Samples:
    return load_samples()


def test_the_samples_are_the_published_pairs(samples: Samples) -> None:
    assert set(samples.truths) == set(PUBLISHED)
    assert set(samples.predictions) == set(PUBLISHED)


@pytest.mark.parametrize("name", sorted(PUBLISHED))
def test_a_published_value_is_reproduced(samples: Samples, name: str) -> None:
    value = official_value(samples.predictions[name], samples.truths[name])
    assert value == pytest.approx(PUBLISHED[name], abs=TOLERANCE)


def test_the_single_example_is_reproduced(samples: Samples) -> None:
    prediction, truth = samples.single
    assert official_value(prediction, truth) == pytest.approx(PUBLISHED_SINGLE, abs=TOLERANCE)


def test_the_count_includes_formatting_elements_that_are_not_nodes(samples: Samples) -> None:
    """The official divisor counts the ``b`` elements of the example's header cells, which
    are not nodes of its tree (they are tokens of the cells' content)."""
    prediction, _ = samples.single
    tree = official_tree(prediction)
    assert tree is not None
    # thead, tbody, 6 rows, 12 cells and 2 b elements.
    assert tree.elements == 22
    assert size(tree.root) - 1 == 20

    def cells(node: TedsNode) -> list[TedsNode]:
        found: list[TedsNode] = []
        stack = [node]
        while stack:
            current = stack.pop()
            if current.tag == CELL:
                found.append(current)
            stack.extend(current.children)
        return found

    assert any(item.content[:1] == ("<b>",) for item in cells(tree.root))
