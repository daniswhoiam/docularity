"""Caps every generated document keeps, whatever its category (ADR 0024).

* **Repetition** (ADR 0021 finding 1). Documents deal their texts (see
  :mod:`docularity.corpus.content.deal`), so a sentence or a list item comes
  back only once its pool is used up. Measured on the finished tree, on the
  document's running text (the sentences of its paragraphs and footnotes and
  the texts of its list items, labelled notes such as "Priorität: hoch" left
  out; headings are distinct by construction and table cells repeat values
  by nature):

  - no text occurs more than ``max(3, ceil(words / 1000))`` times: a text may
    come back about once every two pages;
  - no three-word sentence opening occurs more than
    ``max(4, ceil(words / 600))`` times.

  The generator before ADR 0024 breaks these caps in 74 of the 200 documents
  of seed 2026 (24 of 25 mixed-long, 15 deep-headings, 13 nested-lists
  documents); the caps are measured here on the corpus seed and two others.
* **Determinism.** The trees of every category are byte-identical when built
  in fresh processes under different hash seeds, so a seed defines its
  corpus (ADR 0003).
* **Footnote references after digits** (ADR 0021 finding 5): at most
  :data:`~docularity.corpus.categories.footnotes.MAX_REFERENCES_AFTER_DIGITS`
  per document, and exactly the documents with one are tagged
  ``feature:footnote-after-digit``.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from functools import cache
from typing import Final

import pytest

from docularity.canonical import pretty_json
from docularity.corpus.build import heading, para
from docularity.corpus.categories import CATEGORY_ORDER
from docularity.corpus.categories.base import references_after_digits
from docularity.corpus.categories.footnotes import MAX_REFERENCES_AFTER_DIGITS
from docularity.corpus.content.lists import LIST_VOCABULARIES
from docularity.corpus.generator import build_tree
from docularity.corpus.tree import DocTree, ListBlock, ListItem, Paragraph, inline_text

SEEDS: Final = (2026, 7, 4242)
DOCUMENTS: Final = 25

#: A text may come back once per this many words of running text, and at
#: least this often in any document.
WORDS_PER_REPEAT: Final = 1000
LEAST_REPEATS: Final = 3
#: A sentence opening may come back once per this many words, and at least
#: this often.
WORDS_PER_OPENING: Final = 600
LEAST_OPENINGS: Final = 4

#: A sentence ends after a word of five lower-case letters or more, so that
#: "Dr.", "z. B." and "1. März" are never taken for a sentence end.
SENTENCE_END: Final = re.compile(r"(?<=[a-zäöüß]{5}[.!?…])\s+(?=[A-ZÄÖÜ„“\"»])")
NOTE_LABELS: Final = frozenset(
    f"{label}:"
    for vocabulary in LIST_VOCABULARIES.values()
    for words in vocabulary.kinds.values()
    for label, _ in words.notes
)


@cache
def built(seed: int, category: str, index: int) -> tuple[DocTree, tuple[str, ...]]:
    return build_tree(seed, category, index)


def documents() -> Iterator[tuple[str, DocTree, tuple[str, ...]]]:
    for seed in SEEDS:
        for category in CATEGORY_ORDER:
            for index in range(DOCUMENTS):
                tree, tags = built(seed, category, index)
                yield f"{category}-{index:03d}@{seed}", tree, tags


def _items(block: ListBlock) -> Iterator[str]:
    for item in block.items:
        text = inline_text(item.inlines)
        if text.split(" ", 1)[0] not in NOTE_LABELS:
            yield text
        for sublist in item.sublists:
            yield from _items(sublist)


def running_text(tree: DocTree) -> tuple[list[str], list[str]]:
    """The sentences of the paragraphs and footnotes, and the texts of the list items."""
    sentences: list[str] = []
    items: list[str] = []
    paragraphs = [block for block in tree.blocks if isinstance(block, Paragraph)]
    paragraphs += [block for note in tree.footnotes for block in note.blocks]
    for paragraph in paragraphs:
        sentences += [part for part in SENTENCE_END.split(inline_text(paragraph.inlines)) if part]
    for block in tree.blocks:
        if isinstance(block, ListBlock):
            items += _items(block)
    return sentences, items


def repetition_problems(tree: DocTree) -> list[str]:
    """Where ``tree`` says a text or opens a sentence more often than the caps allow."""
    sentences, items = running_text(tree)
    texts = [*sentences, *items]
    words = sum(len(text.split()) for text in texts)
    problems: list[str] = []
    most = max(LEAST_REPEATS, math.ceil(words / WORDS_PER_REPEAT))
    for text, count in Counter(texts).items():
        if count > most:
            problems.append(f"{text!r} {count} times in {words} words (cap {most})")
    most = max(LEAST_OPENINGS, math.ceil(words / WORDS_PER_OPENING))
    for opening, count in Counter(tuple(text.split()[:3]) for text in sentences).items():
        if count > most:
            problems.append(f"opening {opening!r} {count} times in {words} words (cap {most})")
    return problems


def test_the_repetition_check_fires() -> None:
    said = "Die Anlage wird jeden Morgen geprüft."
    items = tuple(ListItem(inlines=para("Kartons bestellen").inlines) for _ in range(4))
    repeated = DocTree(
        schema_version="1",
        blocks=(
            heading(1, "Bericht"),
            para(" ".join([said] * 4)),
            ListBlock(type="list", ordered=False, items=items),
        ),
    )
    problems = repetition_problems(repeated)
    assert any("Die Anlage" in problem for problem in problems)
    assert any("Kartons bestellen" in problem for problem in problems)
    openings = " ".join(f"Die Anlage wird {word} geprüft." for word in "abcde")
    assert any(
        "opening" in p
        for p in repetition_problems(DocTree(schema_version="1", blocks=(para(openings),)))
    )
    varied = DocTree(schema_version="1", blocks=(para(" ".join([said] * 3)),))
    assert repetition_problems(varied) == []


@pytest.mark.parametrize("category", CATEGORY_ORDER)
def test_no_document_repeats_itself_beyond_the_caps(category: str) -> None:
    for seed in SEEDS:
        for index in range(DOCUMENTS):
            tree, _ = built(seed, category, index)
            assert repetition_problems(tree) == [], (seed, index)


def test_no_document_has_more_than_one_reference_after_a_digit_and_those_are_tagged() -> None:
    tagged = 0
    for name, tree, tags in documents():
        found = references_after_digits(tree.blocks)
        assert found <= MAX_REFERENCES_AFTER_DIGITS, name
        assert ("feature:footnote-after-digit" in tags) == (found > 0), name
        tagged += found > 0
    assert tagged > 0, "the stress case stays in the corpus"


_DIGEST: Final = """
import hashlib, sys
from docularity.canonical import pretty_json
from docularity.corpus.categories import CATEGORY_ORDER
from docularity.corpus.generator import build_tree
digest = hashlib.sha256()
for category in CATEGORY_ORDER:
    for index in range(int(sys.argv[1])):
        tree, tags = build_tree(2026, category, index)
        digest.update(pretty_json(tree).encode())
        digest.update(repr(tags).encode())
print(digest.hexdigest())
"""
DETERMINISM_DOCUMENTS: Final = 4


def test_every_category_builds_the_same_trees_in_any_process() -> None:
    expected = hashlib.sha256()
    for category in CATEGORY_ORDER:
        for index in range(DETERMINISM_DOCUMENTS):
            tree, tags = built(2026, category, index)
            expected.update(pretty_json(tree).encode())
            expected.update(repr(tags).encode())
    for hash_seed in ("0", "4242"):
        completed = subprocess.run(
            [sys.executable, "-c", _DIGEST, str(DETERMINISM_DOCUMENTS)],
            capture_output=True,
            text=True,
            env=dict(os.environ, PYTHONHASHSEED=hash_seed),
            check=True,
            timeout=600,
        )
        assert completed.stdout.strip() == expected.hexdigest(), hash_seed
