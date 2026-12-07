"""``docs/metrics.md`` says of each metric what the scorer registry registers.

The page's overview table names every metric's family, direction, best and worst value, what
one value is taken over, and scorer version. It is written by hand, so this test holds it to
:data:`docularity.scoring.registry.SCORERS`: a metric added, renamed, re-versioned or turned
round without the page fails here.
"""

from __future__ import annotations

from pathlib import Path

from docularity.scoring.registry import SCORERS

PAGE = Path(__file__).resolve().parents[2] / "docs" / "metrics.md"


def _overview() -> dict[str, dict[str, str]]:
    """The rows of the overview table, by metric."""
    lines = PAGE.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("| Metric | Family |"))
    header = [cell.strip() for cell in lines[start].strip("|").split("|")]
    rows: dict[str, dict[str, str]] = {}
    for line in lines[start + 2 :]:
        if not line.startswith("|"):
            break
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        rows[cells[0].strip("`")] = dict(zip(header, cells, strict=True))
    return rows


def test_the_overview_lists_exactly_the_registered_metrics_in_their_order() -> None:
    assert tuple(_overview()) == tuple(SCORERS)


def test_the_overview_gives_each_metric_as_the_registry_does() -> None:
    for name, row in _overview().items():
        scorer = SCORERS[name]
        # "docularity, secondary" for teds_policy: the family comes first.
        assert row["Family"].split(",")[0] == scorer.family.value, name
        assert row["Direction"] == scorer.direction.value, name
        assert row["Best / worst"] == f"{scorer.best:g} / {scorer.worst:g}", name
        assert row["One value per"] == ("reference table" if scorer.per_table else "document"), name
        assert row["Version"] == scorer.version, name
