"""Document producers and their registry.

``REGISTERED_PRODUCERS`` is the allowlist of software that may have produced
a corpus document: ``docularity corpus validate`` (and verify check V10)
reject any manifest entry whose provenance names a producer not listed here.
"""

from __future__ import annotations

from typing import Final

from docularity.corpus.producers.base import Producer, UnsupportedNodeError
from docularity.corpus.producers.python_docx import PythonDocxProducer

__all__ = [
    "REGISTERED_PRODUCERS",
    "Producer",
    "PythonDocxProducer",
    "UnsupportedNodeError",
    "get_producer",
]

REGISTERED_PRODUCERS: Final[dict[str, Producer]] = {
    producer.name: producer for producer in (PythonDocxProducer(),)
}


def get_producer(name: str) -> Producer:
    try:
        return REGISTERED_PRODUCERS[name]
    except KeyError:
        known = ", ".join(sorted(REGISTERED_PRODUCERS))
        raise ValueError(f"unknown producer {name!r}; registered: {known}") from None
