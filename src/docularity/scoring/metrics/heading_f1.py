"""``heading_f1``: F1 over headings matched by text and relative level (SPEC 3.5, policy 3).

Definition (scorer version 1.2.0)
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
has footnotes; each element is kept or set apart as a whole, see
:meth:`docularity.scoring.pieces.UnitText.spells`). If the ground-truth heading
holds footnote references, its text with any of the notes placed inline at
their references is accepted as well, each reference decided on its own and
any number of them (policy section 2: "Inline placement of the footnote text is
also accepted"). The comparison is exact and lists no readings
(:mod:`docularity.scoring.lattice`).

What is marker-shaped is stated once, in :mod:`docularity.scoring.html_dom`
(a run of more than three Unicode superscript digits is cut into pieces of at
most three, each an element of its own: Q76, decided (c)). A document *has
footnotes* when its ground truth has at least one; the output's own footnotes
play no part. In such a document a marker-shaped element is free on any
heading, also on one that holds no reference (Q80, decided (a) for slice 1):
this metric has no marker allowance (``text_f1``, which reads the same headings
as text, counts them against its own). An element inside another (Q58, ADR 0022
B6) is set apart with it as a whole or, if the outer one is kept, decided on
its own. A heading has no typed list label (:mod:`docularity.scoring.labels`):
a number typed in front of a heading's text is part of it.

**Headings that may be left out.** Three kinds of output heading are *optional*:
paired if they can be, and otherwise not counted at all.

* One whose text is a header or footer text of the document (a whole header or
  footer, or one of its paragraphs). Such a text may stand "anywhere (top,
  bottom, or a marked block)" and "counts once, even if the engine repeats it"
  (policy section 2), so an engine may mark it with heading syntax, as often as
  it likes. If the same text is also a heading of the document, one copy can
  be that heading.
* In a document with footnotes, one that holds nothing but markers. The marker
  is "neither rewarded nor penalized" (policy section 2), and it is all there
  is: a ground-truth heading consisting of footnote references alone has no
  text and is not in G either.
* One whose text is such a ground-truth heading with notes placed inline at
  its references ("Inline placement of the footnote text is also accepted",
  policy section 2): it is the same heading as the marker-only one.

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
from docularity.scoring.noted import NotedText
from docularity.scoring.pieces import UnitText
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import HeadingReference

NAME: Final = "heading_f1"
#: Bump on any change to the definition above.
VERSION: Final = "1.2.0"

#: Heading levels run from 1 to 6, so no offset beyond 5 can pair anything.
MAX_OFFSET: Final = 5

#: Offsets in the order they are preferred when they agree equally well.
OFFSETS: Final = (0, *(sign * size for size in range(1, MAX_OFFSET + 1) for sign in (1, -1)))


def applies(reference: HeadingReference) -> bool:
    return len(reference.headings) > 0


class _Texts:
    """What the output headings are compared with, and which of them each spells.

    Whether a heading spells a text does not depend on levels or offsets, so it
    is decided once per heading text (texts with marker-shaped elements are
    distinct wherever they stand, since each element carries its number).
    """

    def __init__(self, reference: HeadingReference) -> None:
        self.markers_possible = reference.n_footnotes > 0
        # Headings without references are the same text when their tokens are.
        counts = Counter(
            (
                heading.level,
                heading.target if heading.target.n_references else NotedText.plain(heading.tokens),
            )
            for heading in reference.headings
        )
        self.capacity = list(counts.values())
        self.kinds = list(counts)
        self.targets = list(dict.fromkeys(target for _, target in self.kinds))
        number_of = {target: number for number, target in enumerate(self.targets)}
        self._by_level: dict[int, list[tuple[int, int]]] = {}
        for index, (level, target) in enumerate(self.kinds):
            self._by_level.setdefault(level, []).append((index, number_of[target]))
        self._plain = {
            target.tokens: number
            for number, target in enumerate(self.targets)
            if not target.n_references
        }
        self._noted = [number for number, target in enumerate(self.targets) if target.n_references]
        self._regions = reference.region_texts
        self._region_targets = [NotedText.plain(text) for text in sorted(reference.region_texts)]
        self._notes_only = reference.notes_only
        self._spelled: dict[UnitText, frozenset[int]] = {}
        self._optional: dict[UnitText, bool] = {}

    def _open(self, text: UnitText) -> bool:
        return self.markers_possible and text.n_markers > 0

    def spelled(self, text: UnitText) -> frozenset[int]:
        """The numbers of the ground-truth texts ``text`` spells."""
        known = self._spelled.get(text)
        if known is not None:
            return known
        found: set[int] = set()
        if self._open(text):
            candidates = range(len(self.targets))
        else:
            plain = self._plain.get(text.inline_tokens)
            if plain is not None:
                found.add(plain)
            candidates = self._noted
        for number in candidates:
            if number not in found and text.spells(
                self.targets[number], markers_possible=self.markers_possible
            ):
                found.add(number)
        result = frozenset(found)
        self._spelled[text] = result
        return result

    def optional(self, heading: OutputHeading) -> bool:
        """True if ``heading`` is left out of the count unless it is paired."""
        text = heading.text
        known = self._optional.get(text)
        if known is not None:
            return known
        if (self.markers_possible and not text.tokens) or (
            not self._open(text) and text.inline_tokens in self._regions
        ):
            result = True
        else:
            result = any(
                text.spells(target, markers_possible=self.markers_possible)
                for target in (
                    *(self._region_targets if self._open(text) else ()),
                    *self._notes_only,
                )
            )
        self._optional[text] = result
        return result

    def open_to(self, heading: OutputHeading, offset: int) -> list[int]:
        """The kinds ``heading`` can be paired with at ``offset``."""
        kinds = self._by_level.get(heading.level - offset, [])
        if not kinds:
            return []
        spelled = self.spelled(heading.text)
        return [index for index, number in kinds if number in spelled]


def score(reference: HeadingReference, headings: Sequence[OutputHeading]) -> MetricScore:
    """Score the heading view of an engine output against a reference."""
    if not applies(reference):
        return MetricScore(value=None)

    kinds = _Texts(reference)
    required = [heading for heading in headings if not kinds.optional(heading)]
    optional = [heading for heading in headings if kinds.optional(heading)]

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
