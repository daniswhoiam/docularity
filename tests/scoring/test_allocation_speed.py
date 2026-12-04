"""Three exact speed-ups of the allocation (ADR 0034): the fast code finds what the old one did.

ADR 0028 defines the allocation by its rules, and ``allocation.py`` computes them. ADR 0034
makes three parts of that computation faster without changing any result:

1. A1 (``_from``) stops reading later words once no partial occurrence can continue there.
2. O3 (``_reading_cuts``) builds only the reading cuts that A1 can use, and finds where a
   reading's tokens end by counting the tokens of each prefix as its characters are appended,
   instead of tokenizing every prefix again.
3. The occurrences are indexed once (labels, held occurrences by start) instead of being
   scanned once per block, per visible piece or per label.

The code each change replaced is kept here, word for word as it stood on ``s1`` at 97301fb,
as the definition: ``_reading_cuts_by_definition``, ``_from_by_definition`` and the three
scans. The tests compare the new code with it directly, on random and adversarial inputs, and
compare whole allocations made with the new code against allocations made with the
definitions patched in. Each shape that was slow has a time budget.
"""

from __future__ import annotations

import itertools
import time
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from docularity.corpus.generator import CATEGORY_ORDER, build_tree
from docularity.corpus.tree import DocTree
from docularity.scoring import allocation
from docularity.scoring import fixtures as fx
from docularity.scoring.allocation import (
    Allocation,
    Occurrence,
    _Allocator,  # pyright: ignore[reportPrivateUsage]
    _appended_form,  # pyright: ignore[reportPrivateUsage]
    _appends_plainly,  # pyright: ignore[reportPrivateUsage]
    _Block,  # pyright: ignore[reportPrivateUsage]
    _Candidate,  # pyright: ignore[reportPrivateUsage]
    _element_pieces,  # pyright: ignore[reportPrivateUsage]
    _from,  # pyright: ignore[reportPrivateUsage]
    _line_ends,  # pyright: ignore[reportPrivateUsage]
    _line_spans,  # pyright: ignore[reportPrivateUsage]
    _plainly_by_data,  # pyright: ignore[reportPrivateUsage]
    _PrefixTokens,  # pyright: ignore[reportPrivateUsage]
    _reading_cuts,  # pyright: ignore[reportPrivateUsage]
    _ReadingCut,  # pyright: ignore[reportPrivateUsage]
    _second_characters,  # pyright: ignore[reportPrivateUsage]
    _Word,  # pyright: ignore[reportPrivateUsage]
    _word,  # pyright: ignore[reportPrivateUsage]
    allocate,
)
from docularity.scoring.candidate import project_markdown
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.metrics.text_f1 import MAX_TRIED_MARKERS
from docularity.scoring.pieces import tokens_of
from docularity.scoring.reference import build_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import score_output
from support.forms import Form, all_forms, render_form
from support.overlap_trees import overlap_trees

type _Spans = dict[tuple[int, int], list[tuple[int, int, int, int, tuple[bool, ...]]]]

# ---------------------------------------------------------------------------
# The definitions: the code as it stood before ADR 0034, without the shortcuts
# ---------------------------------------------------------------------------


