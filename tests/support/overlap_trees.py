"""Trees whose body, header, footer, footnote and merged-cell texts overlap (ADR 0028, T-P1).

The strategy draws a small vocabulary on purpose, so that texts share words, one text is a
prefix or suffix of another, short numbers and single words recur, references follow
punctuation, and units begin with a short number directly followed by a reference (E25).

The limits of ADR 0028 section 8 under which P1 does not hold are excluded per (tree, form)
by :func:`in_a_p1_limit`, each by its own test, as narrow as the limit's statement.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from typing import cast

from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring.html_dom import _MARKER_TEXT  # pyright: ignore[reportPrivateUsage]
from docularity.scoring.normalize import normalize_text
from docularity.scoring.tokens import tokenize
from support.forms import Form

type Json = dict[str, object]

#: Words that are not label-shaped, numbers that are, and punctuation.
WORDS = ("Annual", "Report", "Draft", "Total", "pay", "net", "Results", "hold", "Checked",
         "twice", "Page", "Sales", "rose", "Wages", "cost")  # fmt: skip
NUMBERS = ("1", "2", "12", "2024")
#: Note texts made only of marker-shaped content (version 4.6, finding 6).
SUPERSCRIPTS = ("²", "³", "¹²")
SUPERSCRIPT_DIGITS = frozenset("⁰¹²³⁴⁵⁶⁷⁸⁹")


def _text(value: str) -> Json:
    return {"type": "text", "text": value}


@st.composite
def phrases(draw: st.DrawFn) -> str:
    words = draw(st.lists(st.sampled_from(WORDS + NUMBERS), min_size=1, max_size=4))
    text = " ".join(words)
    if draw(st.booleans()):
        text += "."
    return text


@st.composite
def overlap_trees(draw: st.DrawFn, *, widened: bool = False) -> DocTree:
    """``widened`` adds the shapes of ADR 0028 versions 4.5 to 4.7 (a merged value that is a
    linked number; notes made of superscript digits; a header of a label-shaped word and a
    note's first line beside a footer of that line; a note whose text starts with another
    note's first line). The suite runs without them (the coordinator's decision of
    2026-12-03, pending Q118); ``tests/scoring/p1_widened_strategy.py`` runs them."""
    pool = draw(st.lists(phrases(), min_size=2, max_size=5))
    units: list[str] = []
    for _ in range(draw(st.integers(1, 4))):
        parts = draw(st.lists(st.sampled_from(pool), min_size=1, max_size=2))
        units.append(" ".join(parts))

    def fragment(text: str) -> str:
        words = text.split()
        start = draw(st.integers(0, len(words) - 1))
        end = draw(st.integers(start + 1, len(words)))
        return " ".join(words[start:end])

    def furniture_text() -> str:
        source = draw(st.sampled_from(units + pool))
        return fragment(source) if draw(st.booleans()) else source

    notes = [
        draw(st.sampled_from(SUPERSCRIPTS))
        if widened and draw(st.integers(0, 11)) == 0
        else furniture_text()
        for _ in range(draw(st.integers(0, 3)))
    ]
    if widened and notes and draw(st.booleans()):
        # version 4.7, finding 8: a note whose text starts with another note's first line; the
        # references below put it after a label-shaped first word in a cell (E25)
        first = notes[0]
        notes.append(f"{first} {draw(st.sampled_from((first, *WORDS)))}")

    labels = ("1", "2", "12", "a", "B", "iv", "XI")

    def region_line() -> list[Json]:
        """A header or footer line. Shapes ADR 0028 version 4.2 asks T-P1 for: a label-shaped
        word, typed or as a link into the document, before a footnote's first line, with
        and without further text (E26); otherwise text drawn from the body and the pool."""
        kind = draw(
            st.sampled_from(("text", "typed-label", "link-label", "link-punctuation", "number"))
            if notes
            else st.sampled_from(("text", "link-punctuation", "number"))
        )
        if kind == "text":
            return [_text(furniture_text())]
        if kind == "link-punctuation":
            # a content link followed by punctuation (version 4.3, first reviewer R2)
            number = draw(st.sampled_from(NUMBERS[:3]))
            return [
                _text(draw(st.sampled_from(WORDS)) + " "),
                {"type": "link", "href": f"#p{number}", "inlines": [_text(number)]},
                _text("."),
            ]
        if kind == "number":
            # a one-token line equal to a body content link's text (R6's Q102 mirror)
            return [_text(draw(st.sampled_from(NUMBERS[:3])))]
        word = draw(st.sampled_from(labels))
        rest = draw(st.sampled_from(notes))
        if draw(st.booleans()):
            rest += " " + draw(st.sampled_from(WORDS))
        if kind == "typed-label":
            return [_text(f"{word} {rest}")]
        return [{"type": "link", "href": f"#p{word}", "inlines": [_text(word)]}, _text(f" {rest}")]

    def line_text(line: list[Json]) -> str:
        return "".join(
            str(item["text"]) if item["type"] == "text" else str(item["inlines"][0]["text"])  # type: ignore[index]
            for item in line
        )

    def region(kind: str, lines: list[list[Json]]) -> Json:
        return {
            "type": "region",
            "kind": kind,
            "blocks": [{"type": "paragraph", "inlines": line} for line in lines],
        }

    def split(words: list[str], cuts: list[int]) -> list[list[Json]]:
        bounds = [0, *sorted(set(cuts)), len(words)]
        return [[_text(" ".join(words[a:b]))] for a, b in itertools.pairwise(bounds) if a < b]

    regions: list[Json] = []
    shapes = ["independent", "same-text-split-differently", "shared-line"]
    if widened:
        shapes.append("label-and-note")
    shape = draw(st.sampled_from(shapes))
    if shape == "label-and-note" and notes:
        # version 4.6, finding 7: header "1 Annual", footer "Annual", note "Annual"
        note = draw(st.sampled_from(notes))
        regions += [
            region("header", [[_text(f"{draw(st.sampled_from(labels))} {note}")]]),
            region("footer", [[_text(note)]]),
        ]
    elif shape == "same-text-split-differently":
        # One text carried by header and footer, split into paragraphs differently: one line
        # against several, or misaligned splits (Q98, E27).
        words = " ".join(line_text(region_line()) for _ in range(2)).split()
        if len(words) >= 2:
            cuts = st.lists(st.integers(1, len(words) - 1), max_size=2)
            regions += [
                region("header", split(words, draw(cuts))),
                region("footer", split(words, draw(cuts))),
            ]
    elif shape == "shared-line":
        # Two different texts that share a line: each needs its own occurrence (Q94).
        shared = region_line()
        regions += [
            region("header", [shared, region_line()]),
            region("footer", [shared, [_text(draw(st.sampled_from(WORDS)))]]),
        ]
    else:
        for kind in ("header", "footer"):
            if draw(st.booleans()):
                regions.append(
                    region(kind, [region_line() for _ in range(draw(st.integers(1, 2)))])
                )

    # A body unit that starts with a label-shaped word before a note's first line (E20, G1),
    # to stand beside a header or footer line of the same shape (the second reviewer's case
    # on A2', version 4.2).
    if notes and draw(st.booleans()):
        units.append(f"{draw(st.sampled_from(labels))} {draw(st.sampled_from(notes))}")

    # Each note is referenced once, after a word of some unit (glued), after its
    # punctuation, or from a cell holding a short number (E25).
    inlines: list[list[Json]] = [[_text(unit)] for unit in units]
    table_cells: list[list[Json]] = []
    for index, _note in enumerate(notes):
        ident = f"n{index}"
        where = draw(st.sampled_from(("unit-end", "unit-split", "cell-number")))
        if where == "cell-number":
            table_cells.append(
                [_text(draw(st.sampled_from(NUMBERS))), {"type": "footnote_ref", "id": ident}]
            )
            continue
        target = draw(st.integers(0, len(inlines) - 1))
        run = inlines[target]
        last = run[-1]
        if where == "unit-split" and last.get("type") == "text":
            words = str(last["text"]).split(" ")
            cut = draw(st.integers(1, len(words) - 1)) if len(words) > 1 else 0
            if cut and " ".join(words[:cut]):
                run[-1] = _text(" ".join(words[:cut]))
                run.append({"type": "footnote_ref", "id": ident})
                run.append(_text(" " + " ".join(words[cut:])))
                continue
        run.append({"type": "footnote_ref", "id": ident})

    extra_notes: list[tuple[str, str]] = []
    lines = [line_text(block["inlines"]) for region_ in regions for block in region_["blocks"]]  # type: ignore[index]
    lines = [line for line in lines if line.strip()]
    # E29, R1: a title equal to a header or footer line, and a word that a reference after it
    # spells into that line
    if lines and draw(st.booleans()):
        line = draw(st.sampled_from(lines))
        inlines.append([_text(line)])
        words = line.split()
        if len(words) >= 2:
            extra_notes.append(("n8", "Checked."))
            inlines.append([_text(" ".join(words[:-1])), {"type": "footnote_ref", "id": "n8"}])
    # R6's mirror: a body content link of marker shape
    if draw(st.booleans()):
        number = draw(st.sampled_from(NUMBERS[:3]))
        inlines.append(
            [
                _text(draw(st.sampled_from(WORDS)) + " "),
                {"type": "link", "href": f"#s{number}", "inlines": [_text(number)]},
            ]
        )

    blocks: list[Json] = []
    for run in inlines:
        kind = draw(st.sampled_from(("paragraph", "heading", "item")))
        if kind == "heading":
            blocks.append({"type": "heading", "level": draw(st.integers(1, 3)), "inlines": run})
        elif kind == "item":
            blocks.append({"type": "list", "ordered": False, "items": [{"inlines": run}]})
        else:
            blocks.append({"type": "paragraph", "inlines": run})
    if table_cells or draw(st.booleans()):
        texts = lines + notes
        source = draw(
            st.sampled_from(
                ("pool", "line", "fragment", "link") if widened else ("pool", "line", "fragment")
            )
        )
        if source == "link":
            # a merged value that is itself a linked number (version 4.5)
            number = draw(st.sampled_from(NUMBERS[:3]))
            merged: list[Json] = [
                {"type": "link", "href": f"#t{number}", "inlines": [_text(number)]}
            ]
            value = number
        else:
            if source == "line" and texts:
                value = draw(st.sampled_from(texts))
            elif source == "fragment" and texts:
                value = fragment(draw(st.sampled_from(texts)))
            else:
                value = draw(st.sampled_from(pool))
            merged = [_text(value)]
            if source != "pool" and texts and draw(st.booleans()):
                # a body unit equal to the line the value comes from (F3 to F5)
                blocks.append(
                    {"type": "paragraph", "inlines": [_text(draw(st.sampled_from(texts)))]}
                )
        if draw(st.booleans()):
            # a reference on the merged cell: its copies carry markers or inline notes (E23,
            # E25, Q109, version 4.4)
            extra_notes.append(("n9", draw(st.sampled_from([*notes, "Estimated."]))))
            merged.append({"type": "footnote_ref", "id": "n9"})
        first = draw(st.sampled_from(pool))
        rows: list[Json] = [
            {"cells": [{"inlines": merged, "rowspan": 2}, {"inlines": [_text(first)]}]},
            {"cells": [{"inlines": [_text(draw(st.sampled_from(pool)))]}]},
        ]
        extra_cell = draw(st.sampled_from(("none", "value-and-more", "line", "damaged-line")))
        if extra_cell == "value-and-more":
            # the value as a proper part of another cell's text (version 4.4, "North East"),
            # that text also a header, footer or note line when one is drawn
            more = f"{value} {draw(st.sampled_from(WORDS))}"
            rows.append({"cells": [{"inlines": [_text(more)]}, {"inlines": [_text("cost")]}]})
            if draw(st.booleans()):
                regions.append(region("footer", [[_text(more)]]))
        elif extra_cell in ("line", "damaged-line") and lines:
            # a header or footer written in a table cell, whole or with one word changed (Q101)
            text = draw(st.sampled_from(lines))
            if extra_cell == "damaged-line":
                words = text.split()
                words[draw(st.integers(0, len(words) - 1))] = draw(st.sampled_from(WORDS))
                text = " ".join(words)
            rows.append({"cells": [{"inlines": [_text(text)]}, {"inlines": [_text("cost")]}]})
        for cell in table_cells:
            rows.append(
                {"cells": [{"inlines": cell}, {"inlines": [_text(draw(st.sampled_from(WORDS)))]}]}
            )
        blocks.append({"type": "table", "rows": rows})
    footnotes = [
        {
            "type": "footnote",
            "id": f"n{index}",
            "blocks": [{"type": "paragraph", "inlines": [_text(text)]}],
        }
        for index, text in enumerate(notes)
    ] + [
        {
            "type": "footnote",
            "id": ident,
            "blocks": [{"type": "paragraph", "inlines": [_text(text)]}],
        }
        for ident, text in extra_notes
    ]
    return DocTree.model_validate(
        {"schema_version": "1", "blocks": blocks, "footnotes": footnotes, "regions": regions}
    )


# ---------------------------------------------------------------------------
# The limits of ADR 0028 section 8 under which P1 does not hold
# ---------------------------------------------------------------------------


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(tokenize(normalize_text(text)))


def _label_shaped(word: str) -> bool:
    return _MARKER_TEXT.match(normalize_text(word)) is not None


def _units_with_references(tree: DocTree) -> list[list[tuple[str, str | None]]]:
    """Each body unit as (text, reference id) pieces: text pieces and references in order."""
    from docularity.corpus.tree import Heading, ListBlock, Paragraph, iter_inline_runs

    units: list[list[tuple[str, str | None]]] = []

    def flatten(inlines: Sequence[object]) -> list[tuple[str, str | None]]:
        out: list[tuple[str, str | None]] = []
        for inline in inlines:
            kind = getattr(inline, "type", None)
            if kind == "text":
                out.append((str(getattr(inline, "text")), None))  # noqa: B009
            elif kind == "footnote_ref":
                out.append(("", str(getattr(inline, "id"))))  # noqa: B009
            else:
                out.extend(flatten(getattr(inline, "inlines", ())))
        return out

    for block in tree.blocks:
        if isinstance(block, Heading | Paragraph):
            units.append(flatten(block.inlines))
        elif isinstance(block, ListBlock):
            stack = list(block.items)
            while stack:
                item = stack.pop(0)
                units.append(flatten(item.inlines))
                for sublist in item.sublists:
                    stack.extend(sublist.items)
        else:
            units.extend(flatten(run) for run in iter_inline_runs((block,)))
    return units


def _numbers(tree: DocTree, form: Form) -> dict[str, str]:
    """The number each reference shows in ``form``'s output."""
    if form.refs != "markdown" or form.notes == "inline":
        return {note.id: str(index) for index, note in enumerate(tree.footnotes, 1)}
    order: list[str] = []
    for unit in _units_with_references(tree):
        order.extend(ident for _, ident in unit if ident is not None and ident not in order)
    return {ident: str(index) for index, ident in enumerate(order, 1)}


