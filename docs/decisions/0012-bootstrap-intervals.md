# 0012 — Bootstrap confidence intervals

- **Status:** accepted (M1); **for the maintainer**: points 1, 4 and 6 fill gaps in SPEC §3.5
  (CLAUDE.md: metric definitions and aggregation are ask-first), and "Open question" below
- **Date:** 2026-11-30
- **Code:** `src/docularity/scoring/bootstrap.py`, `tests/scoring/test_bootstrap.py`

## Context

SPEC §3.5: "Pairwise engine differences come with paired bootstrap 95% CIs: resample documents,
10,000 resamples, fixed seed". SPEC §3.9 asks for "all metrics with CIs" in the per-engine table
and a pairwise difference table with CIs. The SPEC does not say which bootstrap interval, how the
resamples are drawn, or what is paired with what. The intervals appear in the report, and the
report must regenerate byte for byte (V9), so the procedure has to be a definition that any
reimplementation can reproduce exactly, not a library call.

## Decision

1. **Unit and statistic.** The document is resampled. For one engine, one metric and one group of
   documents, the statistic is the mean of the document scores over the documents the metric
   applies to (ADR 0007), in manifest order. With repetitions, a document score is already the
   mean over its repetitions; repetitions are not resampled.
2. **Index stream.** `B = 10,000` resamples, seed `20260101`. For a mean over `n` documents, the
   stream `Rng.from_labels("docularity-bootstrap", seed, n)` (ADR 0003's SplitMix64) is consumed by
   `below(n)`: `n` positions for resample 0, then `n` for resample 1, and so on. Positions are
   drawn uniformly with replacement; `below` uses rejection sampling, so there is no modulo bias.
3. **Pairing.** The stream depends on `(seed, n)` only. Every engine and every metric averaged over
   the same number of documents is resampled with the same draws. For two engines `a` and `b`
   scored on the same documents (guaranteed, because applicability depends on the ground truth
   alone), the statistic of a resample is `mean(a resampled) - mean(b resampled)` with the same
   positions, and the reported difference is `fsum(a)/n - fsum(b)/n`. A document that is hard for
   both engines then moves both means together and cancels, instead of widening the interval.
   Unequal lengths are an error.
4. **Interval: the percentile method.** With the `B` statistics sorted and `alpha = 1 - 0.95`:
   `low = sorted[floor(B * alpha / 2)]`, `high = sorted[ceil(B * (1 - alpha / 2)) - 1]`, that is
   `sorted[250]` and `sorted[9749]`, with 250 sorted positions outside on each side (with ties,
   some of those statistics equal a bound, so fewer lie strictly outside). Bounds are observed
   statistics and are never interpolated. The positions are computed in exact rational arithmetic
   on the confidence as written (in binary floating point `40 * (1 - 0.9) / 2` is
   `1.9999999999999996`, one position off). The two positions add up to `B - 1`, so swapping the
   engines negates the interval exactly.
5. **Sums** use `math.fsum` (exactly rounded): a resample mean does not depend on the order of
   addition, and not on the build either (the builtin `sum` of floats is build-dependent since
   Python 3.12).
6. **Edges.** No documents (`n = 0`) is an error: the caller decides what "no applicable
   documents" means (ADR 0007 gives such a group no mean, so it gets no interval either). One
   document gives a zero-width interval at its score. Non-finite scores are refused.
7. **Caching.** The index lists are generated once per `(n, resamples, seed)` per process and
   shared. They are a pure function of those numbers, so the cache cannot change a result. Keys
   are type-checked first, because `2.0` and `True` would otherwise hit the entries of `2` and `1`.
8. **Versioning.** `BOOTSTRAP_VERSION = "1"`. It is bumped whenever any number the module returns
   for the same input would change: the stream, the statistic, the positions or the constants.

## Why not numpy

ADR 0001 already excludes it. For the bootstrap specifically: NumPy's random-number policy
(NEP 19) does not promise that `Generator` streams stay the same across releases, and vectorized
sums depend on SIMD width and pairwise-summation blocking. Either would make the report depend on
the installed numpy. Pure Python is fast enough. Measured on the development machine (Apple
silicon, Python 3.12, fresh process), with 200 documents, 6 engines, 4 metrics and 15 pairs:

| Step | Time |
|---|---|
| Index generation for `n = 200` (once per distinct `n`) | 1.0 s |
| 24 per-engine intervals | 0.9 s |
| 60 pairwise difference intervals | 4.6 s |
| **Everything SPEC §3.9 asks for** | **6.6 s** |
| Additionally per category (8 × 25 documents), intervals and all pairs | 8.2 s |

Each further distinct `n` (a metric that applies to fewer documents) costs about `n × 5 ms` of
generation. Memory: the index lists for `n = 200` take about 16 MB, and they are kept for the
process.

## What these intervals mean, and what they do not

- **Population.** They describe how a mean, or a difference of means, would vary if the documents
  were drawn again from the same distribution at the same corpus size. Here that is the
  generator's distribution with its category mix. They say nothing about real-world documents,
  other generators or other DOCX producers.
- **Engine nondeterminism is not covered.** Repetitions are averaged into the document score before
  resampling. Run-to-run variation enters only through those means, and for deterministic
  adapters (V11) there is none. An interval is not a statement about rerunning the same engine on
  the same corpus.
- **Monte Carlo error.** The endpoints are one realization of the bootstrap. A different seed moves
  them by about 2–3 % of the bootstrap standard error: measured on 200 uniform scores, 0.0004 to
  0.0005 on a mean whose interval is 0.075 wide. The fixed seed makes them reproducible, not more
  accurate, so a report should not print more than three decimals of an endpoint. For the same
  reason, permuting the documents consistently in both series leaves the mean unchanged but can
  move an endpoint: the same draws land on other documents (see the tests).
- **Small groups.** Percentile intervals undercover for small `n` and skewed statistics. With 25
  documents per category, read them as approximate. A zero-width interval (all scores equal, for
  example the `empty` baseline at 0) means that the sampled documents did not vary, not that the
  mean is certain.
- **Stratification is ignored.** The corpus has a fixed number of documents per category, but the
  overall interval resamples all documents together, so the category mix varies between
  resamples. When categories differ in difficulty, this makes the overall interval somewhat wider
  than a stratified bootstrap would.
- **Shared draws.** Groups with the same `n` (for example every category with 25 documents) use the
  same draws. Their Monte Carlo errors are correlated; each interval on its own is still a valid
  bootstrap.
- **Multiplicity.** 15 pairs × 4 metrics = 60 intervals, each at 95 %, without family-wise
  correction. By chance alone about three of them may miss the true difference. An interval that
  excludes 0 is not a ranking or a "winner" (SPEC §3.9).

## Open question (for the maintainer)

Should the overall interval resample within categories (stratified bootstrap) to match the
corpus design? Options: (a) keep plain resampling of documents, as SPEC §3.5 literally says; it is
somewhat conservative. (b) Stratify by category for the overall and pairwise intervals; this is
tighter and matches the design, but is a different definition (version bump) and departs from the
SPEC wording. Recommendation: (a) for slice 1, revisit with real-world corpora, where categories
are not fixed by design.

## Alternatives considered

- *BCa intervals* (bias-corrected and accelerated). Better coverage for skewed statistics, but they
  need a jackknife and a normal quantile function, so there are more parts to pin. They could
  replace the percentile method later, under a version bump.
- *Basic (reverse-percentile), studentized, or normal-approximation intervals.* The normal
  approximation can leave [0, 1]. The studentized interval needs a nested bootstrap or a variance
  formula per resample.
- *Interpolated quantiles.* Their endpoints are no resample's statistic, and there are many
  conventions (Hyndman and Fan list nine). The order-statistic positions above are unambiguous.
- *Independent streams per engine, or a stream keyed by engine, metric or category.* This would
  break the pairing.
- *A stream keyed by `(seed, n, B)`.* There is no benefit, and fewer resamples would no longer be a
  prefix of more.
- *Several positions from one 64-bit draw.* Faster, but harder to state and to reimplement.
  `below(n)` per position is the obvious definition.
- *Caching per-engine resample means across pairs.* This would cut the pairwise step about
  fivefold, but it needs a cache keyed by exact float bits, and the measured time is already well
  within budget.

## References (definitions only)

- B. Efron, "Bootstrap methods: another look at the jackknife", *Annals of Statistics* 7(1), 1979.
- B. Efron and R. J. Tibshirani, *An Introduction to the Bootstrap*, Chapman & Hall, 1993:
  ch. 13 (percentile intervals), ch. 14 (BCa).
- P. Koehn, "Statistical significance tests for machine translation evaluation", EMNLP 2004
  (paired bootstrap resampling of two systems on the same test items).
- R. J. Hyndman and Y. Fan, "Sample quantiles in statistical packages", *The American
  Statistician* 50(4), 1996.
- NumPy Enhancement Proposal 19, "Random number generator policy".