# O3's cuts, as ``_reading_cuts`` computed them on s1 at 97301fb.
def _reading_cuts_by_definition(index: int, word: _Word) -> tuple[_ReadingCut, ...]:
    """O3: every cut of a marker word at a token boundary of a reading that keeps an element
    on the occurrence's side, with the other side's elements set apart. A boundary that
    falls inside a token of the set-apart reading is not taken (stated simplification), nor
    are words with nested elements or more than ``MAX_TRIED_MARKERS`` elements."""
    piece = word.piece
    if not word.marker or word.label_piece or piece.n_markers > MAX_TRIED_MARKERS:
        return ()
    if any(len(path) > 1 for path in piece.paths):
        return ()
    numbers = {key: number for number, key in enumerate(piece.elements)}
    owner = [numbers[path[0]] if path else -1 for path in piece.paths]
    texts = [part.text for part in piece.parts]
    #: every position: (part, character offset); set-apart elements at a boundary go left,
    #: to the token before them (O3), so the rightmost position of each boundary is used
    positions: list[tuple[int, int]] = []
    for part, text in enumerate(texts):
        positions.append((part, 0))
        if owner[part] < 0:
            positions.extend((part, offset) for offset in range(1, len(text)))
    positions.append((len(texts), 0))
    cuts: dict[tuple[bool, tuple[str, ...], int], _ReadingCut] = {}
    count = piece.n_markers
    for mask in itertools.product((True, False), repeat=count):
        if not any(mask):
            continue
        reading = piece.read(mask)[0]
        boundaries: dict[int, tuple[str, str, str, str, frozenset[int]]] = {}
        for part, offset in positions:
            kept_left = kept_right = plain_left = plain_right = ""
            left_elements: set[int] = set()
            for number, text in enumerate(texts):
                element = owner[number]
                if number < part:
                    before, after = text, ""
                elif number == part and offset and element < 0:
                    before, after = text[:offset], text[offset:]
                else:
                    before, after = "", text
                if element >= 0:
                    if before:
                        left_elements.add(element)
                    if mask[element]:
                        kept_left += before
                        kept_right += after
                else:
                    kept_left += before
                    kept_right += after
                    plain_left += before
                    plain_right += after
            left = tokens_of(kept_left)
            if left and len(left) < len(reading):
                boundaries[len(left)] = (
                    kept_left,
                    kept_right,
                    plain_left,
                    plain_right,
                    frozenset(left_elements),
                )
        for size, (kept_left, kept_right, plain_left, plain_right, left_side) in sorted(
            boundaries.items()
        ):
            left, right = tokens_of(kept_left), tokens_of(kept_right)
            if left + right != reading:
                continue
            apart_left, apart_right = tokens_of(plain_left), tokens_of(plain_right)
            if apart_left + apart_right != word.apart:
                continue  # the boundary falls inside a token of the set-apart reading
            right_side = frozenset(range(count)) - left_side
            for tail, side, other in (
                (True, left_side, right_side),
                (False, right_side, left_side),
            ):
                if not any(mask[e] for e in side) or any(mask[e] for e in other):
                    continue
                order = sorted(side)
                cut = _ReadingCut(
                    word=index,
                    tail=tail,
                    tokens=left if tail else right,
                    rest=apart_right if tail else apart_left,
                    n_left=len(apart_left),
                    elements=side,
                    kept=sum(1 for e in side if mask[e]),
                    apart=sum(1 for e in side if not mask[e]),
                    keeps=tuple(0 if mask[e] else 1 for e in order),
                    only=not (apart_left if tail else apart_right),
                )
                key = (tail, cut.tokens, size)
                known = cuts.get(key)
                if known is None or (cut.apart, cut.keeps) < (known.apart, known.keeps):
                    cuts[key] = cut
    return tuple(cuts.values())