def _line_texts(tree: DocTree) -> list[tuple[str, ...]]:
    lines = [
        _tokens("".join(getattr(i, "text", "") for i in block.inlines))
        for region in tree.regions
        for block in region.blocks
    ]
    lines += [
        _tokens("".join(getattr(i, "text", "") for i in block.inlines))
        for note in tree.footnotes
        for block in note.blocks
    ]
    return [line for line in lines if line]


def in_limit_l1(tree: DocTree, form: Form) -> bool:
    """L1: a reference with whitespace before it, and a line text that spells the words before
    it plus the reference's output number."""
    if form.notes == "inline":
        return False
    numbers = _numbers(tree, form)
    lines = _line_texts(tree)
    for unit in _units_with_references(tree):
        before: list[str] = []
        for text, ident in unit:
            if ident is None:
                before.append(text)
                continue
            preceding = "".join(before)
            if preceding.endswith((" ", " ")) or not preceding:
                spelled = (*_tokens(preceding), numbers[ident])
                if any(len(line) >= 2 and spelled[-len(line) :] == line for line in lines):
                    return True
    return False


def in_limit_l7(tree: DocTree, form: Form) -> bool:
    """L7: a unit whose first word is label-shaped, followed by words that, with a reference
    read as its output number, spell a footnote's first line."""
    numbers = _numbers(tree, form)
    firsts = [
        _tokens("".join(getattr(i, "text", "") for i in note.blocks[0].inlines))
        for note in tree.footnotes
    ]
    for unit in _units_with_references(tree):
        text = "".join(t if ident is None else f" {numbers[ident]} " for t, ident in unit)
        words = text.split()
        if len(words) < 2 or not _label_shaped(words[0]):
            continue
        rest = _tokens(" ".join(words[1:]))
        if any(first and rest[: len(first)] == first for first in firsts):
            plain = _tokens("".join(t for t, ident in unit if ident is None))
            if not any(first and plain[1 : 1 + len(first)] == first for first in firsts):
                return True
    return False


