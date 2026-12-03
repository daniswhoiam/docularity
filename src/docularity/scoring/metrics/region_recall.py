"""``region_recall``: recall over the headers and footers (SPEC 3.5, policy 0.2 section 2.1).

Definition (scorer version 1.0.0)
---------------------------------
The output's text is allocated between the body and the furniture as ADR 0028 defines (D1,
version 4.1; :mod:`docularity.scoring.allocation`). Every line of each distinct header or
footer text is a requirement (R2: Q92 line by line, Q98 one text for equal regions, Q94 each
requirement its own occurrence). A requirement credited with a whole occurrence (B3) earns
all its tokens; one found nowhere whole earns the weight of its best partial stretch under
the ANLS rule at token level, threshold 0.5 (C2, Q99, Q105), or nothing. An occurrence inside
an output table cell never credits a header or footer (Q101)::

    region_recall = (sum over requirements of the tokens earned) / (all requirement tokens)

There is no precision: output text that accounts for a header or footer is neither rewarded
nor penalized in ``text_f1``, and a header written more often than once costs nothing
(policy section 2, "counts once, even if the engine repeats it"). The metric applies to every
document whose ground truth has a header or footer with a token (ADR 0007: decided by the
ground truth alone). A failed attempt scores 0; an empty output scores 0.
"""

from __future__ import annotations

from typing import Final

from docularity.scoring.allocation import Allocation
from docularity.scoring.allocation_reference import AllocationReference
from docularity.scoring.records import MetricScore

NAME: Final = "region_recall"
#: Bump on any change to the definition above or to docularity.scoring.allocation.
VERSION: Final = "1.0.0"


def applies(reference: AllocationReference) -> bool:
    return reference.requirement_tokens("region") > 0


def score(reference: AllocationReference, allocation: Allocation) -> MetricScore:
    if not applies(reference):
        return MetricScore(value=None)
    value = float(allocation.region_weight / allocation.region_total)
    return MetricScore(
        value=value,
        recall=value,
        counts={"reference": allocation.region_total},
    )
