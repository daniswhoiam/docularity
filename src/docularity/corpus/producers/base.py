"""The producer contract: software that renders a ground-truth tree to a document.

A producer is the only way a corpus document comes into existence (SPEC
principle 3): ground truth is the tree, and the document is rendered from it.
Producers must be deterministic, because documents are pinned by SHA-256 and
``docularity corpus validate`` re-renders trees to prove the link.
"""

from __future__ import annotations

from typing import Protocol

from docularity.corpus.tree import DocTree


class UnsupportedNodeError(ValueError):
    """The tree contains something this producer cannot render faithfully.

    Producers raise instead of skipping: a document that silently lacks part
    of its tree would make the ground truth wrong.
    """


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
        """The document for ``tree``. Equal trees give byte-identical output."""
        ...
