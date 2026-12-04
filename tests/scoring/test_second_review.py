"""Regressions from the second adversarial review of the scorers (version 1.1.0).

One test (or a few) per finding, built from the reviewers' reproduction cases.
Cost tests compare two sizes and bound the ratio, so that quadratic behaviour
fails them on any machine, and bound the absolute time generously.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from docularity.adapters.limits import MAX_NESTING_WORK
from docularity.corpus.tree import DocTree
from docularity.scoring import tables
from docularity.scoring.candidate import project_markdown
from docularity.scoring.html_dom import ProjectionError, parse_markdown
from docularity.scoring.metrics import text_f1
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import score_output

ALL = ["text_f1", "heading_f1", "table_cell_f1", "teds_policy"]


def text(value: str) -> dict[str, object]:
    return {"type": "text", "text": value}


def paragraph(value: str) -> dict[str, object]:
    return {"type": "paragraph", "inlines": [text(value)]}


def ref(identifier: str) -> dict[str, object]:
    return {"type": "footnote_ref", "id": identifier}


def note(identifier: str, value: str) -> dict[str, object]:
    return {"type": "footnote", "id": identifier, "blocks": [paragraph(value)]}


def cell(*inlines: dict[str, object], rowspan: int = 1, colspan: int = 1) -> dict[str, object]:
    return {"inlines": list(inlines), "rowspan": rowspan, "colspan": colspan, "is_header": False}


def tree(*blocks: dict[str, object], **parts: object) -> DocTree:
    return DocTree.model_validate({"schema_version": "1", "blocks": list(blocks), **parts})


def scores(document: DocTree, markdown: str, metrics: list[str] = ALL) -> dict[str, MetricScore]:
    return score_output(metrics, build_reference(document), project_markdown(markdown))


def values(document: DocTree, markdown: str, metrics: list[str] = ALL) -> dict[str, float | None]:
    return {name: result.value for name, result in scores(document, markdown, metrics).items()}


def perfect(document: DocTree, markdown: str) -> None:
    for name, result in scores(document, markdown).items():
        assert result.value in (None, 1.0), (name, markdown, result)


def seconds(work: Callable[[], object]) -> float:
    """The faster of two runs, to keep scheduling noise out of a ratio."""
    best = float("inf")
    for _ in range(2):
        started = time.process_time()
        work()
        best = min(best, time.process_time() - started)
    return best


def assert_linear(small: Callable[[], object], large: Callable[[], object], limit: float) -> None:
    """``large`` does twice the work of ``small``: linear cost doubles, quadratic quadruples."""
    first, second = seconds(small), seconds(large)
    assert second < limit, second
    assert second < 3.0 * max(first, 0.05), (first, second)


# ---------------------------------------------------------------------------
# 1. text-f1-quadratic-superscripts
# ---------------------------------------------------------------------------


def _quadratic_reference(*, header: bool) -> DocTree:
    regions = [{"type": "region", "kind": "header", "blocks": [paragraph("Muster GmbH")]}]
    return tree(
        paragraph("Kapitel eins, Fläche 10 m² und mehr."), regions=regions if header else []
    )


def _text_score(document: DocTree, markdown: str) -> Callable[[], object]:
    reference = build_reference(document).text
    candidate = project_markdown(markdown)
    return lambda: text_f1.score(reference, candidate.text)


def test_one_word_of_superscript_digits_costs_linear_time() -> None:
    document = _quadratic_reference(header=False)
    assert_linear(
        _text_score(document, "Kapitel" + "¹" * 6000 + "\n"),
        _text_score(document, "Kapitel" + "¹" * 12_000 + "\n"),
        limit=20.0,
    )


def test_words_with_six_superscript_runs_cost_linear_time() -> None:
    document = _quadratic_reference(header=False)
    junk = "¹²³⁴⁵⁶⁷⁸⁹¹²³⁴⁵⁶⁷⁸"
    assert_linear(
        _text_score(document, f"Kapitel{junk} " * 1000 + "\n"),
        _text_score(document, f"Kapitel{junk} " * 2000 + "\n"),
        limit=20.0,
    )


def test_units_with_superscripts_and_a_header_cost_linear_time() -> None:
    """100 KB of 'Fläche 10 m² ' against a reference with a page header."""
    document = _quadratic_reference(header=True)
    assert_linear(
        _text_score(document, "Fläche 10 m² " * 4000 + "\n"),
        _text_score(document, "Fläche 10 m² " * 8000 + "\n"),
        limit=20.0,
    )
    result = text_f1.score(
        build_reference(document).text, project_markdown("Fläche 10 m² " * 8000).text
    )
    assert result.counts["matched"] == 3  # "Fläche", "10" and "m²" once each


# ---------------------------------------------------------------------------
# 2. seven-markers-one-word
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("n_refs", [5, 6, 9])
def test_a_heading_with_many_markers_in_one_word_matches_its_rendering(n_refs: int) -> None:
    content: list[dict[str, object]] = [
        text("Anhang "),
        {"type": "link", "href": "#anhang-a", "inlines": [text("A")]},
        *(ref(f"f{index}") for index in range(n_refs)),
    ]
    footnotes = [note(f"f{index}", f"Note {index}.") for index in range(n_refs)]
    heading = tree(
        {"type": "heading", "level": 1, "inlines": content}, paragraph("Text."), footnotes=footnotes
    )
    perfect(heading, render_reference_markdown(heading))
    table = tree(
        {"type": "table", "rows": [{"cells": [cell(*content), cell(text("B"))]}]},
        footnotes=footnotes,
    )
    perfect(table, render_reference_markdown(table))


@pytest.mark.parametrize("formula", ["a²+b²+c²+d²+e²", "a²+b²+c²+d²+e²+f²+g²"])
def test_superscript_digits_next_to_a_marker_in_a_heading(formula: str) -> None:
    document = tree(
        {"type": "heading", "level": 1, "inlines": [text(f"Summe {formula}"), ref("n")]},
        paragraph("Text."),
        footnotes=[note("n", "Herleitung.")],
    )
    perfect(document, render_reference_markdown(document))


# ---------------------------------------------------------------------------
# 3. text-f1-local-search-reference
# ---------------------------------------------------------------------------


def test_superscript_content_next_to_real_markers_scores_one() -> None:
    document = tree(
        {
            "type": "table",
            "rows": [
                {"cells": [cell(text("2"), ref("f2")), cell(ref("f1"), ref("f0"))]},
                {"cells": [cell(), cell(text("³"))]},
            ],
        },
        footnotes=[note("f0", "⁹⁾²"), note("f1", "¹2"), note("f2", "X")],
    )
    perfect(document, render_reference_markdown(document))


# ---------------------------------------------------------------------------
# 4. closed-details-tail
# ---------------------------------------------------------------------------

REPORT = tree(
    {"type": "heading", "level": 1, "inlines": [text("Bericht")]},
    paragraph("Text."),
    {"type": "heading", "level": 2, "inlines": [text("Zahlen")]},
    paragraph("Mehr Worte hier."),
)


@pytest.mark.parametrize(
    ("hidden", "omitted"),
    [
        (
            "# Bericht\n\nText.\n\n## Zahlen\n\n"
            "<details><summary></summary>Mehr Worte hier.</details>\n",
            "# Bericht\n\nText.\n\n## Zahlen\n",
        ),
        (
            "# Bericht\n\nText.\n\n<h2><details><summary></summary>Zahlen</details></h2>\n\n"
            "<details><summary></summary>Mehr Worte hier.</details>\n",
            "# Bericht\n\nText.\n",
        ),
        (
            "# Bericht\n\nText.\n\n"
            "<div><video><h2>Zahlen</h2><p>Mehr Worte hier.</p></video></div>\n",
            "# Bericht\n\nText.\n",
        ),
        (
            "# Bericht\n\nText.\n\n"
            "<div><audio><h2>Zahlen</h2><p>Mehr Worte hier.</p></audio></div>\n",
            "# Bericht\n\nText.\n",
        ),
        (
            "# Bericht\n\nText.\n\n"
            '<div><object data="x.svg"><h2>Zahlen</h2><p>Mehr Worte hier.</p></object></div>\n',
            "# Bericht\n\nText.\n",
        ),
    ],
    ids=["after-summary", "heading-after-summary", "video", "audio", "object-with-data"],
)
def test_text_a_browser_does_not_show_scores_like_omitted_text(hidden: str, omitted: str) -> None:
    """Inside a ``div``, so that the parser keeps the content inside the element
    (in a paragraph, a browser's parser closes it before the heading)."""
    metrics = ["text_f1", "heading_f1"]
    assert values(REPORT, hidden, metrics) == values(REPORT, omitted, metrics)


def test_object_fallback_without_a_resource_is_shown() -> None:
    shown = (
        "# Bericht\n\nText.\n\n<div><object><h2>Zahlen</h2><p>Mehr Worte hier.</p></object></div>\n"
    )
    assert values(REPORT, shown, ["text_f1", "heading_f1"]) == {"text_f1": 1.0, "heading_f1": 1.0}


def test_the_text_before_and_after_the_summary_of_a_closed_details_is_hidden() -> None:
    collapsed = "<details>vor<summary>Mehr</summary>nach<p>versteckt</p>danach</details>"
    assert list(project_markdown(collapsed).text_tokens) == ["Mehr"]
    nested = "<details><summary>Kopf<b>fett</b>Ende</summary>weg</details>"
    assert list(project_markdown(nested).text_tokens) == ["KopffettEnde"]


# ---------------------------------------------------------------------------
# 5. marker-only-heading-inline-note
# ---------------------------------------------------------------------------


def test_a_note_written_inline_in_a_marker_only_heading_is_not_an_added_heading() -> None:
    document = tree(
        {"type": "heading", "level": 1, "inlines": [ref("n")]},
        {"type": "heading", "level": 2, "inlines": [text("Echt")]},
        paragraph("Text."),
        footnotes=[note("n", "Anm.")],
    )
    for markdown in (
        "# <sup>1</sup>\n\n## Echt\n\nText.\n\nAnm.\n",
        "# Anm.\n\n## Echt\n\nText.\n",
    ):
        result = scores(document, markdown, ["heading_f1"])["heading_f1"]
        assert (result.value, result.counts["output"], result.counts["left_out"]) == (1.0, 1, 1)


# ---------------------------------------------------------------------------
# 6. four-notes-inline
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("k", [3, 4, 7])
def test_one_note_inline_among_many_references(k: int) -> None:
    ids = [f"f{index}" for index in range(k)]
    document = tree(
        {"type": "heading", "level": 1, "inlines": [text("Ergebnisse"), *(ref(i) for i in ids)]},
        paragraph("Text."),
        footnotes=[note(i, f"Quelle {n}.") for n, i in enumerate(ids)],
    )
    markers = "".join(f"<sup>{n + 2}</sup>" for n in range(k - 1))
    others = "".join(f"Quelle {n}.\n\n" for n in range(1, k))
    for markdown in (
        f"# Ergebnisse<sup>1</sup>{markers}\n\nText.\n\nQuelle 0.\n\n{others}",
        f"# Ergebnisse Quelle 0.{markers}\n\nText.\n\n{others}",
    ):
        assert values(document, markdown, ["heading_f1", "text_f1"]) == {
            "heading_f1": 1.0,
            "text_f1": 1.0,
        }


# ---------------------------------------------------------------------------
# 7. depth-work-end-tags
# ---------------------------------------------------------------------------


def test_end_tags_at_great_depth_are_charged() -> None:
    """A megabyte of end tags at depth 500 is refused at the published budget; at depth 0
    it parses.

    The budget (``MAX_NESTING_WORK``) counts the elements open at each token, so the
    refusal comes after the same number of end tags however long the output is, and costs
    what the budget costs. That is held to the cost of a twentieth of the budget, measured
    here on the same input shape before and after: about twenty times as much, and less
    than thirty. A number of seconds instead (it was fifteen, with eleven needed on the
    machine it was set on) says as much about the processor as about the parser.
    """
    deep = "<span>" * 500

    def spent(end_tags: int) -> float:
        started = time.process_time()
        parse_markdown(deep + "</h1>" * end_tags + "\n")
        return time.process_time() - started

    sample = MAX_NESTING_WORK // 20 // 500
    before = spent(sample)
    n = (1_000_000 - len(deep)) // len("</h1>")
    started = time.process_time()
    with pytest.raises(ProjectionError, match="too many elements too deeply"):
        parse_markdown(deep + "</h1>" * n + "\n")
    refused = time.process_time() - started
    after = spent(sample)
    assert refused < 30.0 * max(before, after), (before, refused, after)
    parse_markdown("</h1>" * (1_000_000 // len("</h1>")) + "\n")


def test_parsing_at_moderate_depth_stays_linear() -> None:
    def deep(count: int) -> Callable[[], object]:
        markdown = "<div>" * 20 + "<p>Wort</p>" * count + "</div>" * 20
        return lambda: parse_markdown(markdown)

    assert_linear(deep(20_000), deep(40_000), limit=20.0)


# ---------------------------------------------------------------------------
# 8. ref-only-row
# ---------------------------------------------------------------------------

REF = ref("n1")
NOTES = [note("n1", "Note text.")]
REF_ROW = tree(
    {
        "type": "table",
        "rows": [
            {"cells": [cell(text("A")), cell(text("B"))]},
            {"cells": [cell(REF), cell()]},
            {"cells": [cell(text("C")), cell(text("D"))]},
        ],
    },
    footnotes=NOTES,
)
REF_COLUMN = tree(
    {
        "type": "table",
        "rows": [
            {"cells": [cell(REF), cell(text("A")), cell(text("B"))]},
            {"cells": [cell(), cell(text("C")), cell(text("D"))]},
        ],
    },
    footnotes=NOTES,
)


@pytest.mark.parametrize(
    "markdown",
    [
        render_reference_markdown(REF_ROW),
        "| A | B |\n|---|---|\n| <sup>1</sup> | |\n| C | D |\n\n1. Note text.\n",
        "| A | B |\n|---|---|\n| ¹ | |\n| C | D |\n\n1. Note text.\n",
        "| A | B |\n|---|---|\n| Note text. | |\n| C | D |\n",
        "| A | B |\n|---|---|\n|  | |\n| C | D |\n\nNote text.\n",
        "| A | B |\n|---|---|\n| C | D |\n\nNote text.\n",
    ],
    ids=["rendering", "sup", "superscript", "inline", "empty", "left-out"],
)
def test_a_row_holding_only_a_reference_may_be_shown_or_left_out(markdown: str) -> None:
    assert values(REF_ROW, markdown, ["table_cell_f1", "teds_policy"]) == {
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }


@pytest.mark.parametrize(
    "markdown",
    [
        render_reference_markdown(REF_COLUMN),
        "| <sup>1</sup> | A | B |\n|---|---|---|\n| | C | D |\n\n1. Note text.\n",
        "| Note text. | A | B |\n|---|---|---|\n| | C | D |\n",
        "|  | A | B |\n|---|---|---|\n| | C | D |\n\nNote text.\n",
        "| A | B |\n|---|---|\n| C | D |\n\nNote text.\n",
    ],
    ids=["rendering", "sup", "inline", "empty", "left-out"],
)
def test_a_column_holding_only_a_reference_may_be_shown_or_left_out(markdown: str) -> None:
    assert values(REF_COLUMN, markdown, ["table_cell_f1", "teds_policy"]) == {
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }


def test_a_reference_only_row_is_not_text_that_can_be_missed() -> None:
    reference = build_reference(REF_ROW).tables
    assert reference.n_cells == 4
    assert reference.tables[0].n_rows == 3


# ---------------------------------------------------------------------------
# 9. teds-readings-unfixed
# ---------------------------------------------------------------------------


def _marked_table(n_rows: int, markers: int) -> tuple[DocTree, str]:
    document = tree(
        {"type": "paragraph", "inlines": [text("Intro"), ref("n1")]},
        {
            "type": "table",
            "rows": [{"cells": [cell(text(f"w{r}x{c}")) for c in range(6)]} for r in range(n_rows)],
        },
        footnotes=[note("n1", "Note.")],
    )
    sup = "".join(f"<sup>{k}</sup>" for k in range(1, markers + 1))
    rows: list[str] = []
    for r in range(n_rows):
        cells = [f"w{r}x{c}{sup}" for c in range(6)]
        if r == 0:
            cells[0] = "different"
        rows.append("<tr>" + "".join(f"<td>{value}</td>" for value in cells) + "</tr>")
    return document, "Intro\n\n<table>\n" + "\n".join(rows) + "\n</table>\n"


def test_markers_in_every_cell_cost_a_small_constant() -> None:
    plain_tree, plain = _marked_table(40, 0)
    marked_tree, marked = _marked_table(40, 6)
    without = seconds(lambda: values(plain_tree, plain, ["teds_policy"]))
    with_markers = seconds(lambda: values(marked_tree, marked, ["teds_policy"]))
    assert with_markers < 5.0 * max(without, 0.05) + 1.0, (without, with_markers)
    assert values(marked_tree, marked, ["teds_policy"])["teds_policy"] == pytest.approx(1 - 1 / 281)
    small_tree, small = _marked_table(20, 6)
    assert_linear(
        lambda: values(small_tree, small, ["table_cell_f1"]),
        lambda: values(marked_tree, marked, ["table_cell_f1"]),
        limit=20.0,
    )


# ---------------------------------------------------------------------------
# 10. fits-truncation
# ---------------------------------------------------------------------------


def _pipe(rows: list[list[str]]) -> str:
    head = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    return "\n".join(head + ["| " + " | ".join(row) + " |" for row in rows[1:]]) + "\n"


def _html(rows: list[list[str]]) -> str:
    return (
        "<table>\n"
        + "\n".join(
            "<tr>" + "".join(f"<td>{value}</td>" for value in row) + "</tr>" for row in rows
        )
        + "\n</table>\n"
    )


def _cell_text(value: str, rowspan: int = 1, colspan: int = 1) -> dict[str, object]:
    return cell(*([text(value)] if value else []), rowspan=rowspan, colspan=colspan)


def test_mixed_forms_with_many_empty_rows_and_columns_score_one() -> None:
    first = tree(
        {
            "type": "table",
            "rows": [
                {"cells": [_cell_text("A", 3, 2), _cell_text("B", 3, 1)]},
                {"cells": []},
                {"cells": []},
                {"cells": [_cell_text("C", 1, 2), _cell_text("D")]},
            ],
        }
    )
    mixed = [["A", "", "B"], ["", "", ""], ["A", "A", "B"], ["C", "C", "D"]]
    strays = [mixed[0], ["", "", ""], *mixed[1:]]
    strays = [[row[0], "", "", "", "", *row[1:]] for row in strays]
    assert values(first, _pipe(strays), ["table_cell_f1", "teds_policy"]) == {
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }
    second = tree(
        {
            "type": "table",
            "rows": [{"cells": [_cell_text("a", 3, 2)]}, {"cells": []}, {"cells": []}],
        }
    )
    rows = [["a", "", ""], ["", "", ""], ["", "", ""], ["", "", ""], ["a", "", ""]]
    assert values(second, _html(rows), ["table_cell_f1", "teds_policy"]) == {
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }
    third = tree(
        {
            "type": "table",
            "rows": [{"cells": [_cell_text("a", 2, 4), _cell_text("a b", 2, 1)]}, {"cells": []}],
        }
    )
    rows = [["a", "", "", "", "a", "", "a b"], [""] * 7, ["a", "", "", "", "a", "", "a b"]]
    assert values(third, _html(rows), ["table_cell_f1", "teds_policy"]) == {
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }


# ---------------------------------------------------------------------------
# 11. fit-tie-teds
# ---------------------------------------------------------------------------

TIE = tree(
    {
        "type": "table",
        "rows": [
            {"cells": [_cell_text("A", 2), _cell_text("B", 2)]},
            {"cells": []},
            {"cells": [_cell_text("C"), _cell_text("D")]},
        ],
    }
)


@pytest.mark.parametrize(
    "rows",
    [
        ["<td>A</td><td>B</td>", "<td></td><td></td>", "<td>C</td><td>D</td>"],
        [
            "<td>A</td><td>B</td>",
            "<td></td><td></td>",
            '<td colspan="2"></td>',
            "<td>C</td><td>D</td>",
        ],
        [
            "<td>A</td><td>B</td>",
            '<td colspan="2"></td>',
            "<td></td><td></td>",
            "<td>C</td><td>D</td>",
        ],
        [
            '<td rowspan="2">A</td><td rowspan="2">B</td>',
            "",
            '<td colspan="2"></td>',
            "<td>C</td><td>D</td>",
        ],
    ],
    ids=["anchor-only", "empty-row-after", "empty-row-before", "spans"],
)
def test_where_an_empty_row_stands_changes_nothing(rows: list[str]) -> None:
    markdown = "<table>\n" + "\n".join(f"<tr>{row}</tr>" for row in rows) + "\n</table>\n"
    assert values(TIE, markdown, ["table_cell_f1", "teds_policy"]) == {
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }


# ---------------------------------------------------------------------------
# 12. split-marker-element
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("truth", "written"),
    [
        ("Preis 2", "Preis<sup>1, 2</sup>"),
        ("Preis B", "Preis<sup>A, B</sup>"),
        ("2", "<sup>1, 2</sup>"),
    ],
)
def test_one_marker_element_is_kept_or_set_apart_as_a_whole(truth: str, written: str) -> None:
    document = tree(
        {"type": "paragraph", "inlines": [text("Intro"), ref("n1")]},
        {"type": "table", "rows": [{"cells": [cell(text("Wert")), cell(text(truth))]}]},
        footnotes=[note("n1", "Note.")],
    )
    result = scores(document, f"Intro\n\n| Wert | {written} |\n|---|---|\n", ["table_cell_f1"])
    counts = result["table_cell_f1"].counts
    assert (counts["matched"], counts["reference"]) == (1, 2)


# ---------------------------------------------------------------------------
# 13. fits-cost
# ---------------------------------------------------------------------------


def _small_table(k: int) -> dict[str, object]:
    """A table of 4 x 4 whose first row spans three rows: rows 1 and 2 are spanned."""
    rows: list[dict[str, object]] = [
        {"cells": [_cell_text(f"{name}{k}", 3) for name in "abcd"]},
        {"cells": []},
        {"cells": []},
        {"cells": [_cell_text(f"{name}{k}") for name in "efgh"]},
    ]
    return {"type": "table", "rows": rows}


def _small_tables(count: int) -> DocTree:
    return tree(*(_small_table(k) for k in range(count)))


def test_empty_rows_in_a_large_table_cost_linear_time() -> None:
    reference = build_reference(_small_tables(10))

    def table(n_rows: int) -> Callable[[], object]:
        markdown = (
            "| a0 | b0 | c0 | d0 |\n|---|---|---|---|\n"
            + "|  |  |  |  |\n" * 4
            + "| e0 | f0 | g0 | h0 |\n" * n_rows
        )
        candidate = project_markdown(markdown)
        # A new tuple of the same tables each time: the metrics share an
        # alignment through a cache keyed by identity, and a second run that hit
        # it would measure everything but the fitting.
        return lambda: score_output(
            ["table_cell_f1", "teds_policy"],
            reference,
            replace(candidate, tables=(*candidate.tables,)),
        )

    assert_linear(table(10_000), table(20_000), limit=30.0)


def test_the_two_table_metrics_share_one_alignment(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    original = tables.align

    def counted(*args: Any, **kwargs: Any) -> tables.Alignment:
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(tables, "align", counted)
    reference = build_reference(_small_tables(2))
    candidate = project_markdown(
        "| a0 | b0 | c0 | d0 |\n|---|---|---|---|\n| e0 | f0 | g0 | h0 |\n"
    )
    score_output(["table_cell_f1", "teds_policy"], reference, candidate)
    assert len(calls) == 1


def test_one_megabyte_table_against_ten_tables() -> None:
    reference = build_reference(_small_tables(10))
    markdown = (
        "| a0 | b0 | c0 | d0 |\n|---|---|---|---|\n"
        + "|  |  |  |  |\n" * 4
        + "| e0 | f0 | g0 | h0 |\n" * 45_000
    )
    candidate = project_markdown(markdown)
    started = time.process_time()
    result = score_output(["table_cell_f1"], reference, candidate)["table_cell_f1"]
    assert time.process_time() - started < 60.0
    assert result.counts["matched"] == 8


# ---------------------------------------------------------------------------
# 14. trailing-rowspan (decided provisionally: both readings)
# ---------------------------------------------------------------------------

TRAILING = tree(
    {
        "type": "table",
        "rows": [
            {"cells": [_cell_text("Jahr"), _cell_text("Wert")]},
            {"cells": [_cell_text("2024", 2), _cell_text("k. A.", 2)]},
            {"cells": []},
        ],
    }
)


@pytest.mark.parametrize(
    "markdown",
    [
        '<table>\n<tr><td>Jahr</td><td>Wert</td></tr>\n<tr><td rowspan="2">2024</td>'
        '<td rowspan="2">k. A.</td></tr>\n<tr></tr>\n</table>\n',
        '<table>\n<tr><td>Jahr</td><td>Wert</td></tr>\n<tr><td rowspan="2">2024</td>'
        '<td rowspan="2">k. A.</td></tr>\n</table>\n',
    ],
    ids=["with-empty-last-row", "without"],
)
def test_a_span_past_the_last_row_is_read_both_ways(markdown: str) -> None:
    assert values(TRAILING, markdown, ["table_cell_f1", "teds_policy"]) == {
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }


def test_a_span_past_the_last_row_never_grows_the_table_beyond_the_reference() -> None:
    markdown = (
        '<table>\n<tr><td>Jahr</td><td>Wert</td></tr>\n<tr><td rowspan="9">2024</td>'
        '<td rowspan="9">k. A.</td></tr>\n</table>\n'
    )
    assert values(TRAILING, markdown, ["table_cell_f1", "teds_policy"]) == {
        "table_cell_f1": 1.0,
        "teds_policy": 1.0,
    }
    (layout,) = project_markdown(markdown).tables
    extended = layout.extended_to(3)
    assert extended is not None
    assert extended.n_rows == 3
    assert layout.extended_to(2) is None
