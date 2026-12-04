# 0035 — The slice-1 integrity audit: findings and what changed (WP10)

- **Status:** accepted for S1. Every finding is fixed, decided by the maintainer, or recorded
  as a limit. Confirmed at the review of the S1 checkpoint (2026-12-04): the deferrals of Q125
  and Q126, Q128 (c), Q129 (b), and the two places where a check was built stricter than the
  decision's wording (findings 6 and 10), which SPEC §3.8 now states.
- **Date:** 2026-12-04
- **Spec:** `docs/slices/s1-remainder.md`, WP10 and exit criterion 7; CLAUDE.md, "Integrity red
  team"; questions Q104 (d), Q114, Q121 to Q129 in `docs/slices/s1-remainder-questions.md`
- **Code:** `src/docularity/report/markdown.py`, `report/limitations.py`;
  `runner/execute.py`, `runner/layout.py`; `corpus/validate.py`, `corpus/generator.py`,
  `corpus/producers/`; `adapters/build.py`; `verify/context.py`; `verify/checks/`
  (`v03_attempts.py`, `v04_denominators.py`, `v06_baselines.py`, `v10_provenance.py`,
  `v11_determinism.py`); `scoring/allocation.py` (ADR 0034)
- **Tests:** `tests/report/test_markdown_text.py`; `tests/mutation/`
  (`test_v03_attempt_completeness.py`, `test_v04_denominator_integrity.py`,
  `test_v06_baselines.py`, `test_v10_corpus.py`, `test_v10_libreoffice.py`,
  `test_v10_provenance.py`, `test_v11_determinism.py`); `tests/corpus/test_validate.py`;
  `tests/scoring/test_allocation_speed.py`
- **Builds on:** ADR 0019 (the M1 audit), ADR 0020 (V1, V2, V5 to V12), ADR 0026 (reproducible
  image builds), ADR 0029 (stale pins, `unscorable`), ADR 0031 (oracle, report), ADR 0033 (the
  golden run), ADR 0034 (allocation speed)

## Context

CLAUDE.md asks for an integrity red team at the end of M1 and M2: every run it constructs that
violates a principle but passes `verify` becomes a mutation test plus a fix. The M1 audit is ADR
0019. This is the audit at the end of slice 1.

The `integrity-auditor` worked on `s1` at `97301fb`, the commit at which both S1 runs had passed
all twelve checks. It used no Docker and changed nothing in the repository. Each finding came
with a script that builds the run and shows the result of `verify`; a control script builds a
healthy run that passes all twelve checks. The orchestrator re-ran the control and findings 1 to
3. A fork of the auditor attacked the body-and-furniture allocation (ADR 0028) on its own. A
second pass went over the golden run of WP9 before it was merged.

Who decides followed the working agreement. A defect in code that already claimed to cover the
case was fixed with a mutation test. Whatever adds a check, changes what a check covers or
changes a schema went to the maintainer as a question with options, a field-practice check and
a recommendation.

## Findings and decisions

Twelve findings, in the auditor's order: by how much each could distort a published result.