# L8 (version 4.2) needs a note that the output does not write; every form here writes
# every note, so it cannot arise in P1 and has no predicate.


# ---------------------------------------------------------------------------
# ADR 0028 version 4.8, section 8.1 (Q118): one predicate per limit, implementing the scope
# the section states, in its terms
# ---------------------------------------------------------------------------


def _is_marker_link(inline: object) -> bool:
    """Marker-shaped content, first kind: a link into the document ("#...") whose whole text
    is a marker in the projection's marker grammar."""
    from docularity.corpus.tree import inline_text

    if getattr(inline, "type", None) != "link":
        return False
    if not str(getattr(inline, "href", "")).startswith("#"):
        return False
    return _label_shaped(inline_text(getattr(inline, "inlines", ())).strip())


def _text_of(inlines: Sequence[object], *, links: bool = True, superscripts: bool = True) -> str:
    """The visible text of inlines, references giving nothing. ``links=False`` leaves out the
    marker-shaped links into the document; ``superscripts=False`` the superscript digits."""
    out: list[str] = []
    for inline in inlines:
        kind = getattr(inline, "type", None)
        if kind == "text":
            text = str(getattr(inline, "text"))  # noqa: B009
            if not superscripts:
                text = "".join(char for char in text if char not in SUPERSCRIPT_DIGITS)
            out.append(text)
        elif kind == "footnote_ref" or (_is_marker_link(inline) and not links):
            continue
        else:
            children = cast("Sequence[object]", getattr(inline, "inlines", ()))
            out.append(_text_of(children, links=links, superscripts=superscripts))
    return "".join(out)


