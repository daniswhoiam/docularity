"""The Levenshtein distance of long sequences: Myers' bit-vector algorithm, global form.

``ned`` compares a document's whole body text with an engine's, tens of thousands of characters
each (ADR 0038). The plain dynamic programme (:func:`docularity.scoring.tree_edit.levenshtein`)
fills one cell at a time, ``m * n`` steps in Python: minutes for two such texts. This module
computes the same number column by column, a whole column at once, with the column held as bit
vectors in Python integers.

Definition
----------
The distance between ``a`` and ``b`` is the least number of single-symbol insertions, deletions
and substitutions, each costing 1, that turn ``a`` into ``b`` (Levenshtein 1966; the table of
Wagner and Fischer 1974). A symbol is an item of the sequence: a code point of a ``str``, or any
hashable item. Symbols are compared with ``==``.

Algorithm
---------
Let ``p`` be the shorter sequence (``m`` symbols, the rows of the table) and ``t`` the longer
(``n`` symbols, the columns), and ``D[i][j]`` the distance of ``p[:i]`` and ``t[:j]``. Adjacent
cells differ by -1, 0 or +1 (Ukkonen 1985), so a column is described by two bit vectors of
``m`` bits: ``Pv`` has bit ``i - 1`` set where ``D[i][j] - D[i - 1][j] = +1`` and ``Mv`` where
it is -1. ``Peq[c]`` has bit ``i - 1`` set where ``p[i - 1] == c``. Myers (1999) derives the next
column from the previous one and ``Eq = Peq[t[j - 1]]`` with a constant number of bitwise
operations and one addition, through the horizontal deltas ``Ph`` and ``Mh`` of the column
(bit ``i - 1`` for row ``i``)::

    Xv = Eq | Mv
    Xh = (((Eq & Pv) + Pv) ^ Pv) | Eq
    Ph = Mv | ~(Xh | Pv)
    Mh = Pv & Xh
    score += 1 if bit m - 1 of Ph, -1 if bit m - 1 of Mh       (row m: D[m][j] - D[m][j - 1])
    Ph = (Ph << 1) | 1
    Mh = Mh << 1
    Pv = Mh | ~(Xv | Ph)
    Mv = Ph & Xv

Myers' paper searches for ``p`` anywhere in ``t``, where the first row of the table is 0. For the
distance of the two whole sequences the first row is ``D[0][j] = j``: every horizontal delta of
row 0 is +1, which enters the column as the 1 shifted into ``Ph`` (Hyyrö 2001, 2003). The first
column is ``D[i][0] = i``: ``Pv`` starts with all ``m`` bits set, ``Mv`` empty, and the score at
``D[m][0] = m``. After the last column the score is ``D[m][n]``.

Two details of this implementation, neither of which changes a value:

* **A common prefix and suffix are removed first.** If ``a[-1] == b[-1]`` then
  ``D[i][j] = D[i - 1][j - 1]``: the diagonal candidate is ``D[i - 1][j - 1]`` and the other two
  are at least ``D[i - 1][j - 1] - 1 + 1`` because neighbouring cells differ by at most 1. So a
  common suffix can be dropped, and a common prefix too, the distance being the same for both
  sequences reversed. Near-identical texts, the usual case, then cost little.
* **No masking at every step.** ``~x`` is written ``mask ^ x``, which complements the low ``m``
  bits and keeps the vectors non-negative. Every operation used carries information only
  upwards (``&``, ``|``, ``^``, ``+`` and ``<<``), so bits at ``m`` and above never change a bit
  below ``m``; they are cleared every :data:`_TRIM_EVERY` columns only so that the integers stay
  at about ``m`` bits.

Time ``O(n * m / w)`` with ``w`` the digit size of Python's integers, plus ``O(m)`` to build
``Peq``; memory one integer of at most ``m`` bits per distinct symbol of ``p`` that ``t`` also
holds. Measured in ADR 0038: two unrelated texts of 60,000 characters in about a second.

Sources: G. Myers, "A fast bit-vector algorithm for approximate string matching based on dynamic
programming", Journal of the ACM 46(3) (1999) 395-415. H. Hyyrö, "Explaining and extending the
bit-parallel approximate string matching algorithm of Myers", technical report A-2001-10,
University of Tampere (2001); H. Hyyrö, "A bit-vector algorithm for computing Levenshtein and
Damerau edit distances", Nordic Journal of Computing 10(1) (2003) 29-39, read in its Prague
Stringology Conference 2002 version (www.stringology.org/event/2002/p6.html). E. Ukkonen,
"Algorithms for approximate string matching", Information and Control 64 (1985) 100-118, for the
deltas. R. A. Wagner and M. J. Fischer, "The string-to-string correction problem", Journal of the
ACM 21(1) (1974) 168-173.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from typing import Final

#: Columns between two clearings of the bits above the pattern (see the module docstring).
_TRIM_EVERY: Final = 64


def levenshtein_distance(first: Sequence[Hashable], second: Sequence[Hashable]) -> int:
    """The Levenshtein distance of two sequences, in symbols (see the module docstring)."""
    start = 0
    limit = min(len(first), len(second))
    while start < limit and first[start] == second[start]:
        start += 1
    end_first, end_second = len(first), len(second)
    while start < min(end_first, end_second) and first[end_first - 1] == second[end_second - 1]:
        end_first -= 1
        end_second -= 1
    a = first[start:end_first]
    b = second[start:end_second]
    if len(a) > len(b):
        a, b = b, a
    if not a:
        return len(b)
    return _columns(a, b)


def _match_vectors(pattern: Sequence[Hashable], wanted: set[Hashable]) -> dict[Hashable, int]:
    """``Peq``: for each symbol of ``pattern`` that is in ``wanted``, the integer whose bit ``i``
    is set where ``pattern[i]`` is that symbol. Each integer is built once from its bytes."""
    positions: dict[Hashable, list[int]] = {}
    for index, symbol in enumerate(pattern):
        if symbol in wanted:
            positions.setdefault(symbol, []).append(index)
    vectors: dict[Hashable, int] = {}
    for symbol, indexes in positions.items():
        raw = bytearray(indexes[-1] // 8 + 1)
        for index in indexes:
            raw[index >> 3] |= 1 << (index & 7)
        vectors[symbol] = int.from_bytes(raw, "little")
    return vectors


def _columns(pattern: Sequence[Hashable], text: Sequence[Hashable]) -> int:
    """``D[m][n]`` for a non-empty ``pattern`` no longer than ``text``, column by column."""
    m = len(pattern)
    mask = (1 << m) - 1
    top = m - 1
    peq = _match_vectors(pattern, set(text))
    lookup = peq.get
    pv = mask
    mv = 0
    score = m
    for column, symbol in enumerate(text, start=1):
        eq = lookup(symbol, 0)
        xv = eq | mv
        xh = (((eq & pv) + pv) ^ pv) | eq
        ph = mv | (mask ^ (xh | pv))
        mh = pv & xh
        if (ph >> top) & 1:
            score += 1
        elif (mh >> top) & 1:
            score -= 1
        ph = (ph << 1) | 1
        mh <<= 1
        pv = mh | (mask ^ (xv | ph))
        mv = ph & xv
        if not column % _TRIM_EVERY:
            pv &= mask
            mv &= mask
    return score
