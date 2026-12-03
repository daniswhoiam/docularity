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


def in_limit_l6(tree: DocTree, form: Form) -> bool:
    """L6: a heading or list item whose first word is label-shaped and directly followed by a
    reference, while the output types that note's label with the same text."""
    from docularity.corpus.tree import Heading, ListBlock

    if form.notes != "end" or form.labels not in ("typed", "typed-dot", "parenthesised"):
        return False
    numbers = _numbers(tree, form)
    for block in tree.blocks:
        runs = []
        if isinstance(block, Heading):
            runs = [block.inlines]
        elif isinstance(block, ListBlock):
            runs = [item.inlines for item in block.items]
        for inlines in runs:
            if len(inlines) >= 2 and getattr(inlines[0], "type", None) == "text":
                word = str(getattr(inlines[0], "text")).strip()  # noqa: B009
                ref = inlines[1]
                if " " in word or getattr(ref, "type", None) != "footnote_ref":
                    continue
                number = numbers[str(getattr(ref, "id"))]  # noqa: B009
                # "the output types that note's label with that text": the label as the form
                # writes it ("1", "1." or "(1)")
                typed = {"typed": number, "typed-dot": f"{number}.", "parenthesised": f"({number})"}
                if _label_shaped(word) and typed[form.labels] == word:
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


def _marker_shaped_first_line(note: object) -> bool:
    """True if the note's first line is made only of marker-shaped content (superscript
    digits, spaces between them)."""
    blocks: Sequence[object] = getattr(note, "blocks", ())
    inlines: Sequence[object] = getattr(blocks[0], "inlines", ()) if blocks else ()
    text = "".join(getattr(i, "text", "") for i in inlines).strip()
    return bool(text) and all(char in SUPERSCRIPT_DIGITS or char == " " for char in text)


def in_limit_l10(tree: DocTree, form: Form) -> bool:
    """L10 (version 4.6, scope widened by the coordinator after finding 9): a footnote whose
    first line is made only of marker-shaped content. Smallest trees: paragraph "Zinc" +
    reference, note "²", written inline ("Zinc²": 1, -, 0); paragraph "Annual" + references
    to n0 and n1, notes n0 "²" and n1 "² ²", Markdown notes at the end (2/3, -, 1/3). A note
    that merely contains a marker-shaped word is not excluded."""
    del form
    return any(_marker_shaped_first_line(note) for note in tree.footnotes)


def _line_tokens(inlines: Sequence[object], *, links: bool) -> tuple[str, ...]:
    text = "".join(
        getattr(i, "text", "")
        if getattr(i, "type", "") == "text"
        else ("".join(getattr(j, "text", "") for j in getattr(i, "inlines", ())) if links else "")
        for i in inlines
    )
    return _tokens(text)


def in_finding_11(tree: DocTree, form: Form) -> bool:
    """Open finding 11 of WP2 (reported 2026-12-03, with the ADR's author): with notes
    written inline, the note texts and the body text of one unit run together, and a line
    text (a note's first line or a header or footer line) found in that run other than as one
    inline note's own text is cut against R6's count, which reads the body unit without its
    notes. Three trees:

    * paragraph "Annual" + references to n0 and n1; notes n0 "Annual", n1 "Annual Annual":
      A3 reads "Annual Annual Annual Annual" as n1 twice (text_f1 0, footnote_recall 2/3);
    * the same with notes n0 to n2 "Annual" and a header and footer "Annual Annual": read as
      the header line twice;
    * paragraph "Annual" + reference to n1 + " Report", n1 "Annual Report", n2 "Annual": the
      inline note splits the body's "Annual Report", whose "Annual" becomes n2's held copy
      (text_f1 5/6).

    Shape: notes written inline, and a unit holding a reference in which, as written, a line
    text occurs that is not exactly one inline note's own text."""
    if form.notes != "inline":
        return False
    firsts = {
        note.id: _tokens("".join(getattr(i, "text", "") for i in note.blocks[0].inlines))
        for note in tree.footnotes
    }
    lines = [line for line in firsts.values() if line] + [
        line
        for region in tree.regions
        for block in region.blocks
        if (line := _line_tokens(block.inlines, links=True))
    ]
    for unit in _units_with_references(tree):
        if all(ident is None for _, ident in unit):
            continue
        written: list[tuple[str, int, bool]] = []
        for segment, (text, ident) in enumerate(unit):
            tokens = _tokens(text) if ident is None else firsts.get(ident, ())
            written.extend((token, segment, ident is not None) for token in tokens)
        sizes: dict[int, int] = {}
        for _, segment, _ in written:
            sizes[segment] = sizes.get(segment, 0) + 1
        for line in lines:
            for start in range(len(written) - len(line) + 1):
                window = written[start : start + len(line)]
                if tuple(token for token, _, _ in window) != line:
                    continue
                segments = {segment for _, segment, _ in window}
                own_note = len(segments) == 1 and window[0][2] and sizes[window[0][1]] == len(line)
                if not own_note:
                    return True
    return False


