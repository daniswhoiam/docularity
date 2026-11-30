"""``heading_f1``: F1 over headings matched by text and relative level (SPEC 3.5, policy 3).

Definition (scorer version 1.1.0)
---------------------------------
**Ground truth.** G is the list of headings of the document body that have
text, each with a level from 1 to 6 and a token sequence. Headers and footers
are "not part of the heading sequence" (policy section 2).

**Output.** The heading elements of the output that hold text
(:func:`docularity.scoring.candidate.output_headings`): Markdown headings and
HTML ``<h1>`` to ``<h6>`` alike, wherever they stand.

**Pairs.** For a level offset ``d``, an output heading can be paired with a
ground-truth heading if ``output level - ground-truth level == d`` and the
output heading's text is the ground-truth heading's text. Text is compared as
token sequences, in every reading of the output heading that is open (a heading
has more than one only if it contains marker-shaped elements and the document
has footnotes, see :class:`docularity.scoring.pieces.UnitText`). If the
ground-truth heading holds a footnote reference, its text with the note placed
inline at the reference is accepted as well (policy section 2: "Inline placement
of the footnote text is also accepted").

**Headings that may be left out.** Two kinds of output heading are *optional*:
paired if they can be, and otherwise not counted at all.

* One whose text is a header or footer text of the document (a whole header or
  footer, or one of its paragraphs). Such a text may stand "anywhere (top,
  bottom, or a marked block)" and "counts once, even if the engine repeats it"
  (policy section 2), so an engine may mark it with heading syntax, as often as
  it likes. If the same text is also a heading of the document, one copy can
  be that heading.
* In a document with footnotes, one that holds nothing but markers. The marker
  is "neither rewarded nor penalized" (policy section 2), and it is all there
  is: a ground-truth heading consisting of a footnote reference alone has no
  text and is not in G either.

**Matching.** ``m(d)`` is the size of a maximum matching at offset ``d``: the
largest number of pairs with every heading in at most one pair. Order plays no
part, so the headings are compared as multisets (decided by the maintainer on
2026-11-30). Among the maximum matchings, one that pairs as many of the
headings that are not optional as possible is used; O(d) is those headings
plus the optional ones it pairs.

**Relative levels** (policy section 3: "The scorer finds the single global
level offset that maximizes agreement, then compares levels after that shift").
The offset ``d`` in -5..5 with the largest ``m(d)`` is used. An engine that
writes every heading one level deeper loses nothing; one that shifts only some
headings loses those. Among offsets with the same ``m(d)``, the one with the
smallest ``|O(d)|`` is used, then the smallest in magnitude, a positive one
before a negative one.

**Score.** With ``matched = m(d)`` and ``O = O(d)``::

    precision = matched / |O|        recall = matched / |G|
    F1        = 2 * matched / (|O| + |G|)

Precision is 0 when no output heading is counted. A heading written as a bold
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
VERSION: Final = "1.1.0"

#: Heading levels run from 1 to 6, so no offset beyond 5 can pair anything.
MAX_OFFSET: Final = 5

#: Offsets in the order they are preferred when they agree equally well.
OFFSETS: Final = (0, *(sign * size for size in range(1, MAX_OFFSET + 1) for sign in (1, -1)))

type _Variants = tuple[tuple[str, ...], ...]


def applies(reference: HeadingReference) -> bool:
    return len(reference.headings) > 0


def is_optional(reference: HeadingReference, heading: OutputHeading) -> bool:
    """True if ``heading`` is left out of the count unless it is paired."""
    markers_possible = reference.n_footnotes > 0
    if markers_possible and not heading.text.tokens:
        return True
    return any(
        heading.text.matches(text, markers_possible=markers_possible)
        for text in reference.region_texts
    )


class _Kinds:
    """The ground-truth headings grouped by level and accepted texts."""

    def __init__(self, reference: HeadingReference) -> None:
        counts = Counter((heading.level, heading.accepted) for heading in reference.headings)
        self.capacity = list(counts.values())
        self._by_text: dict[tuple[int, tuple[str, ...]], list[int]] = {}
        self._by_level: dict[int, list[tuple[int, _Variants]]] = {}
        for index, (level, accepted) in enumerate(counts):
            self._by_level.setdefault(level, []).append((index, accepted))
            for text in accepted:
                self._by_text.setdefault((level, text), []).append(index)
        self._markers_possible = reference.n_footnotes > 0

    def open_to(self, heading: OutputHeading, offset: int) -> list[int]:
        """The kinds ``heading`` can be paired with at ``offset``."""
        level = heading.level - offset
        if not (self._markers_possible and heading.text.n_markers):
            return self._by_text.get((level, heading.text.inline_tokens), [])
        return [
            index
            for index, accepted in self._by_level.get(level, [])
            if any(heading.text.matches(text, markers_possible=True) for text in accepted)
        ]


def score(reference: HeadingReference, headings: Sequence[OutputHeading]) -> MetricScore:
    """Score the heading view of an engine output against a reference."""
    if not applies(reference):
        return MetricScore(value=None)

    required = [heading for heading in headings if not is_optional(reference, heading)]
    optional = [heading for heading in headings if is_optional(reference, heading)]
    kinds = _Kinds(reference)

    matched, n_output, offset = 0, len(required), 0
    for candidate in OFFSETS:
        open_required = [kinds.open_to(heading, candidate) for heading in required]
        open_optional = [kinds.open_to(heading, candidate) for heading in optional]
        # Placing the required headings first keeps every one of them that can
        # be paired in the final matching: later items only ever move earlier
        # ones to another kind, never out.
        paired_required = max_matching(open_required, kinds.capacity)
        paired = max_matching([*open_required, *open_optional], kinds.capacity)
        counted = len(required) + paired - paired_required
        if paired > matched or (paired == matched and counted < n_output):
            matched, n_output, offset = paired, counted, candidate

    n_reference = len(reference.headings)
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
