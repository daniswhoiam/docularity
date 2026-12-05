"""Write the table pairs of the official reference values (S1.5 WP1) to ``pairs.json``.

Run from the repository root after changing a pair::

    .venv/bin/python tests/reference/official/write_pairs.py

Each pair is a reference table (``true``) and a prediction (``pred``), written in the input
form of each official implementation: for TEDS (PubTabNet's ``TEDS.evaluate``) a whole HTML
document, ``<html><body><table>...</table></body></html>``; for GriTS (table-transformer's
``grits_from_html``) the table alone as strict XML. Unless a pair says otherwise, both forms
hold the same table string. An empty string stands for "no table at all".

Cell content is written as markup, not escaped: a ``<b>`` in a cell is a formatting element.
This file is ASCII only. Every other character is built with ``chr`` and lands in
``pairs.json`` as a JSON escape, so no invisible character sits literally in a file.

The pairs are docularity's own and are committed in full. Their values come only from the
official code, run in the reference image (``regenerate.py``). Nothing here is part of the test
suite; ``tests/reference/test_official_reference.py`` checks that ``pairs.json`` is what this
script writes.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = HERE / "pairs.json"

NEWLINE = chr(0x0A)
O_UMLAUT = chr(0x00F6)
U_UMLAUT = chr(0x00FC)
SHARP_S = chr(0x00DF)
E_ACUTE = chr(0x00E9)
COMBINING_ACUTE = chr(0x0301)
EURO = chr(0x20AC)
TOKYO = chr(0x6771) + chr(0x4EAC)
GREECE = chr(0x0395) + chr(0x03BB) + chr(0x03BB) + chr(0x03AC) + chr(0x03B4) + chr(0x03B1)


# --------------------------------------------------------------------------- building tables


def td(content: str = "", *, colspan: int = 1, rowspan: int = 1) -> str:
    return _cell("td", content, colspan=colspan, rowspan=rowspan)


def th(content: str = "") -> str:
    return _cell("th", content, colspan=1, rowspan=1)


def _cell(tag: str, content: str, *, colspan: int, rowspan: int) -> str:
    attributes = ""
    if colspan != 1:
        attributes += f' colspan="{colspan}"'
    if rowspan != 1:
        attributes += f' rowspan="{rowspan}"'
    return f"<{tag}{attributes}>{content}</{tag}>"


def tr(*cells: str) -> str:
    return "<tr>" + "".join(cells) + "</tr>"


def table(*parts: str) -> str:
    return "<table>" + "".join(parts) + "</table>"


def rows(grid: list[list[str]]) -> list[str]:
    return [tr(*(td(text) for text in row)) for row in grid]


def plain(grid: list[list[str]]) -> str:
    """A table of ``td`` cells without spans or sections."""
    return table(*rows(grid))


def header_row(row: list[str]) -> str:
    return tr(*(th(text) for text in row))


def replaced(grid: list[list[str]], row: int, column: int, text: str) -> list[list[str]]:
    copy = [list(cells) for cells in grid]
    copy[row][column] = text
    return copy


def teds_form(table_markup: str) -> str:
    return "" if table_markup == "" else f"<html><body>{table_markup}</body></html>"


# --------------------------------------------------------------------------- the tables

BASE = [["Name", "Qty", "Price"], ["Apple", "3", "1.20"], ["Pear", "5", "0.80"]]
CITY = [["City", "Country"], ["New York", "USA"]]
AREA = [["Item", "Size"], ["Room", "12 m2"]]
REPEATED = [["Key", "Value"], ["x", "1"], ["x", "1"], ["x", "1"]]
NAMES = [["Name", "City"], ["M" + U_UMLAUT + "ller", "Berlin"]]
CAFE = [["Place", "Rating"], ["Caf" + E_ACUTE, "4"]]
NON_ASCII = [
    ["Gr" + O_UMLAUT + SHARP_S + "e", "Ort"],
    [EURO + " 5", TOKYO],
    ["Stra" + SHARP_S + "e", GREECE],
]

SPANS = table(
    tr(td("Fruit", colspan=2), td("Price")),
    tr(td("Apple", rowspan=2), td("red"), td("1.20")),
    tr(td("green"), td("1.10")),
)
SPANS_WITHOUT_COLSPAN = table(
    tr(td("Fruit"), td(""), td("Price")),
    tr(td("Apple", rowspan=2), td("red"), td("1.20")),
    tr(td("green"), td("1.10")),
)
SPANS_WITHOUT_ROWSPAN = table(
    tr(td("Fruit", colspan=2), td("Price")),
    tr(td("Apple"), td("red"), td("1.20")),
    tr(td(""), td("green"), td("1.10")),
)
SECTIONS = table(
    "<thead>" + rows(BASE)[0] + "</thead>",
    "<tbody>" + "".join(rows(BASE)[1:]) + "</tbody>",
)

# Long cells, cut to 200 and to 199 characters, with the character at position 100 changed.
# difflib's SequenceMatcher treats a character of its second sequence as "popular" when that
# sequence has 200 elements or more and the character makes up more than 1% of it
# ("autojunk"). PROSE has rare characters on both sides of the change; DIGITS has none, every
# digit occurring 20 times in 200.
PROSE = (
    "The committee reviewed the annual report and noted that the results of the trial were "
    "consistent with the earlier findings, although the sample size remained small and "
    "further work will be needed before any firm conclusion can be drawn."
)
DIGITS = "0123456789" * 20
CHANGED_AT = 100


def one_character_changed(text: str) -> str:
    assert text[CHANGED_AT] != "X"
    return text[:CHANGED_AT] + "X" + text[CHANGED_AT + 1 :]


LONG_200 = PROSE[:200]
LONG_199 = PROSE[:199]
DIGITS_200 = DIGITS[:200]
DIGITS_199 = DIGITS[:199]


def pretty(grid: list[list[str]]) -> str:
    """The table of ``plain(grid)`` with a line break and indentation between elements."""
    lines = ["<table>"]
    for row in grid:
        lines.append("  <tr>")
        lines.extend(f"    <td>{text}</td>" for text in row)
        lines.append("  </tr>")
    lines.append("</table>")
    return NEWLINE.join(lines)


# --------------------------------------------------------------------------- the pairs


@dataclass(frozen=True)
class Pair:
    id: str
    shows: str
    true: str
    pred: str
    teds_pred: str | None = None
    grits_pred: str | None = None

    def entry(self) -> dict[str, object]:
        teds_pred = teds_form(self.pred) if self.teds_pred is None else self.teds_pred
        grits_pred = self.pred if self.grits_pred is None else self.grits_pred
        return {
            "id": self.id,
            "shows": self.shows,
            "teds": {"true": teds_form(self.true), "pred": teds_pred},
            "grits": {"true": self.true, "pred": grits_pred},
        }


def _pairs() -> list[Pair]:
    base = plain(BASE)
    city = plain(CITY)
    return [
        # Identity and the text of one cell
        Pair("identical", "Two identical 3x3 tables.", base, base),
        Pair(
            "text-one-char",
            "One cell's text differs by one character (Pear, Peer).",
            base,
            plain(replaced(BASE, 2, 0, "Peer")),
        ),
        Pair(
            "text-replaced",
            "One cell's text is replaced by a text with no character in common (Pear, Kiwi).",
            base,
            plain(replaced(BASE, 2, 0, "Kiwi")),
        ),
        Pair(
            "cell-emptied",
            "One cell of the prediction is empty where the reference has text.",
            base,
            plain(replaced(BASE, 2, 0, "")),
        ),
        Pair(
            "both-empty-same-position",
            "Identical tables in which both have an empty cell at the same position.",
            plain(replaced(BASE, 1, 1, "")),
            plain(replaced(BASE, 1, 1, "")),
        ),
        Pair(
            "single-cell-text-differs",
            "Two 1x1 tables whose one character differs; shows the divisor of TEDS.",
            table(tr(td("a"))),
            table(tr(td("b"))),
        ),
        Pair(
            "structure-same-all-text-differs",
            "The same 3x3 structure with every cell's text different.",
            base,
            plain([["K", "L", "M"], ["k1", "l1", "m1"], ["k2", "l2", "m2"]]),
        ),
        # Rows and columns
        Pair(
            "row-deleted",
            "The prediction lacks the middle row.",
            base,
            plain([BASE[0], BASE[2]]),
        ),
        Pair(
            "row-added",
            "The prediction has an extra row at the end.",
            base,
            plain([*BASE, ["Plum", "7", "2.10"]]),
        ),
        Pair(
            "row-swapped",
            "The prediction has the two data rows in the other order.",
            base,
            plain([BASE[0], BASE[2], BASE[1]]),
        ),
        Pair(
            "column-deleted",
            "The prediction lacks the middle column.",
            base,
            plain([[row[0], row[2]] for row in BASE]),
        ),
        Pair(
            "column-added",
            "The prediction has an extra column at the end.",
            base,
            plain(
                [
                    [*row, extra]
                    for row, extra in zip(BASE, ["Origin", "Spain", "Italy"], strict=True)
                ]
            ),
        ),
        Pair(
            "column-swapped",
            "The prediction has the second and third columns in the other order.",
            base,
            plain([[row[0], row[2], row[1]] for row in BASE]),
        ),
        Pair(
            "repeated-rows-one-deleted",
            "The reference repeats one row three times; the prediction has it twice.",
            plain(REPEATED),
            plain(REPEATED[:3]),
        ),
        Pair(
            "pred-sub-table",
            "The prediction is the top-left 2x2 part of the 3x3 reference.",
            base,
            plain([row[:2] for row in BASE[:2]]),
        ),
        Pair(
            "true-sub-table",
            "The reference is the top-left 2x2 part of the 3x3 prediction.",
            plain([row[:2] for row in BASE[:2]]),
            base,
        ),
        # Spans
        Pair(
            "spans-both-sides",
            "Identical tables, each with a colspan and a rowspan.",
            SPANS,
            SPANS,
        ),
        Pair(
            "colspan-true-only",
            "The reference spans two columns; the prediction writes the text and an empty cell.",
            SPANS,
            SPANS_WITHOUT_COLSPAN,
        ),
        Pair(
            "colspan-pred-only",
            "The prediction spans two columns; the reference has the text and an empty cell.",
            SPANS_WITHOUT_COLSPAN,
            SPANS,
        ),
        Pair(
            "rowspan-true-only",
            "The reference spans two rows; the prediction writes the text and an empty cell.",
            SPANS,
            SPANS_WITHOUT_ROWSPAN,
        ),
        Pair(
            "rowspan-pred-only",
            "The prediction spans two rows; the reference has the text and an empty cell.",
            SPANS_WITHOUT_ROWSPAN,
            SPANS,
        ),
        Pair(
            "colspan-vs-rowspan",
            "At the same place the reference spans two columns and the prediction two rows.",
            table(tr(td("A", colspan=2)), tr(td("B"), td("C"))),
            table(tr(td("A", rowspan=2), td("B")), tr(td("C"))),
        ),
        Pair(
            "ragged-row",
            "The prediction's last row has one cell fewer than the others.",
            base,
            table(*rows(BASE[:2]), tr(td("Pear"), td("5"))),
        ),
        Pair(
            "rowspan-past-last-row",
            "The prediction's rowspan reaches one row beyond the last row.",
            table(tr(td("A", rowspan=2), td("B")), tr(td("C"))),
            table(tr(td("A", rowspan=3), td("B")), tr(td("C"))),
        ),
        Pair(
            "empty-row-middle",
            "The prediction has a row without cells between the first and second rows.",
            base,
            table(rows(BASE)[0], "<tr></tr>", *rows(BASE)[1:]),
        ),
        # Header and body sections, header cells
        Pair(
            "sections-both",
            "Identical tables, each with a thead holding the first row and a tbody.",
            SECTIONS,
            SECTIONS,
        ),
        Pair(
            "sections-true-only",
            "The reference has thead and tbody; the prediction has the same rows without them.",
            SECTIONS,
            base,
        ),
        Pair(
            "sections-pred-only",
            "The prediction has thead and tbody; the reference has the same rows without them.",
            base,
            SECTIONS,
        ),
        Pair(
            "tbody-only-pred",
            "The prediction wraps all rows in a tbody; the reference has no section.",
            base,
            table("<tbody>" + "".join(rows(BASE)) + "</tbody>"),
        ),
        Pair(
            "thead-row-count-differs",
            "Both have sections; the prediction's thead holds two rows, the reference's one.",
            SECTIONS,
            table(
                "<thead>" + "".join(rows(BASE)[:2]) + "</thead>",
                "<tbody>" + rows(BASE)[2] + "</tbody>",
            ),
        ),
        Pair(
            "th-vs-td",
            "The reference's first row is th cells; the prediction's is td cells, same text.",
            table(header_row(BASE[0]), *rows(BASE)[1:]),
            base,
        ),
        Pair(
            "th-text-differs",
            "Both first rows are th cells; one th's text differs (Price, Cost).",
            table(header_row(BASE[0]), *rows(BASE)[1:]),
            table(header_row(["Name", "Qty", "Cost"]), *rows(BASE)[1:]),
        ),
        # Markup inside cells
        Pair(
            "bold-pred-only",
            "One cell of the prediction is wholly bold (b); the text is the same.",
            base,
            plain(replaced(BASE, 1, 0, "<b>Apple</b>")),
        ),
        Pair(
            "italic-mid-word-pred-only",
            "Part of a word in the prediction is italic (i); the text is the same.",
            base,
            plain(replaced(BASE, 1, 0, "Ap<i>pl</i>e")),
        ),
        Pair(
            "sup-pred-only",
            "The prediction writes a unit's exponent as sup (12 m, sup 2); the text is the same.",
            plain(AREA),
            plain(replaced(AREA, 1, 1, "12 m<sup>2</sup>")),
        ),
        Pair(
            "line-break-in-cell",
            "The reference has a space where the prediction has a br element.",
            city,
            plain(replaced(CITY, 1, 0, "New<br/>York")),
        ),
        Pair(
            "pretty-printed-vs-compact",
            "The same table, the prediction with line breaks and indentation between elements.",
            base,
            pretty(BASE),
        ),
        # Long cells
        Pair(
            "long-200-one-char",
            "A prose cell of 200 characters, one character changed: difflib's autojunk is on.",
            plain([["Field", "Text"], ["Note", LONG_200]]),
            plain([["Field", "Text"], ["Note", one_character_changed(LONG_200)]]),
        ),
        Pair(
            "long-199-one-char",
            "As long-200-one-char with the cell cut to 199 characters: autojunk is off.",
            plain([["Field", "Text"], ["Note", LONG_199]]),
            plain([["Field", "Text"], ["Note", one_character_changed(LONG_199)]]),
        ),
        Pair(
            "long-200-digits-one-char",
            "A cell of 200 digits in which every character is popular, one character changed.",
            plain([["Field", "Text"], ["Note", DIGITS_200]]),
            plain([["Field", "Text"], ["Note", one_character_changed(DIGITS_200)]]),
        ),
        Pair(
            "long-199-digits-one-char",
            "As long-200-digits-one-char with the cell cut to 199 characters: autojunk is off.",
            plain([["Field", "Text"], ["Note", DIGITS_199]]),
            plain([["Field", "Text"], ["Note", one_character_changed(DIGITS_199)]]),
        ),
        # Empty and malformed predictions
        Pair(
            "empty-prediction-string",
            "The prediction is the empty string: no table at all.",
            base,
            "",
        ),
        Pair(
            "empty-prediction-table",
            "The prediction is a table element without rows.",
            base,
            table(),
        ),
        Pair(
            "empty-table-both",
            "Both are a table element without rows.",
            table(),
            table(),
        ),
        Pair(
            "pred-not-well-formed-xml",
            "The prediction has an HTML br without a closing tag in both forms: not XML.",
            city,
            plain(replaced(CITY, 1, 0, "New<br>York")),
        ),
        # Characters and whitespace
        Pair(
            "non-ascii-identical",
            "Identical tables with Latin, Greek, CJK and euro-sign text.",
            plain(NON_ASCII),
            plain(NON_ASCII),
        ),
        Pair(
            "non-ascii-umlaut",
            "One cell differs by one non-ASCII character (u-umlaut against u).",
            plain(NAMES),
            plain(replaced(NAMES, 1, 0, "Muller")),
        ),
        Pair(
            "combining-vs-precomposed",
            "Precomposed e-acute (U+00E9) against e and a combining acute accent (U+0301).",
            plain(CAFE),
            plain(replaced(CAFE, 1, 0, "Cafe" + COMBINING_ACUTE)),
        ),
        Pair(
            "whitespace-double-space",
            "The prediction has two spaces where the reference has one.",
            city,
            plain(replaced(CITY, 1, 0, "New  York")),
        ),
        Pair(
            "whitespace-leading-trailing",
            "The prediction's cell text has a leading and a trailing space.",
            city,
            plain(replaced(CITY, 1, 0, " New York ")),
        ),
        Pair(
            "whitespace-newline",
            "The prediction has a line break (U+000A) where the reference has a space.",
            city,
            plain(replaced(CITY, 1, 0, "New" + NEWLINE + "York")),
        ),
        Pair(
            "nbsp-vs-space",
            "The prediction has a no-break space (U+00A0) where the reference has a space.",
            city,
            plain(replaced(CITY, 1, 0, "New&#160;York")),
            teds_pred=teds_form(plain(replaced(CITY, 1, 0, "New&nbsp;York"))),
        ),
    ]


def document() -> dict[str, object]:
    pairs = _pairs()
    assert len(LONG_200) == len(DIGITS_200) == 200
    assert len(LONG_199) == len(DIGITS_199) == 199
    assert len({pair.id for pair in pairs}) == len(pairs)
    return {
        "about": (
            "Table pairs for the official reference values of TEDS, TEDS-S, GriTS-Con and "
            "GriTS-Top (S1.5 WP1). Written by tests/reference/official/write_pairs.py; the "
            "values are in official_values.json; see README.md."
        ),
        "forms": {
            "teds": "the argument of PubTabNet's TEDS.evaluate: <html><body><table>...",
            "grits": "the argument of table-transformer's grits_from_html: <table>... as XML",
        },
        "pairs": [pair.entry() for pair in pairs],
    }


def render() -> str:
    return json.dumps(document(), indent=2, ensure_ascii=True) + NEWLINE


def main() -> int:
    PAIRS.write_text(render(), encoding="ascii")
    print(f"wrote {PAIRS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
