# 0019 — The M1 integrity audit: findings and what changed

- **Status:** accepted for M1; the three items marked **for the maintainer** are applied
  provisionally by the maintainer's decision of 2026-11-30 to keep going
- **Date:** 2026-11-30
- **Code:** `src/docularity/yamlio.py`, `src/docularity/jsonl.py`, `src/docularity/runner/`
  (`layout.py`, `execute.py`, `spec.py`, `context.py`), `src/docularity/verify/checks/`
  (`v03_attempts.py`, `v04_denominators.py`), `src/docularity/report/` (`limitations.py`,
  `markdown.py`, `build.py`), `src/docularity/cli.py`
- **Tests:** `tests/test_yamlio.py`, `tests/test_jsonl.py`, `tests/verify/test_damaged_runs.py`,
  `tests/mutation/test_v03_attempt_completeness.py`,
  `tests/mutation/test_v04_denominator_integrity.py`, `tests/report/test_report.py`
- **Builds on:** ADR 0004 (runner), ADR 0008 (V3 and V4), ADR 0018 (report)

## Context

CLAUDE.md asks for an integrity red team at the end of M1: every run it constructs that violates
the principles but passes `verify` becomes a mutation test plus a fix. One agent attacked run,
score, report and verify; a second agent re-ran every finding and judged it against the
specification and the decision records. Eight findings came back: three confirmed defects, two
known gaps worth closing anyway, and three questions the specification does not settle.

What held is recorded in the audit's own summary: dropped, duplicated and added records in every
log, records of another run id, status relabels laundered through score and report, edits to
evidence or to stored outputs alone, failures given a score or made not applicable, every number
of `report.json`, re-pinned specs and manifests, and FIFOs, directories and unreadable files in
place of run files.

## Findings and decisions

1. **Records copied in from a sibling execution** (reported as major; the second agent judged it
   a known gap). A run id is the start time to the second plus eight characters of the run spec's
   hash. Two executions of one run spec started within the same second share it, so whole
   records and outputs copied from one into the other passed V3 and V4 with no field edited:
   best of two executions.
   *Decision.* `run.json` stores a `token`, fixed when the run starts and made from where and
   when it started. Every container name carries it. V3 (point 6) requires each evidence record
   to name the container this execution created for that attempt, and no container to stand
   behind two attempts. A run directory that is moved keeps its token.
   *What this does not close.* Deleting an attempt's records and resuming the run replaces a
   failure by a retry whose records are all genuine. Nothing inside a run directory can show
   that; it is the first limit of ADR 0008 in its cheapest form. Making run ids unique per
   execution was considered and not done: the token already tells executions apart, and a run id
   that people read and type stays short.
   *Changed on 2026-12-04 (slice-1 audit, finding 5).* The token was made from where and when
   the run started, so two executions in the same path at the same clock reading shared it,
   and the copy described above passed again. It is now drawn at random when a run starts
   (`secrets.token_hex(4)`), stored in `run.json` and kept on resume as before.
2. **`report.json` compared only after lenient parsing** (confirmed). A baseline verdict written
   as the text `"false"` is false to this harness and true to nearly every other reader, and of
   two entries under one key some readers take the first.
   *Decision.* V4 (link 5) requires the file to be, byte for byte, the canonical form of what was
   read from it. V9 asks the same of the receipt.
3. **A run spec of about 550 bytes made `verify` need tens of gigabytes** (confirmed). YAML
   aliases describe a structure of exponential size, and the refusal rendered that structure
   into its message.
   *Decision.* Run specs and adapter descriptions are read by one bounded reader
   (`docularity.yamlio`): at most 1 MiB, no aliases, and nesting only as deep as the parser
   follows. A refusal names the place and the reason and never renders a value. Anchors that
   nothing refers to stay legal.
4. **Files of any size in place of run files** (confirmed for the manifest location). A sparse
   file costs nothing to create and days to hash.
   *Decision.* A file that holds one document (a JSON file of a run, a run spec, a manifest, a
   ground-truth tree, a corpus document) is refused above 256 MiB before it is read or hashed.
   Logs are read record by record, with at most 1 MiB per record, so a huge file in place of a
   log is refused after one record's worth of reading and an honest log of any length is still
   read. Stored outputs keep the runner's own limit of 64 MiB.
   `corpus validate` reports a corpus file that is a directory, unreadable or huge as
   `doc-unreadable` or `gt-unreadable`, no longer as missing.
5. **A baseline whose attempts all fail satisfies every "at most" bound** (question).
   *For the maintainer.* Options: keep as is; judge bounds over successful attempts only and mark
   the row "not established"; fail V6 whenever a baseline has a failed attempt. Applied
   provisionally: the report says, next to the baseline rows and among the limitations, that
   a baseline with failed attempts shows nothing about the scorers; V6 fails such a run, and
   requires the `empty` baseline to have output nothing on every document. The rows themselves
   and their verdicts stay arithmetic, so that V4 can recompute them.
6. **A run spec that leaves out metrics** (question). The report claimed to show "every metric"
   and explained table metrics it did not show; a baseline can then not be judged on the missing
   ones.
   *For the maintainer.* Options: require every slice-1 metric in a run spec; allow subsets and
   disclose them. Applied provisionally: subsets stay allowed, because SPEC §3.4 makes the metric
   set a field of the run spec. The report says it shows every metric the run computed, names
   the registered metrics it did not compute, and explains only metrics that are in it. V6 fails
   a run that leaves out a metric a baseline is bounded on, so a run that passes `verify`
   computes all of them.
7. **Receipt facts that other files of the run contradict** (the second agent: by design for M1).
   Handed to the M2 checks: V2 compares each receipt engine with the evidence and with the
   adapter description, V5 compares the scoring environment with this interpreter, V9 compares
   the receipt's harness and start time with `run.json`, and V11 reads the determinism
   declaration from the adapter description, not from the receipt.
8. **Healthy runs that cannot pass** (question). A run directory moved away from its corpus:
   `score`, `report` and `verify` now take `--corpus-manifest`, which must hash to the run spec's
   pin. A read-only run directory: `verify` prints its results and then exits with status 2,
   because `verify.json` cannot be written.
   *For the maintainer.* Options: keep status 2 (the command did not do all it does); exit with
   the checks' own status and warn. Kept as it is: no failing run passes either way, and a
   stored `verify.json` is part of what the command promises.

## Also considered

The auditor suggested confirming timeouts from the evidence (a timeout must have run at least as
long as the limit, a non-timeout shorter). Not done: the same person who edits a status can edit
the measurement next to it, so the comparison would only look like a check.
