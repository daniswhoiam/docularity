# S1.5 integrity audit (focused pass)

- **Date:** 2026-12-05. **Commit audited:** f49100b (branch `s1.5-wp6`), SPEC 0.3.
- **Scope:** what slice 1.5 changed in what `verify` protects (plan `docs/slices/s1.5.md`
  section 4; S15-Q4, S15-Q6, S15-Q7, S15-Q8): a direction per metric, the metrics scored per
  reference table, the new bounds and report schema 5. The slice-1 audits are not repeated.
- **How to run:** from the repository root, `.venv/bin/python docs/reviews/s15-audit/<script>.py`.
  Each script builds its runs without Docker (`tests/support`) under `$TMPDIR` and removes
  them. On a factory corpus V10 always fails (its producer is not registered), so every verdict
  here leaves V10 out; each run is pinned to a clean git checkout, so V9 can pass.

No run was found that violates a principle and passes the full `verify`. One finding, one
question, and the S15-Q22 check confirmed with a point of wording.

## Finding 1: V4 takes a document's number of reference tables from the score records

`f1_table_count_from_records.py`

V4's link 3 (`_table_counts` in `verify/checks/v04_denominators.py`) counts each document with
the largest number of tables any score record gives it, not with the number its ground truth
has. Its docstring says the denominators come "from the corpus manifest and the run spec".

- **(a) Full `verify` can be made to hang.** A failed attempt's record may hold any number of
  worst values; the record validators accept it. Link 2 reports the record, but link 3 then
  bootstraps every group and pair over the claimed number of tables. Measured: 0.6 s for the
  healthy run; about 1 s per 1,000 claimed tables per metric; 293 s for one record of 961 KB
  (60,000 tables on each of the four metrics), within the 1 MiB record limit. Every document
  can carry such a record. `verify` fails in the end. V4 already refuses a forged repetition
  count before recomputing (`test_a_re_pinned_huge_repetition_count_*`).
- **(b) Without stored outputs it passes.** Every engine's record of a three-table document
  holds two tables, with consistent values, and the report is regenerated. V4 without stored
  outputs (`check_without_outputs`, step 3 of the golden test, ADR 0033), V6 and V9 all pass,
  although `oracle.jsonl`, which V6 pins to the ground truth, holds three tables. The document
  weighs two tables instead of three in every engine's mean (SPEC 3.5). Only full V4's link 2
  catches it.