def _holds_marker_link(inlines: Sequence[object]) -> bool:
    for inline in inlines:
        if _is_marker_link(inline):
            return True
        if getattr(inline, "type", None) not in ("text", "footnote_ref"):
            children = cast("Sequence[object]", getattr(inline, "inlines", ()))
            if _holds_marker_link(children):
                return True
    return False


def _first_lines(tree: DocTree) -> dict[str, tuple[str, ...]]:
    return {
        note.id: _tokens(_text_of(note.blocks[0].inlines)) if note.blocks else ()
        for note in tree.footnotes
    }


def _region_inlines(tree: DocTree) -> list[Sequence[object]]:
    return [block.inlines for region in tree.regions for block in region.blocks]


def _note_inlines(tree: DocTree) -> list[Sequence[object]]:
    return [block.inlines for note in tree.footnotes for block in note.blocks]


def _body_runs(tree: DocTree, *, cells: bool) -> list[Sequence[object]]:
    """The inline runs of the body units: paragraphs, headings, list items, and with
    ``cells`` the table cells' units."""
    from docularity.corpus.tree import Heading, ListBlock, Paragraph, iter_inline_runs

    runs: list[Sequence[object]] = []
    for block in tree.blocks:
        if isinstance(block, Heading | Paragraph):
            runs.append(block.inlines)
        elif isinstance(block, ListBlock):
            stack = list(block.items)
            while stack:
                item = stack.pop(0)
                runs.append(item.inlines)
                for sublist in item.sublists:
                    stack.extend(sublist.items)
        elif cells:
            runs.extend(iter_inline_runs((block,)))
    return runs


