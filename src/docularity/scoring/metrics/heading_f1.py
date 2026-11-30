"""``heading_f1``: F1 over headings matched by text and relative level (SPEC 3.5, policy 3).

Definition (scorer version 1.0.0)
---------------------------------
**Ground truth.** G is the list of headings of the document body that have
text, each a pair ``(level, tokens)`` with level 1 to 6. Headers and footers
are "not part of the heading sequence" (policy section 2).

**Output.** O is the list of heading elements of the output that hold text
(:func:`docularity.scoring.candidate.output_headings`): Markdown headings and
HTML ``<h1>`` to ``<h6>`` alike, wherever they stand. An output heading whose
text is a header or footer text of the document, and not the text of any
ground-truth heading, is left out of O: such a text is not part of the heading
sequence on either side, whatever markup an engine gives it.

**Matching.** For a level offset ``d``, an output heading can be paired with a
ground-truth heading if

* one of its readings is exactly the ground-truth heading's token sequence (a
  heading has more than one reading only if it contains marker-shaped elements
  and the document has footnotes, see
  :class:`docularity.scoring.pieces.UnitText`), and
* ``output level - ground-truth level == d``.

``m(d)`` is the size of a maximum matching: the largest number of pairs with
every heading in at most one pair. Order plays no part, so the headings are
compared as multisets (decided by the maintainer on 2026-11-30).

**Relative levels** (policy section 3: "The scorer finds the single global
level offset that maximizes agreement, then compares levels after that shift").
``matched = max over d in -5..5 of m(d)``. An engine that writes every heading
one level deeper, or renders the title as level 1 and everything else one below
its style, loses nothing; one that shifts only some headings loses those. Where
several offsets agree equally well, the reported one is the smallest in
magnitude, a positive one before a negative one.

**Score.** ::

    precision = matched / |O|        recall = matched / |G|
    F1        = 2 * matched / (|O| + |G|)

Precision is 0 when the output has no headings. A heading written as a bold
paragraph is not a heading element, so it is missing here, while its text still
counts in ``text_f1`` (policy section 3).

The metric applies to every document whose ground truth has at least one
heading with text. That is decided by the ground truth alone.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import Final

from docularity.scoring.candidate import OutputHeading
from docularity.scoring.matching import max_matching
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import HeadingReference

NAME: Final = "heading_f1"
#: Bump on any change to the definition above.
VERSION: Final = "1.0.0"

#: Heading levels run from 1 to 6, so no offset beyond 5 can pair anything.
MAX_OFFSET: Final = 5

#: Offsets in the order they are preferred when they agree equally well.
OFFSETS: Final = (0, *(sign * size for size in range(1, MAX_OFFSET + 1) for sign in (1, -1)))


def applies(reference: HeadingReference) -> bool:
    return len(reference.headings) > 0


def counted_headings(
    reference: HeadingReference, headings: Sequence[OutputHeading]
) -> list[OutputHeading]:
    """The output headings that are part of the heading sequence."""
    markers_possible = reference.n_footnotes > 0
    return [
        heading
        for heading in headings
        if not any(
            reading in reference.outside
            for reading in heading.text.readings_when(markers_possible=markers_possible)
        )
    ]


def matches_at(reference: HeadingReference, headings: Sequence[OutputHeading], offset: int) -> int:
    """``m(offset)``: the size of a maximum matching at one level offset."""
    kinds: dict[tuple[int, tuple[str, ...]], int] = {}
    capacity: list[int] = []
    for key, count in Counter(
        (heading.level, heading.tokens) for heading in reference.headings
    ).items():
        kinds[key] = len(capacity)
        capacity.append(count)
    markers_possible = reference.n_footnotes > 0
    options = [
        [
            kinds[key]
            for reading in heading.text.readings_when(markers_possible=markers_possible)
            if (key := (heading.level - offset, reading)) in kinds
        ]
        for heading in headings
    ]
    return max_matching(options, capacity)


def score(reference: HeadingReference, headings: Sequence[OutputHeading]) -> MetricScore:
    """Score the heading view of an engine output against a reference."""
    if not applies(reference):
        return MetricScore(value=None)

    counted = counted_headings(reference, headings)
    matched, offset = 0, 0
    for candidate in OFFSETS:
        found = matches_at(reference, counted, candidate)
        if found > matched:
            matched, offset = found, candidate

    n_reference = len(reference.headings)
    n_output = len(counted)
    return MetricScore(
        value=2 * matched / (n_output + n_reference),
        precision=matched / n_output if n_output else 0.0,
        recall=matched / n_reference,
        counts={
            "matched": matched,
            "reference": n_reference,
            "output": n_output,
            "left_out": len(headings) - n_output,
            "offset": offset,
        },
    )
