"""The body text in reading order, as ``ned`` compares it (ADR 0038; S15-Q2 (a), S15-Q3 (a)).

``text_f1`` compares the body's tokens as a multiset. ``ned`` reads the same body text as a
sequence of characters. This module gives both texts, normalized as policy section 5 says up to
and including the collapsing of whitespace; :mod:`docularity.scoring.metrics.ned` compares them.

The reference text
------------------
The body units of the allocation (ADR 0028 R1) that are not table cells, in document order:
headings, paragraphs and list items. Each unit is its normalized words (a footnote reference
contributes nothing), and the units are joined by single spaces. So a unit boundary is a space,
as whitespace is everywhere else.

The output text
---------------
The output's text as the allocation of ADR 0028 leaves it to the body, in output order, outside
table cells. It is read off the allocation the three metrics of slice 1 share
(:func:`docularity.scoring.allocation.allocation_of`), which records where its decisions stand in
the output (:class:`docularity.scoring.allocation.Allocation`, from ``stream`` on).

* **The body stream.** Step B5's pieces, each on its final reading (step T), in output order.
  Credited and held occurrences, labels of notes and surplus copies are holes in it; held
  occurrences of header and footer lines stand in it as pieces without text.
* **The rule:** the output text holds exactly the tokens ``text_f1`` counts, each where the
  output has it. ``text_f1`` counts the body stream's running tokens and the tokens of held
  occurrences (C1); then C3, C4 and C2 make some of them neutral or credit them to a
  requirement, and C5 adds the set-apart tokens of the elements beyond the allowance. So:
  - **set aside:** every credited occurrence (B3, B3b), every label of a note (A2), every
    surplus copy (A4); the held header and footer copies that C4 makes neutral (a header
    written again "counts once"); the tokens of a stretch that C2 credits to a requirement it
    found nowhere whole; the copies of merged values that C3 absorbs (``Allocation.taken``);
  - **counted:** every other token of the body stream, typed list labels read as content
    included (a typed label set apart is free, as in ``text_f1``); every held occurrence of a
    footnote line (Q93: a note written again costs precision); every held header or footer
    copy that C4 leaves in the pool; every marker-shaped element that C5 counts, its tokens
    written after the rest of its piece, joined to it (``Allocation.counted_markers``).
* **Left out:** every piece and occurrence in a table cell (tables are left out on both sides,
  S15-Q2 (a)).
* **Characters.** A fragment's characters are its tokens joined. Fragments of one output word
  stay joined; fragments of different words are separated by one space.

How the output text is read is the one place where ``ned`` depends on the allocation; another
normalization or unit is a function of the two texts this module returns.

Limits, stated (ADR 0038):

* **Output tables without a partner** (S15-Q11): every output table is left out, so a paragraph
  an engine writes inside a table is missing from the output text, and a layout table costs
  nothing.
* **Which held copies C4 makes neutral** (S15-Q12): C4 decides how many copies of a line text
  are neutral (``c``), not which. Where it makes some but not all of them neutral, the last
  ``c`` in output order are taken as the neutral ones. This happens only when the body's own
  text equals the line (the correction ``K``) or the pool lacks the tokens; the tokens counted
  are the same either way, only their place differs. No output of the slice-1 run and no
  agreed fixture reaches it.
* An element that C5 counts in a word cut on a reading (O3) is written after the piece the
  allocator gives it to; no output of the slice-1 run has one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from docularity.scoring.allocation import Allocation, allocation_of
from docularity.scoring.allocation_reference import AllocationReference
from docularity.scoring.pieces import OutputBlock

#: An output word: (block, word index in the block).
type WordKey = tuple[int, int]


@dataclass(frozen=True)
class Fragment:
    """A stretch of the output text: tokens of one output word, in order."""

    word: WordKey
    tokens: tuple[str, ...]
    at: tuple[int, int, int]
    """Where it stands: (block, first atom, order in the body stream; -1 for a held
    occurrence)."""


@dataclass(frozen=True)
class BodyTexts:
    """The two texts ``ned`` compares, and what the output text is made of."""

    reference: str
    output: str
    fragments: tuple[Fragment, ...]
    """The output text's fragments in output order (the tests of ADR 0038 read them)."""
    allocation: Allocation


