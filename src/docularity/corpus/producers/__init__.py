"""Document producers and their registry.

``REGISTERED_PRODUCERS`` is the allowlist of software that may have produced
a corpus document: ``docularity corpus validate`` (and verify check V10)
reject any manifest entry whose provenance names a producer not listed here.
Every tree is rendered by each of them (decision D5), in this order.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Final

from docularity.adapters.runtime import ContainerRuntime
from docularity.corpus.producers import libreoffice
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
    "PRODUCER_ARCHITECTURE_NOTES",
    "PRODUCER_NOTES",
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


#: Producer -> what a report's breakdown by producer says about its documents (WP5, Q70).
PRODUCER_NOTES: Final[Mapping[str, str]] = {libreoffice.NAME: libreoffice.REPORT_NOTE}

#: Producer -> what a report's known limitations say when the corpus holds its documents,
#: whose bytes depend on the machine that generated them (WP5, Q69).
PRODUCER_ARCHITECTURE_NOTES: Final[Mapping[str, str]] = {
    libreoffice.NAME: libreoffice.ARCHITECTURE_NOTE
}


def get_producer(
    name: str, runtime: ContainerRuntime | None = None, *, producers: Path | None = None
) -> Producer:
    """The registered producer ``name``, running its containers on ``runtime`` if given.

    ``producers`` is the producers directory of the checkout whose pins it follows
    (see :meth:`Producer.pinned_in`); by default the checkout the working directory is in.
    """
    try:
        producer = REGISTERED_PRODUCERS[name]
    except KeyError:
        known = ", ".join(sorted(REGISTERED_PRODUCERS))
        raise ValueError(f"unknown producer {name!r}; registered: {known}") from None
    if producers is not None:
        producer = producer.pinned_in(producers)
    return producer if runtime is None else producer.using(runtime)
