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

The directory holds no disputed case at present. The last two were decided and moved
to the agreed fixtures in WP2 of the S1 remainder (2026-12-03):

- `typed-list-markers-in-a-cell.yaml` to `tests/fixtures/scorers/table_cell_f1/`,
  unchanged: typed list labels are free (ADR 0022 A4, Q17), and the scorers now give
  the reviewer's 1.0.
- `merged-cells-under-a-row-offset.yaml` to `tests/fixtures/scorers/teds_policy/`,
  with the bound set to the decided value 16/31 (Q18, ADR 0022 section E).

When the maintainer decides a question, the case moves to
`tests/fixtures/scorers/<metric>/` with the decided bound, and the scorer
changes if the decision asks for it.