def in_limit_l6(tree: DocTree, form: Form) -> bool:
    """L6, widened in 4.8: notes at the end with typed labels ("k", "k." or "(k)"); a
    paragraph, heading or list item, not a table cell, whose first inline is a text of one
    word directly followed by a reference to a note n; and a note m whose label, as the form
    types it, equals that word and whose first line begins with n's first line (m = n is
    E25's case)."""
    if form.notes != "end" or form.labels not in ("typed", "typed-dot", "parenthesised"):
        return False
    numbers = _numbers(tree, form)
    firsts = _first_lines(tree)
    for inlines in _body_runs(tree, cells=False):
        if len(inlines) < 2 or getattr(inlines[0], "type", None) != "text":
            continue
        word = str(getattr(inlines[0], "text")).strip()  # noqa: B009
        ref = inlines[1]
        if not word or " " in word or getattr(ref, "type", None) != "footnote_ref":
            continue
        first_n = firsts.get(str(getattr(ref, "id")), ())  # noqa: B009
        for m, first_m in firsts.items():
            number = numbers[m]
            typed = {"typed": number, "typed-dot": f"{number}.", "parenthesised": f"({number})"}
            if typed[form.labels] == word and first_m[: len(first_n)] == first_n:
                return True
    return False


def in_limit_l10(tree: DocTree, form: Form) -> bool:
    """L10, widened: a note whose first line is made only of marker-shaped content and
    spaces (superscript digits, marker-shaped links into the document). Any form."""
    del form
    for note in tree.footnotes:
        inlines = note.blocks[0].inlines if note.blocks else ()
        if (
            _text_of(inlines).strip()
            and not _text_of(inlines, links=False, superscripts=False).strip()
        ):
            return True
    return False


