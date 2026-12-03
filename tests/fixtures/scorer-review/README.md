# Reviewer fixtures awaiting agreement

Fixtures written by independent reviewers that are not yet part of the agreed set in
`tests/fixtures/scorers/`. Nothing runs them automatically: `docularity verify` (check V5) and the
fixture test only read the agreed set. They are kept in the repository so that the reviewers'
expectations, each with its hand derivation, stay exactly as written.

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
