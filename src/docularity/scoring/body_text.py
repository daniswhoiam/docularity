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
table cells.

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
    found nowhere whole; the copies of merged values that C3 absorbs;
  - **counted:** every other token of the body stream, typed list labels read as content
    included (a typed label set apart is free, as in ``text_f1``); every held occurrence of a
    footnote line (Q93: a note written again costs precision); every held header or footer
    copy that C4 leaves in the pool; every marker-shaped element that C5 counts, its tokens
    written after the rest of its piece, joined to it.
* **Left out:** every piece and occurrence in a table cell (tables are left out on both sides,
  S15-Q2 (a)).
* **Characters.** A fragment's characters are its tokens joined. Fragments of one output word
  stay joined; fragments of different words are separated by one space.

C2, C3 and C5 decide by counts, or keep the positions of what they take inside the allocator.
They are replayed here on the allocator's own inputs, and each replay is checked against the
allocator's own result (:class:`ReplayError`). How the output text is read is the one place
where ``ned`` depends on the allocation; another normalization or unit is a function of the two
texts this module returns.

Limits, stated:

* **Which held copies C4 makes neutral** (ADR 0038, open point): C4 decides how many copies of
  a line text are neutral (``c``), not which. Where it makes some but not all of them neutral,
  the last ``c`` in output order are taken as the neutral ones. This happens only when the
  body's own text equals the line (the correction ``K``) or the pool lacks the tokens; the
  tokens counted are the same either way, only their place differs. No output of the slice-1
  run and no agreed fixture reaches it.
* An element that C5 counts in a word cut on a reading (O3) is written after the piece the
  allocator gives it to; no output of the slice-1 run has one.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from docularity.scoring.allocation import (
    Allocation,
    Occurrence,
    _Allocator,  # pyright: ignore[reportPrivateUsage]
    _available,  # pyright: ignore[reportPrivateUsage]
    _Block,  # pyright: ignore[reportPrivateUsage]
    _common,  # pyright: ignore[reportPrivateUsage]
    _is_backlink,  # pyright: ignore[reportPrivateUsage]
    _Out,  # pyright: ignore[reportPrivateUsage]
    _ReadingCut,  # pyright: ignore[reportPrivateUsage]
)
from docularity.scoring.allocation_reference import AllocationReference
from docularity.scoring.metrics.text_f1 import PieceReading, find_occurrences
from docularity.scoring.pieces import OutputBlock, TextPiece
from docularity.scoring.tree_edit import levenshtein

#: Where a token the allocation counts is: (piece index, offset in the piece's running tokens)
#: for the body stream, (-1 - occurrence number, offset in its line) for a held occurrence.
type Position = tuple[int, int]

#: An output word: (block, word index in the block). A held header or footer line, which is no
#: word of its own, gets (block, -1 - its first atom).
type WordKey = tuple[int, int]


class ReplayError(RuntimeError):
    """A replay of C2, C3 or C5 did not take what the allocator took: the allocator changed and
    this module was not changed with it."""


@dataclass(frozen=True)
class Fragment:
    """A stretch of the output text: tokens of one output word, in order."""

    word: WordKey
    tokens: tuple[str, ...]
    at: tuple[int, int, int]
    """Where it stands: (block, first atom, order in the body stream)."""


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
    """The reference text and the output text (see the module docstring)."""
    recorder = _Recorder(reference, output)
    allocation = recorder.run()
    fragments = recorder.fragments(allocation)
    return BodyTexts(
        reference=reference_text(reference),
        output=_joined(fragments),
        fragments=tuple(fragments),
        allocation=allocation,
    )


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


