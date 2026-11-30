"""The integrity checks, in the order of SPEC 3.8.

A check is a function taking the :class:`VerifyContext` and returning an
:class:`Outcome`: what it looked at and what it found wrong. A check that cannot
read something it needs fails with that as its finding; a check never passes
because its evidence is missing.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from docularity.verify.context import VerifyContext


@dataclass
class Outcome:
    checked: str = ""
    findings: list[str] = field(default_factory=list[str])


@dataclass(frozen=True)
class Check:
    id: str
    title: str
    run: Callable[[VerifyContext], Outcome] | None
    """None while the check is not implemented yet. It is then reported as such
    and never as a pass."""


def all_checks() -> tuple[Check, ...]:
    from docularity.verify.checks import v03_attempts, v04_denominators

    return (
        Check("V1", "Corpus files and ground truth match their hashes and schema", None),
        Check("V2", "Adapter images are pinned by digest and ran as pinned", None),
        Check("V3", "Attempt completeness", v03_attempts.check),
        Check("V4", "Denominator integrity", v04_denominators.check),
        Check("V5", "Scorer fixtures pass for the recorded scorer versions", None),
        Check("V6", "Baselines are within their bounds", None),
        Check("V7", "Adapters ran with networking disabled", None),
        Check("V8", "Isolation: fresh container and output directory per attempt", None),
        Check("V9", "Receipt is complete and the report regenerates byte-identically", None),
        Check("V10", "Ground-truth provenance", None),
        Check("V11", "Determinism of adapters declared deterministic", None),
        Check("V12", "Neutrality lint", None),
    )
