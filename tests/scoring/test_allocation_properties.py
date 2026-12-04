"""ADR 0028 section 3.6: the tests of P2 to P5, P3b and T1 to T4.

The fixed cases (V1 to V12, W0 to W4, E1 to E27) are fixtures under
``tests/fixtures/scorers/allocation/``. The tests here take the corpus generator's trees,
written in accepted forms (:mod:`support.forms`), change them in one way, and check what the ADR
states for that change. Tests that need the allocation's own decisions read its report
(:func:`docularity.scoring.allocation.allocate`, an internal interface; ADR 0028 section 2.8).
"""

from __future__ import annotations

import dataclasses
import random
import re
from collections import Counter
from collections.abc import Iterator
from functools import cache

import pytest

from docularity.corpus.generator import CATEGORY_ORDER, build_tree, plan_corpus
from docularity.corpus.tree import DocTree
from docularity.scoring.allocation import Allocation, allocate
from docularity.scoring.allocation_reference import AllocationReference, label_shape
from docularity.scoring.candidate import Candidate, OutputBlock, project_markdown
from docularity.scoring.pieces import TextPiece
from docularity.scoring.reference import Reference, build_reference
from docularity.scoring.registry import SCORERS
from support.forms import Form, render_form
from support.overlap_trees import in_a_p1_limit

SEED = 2026
TREES = 60
FORMS = (
    Form(),
    Form(refs="sup", labels="typed", regions=3, merged="duplicated"),
    Form(refs="unicode", notes="inline", merged="anchor"),
)
THREE = ("text_f1", "region_recall", "footnote_recall")
_ROMAN = re.compile(r"[ivxlcdm]+|[IVXLCDM]+")