def in_limit_l11(tree: DocTree, form: Form) -> bool:
    """L11 (finding 10): a header or footer line holding a marker-shaped link into the
    document, whose tokens with that link left out are not empty, differ from its tokens, and
    equal another header, footer or note line. Any form."""
    del form
    lines = [_tokens(_text_of(inlines)) for inlines in _region_inlines(tree)]
    lines += [_tokens(_text_of(inlines)) for inlines in _note_inlines(tree)]
    for index, inlines in enumerate(_region_inlines(tree)):
        if not _holds_marker_link(inlines):
            continue
        whole = _tokens(_text_of(inlines))
        without = _tokens(_text_of(inlines, links=False))
        others = lines[:index] + lines[index + 1 :]
        if without and without != whole and without in others:
            return True
    return False


def in_limit_l12(tree: DocTree, form: Form) -> bool:
    """L12 (finding 11): notes written inline and a unit holding a reference; written with
    each referenced note's first line in place of its reference, the unit holds some line
    text (a note's first line, or a header or footer line) a different number of times than
    its own words do. An occurrence that is exactly one inline note's whole first line is not
    counted."""
    if form.notes != "inline":
        return False
    firsts = _first_lines(tree)
    lines = {line for line in firsts.values() if line}
    lines |= {line for inlines in _region_inlines(tree) if (line := _tokens(_text_of(inlines)))}
    for unit in _units_with_references(tree):
        if all(ident is None for _, ident in unit):
            continue
        segments: list[tuple[tuple[str, ...], bool]] = []
        for is_note, group in itertools.groupby(unit, key=lambda piece: piece[1] is not None):
            if is_note:
                segments.extend((firsts.get(ident or "", ()), True) for _, ident in group)
            else:
                segments.append((_tokens("".join(text for text, _ in group)), False))
        written = [
            (token, segment, is_note)
            for segment, (tokens, is_note) in enumerate(segments)
            for token in tokens
        ]
        sizes = {segment: len(tokens) for segment, (tokens, _) in enumerate(segments)}
        own = _tokens("".join(text for text, ident in unit if ident is None))
        for line in lines:
            size = len(line)
            in_written = 0
            for start in range(len(written) - size + 1):
                window = written[start : start + size]
                if tuple(token for token, _, _ in window) != line:
                    continue
                parts = {segment for _, segment, _ in window}
                whole_note = len(parts) == 1 and window[0][2] and sizes[window[0][1]] == size
                if not whole_note:
                    in_written += 1
            in_own = sum(1 for s in range(len(own) - size + 1) if own[s : s + size] == line)
            if in_written != in_own:
                return True
    return False