def reference_text(reference: AllocationReference) -> str:
    """The body units that are not table cells, as normalized words joined by single spaces."""
    return " ".join(word for unit in reference.units if not unit.cell for word in unit.words)


def body_texts(reference: AllocationReference, output: Sequence[OutputBlock]) -> BodyTexts:
    """The reference text and the output text (see the module docstring), from the allocation
    the other metrics of the same output share."""
    allocation = allocation_of(reference, output)
    fragments = output_fragments(reference, output, allocation)
    return BodyTexts(
        reference=reference_text(reference),
        output=_joined(fragments),
        fragments=tuple(fragments),
        allocation=allocation,
    )


def output_fragments(
    reference: AllocationReference, output: Sequence[OutputBlock], allocation: Allocation
) -> list[Fragment]:
    """The output text's fragments in output order (see the module docstring)."""
    taken = allocation.taken
    found: list[Fragment] = []
    for index, piece in enumerate(allocation.stream):
        if piece.visible or output[piece.block].in_cell:
            continue
        tokens = [t for offset, t in enumerate(piece.tokens) if (index, offset) not in taken]
        for group in allocation.counted_markers.get(index, ()):
            tokens.extend(group)
        found.append(
            Fragment((piece.block, piece.word), tuple(tokens), (piece.block, piece.atom, index))
        )
    for number in sorted(_counted_held(reference, allocation)):
        occurrence = allocation.occurrences[number]
        if not output[occurrence.block].in_cell:
            found.extend(_held_fragments(reference, allocation, number))
    found.sort(key=lambda fragment: fragment.at)
    return found


def _joined(fragments: Sequence[Fragment]) -> str:
    """Fragments of one output word are joined, of different words separated by one space."""
    parts: list[str] = []
    last: WordKey | None = None
    for fragment in fragments:
        text = "".join(fragment.tokens)
        if not text:
            continue
        if parts and fragment.word != last:
            parts.append(" ")
        parts.append(text)
        last = fragment.word
    return "".join(parts)


def _counted_held(reference: AllocationReference, allocation: Allocation) -> set[int]:
    """The held occurrences whose tokens ``text_f1`` leaves in its pool, by number: every held
    note copy (Q93); a header or footer copy that is the text's own writing in another split
    (C4, version 4.2), or that C4 does not make neutral. C4 makes ``c`` copies of a line text
    neutral; the last ``c`` in output order are taken (S15-Q12). A held occurrence in a surplus
    copy's cell is neutral with the copy (A4)."""
    counted: set[int] = set()
    eligible: dict[int, list[int]] = {}
    for number, occurrence in enumerate(allocation.occurrences):
        if occurrence.role != "held" or occurrence.in_copy:
            continue
        if reference.lines[occurrence.line].footnote_only or number in allocation.own_writing:
            counted.add(number)
        else:
            eligible.setdefault(occurrence.line, []).append(number)
    for line, numbers in eligible.items():
        numbers.sort(
            key=lambda n: (allocation.occurrences[n].block, allocation.occurrences[n].start)
        )
        neutral = allocation.header_copies.get(line, 0)
        counted.update(numbers[: len(numbers) - neutral])
    return counted


def _held_fragments(
    reference: AllocationReference, allocation: Allocation, number: int
) -> list[Fragment]:
    """A held occurrence's words where the output has them, on its tentative reading
    (``Allocation.held_words``), without the tokens C2 or C3 took. Their tokens in order are
    its line's, which the positions in ``Allocation.taken`` count in."""
    occurrence = allocation.occurrences[number]
    block = occurrence.block
    words = allocation.held_words[number]
    line = reference.lines[occurrence.line].tokens
    key = -1 - number
    at = (block, occurrence.start, -1)
    if tuple(token for _, tokens in words for token in tokens) != line:
        # not met by any test or run output: every token a word of its own
        return [
            Fragment((block, -2 - occurrence.start - k), (token,), at)
            for k, token in enumerate(line)
            if (key, k) not in allocation.taken
        ]
    fragments: list[Fragment] = []
    offset = 0
    for word, tokens in words:
        kept = [t for k, t in enumerate(tokens, start=offset) if (key, k) not in allocation.taken]
        fragments.append(Fragment((block, word), tuple(kept), at))
        offset += len(tokens)
    return fragments