1. **A corpus put together tree by tree passes** (not covered by any check). V1 and V10 judged
   every manifest entry by itself. A manifest whose trees came from seeds 1 to 8, each chosen
   because an engine converts it, passed all twelve checks; in the auditor's example the
   engine's failure rate fell from 0.625 to 0 with no file forged.
   *Decision (Q122, (a)).* V10 requires the manifest as a whole to be exactly what the generator
   writes for one seed, one size and its producers: one seed, the trees the generator plans,
   every tree rendered by every producer the manifest names, entries in the generator's order.
   `corpus validate` reports the same four problems (`corpus-seeds`, `corpus-trees`,
   `corpus-producers`, `corpus-order`). No schema changed, and both S1 runs pass unchanged.
   *What this does not show.* That the corpus is the published one. Seed, size, categories and
   producers stay the generator's choices; the run spec pins the manifest's hash, and a reader
   compares it with the published run spec. A corpus of real documents has no generator and
   needs its own provenance rule (S2).
   *Field practice.* A generated benchmark names its instances by a seed range, not one by one
   (Procgen's README: "'start_level' and 'num_levels' fully specify the set of possible
   levels").
2. **Forged Markdown in `report.md`** (defect). A free-text value of the receipt (the host's
   operating system, for one) holding line breaks, a table and an unclosed comment produced a
   report with a forged results table and "Known limitations: None", and V9 regenerated it byte
   for byte from the same receipt.
   *Fixed.* The renderer writes every value that comes from a run's files as text on one line
   that adds no structure. No check and no schema changed; the S1 report regenerates byte for
   byte. Whether V9 should also refuse such a receipt is Q129, kept as it is for now.
3. **V10 read the LibreOffice producer's pin from the working directory** (defect). Every other
   input of `verify` came from the harness's own checkout. A run directory given a planted
   `producers/libreoffice/producer.yaml`, and verified from inside it, passed with a corpus
   written by another image.
   *Fixed.* V10 reads the pin from the harness's checkout, never from the working directory or
   `DOCULARITY_ROOT`. Mutation tests cover both.
4. **Scoring time had no bound on some outputs inside every published limit** (not a bypass:
   nothing passed wrongly; one output could hold up `score` and V4 for hours).
   *Fixed for the shapes found,* by exact speed-ups that change no score (ADR 0034, reviewed
   independently). A published limit on scoring work, beyond which an output is `unscorable`,
   is Q126: deferred, because it changes the adapter contract and nothing in slice 1 needs it.
5. **The better outcome of two executions, without editing a byte** (defect in the M1 fix). The
   run token of ADR 0019 was made from where and when a run started, so two executions in the
   same path at the same clock reading shared it, and whole attempts could be copied from one
   into the other.
   *Fixed.* The token is drawn at random when a run starts. V3 now refuses the auditor's run.
6. **A stale adapter pin** (not covered). An adapter's files edited after the run, or a run made
   on a stale pin with the runner's refusal patched out, passed.
   *Decision (Q104, (d2)).* V11, which already resolves every image, compares each image's
   revision label (the hash of the files it was built from, ADR 0026) with the adapter's files
   in the verifying checkout. No schema changed.
   *Built slightly stricter than the wording of (d2).* The option said the check "says nothing
   where the image cannot be resolved". As built, an image that cannot be resolved is a finding
   for every engine, also one declared nondeterministic, because a check here never passes for
   lack of an input (README, "A check never passes because something it needs is missing"). The
   S1 runs are not affected. Listed at the checkpoint for the maintainer.
   *What this does not show.* The label is metadata that whoever builds an image sets. The
   check stops the mistake and the cheap cheat, not someone who builds an image by hand.
   Rebuilding the image from its files and comparing digests is noted in the ROADMAP for the
   slice that publishes images.
7. **The harness commit in the receipt is never looked up** (not covered).
   *Decision (Q123, (c)): left, and recorded as a limit.* A forger names a commit that exists;
   a lookup catches only a typo and costs verification from a source archive.
8. **Bootstrap intervals depend on the order of the manifest's entries** (not covered). On the
   S1 run the upper bound of one paired difference lay between −0.0023 and +0.0007 over 150
   orders, against −0.0010 reported.
   *Closed by the decision on finding 1:* the order is now the generator's, and V10 requires it.
9. **An unscorable baseline attempt hides a bound violation** (not covered; Q114 of WP3,
   returned).
   *Decision (Q114, (b)).* V6 treats an unscorable attempt of a baseline as it treats a failed
   one: the bounds were not judged, and the run is refused.
10. **A defect in the report's own aggregation of the producer groups and the oracle row** (not
    covered; Q121 of WP5, returned). Edited numbers were caught, by V9 alone; a defect in the
    shared aggregation was not.
    *Decision (Q121, (a)).* V4 recomputes `by_producer` and the oracle's aggregates with its own
    aggregation, as it does for engines and categories. As built, V4 also fails when
    `oracle.jsonl` is missing, for the reason given under finding 6.
11. **A run with a config other than `default` passes** (not covered).
    *Decision (Q124, (b)): left, and recorded as a limit.* The config is shown in every row of
    the report and in the receipt.
12. **The Every Eval Ever export has no `verify` gate and leaves `unscorable` out of its failure
    rate.**
    *Deferred (Q125)* with the rest of the export mapping (Q71 to Q75) to S2, which owns it.

