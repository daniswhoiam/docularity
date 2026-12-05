"""A metric where lower is better, registered for one test only (question S15-Q4).

Every metric of slice 1 is a similarity: 1 is best, 0 is worst. The core must not rely on
that, so the tests of the direction register a distance next to them. It is not a metric of
docularity and never enters the real registry: :func:`register` puts it into
:data:`docularity.scoring.registry.SCORERS` through ``monkeypatch``, which takes it out again
when the test ends. Everything that looks a metric up by name (the scoring run, the score
records, the bounds, ``verify``, the export) then finds it.

The scoring of a run in worker processes starts them afresh, and a registration made in a
test does not reach them. The runs of these tests are small enough to be scored in the test's
own process (:data:`docularity.scoring.pool.DOCUMENTS_PER_WORKER`).
"""

from __future__ import annotations

from typing import Final

import pytest

from docularity.scoring.candidate import Candidate
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import Reference
from docularity.scoring.registry import SCORERS, Direction, Scorer

#: The name of the distance. Not a metric of docularity: no run spec of the repository names it.
DISTANCE: Final = "test_distance"


def _text(reference: Reference, candidate: Candidate) -> float | None:
    return SCORERS["text_f1"].score(reference, candidate).value


def _distance(reference: Reference, candidate: Candidate) -> MetricScore:
    """``1 - text_f1``: 0 for a faithful body, 1 for a body with nothing of the reference's."""
    value = _text(reference, candidate)
    return MetricScore(value=None if value is None else 1.0 - value)


def _similarity(reference: Reference, candidate: Candidate) -> MetricScore:
    """``text_f1`` itself: a similarity, wrongly registered as a distance below."""
    return MetricScore(value=_text(reference, candidate))


def _applies(reference: Reference) -> bool:
    return SCORERS["text_f1"].applies(reference)


#: The distance: lower is better, best 0, worst 1. It applies where ``text_f1`` does.
DISTANCE_SCORER: Final = Scorer(
    name=DISTANCE,
    version="0",
    applies=_applies,
    score=_distance,
    direction=Direction.LOWER_IS_BETTER,
)

#: A scorer whose direction is registered the wrong way round: it gives a similarity under a
#: name that says lower is better. The baselines and the oracle must find it out.
BACKWARDS_SCORER: Final = Scorer(
    name=DISTANCE,
    version="0",
    applies=_applies,
    score=_similarity,
    direction=Direction.LOWER_IS_BETTER,
)


def register(monkeypatch: pytest.MonkeyPatch, scorer: Scorer = DISTANCE_SCORER) -> str:
    """Register ``scorer`` under its name for the rest of the test; return the name."""
    monkeypatch.setitem(SCORERS, scorer.name, scorer)
    return scorer.name