# A1 from one start, as ``_from`` computed it on s1 at 97301fb.
def _from_by_definition(
    block: _Block,
    start: int,
    head: _ReadingCut | None,
    line_number: int,
    line: tuple[str, ...],
    spans: dict[tuple[int, int], list[tuple[int, int, int, int, tuple[bool, ...]]]],
    cuts: dict[int, tuple[_ReadingCut, ...]],
) -> list[_Candidate]:
    """Every complete occurrence that begins at atom ``start`` (or at the reading cut
    ``head``). A1 takes the one that ends first, then uses the fewest pieces holding an
    element, then sets apart the fewest elements, then keeps earlier elements."""
    complete: list[_Candidate] = []
    # states at a word start: (word, matched) -> best (cost, readings, kept, only)
    frontier: dict[
        tuple[int, int],
        tuple[tuple[int, int, tuple[int, ...]], dict[int, tuple[bool, ...]], int, bool],
    ] = {}
    size = len(line)

    def offer(
        key: tuple[int, int],
        cost: tuple[int, int, tuple[int, ...]],
        readings: dict[int, tuple[bool, ...]],
        kept: int,
        only: bool,
    ) -> None:
        known = frontier.get(key)
        if known is None or cost < known[0]:
            frontier[key] = (cost, readings, kept, only)

    def add(
        cost: tuple[int, int, tuple[int, ...]], pieces: int, apart: int, keeps: tuple[int, ...]
    ) -> tuple[int, int, tuple[int, ...]]:
        return (cost[0] + pieces, cost[1] + apart, cost[2] + keeps)

    def whole_end(word: int) -> tuple[tuple[int, int, int], int]:
        return (word + 1, 0, 0), block.first_atom[word + 1]

    origin = (0, 0, ())
    if head is not None:
        word_index = head.word
        if head.tokens == line[: len(head.tokens)]:
            cost = add(origin, 1, head.apart, head.keeps)
            if len(head.tokens) == size:
                key, end = whole_end(word_index)
                complete.append((key, end, cost, {}, head.kept, head.only, None))
            else:
                offer((word_index + 1, len(head.tokens)), cost, {}, head.kept, head.only)
    else:
        atom = block.atoms[start]
        word_index = atom.word
        word = block.words[word_index]
        # A word without running tokens (marker-only) can begin an occurrence only through a
        # reading that keeps an element: an occurrence begins at a token.
        first_offset = max(0, atom.offset)
        tokens = word.apart
        # The first word: a cut piece from first_offset, or the whole word from its start.
        for stop in range(first_offset + 1, len(tokens) + 1):
            if tuple(tokens[first_offset:stop]) != line[: stop - first_offset]:
                break
            matched = stop - first_offset
            pieces, apart = _element_pieces(word, first_offset, stop) if word.marker else (0, 0)
            cost = add(origin, pieces, apart, (1,) * apart)
            if matched == size:
                if stop == len(tokens):
                    key, end = whole_end(word_index)
                else:
                    key, end = (word_index, stop, 1), block.first_atom[word_index] + stop
                complete.append((key, end, cost, {}, 0, False, None))
            elif stop == len(tokens):
                offer((word_index + 1, matched), cost, {}, 0, False)
        if first_offset == 0 and word.marker:
            for line_index, s, e, apart, mask in spans.get((block.number, word_index), ()):
                if line_index != line_number or s != 0:
                    continue
                kept = sum(1 for flag in mask if flag)
                keeps = tuple(0 if flag else 1 for flag in mask)
                cost = add(origin, 1, apart, keeps)
                readings = {word_index: mask}
                only = not word.apart and kept > 0
                if e == size:
                    key, end = whole_end(word_index)
                    complete.append((key, end, cost, readings, kept, only, None))
                else:
                    offer((word_index + 1, e), cost, readings, kept, only)

    # Later words: whole words, or a cut piece that ends the occurrence.
    for current in range(word_index + 1, len(block.words) + 1):
        layer = {key: value for key, value in frontier.items() if key[0] == current}
        if not layer:
            continue
        if current == len(block.words):
            break
        nxt = block.words[current]
        for (_, matched), (cost, readings, kept, only) in sorted(layer.items()):
            rest = line[matched:]
            ntokens = nxt.apart
            # whole word, set-apart reading (plain words: their tokens)
            if tuple(ntokens) == rest[: len(ntokens)]:
                pieces, apart = (1, len(nxt.attach)) if nxt.marker else (0, 0)
                new_cost = add(cost, pieces, apart, (1,) * apart)
                new_matched = matched + len(ntokens)
                new_only = only and not ntokens
                if new_matched == size and ntokens:
                    key, end = whole_end(current)
                    complete.append((key, end, new_cost, readings, kept, new_only, None))
                elif new_matched < size:
                    offer((current + 1, new_matched), new_cost, readings, kept, new_only)
            if nxt.marker:
                # whole marker word, another reading
                for line_index, s, e, apart, mask in spans.get((block.number, current), ()):
                    if line_index != line_number or s != matched:
                        continue
                    k = sum(1 for flag in mask if flag)
                    new_cost = add(cost, 1, apart, tuple(0 if flag else 1 for flag in mask))
                    new_readings = {**readings, current: mask}
                    new_only = only and not nxt.apart and k > 0
                    if e == size:
                        key, end = whole_end(current)
                        complete.append(
                            (key, end, new_cost, new_readings, kept + k, new_only, None)
                        )
                    else:
                        offer((current + 1, e), new_cost, new_readings, kept + k, new_only)
                # a cut on a reading that keeps an element (O3, version 4.3)
                for cut in cuts.get(current, ()):
                    if cut.tail and matched + len(cut.tokens) == size and cut.tokens == rest:
                        complete.append(
                            (
                                (current, cut.n_left, 0),
                                block.first_atom[current] + cut.n_left,
                                add(cost, 1, cut.apart, cut.keeps),
                                readings,
                                kept + cut.kept,
                                only and cut.only,
                                cut,
                            )
                        )
            # a cut piece at the end, on the set-apart reading
            for stop in range(1, len(ntokens)):
                if matched + stop != size:
                    continue
                if tuple(ntokens[:stop]) == rest[:stop]:
                    pieces, apart = _element_pieces(nxt, 0, stop) if nxt.marker else (0, 0)
                    new_cost = add(cost, pieces, apart, (1,) * apart)
                    complete.append(
                        (
                            (current, stop, 1),
                            block.first_atom[current] + stop,
                            new_cost,
                            readings,
                            kept,
                            False,
                            None,
                        )
                    )
    return complete


def _label_atoms_by_definition(self: _Allocator) -> set[tuple[int, int]]:
    """``_stream``'s label atoms as it found them: every block against every occurrence."""
    return {
        (b.number, atom)
        for b in self.blocks
        for o in self.occurrences
        if o.block == b.number and o.label is not None
        for atom in b.word_range(o.label)
    }


