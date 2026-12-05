# Reviewer fixtures awaiting agreement

Fixtures written by independent reviewers that are not part of the agreed set in
`tests/fixtures/scorers/`. `docularity verify` (check V5) and the fixture test only read the
agreed set. They are kept in the repository so that the reviewers' expectations, each with its
hand derivation, stay exactly as written.

The suite runs them since 2026-12-04: `tests/scoring/test_reviewer_sets.py` holds every set to
its known state, which is everything met except four cases listed there with the decision that
leaves each unmet. `wp1/text_f1` is not run; its cases, re-derived for policy 0.2, are
`wp2/text-f1-reviewer`.

Run them with the scorers of whichever checkout the interpreter imports:

```
.venv/bin/python tests/fixtures/scorer-review/run_review_fixtures.py wp1/text_f1
```

## `wp1/`: the independent review of scorers 1.2.0 (2026-12-01)

Written against branch `m1-scorer-rework-2` in the format of `tests/fixtures/scorers/README.md`.
Files named `reviewer3-*` are the first round, `reviewer4-*` and `reviewer5-*` the second and
third rounds of `text_f1`.

| Metric | Cases | Met by `a5eeb24` | Met by 1.1.0 |
|---|---|---|---|
| `text_f1` | 185 | 164 | — |
| `heading_f1` | 100 | 99 | — |
| `table_cell_f1` | 93 | 92 | — |
| `teds_policy` | 110 | 105 | — |
| all | 488 | 460 | 367 |

The 28 cases `a5eeb24` does not meet are sorted in `docs/slices/s1-remainder-questions.md`
(Q65, Q76 to Q88): some are open questions for the maintainer, some are defects.

What happens to them:

- A case the scorers meet and nobody disputes moves to `tests/fixtures/scorers/<metric>/` when
  the scorers it was written for are merged.
- A case that waits on a decision moves to `tests/fixtures/scorer-disputes/`.
- The `text_f1` cases are written for a `text_f1` that still holds headers, footers and
  footnotes. When policy 0.2 moves those to `region_recall` and `footnote_recall`, each case is
  re-derived for the three metrics; its tree and output stay.

## `wp2/`: the independent review of the body and furniture allocation (from 2026-12-03)

Written by reviewers who do not see the implementation, by hand from ADR 0028
(`docs/decisions/0028-body-and-furniture-allocation.md`), the policy and the decided questions.
WP2 is done when these cases pass or each disagreement is settled. The implementer does not edit
them.

- `wp2/recall-reviewer/`: 52 files, 168 cases, 504 expectations for `region_recall`,
  `footnote_recall` and `text_f1`, in five groups: forms that must score 1.0, losses that must
  show in the right metric, outputs that try to earn credit they should not, the recorded limits
  (L1 to L7, X3), and the cases of the three paper rounds.
  - Two cases are left at the policy's value although the ADR as written gives another, because
    the reviewer holds the ADR to be wrong there: `1-equivalence/reviewer-eq-split-text`, case
    `footer-form-once` (Q98), and `5-paper-rounds/reviewer-r1-footer-typed-label`.
  - A defective output that scores 1.0 on every metric (limits L2 and X2) cannot be written as a
    known-bad case in the fixture format; it is written as an equivalence and marked LIMIT in
    its description.
- `wp2/text-f1-reviewer/`: 30 files, 240 cases, 720 expectations (derived on version 4.1 of
  the ADR and checked against 4.2, which changed no value; `reviewer6-shared-text-in-cell` was
  added for a step that 4.2 leaves open to two readings). The 185 `wp1/text_f1` cases
  re-derived for the three metrics (trees and outputs unchanged; the old value and derivation
  kept after "Before policy 0.2:"), and 53 new cases in the `reviewer6-*` files.
  - Three cases expect the policy's value where the reviewer holds the ADR as written to give
    another: `title-claim/perfect`, `footer-linked-trailing-period`, and
    `label-release-body/body-unit-lost-typed-label`.
  - Two cases carry both values of a step the reviewer could read two ways:
    `glued-note-spurious-markers` and `merged-cell-labels/dup-inline-both`.

## `s15/`: the independent review of the field-standard metrics (2026-12-05)

Three reviewers wrote cases for `ned`, for `teds` and `teds_s`, and for `grits_con` and
`grits_top`, by hand from the written definitions (ADR 0038 to 0040), each batch committed
before its first run. The directory is empty: every case the scorers meet moved to
`tests/fixtures/scorers/<metric>/` when slice 1.5 registered the metrics.

| Metrics | Files | Cases | Expectations | Met |
|---|---|---|---|---|
| `ned` | 17 | 120 | 271 | 270 |
| `teds`, `teds_s` | 14 | 85 | 174 | 174 |
| `grits_con`, `grits_top` | 14 | 101 | 204 | 204 |

The one expectation not met is a question for the maintainer (S15-Q21, deferred); its file is
`tests/fixtures/scorer-disputes/reviewer-merged-own-words-after-table.yaml`.

