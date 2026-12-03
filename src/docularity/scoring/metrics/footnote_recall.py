"""``footnote_recall``: recall over the footnotes (SPEC 3.5, policy 0.2 section 2.1).

Definition (scorer version 1.0.0)
---------------------------------
The output's text is allocated between the body and the furniture as ADR 0028 defines (D1,
version 4.1; :mod:`docularity.scoring.allocation`). Every paragraph of a footnote with a
token is a requirement (R2, Q92). A requirement credited with a whole occurrence (B3, a
labelled one first, Q96, Q97, Q100) earns all its tokens; one found nowhere whole earns the
weight of its best partial stretch under the ANLS rule at token level, threshold 0.5 (C2,
Q99, Q105), or nothing. A note may be written at the end, as a separate block, or inline at
its reference (policy section 2)::

    footnote_recall = (sum over requirements of the tokens earned) / (all requirement tokens)

There is no precision here: a note written again outside a sanctioned copy costs ``text_f1``
precision instead (Q93). The metric applies to every document whose ground truth has a
footnote with a token (ADR 0007). A failed attempt scores 0; an empty output scores 0.
"""

from __future__ import annotations

from typing import Final

from docularity.scoring.allocation import Allocation
from docularity.scoring.allocation_reference import AllocationReference
from docularity.scoring.records import MetricScore

NAME: Final = "footnote_recall"
#: Bump on any change to the definition above or to docularity.scoring.allocation.
VERSION: Final = "1.0.0"


def applies(reference: AllocationReference) -> bool:
    return reference.requirement_tokens("footnote") > 0


def score(reference: AllocationReference, allocation: Allocation) -> MetricScore:
    if not applies(reference):
        return MetricScore(value=None)
    value = float(allocation.footnote_weight / allocation.footnote_total)
    return MetricScore(
        value=value,
        recall=value,
        counts={"reference": allocation.footnote_total},
    )
