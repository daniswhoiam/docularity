# Fixtures of metrics not yet registered

Fixtures for a metric that is built but not yet in the scorer registry
(`src/docularity/scoring/registry.py`). They are written in the format of
`tests/fixtures/scorers/README.md`, one directory per metric, and move to
`tests/fixtures/scorers/<metric>/` when the metric is registered.

They are kept here because the fixture test and `docularity verify` (check V5) read every file
under `tests/fixtures/scorers/`. There a file for an unregistered metric fails as an "unknown
metric", and the fixture model (`src/docularity/scoring/fixtures.py`) requires a perfect or
equivalence case to expect 1.0 of every metric. That holds only for metrics where higher is
better.

## `ned/` (S1.5 WP2, ADR 0038)

`ned` is a distance: 0 is its best value and 1 its worst (S15-Q4 (a)). Its perfect and
equivalence cases expect `ned: {value: [0.0, 0.0]}`, and a known-bad case bounds it strictly
above 0.0. `tests/scoring/test_ned.py` runs these files with exactly those rules and judges the
other metrics a case names (`text_f1`, `region_recall`, ...) as the fixture test does.

What moving them needs:

- the registry gives every metric a direction and a best value (WP6);
- `fixtures.py` reads "exactly the best value" where it reads `[1.0, 1.0]` today, and "bounded
  away from the best value" where it reads "strictly below 1.0";
- the files move to `tests/fixtures/scorers/ned/`, and the loop over them in `test_ned.py` is
  removed.

The reviewer's fixtures (WP7) are added beside the implementer's, with `author: reviewer`.
