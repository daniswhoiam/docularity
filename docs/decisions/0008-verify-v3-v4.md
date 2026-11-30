# 0008 — `verify`: framework, V3 and V4

- **Status:** accepted for M0
- **Date:** 2026-11-30
- **Code:** `src/docularity/verify/`, mutation tests in `tests/mutation/`

## Context

SPEC §3.8 defines twelve checks; M0 implements V3 and V4 with mutation tests. CLAUDE.md: a check
that fails means the run or the code is wrong, never the check.

## Decision

1. **Three statuses.** A check passes, fails, or is `not-implemented`. An unimplemented check is
   printed as such, listed again in the summary ("these are NOT passes") and stored in
   `verify.json`. `verify` exits non-zero if any implemented check fails. Until M2 the summary
   therefore reads "2 of 12 checks ran".
2. **Missing evidence fails.** A check that cannot read what it needs fails with that as its
   finding. `verify` on something that is not a run directory fails every implemented check
   instead of crashing or passing.
3. **V3, attempt completeness.** The expected set is engines × documents × repetitions from the
   run spec and the manifest whose hash the spec pins, never from the attempt log. Findings:
   missing, duplicated and unexpected attempts, and attempts carrying another run id.
4. **V4, denominator integrity,** rebuilds the chain from the bottom:
   1. every stored output still has the hash in its attempt record;
   2. scoring the stored outputs again with the scorer versions in the receipt gives exactly the
      records in `scores.jsonl` (one per attempt, failures at 0);
   3. aggregating those scores gives exactly the numbers in `report.json`.

   The SPEC wording is "recomputing aggregates from attempts.jsonl plus scores reproduces the
   report". Step 2 goes further and does not trust `scores.jsonl` either: otherwise editing a score
   and regenerating the report would pass. Step 3 uses an aggregation written inside the check,
   on purpose not shared with `scoring/aggregate.py`, so the report's numbers are confirmed by a
   second implementation of the same definition.
5. **Mutation tests** start from a healthy run built with the fake runtime (one perfect engine,
   one that shows every outcome), break it in exactly one way, and assert the check's id is among
   the failures. V3 has 13, V4 has 25; they include the dropped failure, the retried attempt, the
   mean over successes only, the doctored score with a consistently regenerated report, the
   failure relabelled "not applicable", and the edited stored output.

## Not covered until M2

- Tampering that rewrites the attempt log *and* plants an output with a matching hash is only
  caught for deterministic adapters, by V11's sampled re-run.
- `report.md` is checked against `report.json` by V9, not by V4.
