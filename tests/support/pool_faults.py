"""Stand-ins for the scoring of one document, to break a scoring process (ADR 0036).

They are module-level functions so that a worker process, which is started afresh, can
import them by name.
"""

from __future__ import annotations

import os

from docularity.scoring.pool import DocumentResult, DocumentTask, score_document


def die_on_the_marked_document(task: DocumentTask) -> DocumentResult:
    """Score the document, unless a given output says ``die``: then the process ends at once,
    as one killed from outside or out of memory does."""
    for source in task.sources:
        if getattr(source, "content", None) == "die":
            os._exit(7)
    return score_document(task)
