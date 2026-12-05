"""Layer 1 of ``teds`` and ``teds_s`` against the official code's own values (ADR 0039).

Two sets, both from WP1 (``tests/reference/official/``, see its README):

* the 52 pairs of ``pairs.json`` with the TEDS and TEDS-S the official code returned in the
  reference image (``official_values.json``), the surprising ones included: a ``th``'s text
  is never read, sections and formatting elements are nodes or tokens and count in the
  divisor, and the divisor leaves out the table node;
* PubTabNet's 20 sample pairs and the pair of its demo notebook, against the scores the
  notebook published and the TEDS-S the image returned (``pubtabnet_samples.json``). Their
  tables are not committed; ``tests/reference/official/fetch_samples.py`` puts them into a
  git-ignored cache, and these tests are skipped while it is empty.

Each pair is read the way the official code reads HTML (:mod:`support.official_teds`) and
scored by docularity's engine (:mod:`docularity.scoring.teds_core`). Values must agree to
1e-9; the summation order of the distance may differ from APTED's in the last bit.
"""

from __future__ import annotations

from functools import cache

import pytest

from docularity.scoring.teds_core import TedsTree, teds
from reference.official import fetch_samples
from support.official_teds import (
    OfficialPair,
    official_pairs,
    official_tree,
    official_value,
    sample_markup,
    sample_scores,
)

TOLERANCE = 1e-9

PAIRS = official_pairs()
SAMPLES = sample_scores()
_MISSING = fetch_samples.problems()
needs_samples = pytest.mark.skipif(
    bool(_MISSING),
    reason=(
        "PubTabNet's sample files are not in the cache ("
        + "; ".join(_MISSING)
        + "). They are not committed (PubMed Central content under mixed terms); run "
        "tests/reference/official/fetch_samples.py to fetch them at the pinned commit."
    ),
)


@cache
def _markup() -> dict[str, tuple[str, str]]:
    return sample_markup(fetch_samples.CACHE)


def _expected(record: dict[str, object]) -> float | None:
    """The official value, or None where the official code raised."""
    if "raised" in record:
        return None
    value = record["value"]
    assert isinstance(value, float)
    return value


@pytest.mark.parametrize("pair", PAIRS, ids=[pair.id for pair in PAIRS])
@pytest.mark.parametrize("structure", [False, True], ids=["teds", "teds_s"])
def test_an_official_value_is_reproduced(pair: OfficialPair, structure: bool) -> None:
    expected = _expected(pair.teds_s if structure else pair.teds)
    got = official_value(pair.pred, pair.true, structure=structure)
    if expected is None:
        # The official code divides by zero (empty-table-both); the engine's own answer for
        # two tables without any element below them is 1 (ADR 0039).
        assert pair.id == "empty-table-both"
        assert got == 1.0
        return
    assert got == pytest.approx(expected, abs=TOLERANCE)


def test_every_pair_is_compared() -> None:
    assert len(PAIRS) == 52
    raised = [pair.id for pair in PAIRS if "raised" in pair.teds or "raised" in pair.teds_s]
    assert raised == ["empty-table-both"]


def _pair(name: str) -> OfficialPair:
    return next(pair for pair in PAIRS if pair.id == name)


def _tree(markup: str) -> TedsTree:
    tree = official_tree(markup)
    assert tree is not None
    return tree


def test_the_divisor_leaves_out_the_table_and_counts_what_is_not_a_node() -> None:
    # single-cell-text-differs: tr and td below the table, 2, so 1 - 1/2.
    single = _pair("single-cell-text-differs")
    assert _tree(single.true).elements == 2
    # bold-pred-only: the b element counts (13), although it is two tokens of a cell's
    # content and not a node.
    bold = _pair("bold-pred-only")
    predicted, true = _tree(bold.pred), _tree(bold.true)
    assert (predicted.elements, true.elements) == (13, 12)
    assert teds(predicted, true) == pytest.approx(1 - (2 / 7) / 13, abs=1e-15)


def test_the_text_of_a_th_is_never_read() -> None:
    pair = _pair("th-text-differs")
    assert official_value(pair.pred, pair.true) == 1.0


@needs_samples
def test_the_cache_holds_every_published_pair() -> None:
    assert set(_markup()) == set(SAMPLES)


@needs_samples
@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_a_published_sample_value_is_reproduced(name: str) -> None:
    prediction, truth = _markup()[name]
    scores = SAMPLES[name]
    got = official_value(prediction, truth)
    assert got == pytest.approx(scores.notebook, abs=TOLERANCE)
    assert got == pytest.approx(scores.teds, abs=TOLERANCE)
    assert official_value(prediction, truth, structure=True) == pytest.approx(
        scores.teds_s, abs=TOLERANCE
    )
