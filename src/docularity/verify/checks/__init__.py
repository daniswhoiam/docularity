"""The integrity checks, in the order of SPEC 3.8.

A check is a function taking the :class:`VerifyContext` and returning an
:class:`Outcome`: what it looked at and what it found wrong. A check that cannot
read something it needs fails with that as its finding; a check never passes
because its evidence is missing.
"""

from __future__ import annotations

import importlib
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


#: Every check of SPEC 3.8, in order: its id, its title, and the module of this
#: package that implements it.
_CHECKS: tuple[tuple[str, str, str], ...] = (
    ("V1", "Corpus files and ground truth match their hashes and schema", "v01_corpus"),
    ("V2", "Adapter images are pinned by digest and ran as pinned", "v02_images"),
    ("V3", "Attempt completeness", "v03_attempts"),
    ("V4", "Denominator integrity", "v04_denominators"),
    ("V5", "Scorer fixtures pass for the recorded scorer versions", "v05_fixtures"),
    ("V6", "Baselines are within their bounds", "v06_baselines"),
    ("V7", "Adapters ran with networking disabled", "v07_network"),
    ("V8", "Isolation: fresh container and output directory per attempt", "v08_isolation"),
    ("V9", "Receipt is complete and the report regenerates byte-identically", "v09_receipt"),
    ("V10", "Ground-truth provenance", "v10_provenance"),
    ("V11", "Determinism of adapters declared deterministic", "v11_determinism"),
    ("V12", "Neutrality lint", "v12_neutrality"),
)


def _implementation(module: str) -> Callable[[VerifyContext], Outcome] | None:
    """The ``check`` function of ``module``, or None while that module does not exist.

    Only the absence of the module itself counts as "not implemented": a module
    that exists and fails to import is a defect and raises.
    """
    name = f"{__name__}.{module}"
    try:
        loaded = importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name == name:
            return None
        raise
    check: Callable[[VerifyContext], Outcome] = loaded.check
    return check


def all_checks() -> tuple[Check, ...]:
    return tuple(Check(id, title, _implementation(module)) for id, title, module in _CHECKS)
