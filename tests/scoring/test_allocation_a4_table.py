"""ADR 0028 section 2.2, the table after A4 (version 4.5): where an occurrence of a merged value
can stand, and what each step from A4 to C5 does with it. One test per cell of the table; a
cell marked "—" there has no test.

Every scenario has a table whose first cell, the merged value "Kiwi", covers two rows beside
"Lime" / "Plum" (own^fill 1, extra 1). The checks read the allocation report (section 2.8).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pytest

from docularity.corpus.tree import DocTree
from docularity.scoring.allocation import Allocation, Occurrence, allocate
from docularity.scoring.candidate import project_markdown
from docularity.scoring.reference import build_reference
from docularity.scoring.registry import SCORERS

type Json = dict[str, object]


def _t(text: str) -> Json:
    return {"type": "text", "text": text}


def _para(*inlines: Json) -> Json:
    return {"type": "paragraph", "inlines": list(inlines)}


def _ref(ident: str) -> Json:
    return {"type": "footnote_ref", "id": ident}


def _note(ident: str, text: str) -> Json:
    return {"type": "footnote", "id": ident, "blocks": [_para(_t(text))]}


def _region(kind: str, text: str) -> Json:
    return {"type": "region", "kind": kind, "blocks": [_para(_t(text))]}


def _table(first: list[Json], rows: tuple[tuple[str, str], ...] = ()) -> Json:
    return {
        "type": "table",
        "rows": [
            {"cells": [{"inlines": first, "rowspan": 2}, {"inlines": [_t("Lime")]}]},
            {"cells": [{"inlines": [_t("Plum")]}]},
            *({"cells": [{"inlines": [_t(a)]}, {"inlines": [_t(b)]}]} for a, b in rows),
        ],
    }


@dataclass(frozen=True)
class Run:
    report: Allocation
    values: dict[str, float | None]

    def at(self, block: int) -> list[Occurrence]:
        return [o for o in self.report.occurrences if o.block == block]


def _run(payload: Json, markdown: str) -> Run:
    tree = DocTree.model_validate({"schema_version": "1", **payload})
    reference = build_reference(tree)
    candidate = project_markdown(markdown)
    assert reference.furniture is not None
    report = allocate(reference.furniture, candidate.blocks)
    values = {
        metric: SCORERS[metric].score(reference, candidate).value
        for metric in ("text_f1", "region_recall", "footnote_recall")
    }
    return Run(report, values)


SPANS = "| Kiwi | Lime |\n|---|---|\n|  | Plum |\n"
DUPLICATED = "| Kiwi | Lime |\n|---|---|\n| Kiwi | Plum |\n"

#: The scenarios. Block numbers in the checks follow the output's blocks.
SCENARIOS: dict[str, tuple[Json, str]] = {
    # the value's own cell, an occurrence of the footer "Kiwi" in it
    "own": ({"blocks": [_table([_t("Kiwi")])], "regions": [_region("footer", "Kiwi")]},
            SPANS + "\nKiwi\n"),
    # the own cell holding a reference, and a held footer line in a cell of its own
    "own-marker": (
        {"blocks": [_table([_t("Kiwi"), _ref("n0")])], "footnotes": [_note("n0", "Noted.")]},
        "| Kiwi<sup>1</sup> | Lime |\n|---|---|\n|  | Plum |\n\n<sup>1</sup> Noted.\n",
    ),
    "own-held": (
        {
            "blocks": [_para(_t("Kiwi")), _table([_t("Kiwi")])],
            "regions": [_region("footer", "Kiwi")],
        },
        "Kiwi\n\n" + SPANS + "\nKiwi\n\nKiwi\n",
    ),
    # a surplus copy: the note "Kiwi" written at the end and the footer "Kiwi"
    "surplus": (
        {
            "blocks": [_para(_t("Zinc"), _ref("n0")), _table([_t("Kiwi")])],
            "footnotes": [_note("n0", "Kiwi")],
            "regions": [_region("footer", "Kiwi")],
        },
        "Zinc<sup>1</sup>\n\n" + DUPLICATED + "\nKiwi\n\n<sup>1</sup> Kiwi\n",
    ),
    # the copy carries the merged cell's reference: free with its back-link (Q65 (b))
    "surplus-marker": (
        {"blocks": [_table([_t("Kiwi"), _ref("n0")])], "footnotes": [_note("n0", "Noted.")]},
        "| Kiwi<sup>1</sup> | Lime |\n|---|---|\n| Kiwi<sup>1</sup> | Plum |\n\n"
        "<sup>1</sup> Noted.\n",
    ),
    # the note written only inline in the copy (Q109 (a), version 4.4)
    "note-only-in-copy": (
        {"blocks": [_table([_t("Kiwi"), _ref("n0")])], "footnotes": [_note("n0", "Estimated.")]},
        "| Kiwi | Lime |\n|---|---|\n| Kiwi Estimated. | Plum |\n",
    ),
    # the note written inline in both cells
    "inline-note-in-copy": (
        {"blocks": [_table([_t("Kiwi"), _ref("n0")])], "footnotes": [_note("n0", "Estimated.")]},
        "| Kiwi Estimated. | Lime |\n|---|---|\n| Kiwi Estimated. | Plum |\n",
    ),
    # a third copy, beyond extra_v (a stray copy), with a marker
    "stray": (
        {
            "blocks": [_table([_t("Kiwi")], (("Fig", "Date"),)), _para(_t("Zinc"), _ref("n0"))],
            "footnotes": [_note("n0", "Noted.")],
        },
        "| Kiwi | Lime |\n|---|---|\n| Kiwi | Plum |\n| Kiwi<sup>1</sup> | Date |\n\n"
        "Zinc\n\n<sup>1</sup> Noted.\n",
    ),
    # the same stray copy as an occurrence of a footer "Kiwi"
    "stray-footer": (
        {
            "blocks": [_table([_t("Kiwi")], (("Fig", "Date"),))],
            "regions": [_region("footer", "Kiwi")],
        },
        "| Kiwi | Lime |\n|---|---|\n| Kiwi | Plum |\n| Kiwi | Date |\n\nKiwi\n",
    ),
    # the value among other words in a cell ("North East"), equal to the footer
    "among-other-words": (
        {"blocks": [_table([_t("Kiwi")], (("Kiwi East", "Date"),))],
         "regions": [_region("footer", "Kiwi East")]},
        DUPLICATED + "| Kiwi East | Date |\n\nKiwi East\n",
    ),
    # the value outside any table, in body text and as a copy written outside
    "outside-table": ({"blocks": [_para(_t("Kiwi pie")), _table([_t("Kiwi")])]},
                      "Kiwi pie\n\n" + SPANS + "\nKiwi\n"),
    # the value inside a credited footer occurrence
    "inside-credited": ({"blocks": [_table([_t("Kiwi")])],
                         "regions": [_region("footer", "Kiwi Report")]},
                        SPANS + "\nKiwi Report\n"),
    # the value inside a held footer occurrence, outside a copy's cell
    "inside-held": (
        {"blocks": [_table([_t("Kiwi")])],
         "regions": [_region("header", "Kiwi Report"), _region("footer", "Kiwi Report")]},
        "Kiwi Report\n\n" + SPANS + "\nKiwi Report\n",
    ),
    # the value inside a claimed occurrence (a title equal to the footer)
    "inside-claimed": (
        {"blocks": [_para(_t("Kiwi Report")), _table([_t("Kiwi")])],
         "regions": [_region("footer", "Kiwi Report")]},
        "Kiwi Report\n\n" + SPANS + "\nKiwi Report\n",
    ),
    # the value "12" as a typed label before a note
    "inside-label": (
        {"blocks": [_para(_t("Zinc"), _ref("n0")), _table([_t("12")])],
         "footnotes": [_note("n0", "Noted.")]},
        "Zinc\n\n| 12 | Lime |\n|---|---|\n| 12 | Plum |\n\n12 Noted.\n",
    ),
}  # fmt: skip


def _scenario(name: str) -> Run:
    payload, markdown = SCENARIOS[name]
    return _run(payload, markdown)


type Check = Callable[[Run], None]


def _own_a4(run: Run) -> None:
    assert run.report.surplus_copies == {0: 0}
    assert all(not o.in_copy for o in run.at(0))


def _own_b1(run: Run) -> None:
    # the cell's occurrence is a hole in B1, so the body needs "Kiwi" and B2 claims it
    assert [o.role for o in run.at(0)] == ["claimed-b"]


def _own_b2(run: Run) -> None:
    assert run.at(0)[0].role == "claimed-b"


def _own_b3(run: Run) -> None:
    # never a header (Q101): the footer is credited from its own block
    credit = run.report.credits[0]
    assert credit is not None
    assert credit.block == 3


def _own_t(run: Run) -> None:
    assert run.report.matched["Kiwi"] == 1
    assert run.values["text_f1"] == 1.0


def _own_c3(run: Run) -> None:
    assert run.report.copies == {0: 0}


def _own_held_c4(run: Run) -> None:
    # the body's paragraph "Kiwi" and the cell are claimed (b = 2); the repeated footer line
    # is held and counted as held: C4 absorbs one copy
    assert run.report.header_copies[0] == 1
    assert run.values == {"text_f1": 1.0, "region_recall": 1.0, "footnote_recall": None}


def _own_marker_c5(run: Run) -> None:
    # the own cell's reference is in the body stream: counted (within A = 3)
    assert run.report.counted_elements == 1
    assert run.report.counted == 0


def _surplus_a4(run: Run) -> None:
    assert run.report.surplus_copies == {0: 1}
    assert [o.in_copy for o in run.at(3)] == [True]


def _surplus_b1(run: Run) -> None:
    # the copy is a hole: the body still needs its one "Kiwi" and claims the own cell
    assert [o.role for o in run.at(1)] == ["claimed-b"]


def _surplus_b2(run: Run) -> None:
    assert [o.role for o in run.at(3)] == ["held"]


def _surplus_b3(run: Run) -> None:
    # never a header, and the note written elsewhere is not credited from the copy
    assert all(o.block != 3 for o in run.report.credits.values() if o is not None)


def _note_only_in_copy_b3(run: Run) -> None:
    # credits a note written nowhere else
    credit = run.report.credits[0]
    assert credit is not None
    assert credit.in_copy
    assert run.values["footnote_recall"] == 1.0


def _surplus_t(run: Run) -> None:
    assert run.report.matched["Kiwi"] == 1
    assert run.report.neutral["Kiwi"] == 1


def _surplus_c3(run: Run) -> None:
    assert run.report.copies == {0: 0}


def _surplus_c4(run: Run) -> None:
    # the held line in the copy's cell is not counted as held; its tokens never enter P
    assert run.report.header_copies.get(0, 0) == 0
    assert not run.report.extra


def _surplus_marker_c5(run: Run) -> None:
    # the copy's reference is free; the own cell's is counted (within A)
    assert run.report.counted_elements == 1
    assert run.report.free_elements >= 2
    assert run.values["text_f1"] == 1.0


def _stray_a4(run: Run) -> None:
    # extra_v is 1: the third copy is no surplus copy
    assert run.report.surplus_copies == {0: 1}
    assert all(not o.in_copy for o in run.at(4))


def _stray_b1(run: Run) -> None:
    # not part of a copy: its occurrence is an intact one, a hole in B1 like any other, and
    # the body's one "Kiwi" claims the own cell
    assert [o.in_copy for o in run.at(4)] == [False]
    assert [o.role for o in run.at(0)] == ["claimed-b"]


def _stray_b2(run: Run) -> None:
    # may be claimed (no copy, no label); b = 1 is spent on the own cell, so it is held
    assert [(o.label, o.role) for o in run.at(4)] == [(None, "held")]


def _stray_b3(run: Run) -> None:
    # as any cell: never the footer's credit (Q101)
    credit = run.report.credits[0]
    assert credit is not None
    assert credit.block == 6


def _stray_t(run: Run) -> None:
    # body stream; no copy slot is left (T-i: 1 + 1 - 1), so its excess is extra: step T
    # reads "Kiwi¹" as "Kiwi1", which the body lacks
    assert run.report.extra == {"Kiwi1": 1}
    assert run.report.matched["Kiwi"] == 1


def _stray_c3(run: Run) -> None:
    assert run.report.copies == {0: 0}


def _stray_c4(run: Run) -> None:
    # as any cell: its held footer line is counted as held and absorbed
    assert run.report.header_copies[0] == 1
    assert run.values["region_recall"] == 1.0


def _stray_c5(run: Run) -> None:
    # counted, never freed: no copy frees the stray's marker (here step T keeps it as content)
    assert run.report.free_elements == 0
    assert run.report.surplus_copies == {0: 1}


def _among_a4(run: Run) -> None:
    assert run.report.surplus_copies == {0: 1}
    assert all(not o.in_copy for o in run.at(4))


def _among_b1(run: Run) -> None:
    # outside word: "Kiwi East" is the body's text, claimed for it
    assert [o.role for o in run.at(4)] == ["claimed-b"]


def _among_b2(run: Run) -> None:
    assert run.at(4)[0].role == "claimed-b"


def _among_b3(run: Run) -> None:
    credit = run.report.credits[0]
    assert credit is not None
    assert credit.block == 6


def _among_t(run: Run) -> None:
    assert run.report.matched["Kiwi"] == 2
    assert run.values["text_f1"] == 1.0


def _among_c3(run: Run) -> None:
    assert run.report.copies == {0: 0}


def _among_c4(run: Run) -> None:
    assert run.report.header_copies[0] == 0


def _among_c5(run: Run) -> None:
    assert run.report.counted_elements == 0


def _outside_b1(run: Run) -> None:
    # outside words: no occurrence anywhere
    assert run.report.occurrences == []


def _outside_b2(run: Run) -> None:
    assert run.report.matched["Kiwi"] == 2


def _outside_t(run: Run) -> None:
    assert run.values["text_f1"] == 1.0


def _outside_c3(run: Run) -> None:
    # the copy written outside the table is counted by C3's residual count (Q84 (a))
    assert run.report.copies == {0: 1}
    assert run.report.neutral["Kiwi"] == 1


def _outside_c5(run: Run) -> None:
    assert run.report.counted_elements == 0


def _credited_b1(run: Run) -> None:
    assert [o.role for o in run.at(3)] == ["credited"]


def _credited_b3(run: Run) -> None:
    credit = run.report.credits[0]
    assert credit is not None
    assert credit.block == 3


def _credited_t(run: Run) -> None:
    assert run.report.matched["Kiwi"] == 1
    assert run.values["text_f1"] == 1.0


def _credited_c3(run: Run) -> None:
    assert run.report.copies == {0: 0}


def _credited_c5(run: Run) -> None:
    assert run.report.counted_elements == 0


def _held_b1(run: Run) -> None:
    assert [o.role for o in run.at(4)] == ["held"]


def _held_t(run: Run) -> None:
    assert run.report.matched["Kiwi"] == 1
    assert run.values["text_f1"] == 1.0


def _held_c3(run: Run) -> None:
    # skipped (F4): the "Kiwi" inside the held footer is the line's, not a copy
    assert run.report.copies == {0: 0}


def _held_c4(run: Run) -> None:
    # the held line is absorbed whole
    assert run.report.header_copies[0] == 1
    assert run.report.neutral["Report"] == 1


def _held_c5(run: Run) -> None:
    assert run.report.counted_elements == 0


def _claimed_b1(run: Run) -> None:
    assert [o.role for o in run.at(0)] == ["claimed-b"]


def _claimed_b2(run: Run) -> None:
    assert run.at(0)[0].role == "claimed-b"


def _claimed_t(run: Run) -> None:
    assert run.report.matched["Kiwi"] == 2
    assert run.values["text_f1"] == 1.0


def _claimed_c3(run: Run) -> None:
    # counted outside table cells (the body's), no surplus: own^out is 1
    assert run.report.copies == {0: 0}


def _claimed_c5(run: Run) -> None:
    assert run.report.counted_elements == 0


def _label_b1(run: Run) -> None:
    # not an outside word: the label belongs to the note's occurrence
    assert [o.label for o in run.at(5)] == [0]


def _label_t(run: Run) -> None:
    # not text: the label is neutral, never content
    assert run.report.neutral["12"] >= 1
    assert run.values["text_f1"] == 1.0


def _label_c3(run: Run) -> None:
    assert run.report.copies == {0: 0}


def _label_c5(run: Run) -> None:
    assert run.report.counted == 0


def _inline_a4(run: Run) -> None:
    # the note is a hole for the fill: the second cell is a surplus copy
    assert run.report.surplus_copies == {0: 1}
    assert [o.in_copy for o in run.at(2)] == [True]


def _inline_b1(run: Run) -> None:
    assert [o.role for o in run.at(2)] == ["held"]


def _inline_b2(run: Run) -> None:
    assert all(not o.role.startswith("claimed") for o in run.report.occurrences)


def _inline_b3(run: Run) -> None:
    credit = run.report.credits[0]
    assert credit is not None
    assert credit.block == 0


def _inline_t(run: Run) -> None:
    assert run.report.neutral["Estimated"] == 1
    assert run.values["text_f1"] == 1.0


def _inline_c3(run: Run) -> None:
    assert run.report.copies == {0: 0}


def _inline_c5(run: Run) -> None:
    assert run.report.counted == 0


#: (row of the table, column, scenario, check)
CELLS: list[tuple[str, str, str, Check]] = [
    ("own cell", "A4", "own", _own_a4),
    ("own cell", "B1", "own", _own_b1),
    ("own cell", "B2", "own", _own_b2),
    ("own cell", "B3", "own", _own_b3),
    ("own cell", "B5, T", "own", _own_t),
    ("own cell", "C3", "own", _own_c3),
    ("own cell", "C4", "own-held", _own_held_c4),
    ("own cell", "C5", "own-marker", _own_marker_c5),
    ("surplus copy", "A4", "surplus", _surplus_a4),
    ("surplus copy", "B1", "surplus", _surplus_b1),
    ("surplus copy", "B2", "surplus", _surplus_b2),
    ("surplus copy", "B3", "surplus", _surplus_b3),
    ("surplus copy", "B3, a note written nowhere else", "note-only-in-copy", _note_only_in_copy_b3),
    ("surplus copy", "B5, T", "surplus", _surplus_t),
    ("surplus copy", "C3", "surplus", _surplus_c3),
    ("surplus copy", "C4", "surplus", _surplus_c4),
    ("surplus copy", "C5", "surplus-marker", _surplus_marker_c5),
    ("stray copy", "A4", "stray", _stray_a4),
    ("stray copy", "B1", "stray-footer", _stray_b1),
    ("stray copy", "B2", "stray-footer", _stray_b2),
    ("stray copy", "B3", "stray-footer", _stray_b3),
    ("stray copy", "B5, T", "stray", _stray_t),
    ("stray copy", "C3", "stray", _stray_c3),
    ("stray copy", "C4", "stray-footer", _stray_c4),
    ("stray copy", "C5", "stray", _stray_c5),
    ("among other words", "A4", "among-other-words", _among_a4),
    ("among other words", "B1", "among-other-words", _among_b1),
    ("among other words", "B2", "among-other-words", _among_b2),
    ("among other words", "B3", "among-other-words", _among_b3),
    ("among other words", "B5, T", "among-other-words", _among_t),
    ("among other words", "C3", "among-other-words", _among_c3),
    ("among other words", "C4", "among-other-words", _among_c4),
    ("among other words", "C5", "among-other-words", _among_c5),
    ("outside any table", "B1", "outside-table", _outside_b1),
    ("outside any table", "B2", "outside-table", _outside_b2),
    ("outside any table", "B5, T", "outside-table", _outside_t),
    ("outside any table", "C3", "outside-table", _outside_c3),
    ("outside any table", "C5", "outside-table", _outside_c5),
    ("inside a credited occurrence", "B1", "inside-credited", _credited_b1),
    ("inside a credited occurrence", "B3", "inside-credited", _credited_b3),
    ("inside a credited occurrence", "B5, T", "inside-credited", _credited_t),
    ("inside a credited occurrence", "C3", "inside-credited", _credited_c3),
    ("inside a credited occurrence", "C5", "inside-credited", _credited_c5),
    ("inside a held occurrence", "B1", "inside-held", _held_b1),
    ("inside a held occurrence", "B5, T", "inside-held", _held_t),
    ("inside a held occurrence", "C3", "inside-held", _held_c3),
    ("inside a held occurrence", "C4", "inside-held", _held_c4),
    ("inside a held occurrence", "C5", "inside-held", _held_c5),
    ("inside a claimed occurrence", "B1", "inside-claimed", _claimed_b1),
    ("inside a claimed occurrence", "B2", "inside-claimed", _claimed_b2),
    ("inside a claimed occurrence", "B5, T", "inside-claimed", _claimed_t),
    ("inside a claimed occurrence", "C3", "inside-claimed", _claimed_c3),
    ("inside a claimed occurrence", "C5", "inside-claimed", _claimed_c5),
    ("inside a label", "B1", "inside-label", _label_b1),
    ("inside a label", "B5, T", "inside-label", _label_t),
    ("inside a label", "C3", "inside-label", _label_c3),
    ("inside a label", "C5", "inside-label", _label_c5),
    ("inline note in a copy's cell", "A4", "inline-note-in-copy", _inline_a4),
    ("inline note in a copy's cell", "B1", "inline-note-in-copy", _inline_b1),
    ("inline note in a copy's cell", "B2", "inline-note-in-copy", _inline_b2),
    ("inline note in a copy's cell", "B3", "inline-note-in-copy", _inline_b3),
    ("inline note in a copy's cell", "B5, T", "inline-note-in-copy", _inline_t),
    ("inline note in a copy's cell", "C3", "inline-note-in-copy", _inline_c3),
    ("inline note in a copy's cell", "C5", "inline-note-in-copy", _inline_c5),
]


@pytest.mark.parametrize(
    ("row", "column", "scenario", "check"),
    CELLS,
    ids=[f"{row} / {column}" for row, column, _, _ in CELLS],
)
def test_a4_table_cell(row: str, column: str, scenario: str, check: Check) -> None:
    del row, column
    check(_scenario(scenario))
