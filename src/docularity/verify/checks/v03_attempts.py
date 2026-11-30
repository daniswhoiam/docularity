"""V3, attempt completeness (SPEC 3.8).

    "Exactly engines x docs x repetitions attempt records, no duplicates, none
    missing."

The expected set comes from the run spec and the pinned corpus manifest, never
from the attempt log itself. Every attempt must also belong to this run.
"""

from __future__ import annotations

from collections import Counter

from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize


def check(context: VerifyContext) -> Outcome:
    outcome = Outcome()
    try:
        spec = context.spec().spec
        expected = context.expected_keys()
        attempts = context.attempts()
        run_id = context.state().run_id
    except UnavailableError as exc:
        outcome.findings.append(f"cannot check attempt completeness: {exc}")
        return outcome

    n_engines = len(spec.engines)
    n_docs = len(context.docs())
    outcome.checked = (
        f"{len(attempts)} attempt records against {n_engines} engine(s) x {n_docs} "
        f"document(s) x {spec.repetitions} repetition(s) = {len(expected)} expected"
    )

    counts = Counter(attempt.key for attempt in attempts)
    expected_set = set(expected)

    missing = [describe(key) for key in expected if key not in counts]
    duplicated = [describe(key) for key in sorted(counts) if counts[key] > 1]
    unexpected = [describe(key) for key in sorted(counts) if key not in expected_set]
    foreign = [describe(attempt.key) for attempt in attempts if attempt.run_id != run_id]

    if missing:
        outcome.findings.append(summarize("attempt(s) missing", missing))
    if duplicated:
        outcome.findings.append(summarize("attempt(s) recorded more than once", duplicated))
    if unexpected:
        outcome.findings.append(
            summarize("attempt(s) for an engine, document or repetition not in the run", unexpected)
        )
    if foreign:
        outcome.findings.append(summarize("attempt(s) carrying another run id", foreign))
    if len(attempts) != len(expected) and not outcome.findings:
        outcome.findings.append(f"expected {len(expected)} attempt records, found {len(attempts)}")
    return outcome