def _held_owners_by_definition(
    self: _Allocator, where: list[tuple[int, int, int]], visible: set[int]
) -> dict[int, Occurrence]:
    """``_partial``'s owner of each visible piece as it found it: every occurrence per piece,
    the last that matches wins."""
    owner_of_visible: dict[int, Occurrence] = {}
    for index in visible:
        block, low, _ = where[index]
        for occurrence in self.occurrences:
            if occurrence.block == block and occurrence.start == low and occurrence.role == "held":
                owner_of_visible[index] = occurrence
    return owner_of_visible


def _labelled_by_definition(self: _Allocator) -> set[tuple[int, int]]:
    """``run``'s test of each label taken by A2 as it made it: every occurrence per label."""
    return {
        (block, word)
        for block, word in self.labels
        if any(o.block == block and o.label == word for o in self.occurrences)
    }


def _definition_cuts(index: int, word: _Word, ends: object) -> tuple[_ReadingCut, ...]:
    del ends
    return _reading_cuts_by_definition(index, word)


@contextmanager
def _definitions() -> Generator[None]:
    """The allocator with every part ADR 0034 changed put back as it was."""
    with (
        mock.patch.object(allocation, "_from", _from_by_definition),
        mock.patch.object(allocation, "_reading_cuts", _definition_cuts),
        mock.patch.object(_Allocator, "_label_atoms", _label_atoms_by_definition),
        mock.patch.object(_Allocator, "_held_owners", _held_owners_by_definition),
        mock.patch.object(_Allocator, "_labelled", _labelled_by_definition),
    ):
        yield


def _usable(cut: _ReadingCut, lines: Sequence[tuple[str, ...]]) -> bool:
    """A1 can use a cut that begins an occurrence only if its tokens begin a line text, and
    one that ends an occurrence only if its tokens end one (``_from``)."""
    if cut.tail:
        return any(cut.tokens == line[k:] for line in lines for k in range(len(line)))
    return any(cut.tokens == line[: len(cut.tokens)] for line in lines)


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

FORMS: tuple[Form, ...] = tuple(all_forms())
#: The agreed scorer fixtures and the reviewers' sets kept apart for review.
FIXTURE_ROOTS = tuple(
    Path(__file__).resolve().parents[1] / "fixtures" / name for name in ("scorers", "scorer-review")
)


def _mutated(tree: DocTree, markdown: str, mutation: str) -> str:
    """Faithful, or one of the hostile shapes of ADR 0034's context."""
    if mutation == "one-paragraph":
        return markdown.replace("\n\n", "\n")
    if mutation == "glued-markers":
        words = markdown.split(" ")
        return "".join(
            word + ("" if k == len(words) - 1 else ("<sup>2</sup>" if k % 3 == 1 else " "))
            for k, word in enumerate(words)
        )
    if mutation == "copies":
        reference = build_reference(tree).furniture
        assert reference is not None
        lines = [" ".join(line.tokens) for line in reference.lines]
        again = lines + [" ".join(reversed(line.split())) for line in lines]
        return markdown + "\n\n" + "\n\n".join(again * 2) + "\n"
    return markdown


@st.composite
def _overlap_outputs(draw: st.DrawFn) -> tuple[DocTree, str]:
    tree = draw(overlap_trees(widened=True))
    form = draw(st.sampled_from(FORMS))
    mutation = draw(st.sampled_from(["none", "one-paragraph", "glued-markers", "copies"]))
    return tree, _mutated(tree, render_form(tree, form), mutation)


_VOCABULARY = ("Page", "Sales", "Tax", "grew", "Zinc", "Annual")


@st.composite
def _cut_outputs(draw: st.DrawFn) -> tuple[DocTree, str]:
    """O3's shapes: header, footer and note lines that begin or end with a number, written
    with the number as a marker-shaped element glued to punctuation ("Page [2](#p2).",
    ".[2](#p2) Tax"), among body text that holds the same words. Occurrences on reading
    cuts are common here and rare in every other input."""
    word = st.sampled_from(_VOCABULARY)
    lines: list[tuple[str, str, bool]] = []  # (word, number, number first)
    for _ in range(draw(st.integers(1, 3))):
        lines.append((draw(word), str(draw(st.integers(1, 9))), draw(st.booleans())))
    kinds = [draw(st.sampled_from(["header", "footer", "note"])) for _ in lines]

    def line_text(item: tuple[str, str, bool]) -> str:
        text, number, first = item
        return f"{number} {text}" if first else f"{text} {number}"

    body = [" ".join(draw(st.lists(word, min_size=1, max_size=4))) + "." for _ in range(2)]
    notes = [
        (f"f{k}", line_text(item))
        for k, (item, kind) in enumerate(zip(lines, kinds, strict=True))
        if kind == "note"
    ]
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [{"type": "text", "text": text}]
                    + (
                        [{"type": "footnote_ref", "id": ident} for ident, _ in notes]
                        if k == 1
                        else []
                    ),
                }
                for k, text in enumerate(body)
            ],
            "regions": [
                {
                    "type": "region",
                    "kind": kind,
                    "blocks": [
                        {
                            "type": "paragraph",
                            "inlines": [{"type": "text", "text": line_text(item)}],
                        }
                    ],
                }
                for item, kind in zip(lines, kinds, strict=True)
                if kind != "note"
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": ident,
                    "blocks": [{"type": "paragraph", "inlines": [{"type": "text", "text": text}]}],
                }
                for ident, text in notes
            ],
        }
    )
    written: list[str] = []
    for text, number, first in lines:
        element = draw(st.sampled_from([f"[{number}](#p{number})", f"<sup>{number}</sup>"]))
        mark = draw(st.sampled_from([".", ",", ""]))
        written.append(f"{mark}{element} {text}" if first else f"{text} {element}{mark}")
    extra = draw(st.lists(st.sampled_from(written + body), max_size=3))
    blocks = draw(st.permutations(body + written + extra))
    return tree, "\n\n".join(blocks) + "\n"


