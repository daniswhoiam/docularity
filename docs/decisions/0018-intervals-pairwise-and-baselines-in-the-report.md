# 0018 — Confidence intervals, pairwise differences and baseline rows in the report

- **Status:** accepted for M1; items marked **for the maintainer** fill gaps in SPEC §3.5, §3.7
  and §3.9 (CLAUDE.md: aggregation and baseline bounds are ask-first) and are applied
  provisionally by the maintainer's decision of 2026-11-30 to keep going
- **Date:** 2026-11-30
- **Code:** `src/docularity/scoring/aggregate.py`, `src/docularity/baselines.py`,
  `src/docularity/report/` (`model.py`, `build.py`, `markdown.py`, `limitations.py`),
  `src/docularity/verify/checks/v04_denominators.py`
- **Tests:** `tests/scoring/test_aggregate.py`, `tests/test_baselines.py`,
  `tests/report/test_report.py`, `tests/mutation/test_v04_denominator_integrity.py`
- **Builds on:** ADR 0007 (aggregation), ADR 0012 (the bootstrap), ADR 0008 (V4)

## Context

SPEC §3.9 asks the report for a "per-engine table: all metrics with CIs", a "pairwise difference
table with CIs" and "baseline rows". SPEC §3.5 defines the pairwise intervals ("paired bootstrap
95% CIs: resample documents, 10,000 resamples, fixed seed") and SPEC §3.7 the baselines' bounds.

## Decision

1. **Every mean has an interval.** Each mean in the report (per engine, overall and per category,
   per metric) carries the 95 % percentile bootstrap interval over the documents it is taken over
   (ADR 0012). A mean over no documents has none. Intervals are over documents, after the
   repetitions of a document have been averaged (ADR 0007, point 1).
   *For the maintainer:* SPEC §3.5 asks for intervals on pairwise differences only; §3.9 asks for
   "all metrics with CIs" in the per-engine table. Both are done. Per-category intervals are an
   addition; with 25 documents per category they are wide, and the report shows them as they are.
2. **Pairwise differences** are reported for every pair of engines of the run, once per pair, the
   engine that comes first in the run spec first, over all documents a metric applies to: mean of
   the first minus mean of the second, with the paired interval. Baselines are engines of the run
   and take part like any other. Per-category pairwise tables are not produced (8 × the size for
   little information).
3. **Formats.** Means with four decimals, interval endpoints with three (they move in the fourth
   with the seed, ADR 0012), differences with an explicit sign. Nothing is ranked, sorted by
   score, highlighted or called significant; the report says how to read an interval that
   contains 0.
4. **Baselines** (`baselines.py`). The two adapter names of SPEC §3.7, `empty` and `raw-text`, are
   the only adapter names the core knows. They are part of the harness's specification and name
   no document-processing engine, so SPEC principle 1 and check V12 are about other names. The
   bounds:
   - `empty`: every metric of the run at most 0.01;
   - `raw-text`: `text_f1` at least 0.9, `heading_f1` at most 0.1, `table_cell_f1` at most the
     value for flattened text, which is **0** (ADR 0015: a text dump has no table, so no cell can
     match; the fixtures named `flattened-text` define it). No bound on `teds`: SPEC §3.7 states
     none.
   A bound is judged on the baseline's overall mean over the documents the metric applies to. If
   a metric applies to no document of the corpus, the row says so; that is neither inside nor
   outside the bound.
   *For the maintainer:* the SPEC's wording for `raw-text`'s table bound is "≤ the value the
   policy implies for flattened text". That value is exactly 0, and the bound is applied without
   a tolerance. *Alternative:* allow 0.01 as for `empty`. *Recommendation:* keep 0; a text dump
   that scores above 0 on table cells would be a finding worth looking at.
5. **The report shows baselines next to their bounds** and says "NO" in plain capitals when one
   is outside. A run without one or both baselines says so in the baselines section and under
   known limitations. Failing a run for a baseline out of bounds is check V6, which arrives with
   the other checks in M2.
6. **The report states how its intervals were computed** (method, resamples, seed, confidence,
   bootstrap version), and the bootstrap version is recorded with the scoring component versions
   in the receipt.
7. **`teds`** is listed with the other metrics and marked as secondary wherever the tables are
   introduced ("report alongside, do not rank by it", SPEC §3.5).
8. **Report schema version 2.** `report.json` gains `pairwise`, `baselines`, `bootstrap` and an
   `interval` on every metric aggregate.
9. **V4 covers all of it** (ADR 0008, link 3): intervals, pairwise differences, baseline rows and
   the stated bootstrap parameters are recomputed from the scores with V4's own choice of
   documents and compared exactly. V4 also requires the receipt's component versions to equal the
   harness's.
   *For the maintainer:* this extends what V4 compares (a stricter check, not a relaxed one).

## Known limits

- Intervals describe sampling of documents from the generator's distribution, nothing else
  (ADR 0012). The report says so under known limitations.
- The overall intervals resample documents without regard to category (SPEC §3.5: "resample
  documents"); a stratified variant would be tighter (open question in ADR 0012).
- Computing the report takes a few seconds more than before: about 7 s of resampling for 6
  engines, 4 metrics and 200 documents, and V4 repeats it.