### The golden run (WP9)

Seven findings on the unmerged branch; details in ADR 0033.

| Finding | What was wrong | Outcome |
|---|---|---|
| G1 | A success relabelled as a failure in the golden files, with scores and report derived again, passed the golden test | fixed: the test runs `verify`'s Docker-free checks on the rebuilt run directory |
| G2 | The freeze trusted `verify.json` | fixed: the freeze runs the checks itself; a switch makes an absent archive a failure |
| G3 | The S1 golden run has no failed or unscorable attempt and one repetition | fixed: a second, small golden run with every outcome and two repetitions |
| G4 | Bounds and the report's wording have no version | Q128: a review rule for slice 1 |
| G5 | An archive swapped together with its hash and everything derived passes | limit, recorded in ADR 0033 |
| G6 | The archive reader needed five times the archive in memory | fixed |
| G7 | A dangling link at the archive's path counted as "absent" | fixed |

## What held

- **The oracle row.** A changed or stale `oracle.jsonl` fails V6 (compared byte for byte with a
  fresh computation). An oracle from other trees is not possible: it is computed from the
  ground truth of the pinned manifest.
- **Tree pairing.** Document ids must be the generator's (V10), and the renderings of one tree
  must share their ground truth.
- **The manifest alone.** Another producer or producer version in an entry fails V10.
- **An engine named `oracle`.** It fails V12, by the name lint.
- **Healthy runs pass all twelve checks:** the whole tree moved; the run directory alone moved;
  a run resumed after an infrastructure failure, with one and with four jobs; three repetitions;
  an engine whose every attempt failed; a nondeterministic engine whose repetitions differ;
  `verify` called from another working directory; a read-only run directory; both producers.
- **The allocation scorer.** Over 1,270 hostile outputs: values stay in [0, 1], no credit is
  given twice, an output without furniture gets no furniture credit, and no output makes a
  metric not applicable. Scoring gives the same result for every hash seed and order. 47 shapes
  built to crash it raised only the refusal at a published limit.
- **The golden archive reader.** Twelve crafted archives and 4,000 random byte flips were
  refused, or accepted only in the exact form.

## Limits accepted

`verify` checks a run directory against itself, its corpus and the harness that verifies. These
stay outside what it can show; each is in the S1 checkpoint.

- **A failure removed by deleting its records and resuming.** Every remaining record is
  genuine. Recorded since ADR 0008 and ADR 0019; confirmed again by the auditor.
- **The harness commit** in a receipt is what the runner said (Q123).
- **A config other than `default`** passes `verify` and is visible in the report (Q124).
- **An image's revision label can be set by whoever builds it** (finding 6).
- **That a corpus is the published one** is shown by its hash in the published run spec, not by
  `verify` (finding 1).
- **A golden archive swapped together with everything derived from it** (G5); the anchor is the
  git history.

## Alternatives

Each question lists its options in the questions log. The ones not taken, in short:

- **The report states seed and size** (Q122 (b)): a report schema change for something every
  manifest entry already states.
- **A new receipt field for the image's revision** (Q104 (d1)): checks the stale pin without
  Docker, at the price of a receipt schema change.
- **V9 looks the commit up** (Q123 (a), (b)): see finding 7.
- **V3 requires config `default`** (Q124 (a)): recommended by the orchestrator; the maintainer
  chose to leave it visible in the report.
- **The bootstrap sorts trees by key** (Q122 (c)): fixes the order without requiring the
  generator's manifest, and changes every interval slightly.

## Field practice

- Procgen README (https://github.com/openai/procgen, read 2026-12-04), for finding 1.
- npm `ci` and Cargo `--locked` treat a pin that no longer matches its source as an error (as
  under Q104), for finding 6.
- reproducible-builds.org, "Build path" (https://reproducible-builds.org/docs/build-path/, read
  2026-12-04), for the golden run's host paths (Q127): the frozen run is made from a clone at a
  neutral path.
- For finding 7, harnesses record the commit of the code that ran and do not verify it; for
  lm-evaluation-harness this was found only in third-party descriptions of its results file.
- For findings 9 and 10 none was found: baselines as scorer checks and the independent
  recomputation are this harness's own devices.
- No benchmark harness's code was read.