def in_finding_12(tree: DocTree, form: Form) -> bool:
    """Open finding 12 of WP2 (reported 2026-12-03, with the ADR's author): A2' spends the
    releases R7 counts for body units on labelled occurrences in output order, so a header
    or footer block written first, which spells the same label-shaped word before a note's
    first line, takes a release that a body unit needed. Smallest tree found: paragraph
    "Zinc" + references to n0 and n1; paragraph "1 Annual Annual"; paragraph "1 Annual" +
    reference to n8; notes n0 "Annual", n1 "Annual Annual", n8 "Checked."; header
    "1 Annual Annual". Every form with notes at the end scores text_f1 between 8/11 and
    10/11. Shape: a header or footer line that is a label-shaped word followed by a
    footnote's first line, and a body unit that begins with the same word followed by a
    footnote's first line."""
    del form
    firsts = {
        _tokens("".join(getattr(i, "text", "") for i in note.blocks[0].inlines))
        for note in tree.footnotes
    }

    def heads(tokens: tuple[str, ...]) -> set[tuple[str, ...]]:
        return {
            tokens[:size]
            for size in range(1, len(tokens))
            if tokens[size:][: max((len(f) for f in firsts), default=0)]
            and any(f and tokens[size : size + len(f)] == f for f in firsts)
            and _label_shaped("".join(tokens[:size]))
        }

    regional: set[tuple[str, ...]] = set()
    for region in tree.regions:
        for block in region.blocks:
            regional |= heads(_line_tokens(block.inlines, links=True))
    if not regional:
        return False
    for unit in _units_with_references(tree):
        plain = _tokens("".join(text for text, ident in unit if ident is None))
        if heads(plain) & regional:
            return True
    return False


def in_finding_13(tree: DocTree, form: Form) -> bool:
    """Open finding 13 of WP2 (reported 2026-12-03, held by the coordinator pending Q118): B2
    takes occurrences with fewer kept elements first (version 4.3), so a header or footer
    block is claimed before a table cell whose text is a linked number, and Q101 then keeps
    the held cell from crediting the header. Smallest tree: a cell "[1](#t1)" beside "Zinc";
    header "1". Every form with the region written once scores region_recall 0. Shape: a
    table cell whose whole text is a marker-shaped link into the document, and a header or
    footer line equal to its text."""
    del form
    from docularity.corpus.tree import Table, cell_blocks, inline_text, iter_inline_runs

    lines = {
        _line_tokens(paragraph.inlines, links=True)
        for region in tree.regions
        for paragraph in region.blocks
    }
    for block in tree.blocks:
        if not isinstance(block, Table):
            continue
        for placed in block.grid().cells:
            runs = list(iter_inline_runs(cell_blocks(placed.cell)))
            links = [i for run in runs for i in run if getattr(i, "type", "") == "link"]
            text = [i for run in runs for i in run if getattr(i, "type", "") == "text"]
            if len(links) == 1 and not text:
                link = links[0]
                if str(getattr(link, "href", "")).startswith("#") and (
                    _tokens(inline_text(getattr(link, "inlines", ()))) in lines
                ):
                    return True
    return False


