# 0031 — The oracle row, the bootstrap over trees and the report of slice 1 (WP5)

- **Status:** accepted for S1. Q119 to Q121 were decided on 2026-12-03 and 2026-12-04; nothing is
  open.
- **Date:** 2026-12-04
- **Spec:** `docs/slices/s1-remainder.md`: WP5, section 4 (the V5 and V6 rows), decisions D2,
  D3, D4 and D8; questions Q69, Q70, Q118, Q119, Q120 and Q121 in
  `docs/slices/s1-remainder-questions.md`
- **Code:** `src/docularity/scoring/oracle.py` (new), `scoring/run.py`, `scoring/bootstrap.py`,
  `scoring/aggregate.py`, `runner/layout.py`, `runner/context.py`, `baselines.py`,
  `corpus/producers/__init__.py`, `corpus/producers/libreoffice.py`, `report/`,
  `verify/context.py`, `verify/checks/v04_denominators.py`, `v05_fixtures.py`,
  `v06_baselines.py`, `v09_receipt.py`, `cli.py`
- **Tests:** `tests/scoring/test_oracle.py` (new), `tests/report/test_end_to_end.py` (new),
  `tests/scoring/test_bootstrap.py`, `tests/scoring/test_aggregate.py`,
  `tests/report/test_report.py`, `tests/mutation/test_v04_denominator_integrity.py`,
  `test_v05_fixtures.py`, `test_v06_baselines.py`, `tests/export/test_every_eval_ever.py`;
  the support helper `make_paired_run` in `tests/support/generated_run.py`

## Context

WP5 is the last package before the S1 run. It adds three things the decided spec names and
nobody had built yet. The first is a ceiling for the scorers: the oracle row (D3). The second is
intervals that take into account that every tree is now rendered twice (D4). The third is a
report that shows both, breaks the scores down by producer and states what earlier decisions owe
it. It also brings V5 and V6 up to the S1 remainder spec's section 4: fixtures for every scorer
in the receipt, `raw-text`'s bounds on the two recall metrics (D2), and the oracle at 0.99.

## Decisions

### 1. The oracle row (D3)

- **What it is.** For each document of the manifest, the reference rendering of its ground-truth
  tree (`render_reference_markdown`) is wrapped in a real `result.json` (schema 1, status `ok`,
  engine "docularity oracle"). The runner's own reader, `classify_result`, reads it back, then
  `parse_result`, exactly as an attempt's output is read. The result is projected and scored by
  the scorers and metrics of the run. Its records are the oracle row.
- **Computed by `docularity score`**, after the attempts are scored, from the pinned ground
  truth (the same pin check as for the attempts). The command prints one line: either every
  document scores 1.0 on every metric that applies, or which documents and metrics do not.