def _outputs() -> st.SearchStrategy[tuple[DocTree, str]]:
    return st.one_of(_overlap_outputs(), _cut_outputs())


def _allocator(tree: DocTree, markdown: str) -> _Allocator:
    reference = build_reference(tree).furniture
    assert reference is not None
    return _Allocator(reference, project_markdown(markdown).blocks)


#: Pieces of marker words: plain runs, punctuation, characters that compose or vanish
#: (a decomposed accent, a soft hyphen, a zero width space, Hangul jamo, a Tamil two-part
#: vowel), typographic quotes and dashes, superscript digits.
_WORD_PARTS = (
    "a",
    "bb",
    "Zinc",
    "Annual",
    ",",
    ".",
    "-",
    "1",
    "12",
    "\u00e9",
    "e\u0301",
    "\u00ad",
    "\u200b",
    "\uac00",
    "\u1100\u1161",
    "\u11a8",
    "\u0bc6\u0bbe",
    "\u2019",
    "\u2013",
    "\u01d6",
    "\u212b",
    "\u00b9",
)
_ELEMENTS = ("<sup>{n}</sup>", "<sup>[{n}](#fn{n})</sup>", "[{n}](#fn{n})", "<sup>*</sup>")


@st.composite
def _marker_word_cases(draw: st.DrawFn) -> tuple[str, list[tuple[str, ...]]]:
    """A word with one to seven marker-shaped elements, and line texts made largely of its
    readings' tokens, so that cuts A1 can use are common."""
    parts = draw(st.lists(st.sampled_from(_WORD_PARTS), min_size=1, max_size=7))
    elements = draw(st.lists(st.sampled_from(_ELEMENTS), min_size=1, max_size=7))
    places = draw(
        st.lists(st.integers(0, len(parts)), min_size=len(elements), max_size=len(elements))
    )
    pieces: list[str] = list(parts)
    for number, place in sorted(enumerate(places), key=lambda item: -item[1]):
        pieces.insert(place, elements[number].format(n=number + 1))
    markdown = "".join(pieces)
    # the tokens of the words' readings, every element kept or set apart
    pool: list[str] = []
    for _, word in _marker_words(markdown):
        count = word.piece.n_markers
        for mask in itertools.islice(itertools.product((True, False), repeat=count), 16):
            pool.extend(word.piece.read(mask)[0])
    pool.extend(["Zinc", "a", ",", "1", "x"])
    texts: list[tuple[str, ...]] = []
    for _ in range(draw(st.integers(0, 5))):
        start = draw(st.integers(0, len(pool) - 1))
        length = draw(st.integers(1, 4))
        texts.append(tuple(pool[start : start + length]))
    return markdown, texts


def _marker_words(markdown: str) -> list[tuple[int, _Word]]:
    blocks = project_markdown(markdown).blocks
    return [
        (index, word)
        for block in blocks
        for index, word in enumerate(_word(piece) for piece in block.words)
        if word.marker
    ]


# ---------------------------------------------------------------------------
# 1. A1 stops where nothing can continue (``_from``)
# ---------------------------------------------------------------------------


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(case=_outputs())
def test_a1_finds_from_each_start_what_the_definition_finds(case: tuple[DocTree, str]) -> None:
    """Every start of every block, for every line text: atoms and reading cuts alike."""
    allocator = _allocator(*case)
    lines = allocator.lines
    spans = _line_spans(allocator.blocks, lines)
    for block in allocator.blocks:
        cuts = {
            index: found
            for index, word in enumerate(block.words)
            if (found := _reading_cuts_by_definition(index, word))
        }
        heads = [
            (block.first_atom[index] + cut.n_left, cut)
            for index, word_cuts in cuts.items()
            for cut in word_cuts
            if not cut.tail
        ]
        starts: list[tuple[int, _ReadingCut | None]] = [
            (atom, None) for atom in range(len(block.atoms))
        ]
        for number, line in enumerate(lines):
            for start, head in starts + heads:
                expected = _from_by_definition(block, start, head, number, line, spans, cuts)
                assert _from(block, start, head, number, line, spans, cuts) == expected