@cache
def _trees() -> tuple[DocTree, ...]:
    return tuple(
        build_tree(SEED, planned.category, planned.index)[0]
        for planned in plan_corpus(200, CATEGORY_ORDER)
    )[:: max(1, 200 // TREES)]


def _cases() -> Iterator[tuple[int, Form]]:
    for index in range(len(_trees())):
        yield index, FORMS[index % len(FORMS)]


@cache
def _reference(index: int) -> Reference:
    return build_reference(_trees()[index])


def _furniture(index: int) -> AllocationReference:
    furniture = _reference(index).furniture
    assert furniture is not None
    return furniture


def _scores(index: int, candidate: Candidate) -> dict[str, float | None]:
    reference = _reference(index)
    return {m: SCORERS[m].score(reference, candidate).value for m in THREE}


def _faithful(index: int, form: Form) -> Candidate | None:
    tree = _trees()[index]
    if in_a_p1_limit(tree, form) is not None:
        return None
    return project_markdown(render_form(tree, form))


def _report(index: int, candidate: Candidate) -> Allocation:
    return allocate(_furniture(index), candidate.blocks)


def _free_types(index: int) -> set[str]:
    """T1: token types that no line text and no marker-shaped element can supply: words of two
    or more letters that are no roman numeral and no label shape, in no line text or merged
    value."""
    furniture = _furniture(index)
    held = {t for line in furniture.lines for t in line.tokens}
    held |= {t for value in furniture.merged for t in value.tokens}
    return {
        t
        for t in furniture.body.tokens
        if len(t) >= 2
        and t.isalpha()
        and _ROMAN.fullmatch(t) is None
        and not label_shape(t)
        and t not in held
    }


def _with_blocks(candidate: Candidate, blocks: list[OutputBlock]) -> Candidate:
    return dataclasses.replace(candidate, blocks=tuple(blocks))


def _plain(word: TextPiece) -> bool:
    return not word.parts and not word.label


def _running(candidate: Candidate) -> Counter[str]:
    return Counter(t for block in candidate.blocks for word in block.words for t in word.tokens)


# ---------------------------------------------------------------------------
# T3: conservation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("index", "form"), list(_cases()))
def test_t3_conservation(index: int, form: Form) -> None:
    """matched + extra + neutral + credited equals all running tokens on the final readings."""
    candidate = _faithful(index, form)
    if candidate is None:
        pytest.skip("a named limit of ADR 0028 section 8")
    report = _report(index, candidate)
    total = report.matched + report.extra + report.neutral + report.credited
    assert sum(total.values()) == sum(report.running.values())


# ---------------------------------------------------------------------------
# T1: the per-type identity
# ---------------------------------------------------------------------------


def _reshaped(candidate: Candidate, rng: random.Random) -> Iterator[Candidate]:
    blocks = list(candidate.blocks)
    shuffled = blocks[:]
    rng.shuffle(shuffled)
    yield _with_blocks(candidate, shuffled)
    if len(blocks) >= 2:
        at = rng.randrange(len(blocks) - 1)
        merged = OutputBlock(words=blocks[at].words + blocks[at + 1].words, in_cell=False)
        yield _with_blocks(candidate, [*blocks[:at], merged, *blocks[at + 2 :]])
    long = [i for i, block in enumerate(blocks) if len(block.words) >= 2]
    if long:
        at = rng.choice(long)
        cut = rng.randrange(1, len(blocks[at].words))
        first = OutputBlock(words=blocks[at].words[:cut], in_cell=blocks[at].in_cell)
        second = OutputBlock(words=blocks[at].words[cut:], in_cell=blocks[at].in_cell)
        yield _with_blocks(candidate, [*blocks[:at], first, second, *blocks[at + 1 :]])


@pytest.mark.parametrize(("index", "form"), list(_cases()))
def test_t1_free_types_are_matched_as_a_multiset(index: int, form: Form) -> None:
    """For a type that nothing but body text can supply, shuffling, merging or splitting blocks
    leaves matched[t] = min(R[t], B[t])."""
    candidate = _faithful(index, form)
    if candidate is None:
        pytest.skip("a named limit of ADR 0028 section 8")
    body = Counter(_furniture(index).body.tokens)
    free = _free_types(index)
    rng = random.Random(index)
    for changed in _reshaped(candidate, rng):
        report = _report(index, changed)
        output = _running(changed)
        for token in free:
            assert report.matched[token] == min(output[token], body[token]), token


# ---------------------------------------------------------------------------
# T2 and P2 (1): deleting free body tokens costs exactly them, in text_f1 only
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("index", "form"), list(_cases()))
def test_t2_deleting_free_body_words_costs_exactly_them(index: int, form: Form) -> None:
    candidate = _faithful(index, form)
    if candidate is None:
        pytest.skip("a named limit of ADR 0028 section 8")
    free = _free_types(index)
    before = _scores(index, candidate)
    blocks = list(candidate.blocks)
    deleted = 0
    for number, block in enumerate(blocks):
        keep = [
            i for i, w in enumerate(block.words) if i > 0 and _plain(w) and set(w.tokens) <= free
        ]
        if len(keep) >= 2:
            drop = keep[-1]
            deleted += len(block.words[drop].tokens)
            blocks[number] = OutputBlock(
                words=block.words[:drop] + block.words[drop + 1 :], in_cell=block.in_cell
            )
    if not deleted:
        pytest.skip("no free body word to delete")
    after = _scores(index, _with_blocks(candidate, blocks))
    size = len(_furniture(index).body.tokens)
    assert after["text_f1"] is not None
    reference = _reference(index)
    record = SCORERS["text_f1"].score(reference, _with_blocks(candidate, blocks))
    assert record.recall == pytest.approx(1 - deleted / size)
    assert record.precision == 1.0
    for metric in ("region_recall", "footnote_recall"):
        assert after[metric] == before[metric]


# ---------------------------------------------------------------------------
# T4: a whole block no furniture or merged text holds
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("index", "form"), list(_cases()))
def test_t4_whole_foreign_blocks(index: int, form: Form) -> None:
    """Adding or deleting a whole block whose tokens no header, footer, footnote or merged
    text contains leaves both furniture recalls unchanged and changes matched by exactly the
    multiset formula."""
    candidate = _faithful(index, form)
    if candidate is None:
        pytest.skip("a named limit of ADR 0028 section 8")
    furniture = _furniture(index)
    held = {t for line in furniture.lines for t in line.tokens}
    held |= {t for value in furniture.merged for t in value.tokens}
    body = Counter(furniture.body.tokens)
    before_report = _report(index, candidate)
    before = _scores(index, candidate)
    foreign = OutputBlock(
        words=(TextPiece(tokens=("zzqx",), sizes=(1,)), TextPiece(tokens=("zzqy",), sizes=(1,))),
        in_cell=False,
    )
    variants = [_with_blocks(candidate, [*candidate.blocks, foreign])]
    for number, block in enumerate(candidate.blocks):
        tokens = [t for w in block.words for t in w.tokens]
        if block.words and all(_plain(w) for w in block.words) and not set(tokens) & held:
            variants.append(
                _with_blocks(
                    candidate, [*candidate.blocks[:number], *candidate.blocks[number + 1 :]]
                )
            )
            break
    for changed in variants:
        after = _scores(index, changed)
        report = _report(index, changed)
        for metric in ("region_recall", "footnote_recall"):
            assert after[metric] == before[metric], metric
        old, new = _running(candidate), _running(changed)
        expected = sum(min(new[t], body[t]) - min(old[t], body[t]) for t in body)
        assert sum(report.matched.values()) - sum(before_report.matched.values()) == expected


