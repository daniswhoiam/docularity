# 0008 — `verify`: framework, V3 and V4

- **Status:** accepted for M0; V3 and V4 hardened in M1 after the M0 review (findings 6, 8, 9,
  22, 25, 26, 28 and 31)
- **Date:** 2026-11-30
- **Code:** `src/docularity/verify/`, mutation tests in `tests/mutation/`

## Context

SPEC §3.8 defines twelve checks; M0 implements V3 and V4 with mutation tests. CLAUDE.md: a check
that fails means the run or the code is wrong, never the check.

The M0 review showed that both checks trusted too much of what sits in the run directory: the
status in an attempt record, the run spec and manifest that define the denominators, and every
field of `report.json` that is not an aggregate. The maintainer's decisions of 2026-11-30 settled
the designs below.

## Decision

1. **Three statuses.** A check passes, fails, or is `not-implemented`. An unimplemented check is
   printed as such, listed again in the summary ("these are NOT passes") and stored in
   `verify.json`. `verify` exits non-zero if any implemented check fails. Until M2 the summary
   therefore reads "2 of 12 checks ran".
2. **Missing evidence fails.** A check that cannot read what it needs fails with that as its
   finding. `verify` on something that is not a run directory, or on one where a file is missing,
   unreadable, a directory, a FIFO, undecodable or invalid, fails every implemented check that
   needs it instead of crashing, hanging or passing. A finding says where and why a file is
   wrong and never quotes what it contains (location and reason only, as in `parse_result`): a run
   directory may come from elsewhere, any readable file may stand in for a run file, and findings
   are stored in `verify.json`. The corpus manifest is compared with its pinned hash before it is
   parsed, so a `run.json` pointing at some other file never gets that file read as a manifest.
   `score` and `report` load the run through the same loader (`runner/context.py`) and refuse with
   the same messages.
3. **V3, attempt completeness.** The expected set is engines × documents × repetitions from the
   run spec and the manifest whose hash the spec pins, never from the attempt log. Both files live
   in the run directory, so V3 also checks what anchors them to the run that executed:
   1. *Pins.* The run id ends with the first 8 hex characters of the SHA-256 of `run.yaml`
      (ADR 0004, point 10); the receipt pins exactly this `run.yaml` and the manifest in use.
   2. *Engines.* The `(adapter, config)` pairs of the receipt equal those of the run spec, in
      order.
   3. *Completeness.* Missing, duplicated and unexpected attempts. The judgement is linear in the
      attempt log and the corpus: membership is tested, missing attempts are counted and only the
      first five are named, and a count that disagrees is reported as such. The expected set is
      never enumerated, so a repetition count written into a file cannot make `verify` exhaust
      memory.
   4. *Evidence.* `evidence.jsonl` holds exactly one record per attempt record and none without
      one. The runner appends evidence first, so evidence of an attempt the log no longer shows is
      proof that the log was edited (ADR 0004, point 11).
   5. *Run ids.* Every attempt record, every evidence record and the receipt carry the run id of
      `run.json`.

   A missing receipt fails V3.
4. **V4, denominator integrity,** rebuilds the chain from the bottom:
   1. every attempt's status and output hash follow from what is stored. For every attempt that is
      not a `timeout`, classifying the stored `result.json` exactly as the runner does
      (`runner.execute.classify_result`) gives the status and hash in the attempt record; a missing
      file classifies as `malformed`. A timeout cannot be confirmed from a file (a container may
      write a complete result and then hang), so the evidence decides who assigned each status:
      `timeout` and `malformed` must have an evidence record with a harness note, and `ok`,
      `error` and `unsupported` one without. Since M1 the evidence also carries the harness's own
      measurements (ADR 0004, rule 11), and the whole attempt record must be the one the runner
      derives from its evidence record and the stored result
      (`runner.execute.attempt_from_evidence`): status, output hash, wall time, exit code, stderr
      tail and timestamps. That closes two relabels the notes alone could not see: `timeout`
      against `malformed`, and a success turned into a timeout with a forged note. (A stricter
      check, applied provisionally; both reviewers of the M0 fixes recommended it.);
   2. scoring the stored outputs again with the scorer versions in the receipt gives exactly the
      records in `scores.jsonl` (one per attempt, failures at 0);
   3. aggregating those scores gives exactly the numbers in `report.json`: engines, metrics,
      document and category counts, attempt and failure counts, failure rates, means and their
      confidence intervals, the pairwise differences with their paired intervals (every pair
      once, in run-spec order), each baseline's bounds, observed means and verdicts, and the
      parameters the intervals were computed with (added in M1, ADR 0018). *Added 2026-12-04
      (question Q121, decided (a)):* also each engine's groups by producer, and the oracle row's
      groups (overall, by category, by producer) and bound verdicts, from `oracle.jsonl`; see
      ADR 0031, section 5;
   4. what `report.json` says those numbers mean follows from the run: run id, spec version,
      policy version (of the scoring receipt), repetitions, timeout, the corpus summary (manifest
      hash, document count, documents per category, documents per producer), each engine's
      identity (engine, version, licence, determinism, image digest) as the receipt pins it, and
      the receipt it embeds, which must equal `receipt.json`.

   If the attempt log does not hold engines × documents × repetitions records, V4 says so and
   skips links 2 and 3, which would only restate V3's finding at a cost that grows with the
   repetition count.

   The SPEC wording is "recomputing aggregates from attempts.jsonl plus scores reproduces the
   report". Link 2 goes further and does not trust `scores.jsonl` either: otherwise editing a score
   and regenerating the report would pass. Links 3 and 4 use code written inside the check, on
   purpose not shared with `scoring/aggregate.py` or the report builder, so the report is confirmed
   by a second implementation of the same definitions. The resampling itself
   (`scoring/bootstrap.py`) and the bounds of SPEC §3.7 (`baselines.py`) are definitions rather
   than aggregation and are used as they are: what link 3 rebuilds is which documents and which
   scores go into them. The component versions in the scoring receipt (projections, tokenizer,
   bootstrap) must equal the harness's, like the scorer versions.