def test_a1_on_one_long_block_matches_the_definition() -> None:
    """A long block where partial occurrences run on and break off at every length."""
    words = ["Annual", "Report", "of", "the", "Board", "Annual", "Report", "Annual"]
    markdown = " ".join(words[k % len(words)] for k in range(300)) + "\n"
    block = _Block(0, [_word(piece) for piece in project_markdown(markdown).blocks[0].words], False)
    lines = [("Annual", "Report", "of", "the", "Board"), ("Report", "Annual"), ("Board",)]
    spans: _Spans = {}
    for number, line in enumerate(lines):
        for start in range(len(block.atoms)):
            expected = _from_by_definition(block, start, None, number, line, spans, {})
            assert _from(block, start, None, number, line, spans, {}) == expected
            if start % 8 == 0 and number == 0 and start + len(line) <= len(block.atoms):
                assert expected  # an occurrence begins at every eighth word


# ---------------------------------------------------------------------------
# 2. Only the reading cuts A1 can use, at the same boundaries (``_reading_cuts``)
# ---------------------------------------------------------------------------

#: Characters whose composed form depends on their neighbours, vanish, or split tokens.
_HARD_CHARACTERS = st.sampled_from(
    [
        "a",
        "e",
        " ",
        "\t",
        "\u00a0",
        ",",
        "-",
        "\u0301",
        "\u0304",
        "\u0338",
        "<",
        "\u00ad",
        "\u200b",
        "\u2060",
        "\u1100",
        "\u1161",
        "\u11a8",
        "\uac00",
        "\u0bc6",
        "\u0bbe",
        "\u0f71",
        "\u0f72",
        "\u212b",
        "\uf900",
        "\u2018",
        "\u201c",
        "\u2014",
        "\u2212",
        "\u00b2",
        "\u3099",
        "\u304b",
        "\u0915",
        "\u093c",
    ]
)


@settings(max_examples=600, deadline=None)
@given(chars=st.lists(st.one_of(_HARD_CHARACTERS, st.characters()), max_size=30))
def test_prefix_token_counts_are_the_tokens_of_each_prefix(chars: list[str]) -> None:
    counter = _PrefixTokens()
    text = ""
    assert counter.count == len(tokens_of(text))
    for char in chars:
        counter.append(char)
        text += char
        assert counter.count == len(tokens_of(text)), text


#: Characters that append plainly (ADR 0034), and characters that do not: combining marks
#: of different classes (so that canonical reordering acts), Hangul vowels and trailing
#: consonants, a Tamil vowel sign that composes with the one before, default-ignorables, and
#: a combining overlay that composes with "<".
_PLAIN = st.sampled_from(
    ["a", "e", "<", ",", " ", "\u00e9", "\uac00", "\u1100", "\u4e00", "\u0bc6", "\u0915"]
)
_NOT_PLAIN = st.sampled_from(
    [
        "\u0301",
        "\u0316",
        "\u0334",
        "\u05b0",
        "\u0338",
        "\u1161",
        "\u11a8",
        "\u0bbe",
        "\u093c",
        "\u00ad",
        "\u200d",
        "\u3099",
    ]
)


@settings(max_examples=600, deadline=None)
@given(
    segments=st.lists(st.tuples(_PLAIN, st.lists(_NOT_PLAIN, max_size=5)), min_size=1, max_size=12)
)
def test_prefix_token_counts_after_runs_that_do_not_append_plainly(
    segments: list[tuple[str, list[str]]],
) -> None:
    """Each character that appends plainly is followed by a run of characters that do not:
    the count after each of them is recomposed from the last plain character on."""
    counter = _PrefixTokens()
    text = ""
    for plain, run in segments:
        for char in (plain, *run):
            counter.append(char)
            text += char
            assert counter.count == len(tokens_of(text)), ascii(text)


@pytest.mark.parametrize(
    "unit",
    ["e\u0301", "\u1100\u1161", "\u1100\u1161\u11a8", "a\u0316\u0301", "\u0bc6\u0bbe,", "x\u00ad"],
)
def test_prefix_token_counts_on_long_decomposed_text(unit: str) -> None:
    text = ""
    counter = _PrefixTokens()
    for char in unit * 120 + "\u0301" * 40 + unit * 20:
        counter.append(char)
        text += char
        assert counter.count == len(tokens_of(text)), (unit, len(text))