# ---------------------------------------------------------------------------
# P2 (3) and (4): added foreign text, and a note written again
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("index", "form"), list(_cases()))
def test_p2_added_text_costs_text_f1_precision_only(index: int, form: Form) -> None:
    candidate = _faithful(index, form)
    if candidate is None:
        pytest.skip("a named limit of ADR 0028 section 8")
    foreign = OutputBlock(words=(TextPiece(tokens=("zzqx",), sizes=(1,)),), in_cell=False)
    after = _scores(index, _with_blocks(candidate, [*candidate.blocks, foreign]))
    reference = _reference(index)
    record = SCORERS["text_f1"].score(
        reference, _with_blocks(candidate, [*candidate.blocks, foreign])
    )
    if after["text_f1"] is not None:
        assert record.recall == 1.0
        assert record.precision is not None
        assert record.precision < 1.0
    for metric in ("region_recall", "footnote_recall"):
        assert after[metric] in (None, 1.0)


@pytest.mark.parametrize(("index", "form"), list(_cases()))
def test_p2_a_note_written_again_costs_text_f1_precision_only(index: int, form: Form) -> None:
    """Q93: a footnote text written again outside a sanctioned copy costs precision."""
    candidate = _faithful(index, form)
    if candidate is None:
        pytest.skip("a named limit of ADR 0028 section 8")
    furniture = _furniture(index)
    region_lines = {line.tokens for line in furniture.lines if not line.footnote_only}
    merged = {value.tokens for value in furniture.merged}
    notes = [
        line.tokens
        for line in furniture.lines
        if line.footnote_only
        and line.tokens not in region_lines
        and line.tokens not in merged
        and not any(
            unit.tokens[i : i + len(line.tokens)] == line.tokens
            for unit in furniture.units
            for i in range(len(unit.tokens))
        )
    ]
    if not notes:
        pytest.skip("no note text that is nowhere else")
    words = tuple(TextPiece(tokens=(t,), sizes=(1,)) for t in notes[0])
    changed = _with_blocks(candidate, [*candidate.blocks, OutputBlock(words=words, in_cell=False)])
    record = SCORERS["text_f1"].score(_reference(index), changed)
    assert record.recall == 1.0
    assert record.precision is not None
    assert record.precision < 1.0
    after = _scores(index, changed)
    for metric in ("region_recall", "footnote_recall"):
        assert after[metric] in (None, 1.0)


# ---------------------------------------------------------------------------
# P4: writing a header or footer line once more changes no score
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("index", "form"), list(_cases()))
def test_p4_one_more_copy_of_a_header_line_changes_nothing(index: int, form: Form) -> None:
    candidate = _faithful(index, form)
    if candidate is None:
        pytest.skip("a named limit of ADR 0028 section 8")
    furniture = _furniture(index)
    lines = [line.tokens for line in furniture.lines if not line.footnote_only]
    if not lines:
        pytest.skip("no header or footer")
    copy = OutputBlock(
        words=tuple(TextPiece(tokens=(t,), sizes=(1,)) for t in lines[0]), in_cell=False
    )
    changed = _with_blocks(candidate, [*candidate.blocks, copy])
    assert _scores(index, changed) == _scores(index, candidate)


# ---------------------------------------------------------------------------
# P3 and P3b: self-consistency where the allocation is kept
# ---------------------------------------------------------------------------


