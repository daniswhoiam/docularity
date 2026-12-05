# Fixtures of metrics that are not registered yet

Fixtures for `teds` and `teds_s` (S1.5, WP3; ADR 0039), written in the format of
`tests/fixtures/scorers/` (see its README). They are kept here, outside
`tests/fixtures/scorers/`, because the fixture test and `docularity verify` (check V5)
run every file there through the scorer registry, and a metric the registry does not
know fails as "unknown metric".

Until the metrics are registered, `tests/scoring/test_teds_fixtures.py` runs these files
with the metric modules directly. A case's `value` bound for `teds` or `teds_s` is on the
mean of the document's per-table values (one per reference table, 0 for a table without
a partner); every file has one or two reference tables, and its description gives the
per-table values with their arithmetic.

## At registration

- Move `teds/` to `tests/fixtures/scorers/teds/`.
- Decide what a fixture's `value` is for a per-table metric (the per-document mean, as
  here, or something else) and adjust the bounds if it is something else.
- Delete `tests/scoring/test_teds_fixtures.py` and this directory.

`footnote-marker-in-a-cell.yaml` holds a bound of the reading as built, in which a
footnote marker in a cell counts as text. S15-Q14 decided otherwise (ADR 0039, not built
yet); when it is built, the case `with-the-marker` scores 1.0 on `teds`.