5. **Mutation tests** start from a healthy run built with the fake runtime (one perfect engine,
   one that shows every outcome), break it in exactly one way, and assert the check's id is among
   the failures. V3 has 31, V4 has 89. Among them: the dropped failure, the retried attempt, the
   mean over successes only, the doctored score with a consistently regenerated report, the
   failure relabelled "not applicable", the edited stored output, a success relabelled as each
   kind of failure and then laundered through `score` and `report`, a failure relabelled as
   another failure, a relabelled timeout vouched for by a forged second evidence record placed
   ahead of the real one, the three forgeries of review finding 8 (best repetition kept with a
   re-pinned spec, an engine dropped with a re-pinned spec, a failed document dropped with a
   re-pinned manifest), each V3 anchor on its own, one test per report statement V4 compares, and
   a run with two repetitions whose report averages over successful repetitions only, an interval
   narrowed, nudged or removed, a pairwise difference flattered, dropped or listed the other way
   round, and a baseline row with its verdict, bound or score changed or dropped.
   `tests/verify/test_damaged_runs.py` covers point 2.

## After the M1 integrity audit

ADR 0019 records the audit. Two of its findings changed these checks. V3 gained a sixth anchor:
every evidence record names the container this execution created for its attempt (the name
carries a token that `run.json` fixes when the run starts), and no container stands behind two
attempts, so records copied in from another execution of the same run spec are found. V4 gained a
fifth link: `report.json` has to be written in its one canonical form, so that no other reader of
the file sees another report than the one compared.

## Not covered by V3 and V4

- **Consistent forgery inside the run directory.** Every check reads only the run directory and
  the corpus. Someone who rewrites the run spec, the manifest, the receipt, the run id everywhere,
  and filters the attempt and evidence logs consistently is not caught by V3 or V4. The checks
  raise the cost from editing one file to editing all of them; they do not make the run
  tamper-proof. A real anchor has to live outside the run directory (see the open question
  below). The cheapest form needs no rewriting at all: delete the records of a failed attempt and
  resume the run. The runner executes the attempt again, and every record of the retry is
  genuine.
- **Consistent rewrites of an attempt record together with its stored output or its evidence**
  (for example a success relabelled as a timeout with the harness note added to its evidence, or
  an output replaced by one that hashes to the edited record) are caught only for deterministic
  adapters, and only for the attempts V11 converts again: one document per category and engine
  by default. The sample follows from the run unless the verifier names a seed of their own
  (ADR 0020).
- **A relabelling between `timeout` and `malformed`.** Both are assigned by the harness and carry a
  note, and neither changes a score or a failure rate; only the status counts differ. The note's
  wording is not compared, because it holds operating-system messages and paths. Once evidence
  records carry the harness's own timeout measurement, link 1 can confirm a timeout from it.
- **`known_limitations` and `report.md`** are checked by V9's byte-identical regeneration of the
  report, not by V4. Until then `verify` does not protect the report's limitations or its
  Markdown rendering.
- **The receipt itself** (its completeness, the harness commit, host facts) is V9's.

## Open points for the maintainer

- **An anchor outside the run directory.** Options: expose `verify_run`'s existing
  `corpus_manifest` parameter on the command line, so the official manifest can be supplied
  (done: `--corpus-manifest` on `score`, `report` and `verify`); add an option to compare the run
  spec with a committed `run.yaml` or an expected hash; publish or sign the receipt hash.
  Recommendation: the second as well, which closes all three forgeries of review finding 8
  without new infrastructure.
- **The scoring receipt's policy version.** V4 compares the report's policy version with the
  scoring receipt's, and the scorer versions with this harness's. It does not require the scoring
  receipt's policy version to equal this harness's `POLICY_VERSION`, although the scores it
  reproduces are keyed to the latter. Recommendation: compare it the way scorer versions are
  compared.