def _shape(report: Allocation) -> tuple[object, ...]:
    """What 'keeps the allocation' compares (ADR 0028 P3): intact occurrences and their roles,
    labels, the copies of C3 and C4, and which requirements were credited partially."""
    return (
        sorted((o.line, o.block, o.role) for o in report.occurrences),
        sorted(report.labels.items()),
        sorted(report.copies.items()),
        sorted(report.header_copies.items()),
        sorted((n, None if p is None else p[0]) for n, p in report.partial.items()),
    )


def _distances(report: Allocation) -> dict[int, object]:
    return {n: p[3] for n, p in report.partial.items() if p is not None}


@pytest.mark.parametrize(("index", "form"), list(_cases()))
def test_p3_deleting_a_word_where_the_allocation_is_kept_raises_no_recall(
    index: int, form: Form
) -> None:
    candidate = _faithful(index, form)
    if candidate is None:
        pytest.skip("a named limit of ADR 0028 section 8")
    rng = random.Random(1000 + index)
    before_report = _report(index, candidate)
    before = _scores(index, candidate)
    for _ in range(8):
        blocks = list(candidate.blocks)
        number = rng.randrange(len(blocks))
        block = blocks[number]
        if len(block.words) < 2:
            continue
        drop = rng.randrange(len(block.words))
        blocks[number] = OutputBlock(
            words=block.words[:drop] + block.words[drop + 1 :], in_cell=block.in_cell
        )
        changed = _with_blocks(candidate, blocks)
        report = _report(index, changed)
        if _shape(report) != _shape(before_report):
            continue
        if any(
            report_distance < before_distance  # type: ignore[operator]
            for n, report_distance in _distances(report).items()
            if (before_distance := _distances(before_report).get(n)) is not None
        ):
            continue
        after = _scores(index, changed)
        reference = _reference(index)
        for metric in THREE:
            if metric == "text_f1":
                old = SCORERS[metric].score(reference, candidate).recall
                new = SCORERS[metric].score(reference, changed).recall
            else:
                old, new = before[metric], after[metric]
            if old is not None and new is not None:
                assert new <= old, metric


@pytest.mark.parametrize(("index", "form"), list(_cases()))
def test_p3b_adding_a_word_the_body_does_not_lack_raises_no_precision(
    index: int, form: Form
) -> None:
    candidate = _faithful(index, form)
    if candidate is None:
        pytest.skip("a named limit of ADR 0028 section 8")
    rng = random.Random(2000 + index)
    body = Counter(_furniture(index).body.tokens)
    output = _running(candidate)
    spare = [*sorted(t for t in output if output[t] >= body[t]), "zzqx"]
    before_report = _report(index, candidate)
    reference = _reference(index)
    before = SCORERS["text_f1"].score(reference, candidate).precision
    for _ in range(8):
        token = rng.choice(spare)
        blocks = list(candidate.blocks)
        number = rng.randrange(len(blocks))
        block = blocks[number]
        blocks[number] = OutputBlock(
            words=(*block.words, TextPiece(tokens=(token,), sizes=(1,))), in_cell=block.in_cell
        )
        changed = _with_blocks(candidate, blocks)
        report = _report(index, changed)
        if _shape(report) != _shape(before_report):
            continue
        after = SCORERS["text_f1"].score(reference, changed).precision
        if before is not None and after is not None:
            assert after <= before


# ---------------------------------------------------------------------------
# P5: markers and labels (the reference and label axes of the forms)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("index", range(0, TREES, 3))
def test_p5_spelling_references_and_labels_differently_changes_no_score(index: int) -> None:
    """References written as Markdown footnotes, <sup> or Unicode superscripts, and notes
    labelled by a marker, typed, or with punctuation: every metric is the same (and 1.0,
    P1), outside L1 and L6."""
    tree = _trees()[index]
    forms = [
        Form(refs=refs, labels=labels)  # type: ignore[arg-type]
        for refs in ("markdown", "sup", "unicode")
        for labels in ("marker", "typed", "typed-dot", "parenthesised", "marker-dot")
        if refs != "markdown" or labels == "marker"
    ]
    values = {
        form.name: _scores(index, project_markdown(render_form(tree, form)))
        for form in forms
        if in_a_p1_limit(tree, form) is None
    }
    assert len({tuple(sorted(v.items())) for v in values.values()}) <= 1, values