- **Kind:** (a) is a gap in a check that claims to cover it (V4's denominators). (b) is within
  the stated limit of `check_without_outputs` (it takes the scores as stored), so only a check
  not built yet would catch it.
- **Which check should compare what:** V4, in both entry points, takes the number of reference
  tables of each document from the ground truth (`load_trees`, then
  `SCORERS[m].tables(build_reference(tree))` where `SCORERS[m].applies(reference)`, as
  `registry.score_failure` does). Before link 3, it reports every score record of the engines
  and the oracle whose `per_table` length differs, and link 3 recomputes with the ground-truth
  counts. Taking applicability from the same place would close the slice-1 analogue (a metric
  made not applicable in every engine's records also passes without outputs). V6 uses the same
  largest-count rule but no bootstrap, so the change is optional there.
- **Mutation tests:** (i) a failed attempt's record with 100,000 worst values on `teds`: V4
  fails naming the record, in bounded time; (ii) `check_without_outputs` on every engine's
  record of a document shortened by one table, the report regenerated: V4 fails naming the
  document.

## Question 1: the export's per-sample rows of a metric scored per table

`q1_export_samples_per_document.py`

The Every Eval Ever aggregate of `teds` is the mean over reference tables (0.5,
`num_samples` 4, `mean_over: reference tables`). Its per-sample file holds one row per document,
each the document's mean (2 rows, mean 0.667). The rows do not give the aggregate. The export
has no `verify` gate (ADR 0035, finding 12; Q125, deferred to S2).

- **Options:** (a) one per-sample row per reference table, so that the rows match `num_samples`
  and average to the score; (b) keep one row per document and say in `metric_config` that the
  score is not their mean; (c) leave it to S2's mapping (Q71 to Q75, Q125).
- **Recommendation:** decide it with S2's mapping, as (a).
- **Kind:** a question; an export gate (Q125) would compare `num_samples` with the rows and the
  score with their mean.

## The S15-Q22 check

`c1_s15_q22_scope.py`

An added output table goes uncounted in these cases only:

1. In a document whose ground truth has no table (S15-Q22).
2. In a document whose ground-truth tables hold no text, by the same mechanism: no table metric
   applies. The stated limit says "has no table" in S15-Q22, in the report's note under the
   engines and in `docs/metrics.md`. Strictly it is "has no table that holds text". This is a
   point of wording only.
3. An output table without content: footnote markers only in a document with footnotes, or no
   text. Both are stated in `docs/metrics.md` (S15-Q16, ADR 0022 B7, ADR 0039).

Nested output tables are tables of their own and are counted. So is a second copy of a
reference table. `verify` passes the run, correctly.

## What `verify` caught (`tried.py`)

| Tampering | Caught by |
|---|---|
| failed attempt given `ned` 0 | score-record validator (V4, V6, V9 cannot read the scores; the report step refuses) |
| failed attempt holding 2 of its document's 3 tables | V4 link 2; V9 (the report step refuses the shapes) |
| `per_table` not averaging to `value` | score-record validator |
| `per_table` dropped, a flattering `value` kept | score-record validator |
| `counts` edited on a success (`reference_tables`, `unpaired_output_tables`) | V4 link 2 |
| `counts` given to a failed attempt | V4 link 2 |
| one engine's record holds fewer tables, report forged past the aggregation | V4 links 2 and 3; V9 |
| one engine's record holds an extra table at 1.0, report forged | V4 links 2 and 3; V6 rule 9; V9 |
| every engine's record drops the hardest table, report regenerated | V4 link 2 only (without outputs: finding 1b) |
| `oracle.jsonl` drops a table | V6 rules 8 and 9 |
| `empty` given `ned` 0 | V4 link 2; V6 rule 5 |
| the oracle given `ned` 1 | V6 rules 8 and 9 |
| `raw-text` writes one of the three tables of a document | V6 rule 5 (`table_cell_f1` and the four table metrics) |
| report: a mean over tables replaced by one over documents, `n_samples` = `n_docs` | V4 link 3; V9 |
| report: `unpaired_output_tables` edited | V4 link 3; V9 |
| report: `ned` "higher is better", `teds` "per document", `ned` in the docularity family | V4 link 4; V9 |
| report built by an aggregation over documents | V4 link 3; V9 |
| run spec without `ned`, or with the field-standard metrics only | V6 rule 2, by design |
| `-0.0` for `0.0` in a failed attempt's records | not seen (equal values, canonical text), and it reaches no number: `math.fsum` returns `0.0`. An observation only |

A run spec that repeats a metric is refused when it is loaded (`runner/spec.py`).

## Healthy runs that pass (`tried.py`)

Metrics in reverse order; a corpus without tables; twelve tables in one document; documents of
tables only, so that `ned` applies nowhere; an engine whose every attempt failed; the run moved
to another path; three repetitions whose table values differ (declared nondeterministic); an
unscorable attempt on a three-table document (the worst value for each table); `scores.jsonl`
and `oracle.jsonl` scored again under three other hash seeds, byte for byte the same.

## Observation

No V4 mutation test runs the four table metrics on documents with tables: the direction tests use
the stand-in distance of `tests/support/directions.py`, and V6's tests use one table per
document. The table rows of `tried.py` above are candidates.

## Outcome (orchestrator, 2026-12-05)

- **Finding 1: fixed.** V4 reads each document's number of reference tables from the ground
  truth (`_reference_tables`), reports every engine or oracle record that holds another number
  (`_check_table_counts`), and recomputes over the ground truth's tables. If the ground truth
  cannot be read, the metrics scored per table are not recomputed and that is a finding. Four
  mutation tests hold it (`tests/mutation/test_v04_denominator_integrity.py`, the section on
  metrics scored per reference table); rule `verify-v04-tables-from-ground-truth` of the index.
  `f1_table_count_from_records.py` shows the state before the fix: run on the fixed code, part
  (a) takes the same time for any claimed number, and part (b) fails V4.
- **The slice-1 analogue the finding names** (a metric marked not applicable in every engine's
  records passes V4 without the stored outputs) is unchanged: V4 without outputs takes
  applicability from the records, as ADR 0033 states for that entry point; the full V4 scores
  the outputs again. It is listed among the limits of `verify` in the checkpoint.
- **Question 1:** recorded as S15-Q23 and deferred to S2's mapping of the export.
- **S15-Q22, wording:** the report's note and `docs/metrics.md` now say "no table that holds
  text".
- **The observation** (no V4 mutation test ran the real table metrics on documents with
  tables) is answered by the same four tests and their healthy run of documents with no, one
  and three tables.