def test_the_cache_of_appended_forms_is_bounded() -> None:
    """Every code point once through the counter's cache: it keeps at most its stated size."""
    limit = _appended_form.cache_info().maxsize
    assert limit is not None
    assert limit <= 10_000
    for code in range(0, 0x110000, 37):
        _appended_form(chr(code))
    assert _appended_form.cache_info().currsize <= limit


def test_ascii_never_composes_with_the_character_before() -> None:
    """The fast path for ASCII rests on this: no canonical decomposition in the interpreter's
    Unicode database has an ASCII character after its first, and ASCII has no decomposition,
    no combining class and no default-ignorable code point."""
    second = _second_characters()
    assert not any(chr(code) in second for code in range(128))
    assert all(_plainly_by_data(chr(code)) for code in range(128))
    assert all(_appends_plainly(chr(code)) for code in range(128))


def test_characters_that_compose_with_the_one_before_are_not_appended_plainly() -> None:
    for char in ("\u0301", "\u1161", "\u11a8", "\u0bbe", "\u3099", "\u00ad", "\u212b", "\uf900"):
        assert not _appends_plainly(char), repr(char)
    for char in ("\u00e9", "\uac00", "\u304c", "\u4e00", "\u00b9"):
        assert _appends_plainly(char), repr(char)


@settings(max_examples=500, deadline=None)
@given(case=_marker_word_cases())
def test_reading_cuts_are_the_definitions_cuts_that_a1_can_use(
    case: tuple[str, list[tuple[str, ...]]],
) -> None:
    markdown, lines = case
    words = _marker_words(markdown)
    assume(words)
    ends = _line_ends(lines)
    for index, word in words:
        expected = [cut for cut in _reading_cuts_by_definition(index, word) if _usable(cut, lines)]
        assert list(_reading_cuts(index, word, ends)) == expected


def test_no_line_texts_no_reading_cuts() -> None:
    for index, word in _marker_words("Zinc<sup>1</sup>Annual<sup>2</sup>,Report\n"):
        assert _reading_cuts_by_definition(index, word)
        assert _reading_cuts(index, word, _line_ends([])) == ()


# ---------------------------------------------------------------------------
# 3. Occurrences indexed once
# ---------------------------------------------------------------------------


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(case=_outputs())
def test_the_indexes_give_what_the_scans_gave(case: tuple[DocTree, str]) -> None:
    allocator = _allocator(*case)
    allocator.run()
    assert allocator._label_atoms() == _label_atoms_by_definition(allocator)  # pyright: ignore[reportPrivateUsage]
    labelled = allocator._labelled()  # pyright: ignore[reportPrivateUsage]
    assert {key for key in allocator.labels if key in labelled} == _labelled_by_definition(
        allocator
    )
    _, where, visible, _ = allocator._stream(include={"claimed-a", "claimed-b"})  # pyright: ignore[reportPrivateUsage]
    expected = _held_owners_by_definition(allocator, where, visible)
    assert allocator._held_owners(where, visible) == expected  # pyright: ignore[reportPrivateUsage]


# ---------------------------------------------------------------------------
# All three together: the same allocation as the definitions give
# ---------------------------------------------------------------------------


@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(case=_outputs())
def test_allocations_are_those_the_definitions_give(case: tuple[DocTree, str]) -> None:
    tree, markdown = case
    reference = build_reference(tree).furniture
    assert reference is not None
    output = project_markdown(markdown).blocks
    fast = allocate(reference, output)
    with _definitions():
        slow = allocate(reference, output)
    # repr, not ==: a two-way block's occurrences name each other (``alternative``), which
    # dataclass equality follows forever; repr prints every field and stops at the cycle
    assert repr(fast) == repr(slow)


def test_fixture_allocations_are_those_the_definitions_give() -> None:
    """Every case of every scorer fixture, agreed or under review, the reviewers'
    adversarial sets among them (1,581 cases)."""
    cut_occurrences = 0
    paths = sorted(path for root in FIXTURE_ROOTS for path in root.rglob("*.yaml"))
    for fixture in (fx.load_fixture(path, path.parent) for path in paths):
        reference = build_reference(fixture.content.tree).furniture
        assert reference is not None
        for case in fixture.content.cases:
            try:
                output = project_markdown(case.output).blocks
            except ProjectionError:
                continue
            fast = allocate(reference, output)
            with _definitions():
                slow = allocate(reference, output)
            assert repr(fast) == repr(slow), (fixture.name, case.id)
            cut_occurrences += sum(1 for o in fast.occurrences if o.head or o.tail)
    assert cut_occurrences > 0


