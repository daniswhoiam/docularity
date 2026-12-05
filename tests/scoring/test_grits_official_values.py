"""The GriTS engine against the official code's own values (S1.5 WP1 and WP4; ADR 0040).

``tests/reference/official/`` holds 52 table pairs and what the official ``grits_from_html``
(github.com/microsoft/table-transformer at 16d124f) returned for each, run in a container by
WP1. Every pair for which it returned is read here by ``support.grits_official`` (the
official reading of an HTML table) and scored by docularity's engine; all eight numbers must
agree to 1e-9.

On five pairs the official code raises. There the values are docularity's own, read as
docularity reads an output table (:mod:`docularity.scoring.grits_tables`), and the test says
what they are.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from docularity.scoring.candidate import project_markdown
from docularity.scoring.grits import GritsResult, grits, grits_con, grits_top
from docularity.scoring.grits_tables import (
    EMPTY,
    OutputGrids,
    TableGrids,
    closest_reading_similarity,
    content_grits,
    output_grids,
    topology_grits,
)
from support.grits_official import official_grids

OFFICIAL = Path(__file__).resolve().parents[1] / "reference" / "official"
TOLERANCE = 1e-9


def _load() -> tuple[dict[str, dict[str, str]], dict[str, dict[str, Any]]]:
    pairs = json.loads((OFFICIAL / "pairs.json").read_text(encoding="utf-8"))
    values = json.loads((OFFICIAL / "official_values.json").read_text(encoding="utf-8"))
    tables = {
        cast("str", pair["id"]): cast("dict[str, str]", pair["grits"])
        for pair in cast("list[dict[str, Any]]", pairs["pairs"])
    }
    results = {
        cast("str", entry["id"]): cast("dict[str, Any]", entry["grits"])
        for entry in cast("list[dict[str, Any]]", values["values"])
    }
    return tables, results


TABLES, RESULTS = _load()
RETURNED = sorted(key for key, result in RESULTS.items() if "value" in result)
RAISED = sorted(key for key, result in RESULTS.items() if "value" not in result)


def test_the_fixtures_are_all_there() -> None:
    assert len(TABLES) == len(RESULTS) == 52
    assert (len(RETURNED), len(RAISED)) == (47, 5)


def _numbers(result: GritsResult) -> tuple[float, float, float, float]:
    return (result.f, result.precision, result.recall, result.upper_bound)


@pytest.mark.parametrize("pair", RETURNED)
def test_the_engine_gives_the_official_values(pair: str) -> None:
    true_content, true_topology = official_grids(TABLES[pair]["true"])
    pred_content, pred_topology = official_grids(TABLES[pair]["pred"])
    official = cast("dict[str, float]", RESULTS[pair]["value"])
    for variant, result in (
        ("top", grits_top(true_topology, pred_topology)),
        ("con", grits_con(true_content, pred_content)),
    ):
        expected = (
            official[f"grits_{variant}"],
            official[f"grits_precision_{variant}"],
            official[f"grits_recall_{variant}"],
            official[f"grits_{variant}_upper_bound"],
        )
        for got, wanted in zip(_numbers(result), expected, strict=True):
            assert got == pytest.approx(wanted, abs=TOLERANCE), (variant, _numbers(result))


@pytest.mark.parametrize("pair", RETURNED)
def test_one_reading_per_cell_gives_the_official_values_bit_for_bit(pair: str) -> None:
    """GriTS-Con as docularity's reading computes it (S15-Q14): an output cell carries its
    readings and a pair scores the highest similarity over them. With a single reading per
    cell, as wherever markers are not free, every official number comes out exactly."""
    true_content, _ = official_grids(TABLES[pair]["true"])
    pred_content, _ = official_grids(TABLES[pair]["pred"])
    readings = [[(text,) for text in row] for row in pred_content]
    result = grits(true_content, readings, closest_reading_similarity)
    official = cast("dict[str, float]", RESULTS[pair]["value"])
    assert _numbers(result) == (
        official["grits_con"],
        official["grits_precision_con"],
        official["grits_recall_con"],
        official["grits_con_upper_bound"],
    )


@pytest.mark.parametrize("pair", RAISED)
def test_the_official_reading_refuses_what_the_official_code_fails_on(pair: str) -> None:
    # In all five the reference is well formed and the prediction is what fails.
    official_grids(TABLES[pair]["true"])
    with pytest.raises(ValueError, match=r"no cell covers|not strict XML"):
        official_grids(TABLES[pair]["pred"])


def _as_output(html: str) -> OutputGrids:
    """A table string read as docularity reads an output table; no table is EMPTY."""
    tables = project_markdown(html).tables
    assert len(tables) <= 1
    return output_grids(tables[0], markers_possible=False) if tables else EMPTY


def _as_reference(html: str) -> TableGrids:
    """The same reading, as the reference side of a pair (every cell's whole text)."""
    output = _as_output(html)
    return TableGrids(content=output.content, topology=output.topology)


#: Docularity's own values where the official code raises: (F, precision, recall, bound) for
#: GriTS-Con, then for GriTS-Top. Derived by hand:
#: * ragged-row: the last row is one cell short; the position is an empty cell without spans.
#:   Content 8 of 9 on both sides; topology unchanged.
#: * rowspan-past-last-row: rowspan="3" in a table of two rows is cut where the table ends,
#:   as a browser draws it, so the prediction is the reference.
#: * empty-row-middle: a row without cells is a row of three empty positions. Content: the
#:   three reference rows align with the other three (9), P = 9/12, R = 1, F = 6/7; topology
#:   the same (every box a unit box).
#: * empty-prediction-string: no table, so the reference table is scored against an empty
#:   grid, as a table without a partner is: F 0, precision 1, recall 0.
#: * pred-not-well-formed-xml: an HTML parser reads "New<br>York" as a browser does, and the
#:   line break is a space: the prediction is the reference.
OURS: dict[str, tuple[tuple[float, float, float, float], tuple[float, float, float, float]]] = {
    "ragged-row": ((8 / 9, 8 / 9, 8 / 9, 8 / 9), (1.0, 1.0, 1.0, 1.0)),
    "rowspan-past-last-row": ((1.0, 1.0, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0)),
    "empty-row-middle": ((6 / 7, 3 / 4, 1.0, 6 / 7), (6 / 7, 3 / 4, 1.0, 6 / 7)),
    "empty-prediction-string": ((0.0, 1.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0)),
    "pred-not-well-formed-xml": ((1.0, 1.0, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0)),
}


def test_docularity_has_a_value_of_its_own_wherever_the_official_code_raises() -> None:
    assert sorted(OURS) == RAISED


@pytest.mark.parametrize("pair", RAISED)
def test_docularitys_own_values_where_the_official_code_raises(pair: str) -> None:
    reference = _as_reference(TABLES[pair]["true"])
    output = _as_output(TABLES[pair]["pred"])
    content, topology = OURS[pair]
    for result, expected in (
        (content_grits(reference, output), content),
        (topology_grits(reference, output), topology),
    ):
        assert _numbers(result) == pytest.approx(expected, abs=1e-12)