def in_limit_l13(tree: DocTree, form: Form) -> bool:
    """L13 (finding 12): a header or footer line begins with a label-shaped head (one word,
    or tokens that join into one label-shaped word) followed directly by a note's first line
    λ, and a body unit's own words begin with the same head followed by the same λ. Any
    form."""
    del form
    firsts = {first for first in _first_lines(tree).values() if first}
    pairs: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()
    for inlines in _region_inlines(tree):
        tokens = _tokens(_text_of(inlines))
        for size in range(1, len(tokens)):
            head = tokens[:size]
            if not _label_shaped("".join(head)):
                continue
            pairs.update(
                (head, first) for first in firsts if tokens[size : size + len(first)] == first
            )
    if not pairs:
        return False
    for unit in _units_with_references(tree):
        own = _tokens("".join(text for text, ident in unit if ident is None))
        for head, first in pairs:
            if own[: len(head)] == head and own[len(head) : len(head) + len(first)] == first:
                return True
    return False


def in_limit_l14(tree: DocTree, form: Form) -> bool:
    """L14 (finding 13): a table cell whose whole content is one marker-shaped link into the
    document, and a header or footer line whose tokens equal the link's text. Any form."""
    del form
    from docularity.corpus.tree import Table, cell_blocks, inline_text, iter_inline_runs

    lines = {_tokens(_text_of(inlines)) for inlines in _region_inlines(tree)}
    for block in tree.blocks:
        if not isinstance(block, Table):
            continue
        for placed in block.grid().cells:
            items = [
                item
                for run in iter_inline_runs(cell_blocks(placed.cell))
                for item in run
                if not (getattr(item, "type", None) == "text" and not _text_of((item,)).strip())
            ]
            if len(items) == 1 and _is_marker_link(items[0]):
                link_text = _tokens(inline_text(getattr(items[0], "inlines", ())))
                if link_text in lines:
                    return True
    return False


def in_limit_l15(tree: DocTree, form: Form) -> bool:
    """L15 (finding 14): a body unit holding a marker-shaped link into the document, whose
    tokens with that link left out are not empty, differ from its tokens, and equal a header
    or footer line. Any form."""
    del form
    regional = {_tokens(_text_of(inlines)) for inlines in _region_inlines(tree)}
    for run in _body_runs(tree, cells=True):
        if not _holds_marker_link(run):
            continue
        whole = _tokens(_text_of(run))
        without = _tokens(_text_of(run, links=False))
        if without and without != whole and without in regional:
            return True
    return False


#: The fields under which a tree's nodes hold other nodes.
_CHILDREN = ("blocks", "inlines", "rows", "cells", "items", "sublists", "regions", "footnotes")


def _marker_shaped_links(node: object) -> bool:
    """True if a link into the document with marker-shaped text stands anywhere under node."""
    if isinstance(node, list | tuple):
        items = cast("Sequence[object]", node)
        return any(_marker_shaped_links(item) for item in items)
    if _is_marker_link(node):
        return True
    return any(_marker_shaped_links(getattr(node, name, ())) for name in _CHILDREN)


def _superscript_text(tree: DocTree) -> bool:
    """True if a superscript digit stands in the tree's text, inside a link or not."""
    texts: list[str] = []

    def collect(node: object) -> None:
        if isinstance(node, list | tuple):
            for item in cast("Sequence[object]", node):
                collect(item)
            return
        if getattr(node, "type", None) == "text":
            texts.append(str(getattr(node, "text")))  # noqa: B009
        for name in _CHILDREN:
            collect(getattr(node, name, ()))

    collect(tree)
    return any(char in SUPERSCRIPT_DIGITS for text in texts for char in text)


def in_limit_l16(tree: DocTree, form: Form) -> bool:
    """L16 (the family around L11): the tree's text holds marker-shaped content anywhere,
    references aside (a superscript digit counts inside any link too), and the tree has at
    least one header, footer or footnote. Any form."""
    del form
    if not (tree.regions or tree.footnotes):
        return False
    return _marker_shaped_links(tree) or _superscript_text(tree)


