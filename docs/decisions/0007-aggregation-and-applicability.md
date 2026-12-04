# 0007 — Aggregation, repetitions and metrics that do not apply

- **Status:** accepted for M0; **for the maintainer**: this fills gaps in SPEC §3.5 "Aggregation"
  (CLAUDE.md: metric definitions and aggregation are ask-first)
- **Date:** 2026-11-30
- **Code:** `src/docularity/scoring/aggregate.py`, `src/docularity/scoring/records.py`

## Context

SPEC §3.5: "Per document, then per category, then overall, as the mean over documents." It does
not say what a document scores when the run has repetitions, or what a table metric is on a
document without tables. SPEC §3.7 bounds the `empty` baseline at ≤ 0.01 on *all* metrics, which
rules out the usual convention "nothing expected and nothing produced scores 1.0": an engine that
outputs nothing would then score 1.0 on `table_cell_f1` for every document without a table.

## Decision

1. **Document score** = mean of the metric over the document's repetitions. Failed repetitions
   contribute 0.
2. **Category and overall score** = mean of document scores over the documents the metric applies
   to. Overall is the mean over documents, not the mean of category means.
3. **Applicability is decided by the ground truth alone.** A metric applies to a document if the
   reference has something for it to measure (text tokens for `text_f1`; later, headings and
   tables). It never depends on engine output, so every engine is averaged over the same
   documents. A score record carries `value: null` where a metric does not apply; reports show
   the number of documents behind each mean when it differs from the corpus size.
4. **Failures.** Any status other than `ok` scores 0 on every applicable metric and stays in every
   denominator. The failure rate is failed attempts over all attempts.
5. **Denominators come from the manifest and the run spec,** never from the records present.
   Aggregation refuses missing, duplicate or unexpected records and records that disagree on
   applicability.
6. Sums use `math.fsum`, so results do not depend on summation order.

## Consequences

- An engine that invents a table in a document without tables is not penalized by the table
  metrics there (the document is outside their scope); `text_f1` sees the extra text.
- In M0 only `text_f1` exists and it applies to every generated document, so point 3 has no
  visible effect yet. It becomes visible with the heading and table metrics in M1.

## Alternatives considered

- *"Nothing expected, nothing produced" = 1.0.* Contradicts the `empty` baseline bound unless
  every document has headings and tables.
- *Applicability from reference or output.* A document would enter a metric's denominator only
  when an engine made a mistake on it; denominators would differ per engine.
- *Requiring a heading and a table in every document.* Distorts the corpus categories.