def test_corpus_allocations_are_those_the_definitions_give() -> None:
    """The first tree of each corpus category, faithful and in the hostile shapes."""
    for category in CATEGORY_ORDER:
        tree, _ = build_tree(2026, category, 0)
        reference = build_reference(tree).furniture
        assert reference is not None
        for mutation in ("none", "one-paragraph", "glued-markers", "copies"):
            output = project_markdown(_mutated(tree, render_reference_markdown(tree), mutation))
            fast: Allocation = allocate(reference, output.blocks)
            with _definitions():
                slow = allocate(reference, output.blocks)
            assert repr(fast) == repr(slow), (category, mutation)


# ---------------------------------------------------------------------------
# Time budgets: each shape that was slow, at a size that took about a minute before
# ---------------------------------------------------------------------------

_METRICS = ("text_f1", "region_recall", "footnote_recall")


def _scoring_seconds(tree: DocTree, markdown: str) -> float:
    reference = build_reference(tree)
    candidate = project_markdown(markdown)
    started = time.process_time()
    score_output(_METRICS, reference, candidate)
    return time.process_time() - started


def test_one_long_paragraph_beside_footnotes_is_scored_quickly() -> None:
    """ADR 0034, finding 1: 10,000 words in one paragraph took about 40 seconds."""
    tree, _ = build_tree(2026, "footnotes", 0)
    filler = " ".join(f"zz{k % 997}" for k in range(10_000))
    assert _scoring_seconds(tree, render_reference_markdown(tree) + "\n\n" + filler + "\n") < 5


def _six_marker_word(chars: int, head: str = "") -> str:
    part = chars // 7
    return head + "a" * part + "".join(f"<sup>{n + 1}</sup>" + "b" * part for n in range(6))


def test_a_long_word_with_six_markers_is_scored_quickly() -> None:
    """ADR 0034, finding 2: a 4,000-character word with six markers took about 50 seconds."""
    tree, _ = build_tree(2026, "footnotes", 0)
    markdown = render_reference_markdown(tree) + "\n\n" + _six_marker_word(4_000) + "\n"
    assert _scoring_seconds(tree, markdown) < 5


def test_a_long_word_that_begins_with_a_line_ending_is_scored_quickly() -> None:
    """The same word, but its readings begin with the last token of a footnote line, so that
    some of its cuts can end an occurrence and their boundaries must be found."""
    tree, _ = build_tree(2026, "footnotes", 0)
    reference = build_reference(tree).furniture
    assert reference is not None
    last = next(line.tokens[-1] for line in reference.lines if line.tokens)
    word = _six_marker_word(4_000, head=last + ",")
    ((_, marker),) = _marker_words(word)
    assert marker.apart[0] == last  # a cut after it can end an occurrence of that line
    markdown = render_reference_markdown(tree) + "\n\n" + word + "\n"
    assert _scoring_seconds(tree, markdown) < 5


@pytest.mark.parametrize("pairs", [("e\u0301", "o\u0301"), ("\u1100\u1161", "\u1102\u1161")])
def test_a_long_decomposed_word_that_begins_with_a_line_ending_is_scored_quickly(
    pairs: tuple[str, str],
) -> None:
    """The same word written decomposed (an accent after each letter, or Hangul syllables as
    leading consonant and vowel), as PDF extraction and macOS write text: 4,000 characters
    took about 40 seconds before the counter recomposed only from the last character that
    appends plainly."""
    tree, _ = build_tree(2026, "footnotes", 0)
    reference = build_reference(tree).furniture
    assert reference is not None
    last = next(line.tokens[-1] for line in reference.lines if line.tokens)
    one, other = pairs
    part = 4_000 // 7 // 2
    word = last + "," + one * part + "".join(f"<sup>{n + 1}</sup>" + other * part for n in range(6))
    ((_, marker),) = _marker_words(word)
    assert marker.apart[0] == last
    markdown = render_reference_markdown(tree) + "\n\n" + word + "\n"
    assert _scoring_seconds(tree, markdown) < 5


def test_many_header_copies_are_scored_quickly() -> None:
    """ADR 0034, finding 3: 40,000 paragraphs, each the document's one header line written
    again, took about 70 seconds, nearly all of it in the scans of every occurrence per block
    and per visible piece. With one line text, little else is left (about a second)."""
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [{"type": "paragraph", "inlines": [{"type": "text", "text": "Zinc grew."}]}],
            "regions": [
                {
                    "type": "region",
                    "kind": "header",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "inlines": [{"type": "text", "text": "Annual Report"}],
                        }
                    ],
                }
            ],
        }
    )
    copies = "\n\n".join(["Annual Report"] * 40_000)
    assert _scoring_seconds(tree, "Annual Report\n\nZinc grew.\n\n" + copies + "\n") < 10