class _Recorder(_Allocator):
    """The allocator of ADR 0028, unchanged, keeping what its last steps saw.

    Every override calls the allocator's own method and returns its result; nothing decided is
    changed (``tests/scoring/test_ned.py`` holds the allocation equal to
    :func:`docularity.scoring.allocation.allocate`'s). ``run`` builds and reads the body stream
    twice, in B1 and in B5; the second is the one kept.
    """

    def __init__(self, reference: AllocationReference, output: Sequence[OutputBlock]) -> None:
        super().__init__(reference, output)
        self._words: list[WordKey] = []
        self._word: WordKey = (-1, -1)
        self.stream: tuple[
            list[TextPiece], list[tuple[int, int, int]], set[int], dict[int, list[tuple[str, ...]]]
        ] = ([], [], set(), {})
        self.stream_words: list[WordKey] = []
        self.readings: list[PieceReading] = []
        self.taken_c2: set[Position] = set()
        self.taken_c3: set[Position] = set()
        self.counted_c5: dict[int, list[tuple[str, ...]]] = {}

    # ------------------------------------------------------------------ the body stream

    def _stream(
        self, include: set[str]
    ) -> tuple[
        list[TextPiece], list[tuple[int, int, int]], set[int], dict[int, list[tuple[str, ...]]]
    ]:
        self._words = []
        result = super()._stream(include)
        self._tag(len(result[0]))
        self.stream, self.stream_words = result, self._words
        return result

    def _tag(self, count: int) -> None:
        """Pieces appended since the last tag belong to the word being emitted."""
        self._words.extend([self._word] * (count - len(self._words)))

    def _emit_runs(
        self,
        block: _Block,
        index: int,
        atoms: list[int],
        excluded: frozenset[int],
        include: set[str],
        label_atoms: set[tuple[int, int]],
        owner: dict[tuple[int, int], Occurrence],
        out: _Out,
        *,
        whole_ok: bool,
    ) -> None:
        self._word = (block.number, index)
        super()._emit_runs(
            block, index, atoms, excluded, include, label_atoms, owner, out, whole_ok=whole_ok
        )
        self._tag(len(out.pieces))

    def _emit_side(
        self,
        block: _Block,
        index: int,
        cutter: Occurrence,
        cut: _ReadingCut,
        include: set[str],
        out: _Out,
    ) -> None:
        self._word = (block.number, index)
        super()._emit_side(block, index, cutter, cut, include, out)
        self._tag(len(out.pieces))

    def _held_line(self, block: _Block, current: Occurrence, out: _Out) -> None:
        self._tag(len(out.pieces))
        word = self._word
        self._word = (block.number, -1 - current.start)
        super()._held_line(block, current, out)
        self._tag(len(out.pieces))
        self._word = word

    def _read(self, pieces: list[TextPiece], visible: set[int]) -> list[PieceReading]:
        readings = super()._read(pieces, visible)
        self.readings = readings
        return readings

    # ------------------------------------------------------------------ C3

    def _merged_copies(
        self,
        sequences: dict[int, list[tuple[str, str, int]]],
        pool: Counter[str],
        neutral: Counter[str],
    ) -> tuple[dict[int, int], set[int]]:
        copies, absorbed = super()._merged_copies(sequences, pool, neutral)
        self.taken_c3 = self._replay_merged(sequences, copies)
        return copies, absorbed

    def _replay_merged(
        self, sequences: dict[int, list[tuple[str, str, int]]], copies: dict[int, int]
    ) -> set[Position]:
        """C3's absorbed copies, at their positions: the occurrences of each merged value found
        as C3 finds them, in output order; the ``own_out`` first are the body's own, the next
        ``copies_v`` are absorbed (``allocation.py``, ``_merged_copies``)."""
        origin = _origins(sequences)
        masked: set[tuple[int, int]] = set()
        taken: set[Position] = set()
        for number, value in enumerate(self.ref.merged):
            count = copies.get(number, 0)
            if count <= 0:
                continue
            found: list[tuple[int, list[int]]] = []
            for block in sorted(sequences):
                if self.blocks[block].in_cell:
                    continue
                entries = sequences[block]
                visible = [
                    (position, token)
                    for position, (token, kind, _) in enumerate(entries)
                    if kind in ("body", "held") and (block, position) not in masked
                ]
                tokens: list[str | None] = [token for _, token in visible]
                for start in find_occurrences(tokens, value.tokens):
                    positions = [visible[start + k][0] for k in range(len(value.tokens))]
                    kinds = {(entries[p][1], entries[p][2]) for p in positions}
                    if len(kinds) == 1 and next(iter(kinds))[0] == "held":
                        continue
                    found.append((block, positions))
            absorbed = found[value.own_out : value.own_out + count]
            if len(absorbed) != count:
                raise ReplayError(
                    f"C3: {len(absorbed)} copies of merged value {number}, not {count}"
                )
            for block, positions in absorbed:
                for position in positions:
                    masked.add((block, position))
                    if (block, position) in origin:
                        taken.add(origin[block, position])
        return taken

    # ------------------------------------------------------------------ C2

    def _partial(
        self,
        where: list[tuple[int, int, int]],
        readings: list[PieceReading],
        visible: set[int],
        pool: Counter[str],
        credited_tokens: Counter[str],
        credits: dict[int, Occurrence | None],
    ) -> tuple[dict[int, tuple[int, int, int, Fraction, Fraction] | None], Fraction, Fraction]:
        before = Counter(pool)
        result = super()._partial(where, readings, visible, pool, credited_tokens, credits)
        taken, tokens = self._replay_partial(where, readings, visible, before, result[0])
        if +(before - tokens) != +pool:
            raise ReplayError("C2: the replay took other tokens than the allocator")
        self.taken_c2 = taken
        return result

    def _runs(
        self,
        text: int | None,
        where: list[tuple[int, int, int]],
        readings: list[PieceReading],
        visible: set[int],
    ) -> list[tuple[int, list[str], list[Position]]]:
        """C2's runs of stretch material for a requirement of header or footer text ``text``
        (None for a footnote), with the position of each token: ``allocation.py``,
        ``stretches_for``."""
        claimed = {
            (o.block, a)
            for o in self.occurrences
            if o.role.startswith("claimed")
            for a in o.atoms()
        }
        owner_of_visible = self._held_owners(where, visible)
        number_of = {id(occurrence): k for k, occurrence in enumerate(self.occurrences)}
        own_copies = {c.line for c in self._distinct_copy_lines() if c.text == text}
        runs: list[tuple[int, list[str], list[Position]]] = []
        current: list[str] = []
        places: list[Position] = []
        current_block, last_end = -1, -1
        for index, (block, low, high) in enumerate(where):
            tokens: Sequence[str]
            token_places: list[Position]
            if index in visible:
                owner = owner_of_visible.get(index)
                material = (
                    owner is not None
                    and text is not None
                    and owner.line in own_copies
                    and not self.blocks[owner.block].in_cell
                )
                tokens = self.lines[owner.line] if material and owner is not None else ()
                key = -1 - number_of[id(owner)] if owner is not None else 0
                token_places = [(key, offset) for offset in range(len(tokens))]
            else:
                material = (block, low) not in claimed and index not in self._stream_claimed
                tokens = readings[index][0]
                token_places = [(index, offset) for offset in range(len(tokens))]
            if not material or not (block == current_block and low == last_end):
                if current:
                    runs.append((current_block, current, places))
                current, places = [], []
            if material:
                current.extend(tokens)
                places.extend(token_places)
            current_block, last_end = block, high
        if current:
            runs.append((current_block, current, places))
        return runs

    def _replay_partial(
        self,
        where: list[tuple[int, int, int]],
        readings: list[PieceReading],
        visible: set[int],
        pool: Counter[str],
        partial: dict[int, tuple[int, int, int, Fraction, Fraction] | None],
    ) -> tuple[set[Position], Counter[str]]:
        """The positions of the tokens C2 takes from the pool: for each requirement it credits,
        in order, the stretch it chose (the first in output order with the block, start,
        length, distance and weight it recorded, as its tie-break takes), and the common
        subsequence of available positions it takes there."""
        pool = Counter(pool)
        taken: set[Position] = set()
        tokens_taken: Counter[str] = Counter()
        for number, requirement in enumerate(self.ref.requirements):
            entry = partial.get(number)
            if entry is None:
                continue
            block, start, length, distance, weight = entry
            line = self.lines[requirement.line]
            for run_block, tokens, places in self._runs(requirement.text, where, readings, visible):
                if run_block != block or len(tokens) < start + length:
                    continue
                if requirement.kind == "region" and self.blocks[run_block].in_cell:
                    continue
                stretch = tokens[start : start + length]
                if Fraction(levenshtein(stretch, line), max(len(stretch), len(line))) != distance:
                    continue
                count, used = _common(stretch, line, _available(stretch, pool))
                if min(Fraction(count), (1 - distance) * len(line)) != weight:
                    continue
                for position in used:
                    pool[stretch[position]] -= 1
                    tokens_taken[stretch[position]] += 1
                    taken.add(places[start + position])
                break
            else:
                raise ReplayError(f"C2: no stretch for requirement {number} as recorded")
        return taken, tokens_taken

    # ------------------------------------------------------------------ C5

    def _markers(
        self,
        readings: list[PieceReading],
        cut_elements: dict[int, list[tuple[str, ...]]],
        absorbed: set[int],
    ) -> tuple[int, int, int]:
        result = super()._markers(readings, cut_elements, absorbed)
        counted = self._replay_markers(readings, cut_elements, absorbed)
        if sum(len(tokens) for groups in counted.values() for tokens in groups) != result[0]:
            raise ReplayError("C5: the replay counted other elements than the allocator")
        self.counted_c5 = counted
        return result

    def _replay_markers(
        self,
        readings: list[PieceReading],
        cut_elements: dict[int, list[tuple[str, ...]]],
        absorbed: set[int],
    ) -> dict[int, list[tuple[str, ...]]]:
        """The elements C5 counts, by piece: in output order, the back-links freed by absorbed
        copies and the first ``A`` others are free (``allocation.py``, ``_markers``)."""
        freed = self.copy_elements
        candidates: list[tuple[int, bool, tuple[str, ...]]] = []
        for index, (_, apart) in enumerate(readings):
            groups = [tokens for _key, tokens in apart if tokens] + cut_elements.get(index, [])
            for tokens in groups:
                if index in absorbed:
                    freed += 1
                else:
                    candidates.append((index, _is_backlink(tokens), tokens))
        backlinks_free = freed
        allowance = self.ref.allowance
        counted: dict[int, list[tuple[str, ...]]] = {}
        for index, is_backlink, tokens in candidates:
            if is_backlink and backlinks_free > 0:
                backlinks_free -= 1
                continue
            if allowance > 0:
                allowance -= 1
                continue
            counted.setdefault(index, []).append(tokens)
        return counted

    # ------------------------------------------------------------------ the output text

    def fragments(self, allocation: Allocation) -> list[Fragment]:
        """The output text's fragments in output order (see the module docstring)."""
        pieces, where, visible, _ = self.stream
        removed = self.taken_c2 | self.taken_c3
        found: list[Fragment] = []
        for index in range(len(pieces)):
            block, low, _ = where[index]
            if index in visible or self.blocks[block].in_cell:
                continue
            running = self.readings[index][0]
            tokens = [
                token for offset, token in enumerate(running) if (index, offset) not in removed
            ]
            for group in self.counted_c5.get(index, []):
                tokens.extend(group)
            found.append(Fragment(self.stream_words[index], tuple(tokens), (block, low, index)))
        for number in sorted(self._counted_held(allocation)):
            occurrence = allocation.occurrences[number]
            if not self.blocks[occurrence.block].in_cell:
                found.extend(self._held_fragments(number, occurrence, removed))
        found.sort(key=lambda fragment: fragment.at)
        return found

    def _counted_held(self, allocation: Allocation) -> set[int]:
        """The held occurrences whose tokens ``text_f1`` leaves in its pool, by number: every
        held note copy (Q93); a header or footer copy that is the text's own writing in another
        split (C4, version 4.2), or that C4 does not make neutral. C4 makes ``c`` copies of a
        line text neutral; the last ``c`` in output order are taken (see the module docstring).
        A held occurrence in a surplus copy's cell is neutral with the copy (A4)."""
        counted: set[int] = set()
        eligible: dict[int, list[int]] = {}
        for number, occurrence in enumerate(allocation.occurrences):
            if occurrence.role != "held" or occurrence.in_copy:
                continue
            if self.ref.lines[occurrence.line].footnote_only or self._own_writing(occurrence):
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
        self, number: int, occurrence: Occurrence, removed: set[Position]
    ) -> list[Fragment]:
        """A held occurrence's words where the output has them, on its tentative reading, without
        the tokens C2 or C3 took. Its words are read as the allocator reads an occurrence
        (``allocation.py``, ``_running``): a cut word's side as the cut gives it, a whole marker
        word on the occurrence's reading, any other word as its atoms. Their tokens in order
        are the line's, which the positions of C2 and C3 count in."""
        block = self.blocks[occurrence.block]
        words: list[tuple[int, tuple[str, ...]]] = []
        if occurrence.head is not None:
            words.append((occurrence.head.word, occurrence.head.tokens))
        cut = {c.word for c in (occurrence.head, occurrence.tail) if c is not None}
        atoms = set(occurrence.atoms())
        for w in sorted({block.atoms[a].word for a in atoms} - cut):
            word = block.words[w]
            if w in occurrence.readings:
                words.append((w, word.piece.read(occurrence.readings[w])[0]))
                continue
            offsets = [block.atoms[a].offset for a in block.word_range(w) if a in atoms]
            offsets = [offset for offset in offsets if offset >= 0]
            words.append((w, word.apart[min(offsets) : max(offsets) + 1] if offsets else ()))
        if occurrence.tail is not None:
            words.append((occurrence.tail.word, occurrence.tail.tokens))
        line = self.lines[occurrence.line]
        key = -1 - number
        at = (block.number, occurrence.start, -1)
        if tuple(token for _, tokens in words for token in tokens) != line:
            # not met by any test or run output: every token a word of its own
            return [
                Fragment((block.number, -2 - occurrence.start - k), (token,), at)
                for k, token in enumerate(line)
                if (key, k) not in removed
            ]
        fragments: list[Fragment] = []
        offset = 0
        for w, tokens in words:
            kept = [t for k, t in enumerate(tokens, start=offset) if (key, k) not in removed]
            fragments.append(Fragment((block.number, w), tuple(kept), at))
            offset += len(tokens)
        return fragments


def _origins(sequences: dict[int, list[tuple[str, str, int]]]) -> dict[tuple[int, int], Position]:
    """For each entry of C's per-block sequences that ``text_f1`` counts, its position: the
    entries of one piece are its running tokens in order, and those of one held occurrence
    (``ref`` is -1 minus its number) its line's tokens in order (``allocation.py``,
    ``_final_sequences``)."""
    origin: dict[tuple[int, int], Position] = {}
    for block, entries in sequences.items():
        seen: Counter[int] = Counter()
        for position, (_, kind, ref) in enumerate(entries):
            if kind in ("body", "held", "heldnote"):
                origin[block, position] = (ref, seen[ref])
                seen[ref] += 1
    return origin
