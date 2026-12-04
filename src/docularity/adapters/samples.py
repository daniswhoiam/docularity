"""The documents the conformance suite converts.

Conformance is about the contract, not about quality: the suite checks that an
adapter answers with a valid result, never what the result says. So the
samples need no ground truth and no engine output is ever stored or compared
against. They still come from the project's own generator and producer, never
from an engine, so the suite cannot drift into testing against something an
engine once produced.

Two small documents are chosen from one fixed seed of the ``prose`` category:
the first short one without headings and the first short one with headings.
The choice is a search over document numbers rather than two hard-coded
numbers, so a later change to the generator still yields two small documents
of the same two kinds instead of silently picking a long one.
"""

from __future__ import annotations

from functools import cache
from typing import Final, NamedTuple

from docularity.corpus.generator import build_tree
from docularity.corpus.producers import get_producer

#: The generator seed the samples are drawn from.
SAMPLE_SEED: Final = 33
SAMPLE_CATEGORY: Final = "prose"
SAMPLE_PRODUCER: Final = "python-docx"
#: How many documents of the category are looked at before giving up.
SEARCH_LIMIT: Final = 64

_SHORT_TAG: Final = "length:short"
_HEADINGS_TAG: Final = "feature:headings"


class ConformanceSample(NamedTuple):
    name: str
    """Identifies the sample in reports; never shown to the adapter."""
    format: str
    """File format and extension, as listed under ``supports`` in ``adapter.yaml``."""
    data: bytes


@cache
def conformance_samples() -> tuple[ConformanceSample, ...]:
    """The sample documents, identical on every call and on every machine.

    Raises ``RuntimeError`` if the generator no longer produces a short
    document of each kind within :data:`SEARCH_LIMIT` documents.
    """
    producer = get_producer(SAMPLE_PRODUCER)
    wanted = {"prose-plain": False, "prose-headings": True}
    found: dict[str, ConformanceSample] = {}
    for index in range(SEARCH_LIMIT):
        tree, tags = build_tree(SAMPLE_SEED, SAMPLE_CATEGORY, index)
        if _SHORT_TAG not in tags:
            continue
        for name, headings in wanted.items():
            if name not in found and (_HEADINGS_TAG in tags) == headings:
                found[name] = ConformanceSample(name, producer.format, producer.render(tree))
        if len(found) == len(wanted):
            return tuple(found[name] for name in wanted)
    missing = ", ".join(name for name in wanted if name not in found)
    raise RuntimeError(
        f"no short {SAMPLE_CATEGORY!r} document for {missing} among the first {SEARCH_LIMIT} "
        f"documents of seed {SAMPLE_SEED}"
    )
