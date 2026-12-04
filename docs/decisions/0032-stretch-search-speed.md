# 0032 — A faster stretch search for partial credit, with the same answers (WP8)

- **Status:** accepted. A change of speed only; no score changes, so no scorer or component
  version changes.
- **Date:** 2026-12-04
- **Spec:** ADR 0028, rule C2 (partial credit, questions Q99 and Q105); `docs/slices/s1-remainder.md`,
  WP8 and WP9
- **Code:** `src/docularity/scoring/allocation.py` (`_closest_stretches`, used by `_partial`)
- **Tests:** `tests/scoring/test_allocation_stretch_search.py` (new)

## Context

The first S1 run (400 documents, six engines, 2,400 attempts) took 40 minutes to run and 1 hour
52 minutes to score. Scoring is one process on one core.

Nearly all of that time went into one place. Rule C2 of ADR 0028 gives partial credit to a
header, footer or footnote line that the output does not hold in full. It looks for the stretch
of the body stream that is closest to the line: every start, every length up to `2n - 1` tokens
(`n` is the line's length), each compared with the line by Levenshtein distance. The code did
exactly that, one distance computation per start and length.

An engine that leaves out all footnotes makes every footnote line go through this search. For
one such output of 2,100 tokens that was 347,736 distance computations and 24 seconds; the
slowest document in the run took 78 seconds. Documents whose furniture the engine kept cost
almost nothing, because a line found in full never reaches C2.

Two hours of scoring is more than an inconvenience here. `verify` re-scores the run, the
definition of done asks for a re-score that reproduces the report, and WP9's golden test
re-scores all archived outputs. A test that takes two hours does not get run.

## Decision

Keep C2's definition and find the same answer with less work. `_closest_stretches` returns the
lowest normalized distance and every stretch that has it, or nothing when no stretch is below
0.5, exactly as the search over every start and length does. It leaves out only stretches whose
normalized distance is 0.5 or more. Those never appear in the answer: when a stretch below 0.5
exists they are not the lowest, and when none exists the answer is "no partial credit" either
way.

Three steps, each exact:

1. **One table per start.** The distances of the stretches of every length from one start are
   the last column of a single Levenshtein table that grows by one row per token. This replaces
   up to `2n - 1` tables by one.
2. **Skip a start whose longest stretch holds too few of the line's tokens.** An alignment can
   match at most as many tokens as the stretch holds of the line's token types (`hits`), so
   `Levenshtein >= max(len(stretch), n) - hits`. A normalized distance below 0.5 therefore needs
   `hits > n / 2`. Counting `hits` for every start costs one pass over the run.
3. **Leave a start when no later length can come below 0.5.** The lowest value of a row of the
   table never falls from one row to the next, and each distance is a value of its row. When
   twice that lowest value reaches the largest normalizer still to come, every later length is
   at 0.5 or more.

The order of ties (runs, then starts, then lengths) is kept, and fractions are compared by
cross products of integers, so no rounding enters.

## Evidence

- **Held to the definition by tests.** The new test file writes the search out as ADR 0028
  states it, with no shortcut, and compares: 400 random cases over a five-token alphabet (so
  that repeats and ties are common), 400 cases that hide a damaged copy of the line among
  filler, and eight fixed cases (no run, empty line, exactly 0.5, ties within and across runs).
- **Same scores on the S1 run.** All 2,400 outputs and the 400 oracle renderings of run
  `20261204T021608Z-bdd49e9e` were scored again with the new search. `scores.jsonl` and
  `oracle.jsonl` came out byte for byte as the old search had written them.
- **Time.** Scoring that run: 6,731 seconds before, 270 seconds after (241 for the attempts, 29
  for the oracle), on the same machine while other jobs ran. The 24-second document: 0.23
  seconds.

## Alternatives

- **Score in several processes.** It would divide the time by the number of cores and leave the
  78-second document at 78 seconds. It also adds an ordering to get right for byte-identical
  output. Not needed now; it stays possible.
- **A compiled edit-distance library.** A new core dependency for one function, and the search
  would still compute every start and length.
- **Bound the search in the definition** (for example, only stretches near a footnote marker).
  That changes which stretch earns credit. It is a change to a metric definition, which is
  ask-first, and nothing here needs it.

## Field practice

The rule this serves is the ANLS rule, normalized Levenshtein distance with a threshold of 0.5
(Biten et al. 2019, arXiv 1905.13648, §5; ADR 0028 quotes it for C2). The paper defines the
score and says nothing about how to search for a best stretch, which is this harness's own use
of the rule.

That a threshold lets an edit-distance computation skip work is established: Ukkonen,
"Algorithms for Approximate String Matching", Information and Control 64, 100–118 (1985),
checked 2026-12-04 from the author's copy, shows that testing whether a distance is at most `t`
needs only a diagonal band of the table. Steps 2 and 3 above use the same idea, that a
threshold rules candidates out before their distance is known, in a simpler form. Their bounds
are derived in this ADR and tested against the definition. No code was read or adapted.
