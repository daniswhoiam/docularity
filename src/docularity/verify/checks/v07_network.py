"""V7, networking (SPEC 3.8).

    "Adapters ran with networking disabled."

The runner creates every container with ``--network none`` and offers no way to
ask for anything else (ADR 0004, point 2). After the container ran, it reads
back what the container runtime itself reports about it (point 1). This check
judges that report, ``evidence.jsonl``, not the harness's intentions:

1. **Evidence.** Every attempt of the attempt log has exactly one evidence
   record: for an attempt without one, nothing shows how its container ran.
   Every run has an attempt, so the two logs are not both empty.
2. **Network.** Every container ran in network mode ``none`` and was attached
   to no network but ``none``. A container in mode ``none`` that the runtime
   lists on no network at all is offline too.

A finding names each attempt and what the runtime reported for it, cut short
and escaped: the value is read from a file of the run directory.

Not checked: that the runtime's mode ``none`` keeps its promise, which is the
runtime's own guarantee, and that nothing mounted into a container leads to a
network. V8 admits no mount but ``/in`` and ``/out``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence

from docularity.adapters.runtime import NETWORK_NONE
from docularity.runner.attempts import AttemptRecord, ContainerEvidence
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize

#: What this check shows for an attempt, given exactly one evidence record.
_SHOWS = "networking was disabled"

#: Characters of a reported value a finding shows.
_SHOWN_CHARS = 40

#: Networks of one container a finding lists before it says "and N more".
_SHOWN_NETWORKS = 3


def check(context: VerifyContext) -> Outcome:
    outcome = Outcome()
    reasons: list[str] = []

    def load[T](accessor: Callable[[], T]) -> T | None:
        try:
            return accessor()
        except UnavailableError as exc:
            reasons.append(str(exc))
            return None

    attempts = load(context.attempts)
    evidence = load(context.evidence)
    outcome.findings.extend(
        f"cannot check networking: {reason}" for reason in dict.fromkeys(reasons)
    )
    if attempts is not None and evidence is not None:
        outcome.findings.extend(_coverage_findings(attempts, evidence))
    if evidence is None:
        return outcome

    outcome.checked = (
        f"{len(evidence)} container(s) against network mode {NETWORK_NONE!r} and no other network"
    )
    online = [
        f"{describe(item.key)} (network mode {_shown(item.network_mode)})"
        for item in evidence
        if item.network_mode != NETWORK_NONE
    ]
    if online:
        outcome.findings.append(
            summarize(f"container(s) that ran in a network mode other than {NETWORK_NONE}", online)
        )
    attached: list[str] = []
    for item in evidence:
        others = [network for network in item.networks if network != NETWORK_NONE]
        if others:
            attached.append(f"{describe(item.key)} ({_networks(others)})")
    if attached:
        outcome.findings.append(
            summarize(f"container(s) attached to a network other than {NETWORK_NONE}", attached)
        )
    return outcome


def _coverage_findings(
    attempts: Sequence[AttemptRecord], evidence: Sequence[ContainerEvidence]
) -> list[str]:
    """Every attempt of the attempt log has exactly one evidence record.

    V3 judges this as well. Here it says for which attempts the check can show
    nothing: without exactly one record, nothing tells which container ran it.
    Every run has at least one attempt, so two empty logs show nothing at all.
    """
    if not attempts and not evidence:
        return [
            f"cannot show that {_SHOWS}: neither the attempt log nor evidence.jsonl holds a record"
        ]
    witnessed = Counter(item.key for item in evidence)
    keys = list(dict.fromkeys(attempt.key for attempt in attempts))
    findings: list[str] = []
    unwitnessed = [describe(key) for key in keys if witnessed[key] == 0]
    if unwitnessed:
        findings.append(
            f"cannot show that {_SHOWS} for "
            + summarize("attempt(s) without an evidence record", unwitnessed)
        )
    ambiguous = [describe(key) for key in keys if witnessed[key] > 1]
    if ambiguous:
        findings.append(
            f"cannot show that {_SHOWS} for "
            + summarize("attempt(s) with more than one evidence record", ambiguous)
        )
    return findings


def _shown(value: str) -> str:
    """A reported value as a finding shows it: escaped, and cut short."""
    if len(value) <= _SHOWN_CHARS:
        return repr(value)
    return f"{value[:_SHOWN_CHARS]!r}..."


def _networks(names: Sequence[str]) -> str:
    listed = ", ".join(_shown(name) for name in names[:_SHOWN_NETWORKS])
    more = len(names) - _SHOWN_NETWORKS
    return f"network(s) {listed}" + (f", and {more} more" if more > 0 else "")