def in_limit_l17(tree: DocTree, form: Form) -> bool:
    """L17: two regions have texts equal token for token but split into lines differently
    (Q98); the form writes only the last of them; a line of the first of them equals a
    footnote's line, or equals a line of the last that starts at another token position of
    the common text. Lines are tokenised as ``support.forms`` does to find the shared texts;
    with three or more such regions, each one before the last is "the first of them"."""
    from docularity.corpus.tree import Paragraph
    from docularity.scoring.reference import run_tokens

    if form.shared != "last":
        return False

    def lines(blocks: Sequence[Paragraph]) -> list[tuple[int, tuple[str, ...]]]:
        out: list[tuple[int, tuple[str, ...]]] = []
        position = 0
        for block in blocks:
            tokens = tuple(run_tokens(block.inlines))
            out.append((position, tokens))
            position += len(tokens)
        return out

    note_lines = {
        tuple(run_tokens(block.inlines)) for note in tree.footnotes for block in note.blocks
    }
    splits = [lines(region.blocks) for region in tree.regions]
    texts = [tuple(token for _, line in split for token in line) for split in splits]
    for index, first in enumerate(splits):
        same = [other for other, text in enumerate(texts) if text == texts[index]]
        if index == same[-1]:
            continue
        last = splits[same[-1]]
        if [line for _, line in first] == [line for _, line in last]:
            continue
        for position, line in first:
            if not line:
                continue
            if line in note_lines:
                return True
            if any(line == other and position != at for at, other in last):
                return True
    return False


def in_limit_l18(tree: DocTree, form: Form) -> bool:
    """L18: notes written inline and merged cells duplicated; a merged cell spanning more than
    one row or column holds a reference, with own words v; another table cell whose own words
    are exactly v stands, in output order (tables in order, rows top to bottom, cells left to
    right), after the merged cell's first copy."""
    from docularity.corpus.tree import Table, cell_blocks, iter_inline_runs

    if form.notes != "inline" or form.merged != "duplicated":
        return False
    cells: list[tuple[int, int, int, tuple[str, ...], bool, int, int]] = []
    for number, block in enumerate(tree.blocks):
        if not isinstance(block, Table):
            continue
        for placed in block.grid().cells:
            runs = list(iter_inline_runs(cell_blocks(placed.cell)))
            own = _tokens(" ".join(_text_of(run) for run in runs))
            has_ref = any(getattr(i, "type", None) == "footnote_ref" for run in runs for i in run)
            cells.append(
                (
                    number,
                    placed.row,
                    placed.col,
                    own,
                    has_ref,
                    placed.cell.rowspan,
                    placed.cell.colspan,
                )
            )
    for number, row, col, own, has_ref, rowspan, colspan in cells:
        if (rowspan < 2 and colspan < 2) or not has_ref or not own:
            continue
        first_copy = (number, row, col + 1) if colspan > 1 else (number, row + 1, col)
        for other in cells:
            if other[:3] != (number, row, col) and other[:3] > first_copy and other[3] == own:
                return True
    return False


def in_a_p1_limit(tree: DocTree, form: Form) -> str | None:
    """The limit of ADR 0028 section 8 (version 4.8, section 8.1 for L6 and L10 to L18) that
    excludes this (tree, form) from P1, or None. The older property tests, which score a
    tree's reference rendering, call it with ``Form()``. Each limit of section 8.1 has a test
    that pins its smallest trees at the scores the ADR states
    (``tests/scoring/test_allocation_p1.py``)."""
    for name, test in (
        ("L1", in_limit_l1),
        ("L6", in_limit_l6),
        ("L7", in_limit_l7),
        ("L10", in_limit_l10),
        ("L11", in_limit_l11),
        ("L12", in_limit_l12),
        ("L13", in_limit_l13),
        ("L14", in_limit_l14),
        ("L15", in_limit_l15),
        ("L16", in_limit_l16),
        ("L17", in_limit_l17),
        ("L18", in_limit_l18),
    ):
        if test(tree, form):
            return name
    return None
