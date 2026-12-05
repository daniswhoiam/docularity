"""The readings of an output cell's text, for the field-standard table metrics (S15-Q14).

``teds`` and ``teds_s`` (and the GriTS metrics after them) compare a cell's text without
the representation policy's tolerances (S15-Q5), with one exception decided in S15-Q14:
a footnote reference marker. The ground truth does not record the marker a document
shows, and the policy makes it "optional and neither rewarded nor penalized" (section 2).
So these metrics read a marker-shaped element in a cell as slice 1 does (Q80): in a
document whose ground truth has footnotes, it is free in any cell, kept or set apart,
whichever reading is closer to the reference. This module lists the readings; each metric
takes the one closest to the reference cell it compares with.

What is reused, by calling it
-----------------------------
* **Marker-shaped** is :mod:`docularity.scoring.html_dom`'s one statement of it, carried as
  the marker-shaped elements of each word of a unit (:attr:`docularity.scoring.pieces.
  TextPiece.elements`), and a word is read with some of them set apart by
  :meth:`docularity.scoring.pieces.TextPiece.read`. An element inside another that is set
  apart goes with it (Q58, ADR 0022 B6); an element whose text reaches over several words
  is decided once for all of them.
* **The condition** is slice 1's ``markers_possible``: the ground truth has at least one
  footnote. The caller passes it, as it passes it to :func:`docularity.scoring.tables.
  compare_tables`. Without it, a marker-shaped element is content and there is one reading.

The readings
------------
A reading is the cell's text with a set of its marker-shaped elements set apart: every
whitespace-delimited word normalized as policy section 5 says, the words joined by single
spaces, a word left empty by the elements set apart left out. A typed list label stays text
in every reading (S15-Q5: no tolerance for it).

With ``k`` marker-shaped elements in the cell, nested ones counted:

* ``k`` = 0, or no footnotes: one reading, everything kept.
* 1 <= ``k`` <= :data:`MAX_ELEMENTS_ONE_BY_ONE` (3): "tried one by one" means **every
  subset** of the elements is set apart, each element kept or set apart independently of
  the others: 2**k subsets, so at most 8 readings.
* ``k`` > 3: two readings, everything kept and everything set apart.

Order: the subsets by size, the empty one first, and within a size in the order of
:func:`itertools.combinations` over the elements in the order they open; so the first
reading keeps everything and is the cell's whole visible text. Readings that come out the
same text are listed once, at their first place.
"""

from __future__ import annotations

import itertools
from collections.abc import Hashable
from typing import Final

from docularity.scoring.pieces import UnitText

#: Up to this many marker-shaped elements in a cell, every subset is set apart in turn;
#: beyond it, only none and all of them.
MAX_ELEMENTS_ONE_BY_ONE: Final = 3


def _unit_key(piece_number: int, key: object) -> Hashable:
    """An element's key in the unit: an element number is the unit's own (it is numbered
    when the cell is read); any other key belongs to its word."""
    return key if isinstance(key, int) else (piece_number, repr(key))


def marker_elements(text: UnitText) -> tuple[Hashable, ...]:
    """The marker-shaped elements of a cell's text, each once, in the order they open."""
    found: dict[Hashable, None] = {}
    for number, piece in enumerate(text.pieces):
        for key in piece.elements:
            found.setdefault(_unit_key(number, key), None)
    return tuple(found)


def reading(text: UnitText, apart: frozenset[Hashable]) -> str:
    """The cell's text with the marker-shaped elements in ``apart`` set apart."""
    words: list[str] = []
    for number, piece in enumerate(text.pieces):
        if not piece.parts:
            words.extend(piece.words())
            continue
        inline = [_unit_key(number, key) not in apart for key in piece.elements]
        word = "".join(piece.read(inline)[0])
        if word:
            words.append(word)
    return " ".join(words)


def cell_readings(text: UnitText, *, markers_possible: bool) -> tuple[str, ...]:
    """The readings of an output cell's text, everything kept first (see the module
    docstring for the rule and the order)."""
    elements = marker_elements(text) if markers_possible else ()
    if len(elements) > MAX_ELEMENTS_ONE_BY_ONE:
        subsets = [frozenset[Hashable](), frozenset(elements)]
    else:
        subsets = [
            frozenset(chosen)
            for size in range(len(elements) + 1)
            for chosen in itertools.combinations(elements, size)
        ]
    return tuple(dict.fromkeys(reading(text, subset) for subset in subsets))
