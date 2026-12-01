"""Document producers and their registry.

``REGISTERED_PRODUCERS`` is the allowlist of software that may have produced
a corpus document: ``docularity corpus validate`` (and verify check V10)
reject any manifest entry whose provenance names a producer not listed here.
Every tree is rendered by each of them (decision D5), in this order.
"""

from __future__ import annotations

from typing import Final

from docularity.adapters.runtime import ContainerRuntime
from docularity.corpus.producers.base import (
    Producer,
    ProducerImageMismatchError,
    ProducerUnavailableError,
    UnfaithfulDocumentError,
    UnsupportedNodeError,
)
from docularity.corpus.producers.libreoffice import LibreOfficeProducer
from docularity.corpus.producers.python_docx import PythonDocxProducer

__all__ = [
    "REGISTERED_PRODUCERS",
    "LibreOfficeProducer",
    "Producer",
    "ProducerImageMismatchError",
    "ProducerUnavailableError",
    "PythonDocxProducer",
    "UnfaithfulDocumentError",
    "UnsupportedNodeError",
    "get_producer",
]

REGISTERED_PRODUCERS: Final[dict[str, Producer]] = {
    producer.name: producer for producer in (PythonDocxProducer(), LibreOfficeProducer())
}


def get_producer(name: str, runtime: ContainerRuntime | None = None) -> Producer:
    """The registered producer ``name``, running its containers on ``runtime`` if given."""
    try:
        producer = REGISTERED_PRODUCERS[name]
    except KeyError:
        known = ", ".join(sorted(REGISTERED_PRODUCERS))
        raise ValueError(f"unknown producer {name!r}; registered: {known}") from None
    return producer if runtime is None else producer.using(runtime)