- **Kept in `oracle.jsonl`** (question Q119, decided (a) by the maintainer): one record per
  document in manifest order, in the existing score-record schema (engine `oracle`, config
  `default`, repetition 0, the run's id). No field is added to any schema. The oracle never
  enters `attempts.jsonl` or `scores.jsonl`, so aggregation, V3, V4's link 2 and the Every Eval
  Ever export read exactly what they read before. A test shows that the export does not pick the
  file up (mapping section 9, Q75). `write_oracle` and `read_oracle` are the only code that
  writes and reads the file.
- **The contract, V10 and V12 are untouched.** No container sees ground truth, and no adapter
  directory or run spec names `oracle`. V12's lint sees the new name only as a constant: no core
  code compares an engine identity with it. The records are matched by their key, never by their
  engine name.
- **Duplicates are scored once.** The renderings of one tree have byte-identical ground truth, so
  they give the same `result.json`. It is scored once, and each document gets its own record.
- **Failures.** A reference rendering beyond a published output limit is `unscorable` and scores
  0. It is kept, so that V6's bound fails instead of the row going missing. Any other exception
  of the scorers is a defect of docularity, as for an attempt: scoring stops and says so.
- **Practice.** BetterBench asks a benchmark for floors and ceilings, and Harbor requires its
  oracle at 100 % (ADR 0022, addition D1). ParseBench-2 checks that each page's annotations get a
  perfect score when used as both the expected content and the parser output (Q118). That is the
  same self-score check on the benchmark's own documents.
- **Evidence.** Over the S1 corpus (generator 0.3.0, seed 2026, 200 trees, both producers, 400
  documents), all 400 records are `ok`, and no score is below 1.0 on any metric that applies:
  `text_f1` 400 documents, `heading_f1` 362, `table_cell_f1` and `teds_policy` 150 each,
  `region_recall` and `footnote_recall` 100 each. The oracle needs only the trees, so this was
  computed from `build_tree` for the plan of `corpus generate`, without the documents.

### 2. The bootstrap over trees (D4), version 2

- **Definition** (in `scoring/bootstrap.py`). The caller names each document's tree; equal
  names are one tree, and the trees are numbered in the order their first document appears. A
  mean over `n` documents of `m` trees is resampled `B = 10,000` times. Each resample draws `m`
  tree positions from `Rng.from_labels("docularity-bootstrap", seed, m)`, the stream that used to
  draw documents. Its statistic is the `fsum` of the values of every document of every drawn tree
  (a tree drawn twice counts twice), divided by the number of those documents. A paired
  difference draws the same trees for both engines. The percentile interval and its positions are
  those of ADR 0012. The observed mean is unchanged.
- **Version 1 as a special case.** When every document is a tree of its own (one producer, or a
  producer's group in the breakdown), `m = n`, the draws are the same, and so are the sums. Every
  number then equals version 1's. A test pins this, and another pins a known answer for paired
  trees against a reference written out with exact fractions. `BOOTSTRAP_VERSION` is 2, because
  the same scores of a two-producer corpus now give other intervals. The version is pinned in
  every scoring receipt, so V4 and V5 refuse a run scored under version 1.
- **How a document names its tree.** By the generator's document id: `<category>-<index:03d>-
  <producer>`, the producer as its provenance says (`generator.tree_id`, ADR 0025 decision 5).
  This is what ADR 0025 built it for. The renderings of a tree must also share their ground
  truth, byte for byte. If they do not, `docularity report` refuses the run with
  `documents <a> and <b> are renderings of tree <t>, but their ground truths differ (gt_sha256):
  the renderings of a tree are resampled together, so the corpus cannot be reported on`
  (`aggregate.check_trees`, called by `build_report`; so V9 fails such a run as well). A document
  whose id the generator did not assign is a tree of its own. Hand-written corpora fall under
  this, and so would a corpus of real documents.
- **V4 passes the trees (Q120).** V4 recomputes every interval with the bootstrap module, whose
  definitions it uses as they are. It now also passes each document's tree. Nothing else in what
  it checks changed. A test builds a two-producer run, reports it with documents as the unit
  (version 1's way) and shows V4 failing on the intervals and pairwise differences, but on no
  mean.
- **Practice.** Miller 2024 (section 2.2, "Clustered questions") asks for clustered standard
  errors when questions come in related groups. One of its examples is the same question
  translated into several languages, which is the shape of one tree rendered by two producers.
  Cameron, Gelbach and Miller (2008, appendix A.2) define the pairs cluster bootstrap: "resampling
  with replacement G times from the original sample of clusters". The definition above is that
  bootstrap with a tree as the cluster.

### 3. The report, schema 4

- **Schema 4 adds exactly the two fields WP5 names.** `engines[].by_producer` is the breakdown by
  producer, groups like those by category. `oracle` holds the oracle row: overall, by category,
  by producer, and its checks against the bound. The version bump is mine to make under the
  task's terms, because it only adds what the spec names.
- **Markdown.** The new section "By producer" follows "By category", with the failure rate, the
  unscorable rate and every metric. The new section "Oracle" follows "Baselines": the oracle by
  group, with intervals. The oracle's bound checks are listed in the baselines' table as
  `oracle (reference rendering)`, next to the floors. The text on intervals now says "bootstrap
  over trees".
- **The unscorable rate** (D8). WP3 gave it a column in the engine and category tables and in the
  outcome counts. The producer tables have it too, so every table with a failure rate also shows
  the unscorable rate.
- **Known limitations, standing** (WP5's list). There is no field-standard metric yet, so the
  scores are not comparable with published results. Images are pinned locally (unchanged). There
  is one language pair. The documents are generated only. The sentence on intervals now speaks of
  trees.
- **Owed sentences.** Q118: "The scorers have named limits: shapes of output, listed in ADR 0028
  section 8, on which a faithful rendering scores below 1.0. None of them occurs in the slice-1
  corpus [...]". It is standing, because it describes the scorers. Q69: the architecture of the
  LibreOffice documents, and that a slice-1 run cannot be reproduced byte for byte on amd64.
  Q70: LibreOffice's heading numbering of format "none". Both of these appear only when the
  corpus holds LibreOffice documents. Their text lives next to the producer
  (`libreoffice.REPORT_NOTE` and `ARCHITECTURE_NOTE`, gathered in `PRODUCER_NOTES` and
  `PRODUCER_ARCHITECTURE_NOTES`). The report learns them from the corpus summary, so the core
  needs no branch on a producer. Q70's sentence appears under the LibreOffice heading of the
  producer breakdown, and Q69's under known limitations.
- **V9** names the section of `report.md` where a regenerated report differs from the stored
  one. Its list of section headings gains "By producer" and "Oracle". What V9 compares is
  unchanged.

### 4. V5 and V6 (section 4 of the S1 remainder spec)

- **V5** requires fixtures of every kind and by both authors for every metric of the run, and
  now also for every scorer the receipt names. Before, a receipt naming a scorer outside the run
  failed only as "foreign". It now also shows the gap. All six scorers are covered by today's
  fixtures (1,304 expectations, none failing, no gap). New mutation tests: a lenient
  `region_recall` and a lenient `footnote_recall` fail the fixtures; a run of `text_f1` plus
  `region_recall`, `footnote_recall` or `teds_policy` with only `text_f1`'s fixtures fails with a
  gap; a receipt that names `region_recall` without fixtures fails with a gap.
- **V6, D2.** `raw-text` must score at least 0.9 on `region_recall` and `footnote_recall`
  (`baselines.RAW_TEXT_RECALL_MINIMUM`). Mutation tests: a control on a corpus with a header, a
  footer and a note, where the dump holds them; the same dump without them leaves both bounds.
  The bound is within reach. On the python-docx half of the S1 corpus, `raw-text`'s
  entrypoint, run as a plain script, scores 1.0 on both metrics in each of the 50 documents each
  applies to. The LibreOffice half needs the container and is measured by the S1 run (WP8).
- **V6, D3: rules 7 to 10.**
  - Rule 7: `oracle.jsonl` exists and holds exactly one record per document.
  - Rule 8: the file is, byte for byte, what scoring every reference rendering again with the
    installed scorers writes (`compute_oracle_scores`). The oracle has no attempt for V4 to
    re-score, so V6 does it. Otherwise a row edited up to its bound would pass.
  - Rule 9: the stored row's mean over the documents a metric applies to is at least 0.99 on
    every metric (`baselines.ORACLE_MINIMUM`, `oracle_bounds`).
  - Rule 10: `report.json` does not call a violated bound kept.
  - Mutation tests, each failing V6 with its own finding:
    - the row at 0.98;
    - a defect that lowers the oracle both when scoring and when verifying, so that only the
      bound shows it;
    - the file missing, or damaged in six ways;
    - a record too few, one repeated, one for no document;
    - one record nudged within the bound, so that only rule 8 shows it;
    - a report that calls a violated bound kept.
  - The healthy runs show the oracle's bounds judged.
- **Nothing was removed or relaxed.** The bound is judged on the row's mean, as D3 states it
  ("at least 0.99 on every applicable metric"). The evidence above is stronger: every document
  scores 1.0.

### 5. What V4 does not recompute (Q121, deferred to WP10)

V4's link 3 recomputes the engines' overall and category groups, the pairwise table and the
baseline rows from the attempts and scores. It does not recompute two new things in
`report.json`. The first is the producer groups (`engines[].by_producer`). The second is the
oracle row's aggregates (`oracle.overall`, `by_category`, `by_producer`) and its checks. Both are
covered only by V9, which regenerates the whole report with the report step's own code and
compares it byte for byte. So they are checked for consistency with the stored files, but not by
a second, independent implementation of the aggregation. V6 rules 8 to 10 cover the oracle's
records and its bound verdicts, not its group means and intervals. The maintainer deferred
extending V4 to the integrity audit (WP10, Q121).

*Done 2026-12-04 (question Q121, decided (a), after audit finding 10).* The audit showed the gap:
with the report step's aggregation patched to drop failures from the producer groups, all
twelve checks passed, while the same defect in the category groups failed V4. V4's link 3 now
recomputes `engines[].by_producer` with the same code it uses for the categories (a document's
producer is its manifest provenance's), and the oracle row from `oracle.jsonl` as an engine with
one repetition over the manifest's documents: overall, by category, by producer, means, `n` per
metric, intervals over trees (D4, Q120) and the bound verdicts of D3. It calls none of the report
step's grouping code. The links are split so: V6 shows that `oracle.jsonl` is one record per
document and what the scorers give every reference rendering (rules 7 and 8) and judges the
bound (rule 9); V4 shows that the report's oracle aggregates and verdicts follow from those
records; V9 shows that the report step writes the same bytes again. A missing `oracle.jsonl` now
fails V4 as well ("cannot check the oracle row's aggregates"). No schema, definition or bound
changed; the S1 runs pass unchanged.

## Alternatives

- **The oracle as an adapter.** It would mean an image that reads ground truth, which the
  contract, V10 and V12 forbid. D3 rejected it.
- **Its records in `scores.jsonl` (Q119 (c)).** Every reader would have to skip them, and
  `oracle` would become a reserved adapter name. Its records **computed by `report`** (Q119
  (b)) would mean no stored records and nothing for `score` to compute. The maintainer chose
  (a).
- **The bound on every document instead of the row's mean.** That is stricter than D3. Today
  every document is at 1.0, so it would not change a verdict, and it can be proposed at the
  checkpoint.
- **Trees named by their ground-truth hash alone.** It would pair the renderings without parsing
  ids, but also any two documents with equal truth, silently. The generator's id is the
  documented name (ADR 0025), and the hash confirms it.
- **A two-stage bootstrap**, drawing trees and then renderings within them. The two producers are
  not a sample of DOCX writers. They are fixed, and both are always shown, so the second stage
  would add variance that does not describe drawing another corpus.
- **Stratifying by category.** It is still declined, as in ADR 0012's open question. D4 changes
  the unit, not the strata.

## Sources

- ADR 0022 and its sources for D3 (BetterBench: Reuel et al., NeurIPS 2024; Harbor's guide to
  adapters and parity, https://github.com/harbor-framework/harbor) and D4 (Miller, "Adding Error
  Bars to Evals", https://arxiv.org/abs/2411.00640, section 2.2 and appendix A, read again on
  2026-12-04).
- A. C. Cameron, J. B. Gelbach, D. L. Miller, "Bootstrap-Based Improvements for Inference with
  Clustered Errors", Review of Economics and Statistics 90(3), 2008, 414–427. Working paper:
  https://www.nber.org/system/files/working_papers/t0344/t0344.pdf, appendix A.2 (pairs cluster
  bootstrap), read on 2026-12-04.
- ParseBench-2, https://arxiv.org/abs/2611.17400, as quoted in Q118.
- ADR 0012 (the bootstrap), ADR 0025 (tree ids and the producer), ADR 0027 and
  `docs/every-eval-ever.md` section 9 (the oracle not exported), ADR 0028 section 8 (the limits),
  ADR 0029 (`unscorable`, report schema 3).