def in_limit_l11(tree: DocTree, form: Form) -> bool:
    """L11 (finding 10 of WP2, recorded as a limit by the coordinator): A3's criterion 2
    (fewest kept elements) reads a header or footer line holding a marker-shaped content link
    as the line without the link, when that is another line text. Smallest tree: paragraph
    "Zinc"; header "Annual [1](#p1)."; footer "Annual.". Every form scores region_recall 2/5.
    Scope: a header or footer line whose tokens, with a marker-shaped content link left out,
    equal another line text."""
    del form
    lines = {
        _line_tokens(block.inlines, links=True)
        for region in tree.regions
        for block in region.blocks
    } | {
        _tokens("".join(getattr(i, "text", "") for i in block.inlines))
        for note in tree.footnotes
        for block in note.blocks
    }
    for region in tree.regions:
        for block in region.blocks:
            if not any(getattr(i, "type", "") == "link" for i in block.inlines):
                continue
            without = _line_tokens(block.inlines, links=False)
            if without and without != _line_tokens(block.inlines, links=True) and without in lines:
                return True
    return False


def in_finding_14(tree: DocTree) -> bool:
    """Open finding 14 of WP2 (reported 2026-12-03): a body unit whose tokens, with a
    marker-shaped content link left out, equal a header or footer line. Its block is then a
    furniture block (the link reads as a glued reference); B2 (b) claims the header block,
    which comes first, and the body block credits the header, its link free as a marker, so
    the body loses the link's text. Smallest tree: paragraph "0" + link "#anchor" "[1]";
    header "0". The reference rendering scores text_f1 2/5 (1 of 4 tokens matched)."""
    from docularity.corpus.tree import iter_inline_runs

    regional = {
        _line_tokens(block.inlines, links=True)
        for region in tree.regions
        for block in region.blocks
    }
    for run in iter_inline_runs(tree.blocks):
        if any(getattr(i, "type", "") == "link" for i in run):
            without = _line_tokens(run, links=False)
            if without and without in regional and without != _line_tokens(run, links=True):
                return True
    return False


def _marker_shaped_links(node: object) -> bool:
    """True if a link into the document with marker-shaped text stands anywhere under node."""
    if isinstance(node, list | tuple):
        items = cast("Sequence[object]", node)
        return any(_marker_shaped_links(item) for item in items)
    kind = getattr(node, "type", None)
    if kind == "link" and str(getattr(node, "href", "")).startswith("#"):
        from docularity.corpus.tree import inline_text

        text = inline_text(getattr(node, "inlines", ()))
        if _label_shaped(text.strip()):
            return True
    return any(
        _marker_shaped_links(getattr(node, name, ()))
        for name in (
            "blocks",
            "inlines",
            "rows",
            "cells",
            "items",
            "sublists",
            "regions",
            "footnotes",
        )
    )


def in_a_rendering_limit(tree: DocTree) -> str | None:
    """The limit or open finding that excludes a tree's reference rendering from P1 in the
    older property tests, whose strategy (``support.trees``) draws hostile trees (the
    rendering's form is the reference one, so only the form-free shapes apply), or None.

    "L11 family" is broader than L11's scope: any marker-shaped link into the document, or a
    superscript digit in the tree's text. The hostile strategy draws such content beside texts
    equal to header, footer and note lines in shapes beyond L11 and finding 14 (a body unit; a
    footer line "0²" beside a line "0"), and no corpus tree holds a link into the document
    (Q82). It applies only to these older tests, pending Q118."""
    if any(_marker_shaped_first_line(note) for note in tree.footnotes):
        return "L10"
    if in_limit_l11(tree, Form()):
        return "L11"
    if in_finding_14(tree):
        return "finding 14"
    if _marker_shaped_links(tree) or _superscript_text(tree):
        return "L11 family"
    return None


def _superscript_text(tree: DocTree) -> bool:
    """True if a superscript digit stands in the tree's text (marker-shaped content the
    output writes as an element, the L11 family's other form)."""
    return any(char in SUPERSCRIPT_DIGITS for char in tree.model_dump_json())


def in_a_p1_limit(tree: DocTree, form: Form) -> str | None:
    """The name of the ADR 0028 limit, or of the open finding, that excludes this (tree, form)
    from P1, or None. Each open finding also has a strict expected-failure test on its
    smallest tree (``tests/scoring/test_allocation_p1.py``), so that the suite turns red when
    the definition is fixed and the exclusion has to go."""
    for name, test in (
        ("L1", in_limit_l1),
        ("L6", in_limit_l6),
        ("L7", in_limit_l7),
        ("L10", in_limit_l10),
        ("L11", in_limit_l11),
        ("finding 11", in_finding_11),
        ("finding 12", in_finding_12),
        ("finding 13", in_finding_13),
    ):
        if test(tree, form):
            return name
    return None
