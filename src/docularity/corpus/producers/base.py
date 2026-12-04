"""The producer contract: software that renders a ground-truth tree to a document.

A producer is the only way a corpus document comes into existence (SPEC
principle 3): ground truth is the tree, and the document is rendered from it.
Producers must be deterministic, because documents are pinned by SHA-256 and
``docularity corpus validate`` re-renders trees to prove the link.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, Self

from docularity.adapters.runtime import ContainerRuntime
from docularity.corpus.tree import DocTree


class UnsupportedNodeError(ValueError):
    """The tree contains something this producer cannot render faithfully.

    Producers raise instead of skipping: a document that silently lacks part
    of its tree would make the ground truth wrong.
    """


class UnfaithfulDocumentError(UnsupportedNodeError):
    """The producer made a document, but it does not hold its tree's content.

    The fidelity check (:mod:`docularity.corpus.fidelity`) found the difference;
    the message says where. Such a document is refused, never kept.
    """


class ProducerUnavailableError(RuntimeError):
    """The producer cannot run here: no container runtime, no image, no pin.

    That says nothing about the tree. A corpus cannot be generated, and a
    document cannot be rendered again, until it is fixed.
    """


class ProducerImageMismatchError(ProducerUnavailableError):
    """The producer's container image is not the one its pin records."""


class Producer(Protocol):
    @property
    def name(self) -> str:
        """Registry name, recorded as ``provenance.producer``."""
        ...

    @property
    def format(self) -> str:
        """File format and extension of the rendered document, e.g. ``docx``."""
        ...

    def version(self) -> str:
        """What rendered the document, recorded as ``provenance.producer_version``.

        Two producers of one name and version render the same tree to the same
        bytes, so the version covers the producing software and the code of the
        harness that drives it.
        """
        ...

    def render(self, tree: DocTree) -> bytes:
        """The document for ``tree``. Equal trees give byte-identical output.

        Raises :class:`UnsupportedNodeError` (or :class:`UnfaithfulDocumentError`)
        when the tree cannot be rendered faithfully, and
        :class:`ProducerUnavailableError` when the producer cannot run at all.
        """
        ...

    def using(self, runtime: ContainerRuntime) -> Self:
        """This producer, running whatever containers it needs on ``runtime``.

        A producer that runs no container returns itself.
        """
        ...

    def pinned_in(self, producers: Path) -> Self:
        """This producer, with its container image pinned in ``producers``.

        ``producers`` is the producers directory of a checkout
        (:func:`docularity.paths.producers_of`); without this, a producer that
        runs a container reads its pin from the checkout the working directory
        is in. ``verify`` names the harness's own. A producer that runs no
        container returns itself.
        """
        ...

    @property
    def parallelism(self) -> int:
        """How many documents may be rendered at once. Output never depends on it."""
        ...
