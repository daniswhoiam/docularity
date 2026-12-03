# Disputed scorer cases

Cases an independent reviewer wrote, on which the scorers do **not** give the
value the reviewer expects, and where the representation policy does not decide
who is right. Each one is an open question for the maintainer.

They are kept here, outside `tests/fixtures/scorers/`, so that:

- the reviewer's expectation stays exactly as written;
- `docularity verify` (check V5) and the fixture test only run cases that are
  agreed;
- `tests/scoring/test_disputed_fixtures.py` checks that each case still
  disagrees, so that a change in behaviour is noticed and the case is moved
  to the agreed fixtures or rewritten.

| File | Question | Today | Reviewer expects |
|---|---|---|---|
| `typed-list-markers-in-a-cell.yaml` | A pipe-table cell cannot hold a Markdown list. If an engine writes the items as `<br>- item`, are the dashes list markers ("Markers (`-`, `*`, `1.`) are free", policy §2) or text? The same question arises for a numbering label an engine types into a list item (`- 1.1. text`). | text: the cell is wrong, `table_cell_f1` 7/8 | markers: 1.0 |
| `merged-cells-under-a-row-offset.yaml` | The three forms of a merged cell (policy §4.1) score the same when everything stands where it belongs. With an invented row above the merged cell, the form with spans scores 0.8 in `teds_policy` and the anchor-only form 16/31, because merged areas are looked for at the ground truth's own positions. Should the forms also score the same on outputs that are wrong in another way? | positions as they are | the same as with spans: 0.8 |

When the maintainer decides a question, the case moves to
`tests/fixtures/scorers/<metric>/` with the decided bound, and the scorer
changes if the decision asks for it.
