# S1 remainder: from settled decisions to a verified golden run

- **Status:** draft for the maintainer's approval. Nothing here is implemented yet.
- **Date:** 2026-12-01
- **Starts from:** commit `d8dbfd5` on `m1-contract-proven`, with SPEC v0.2, policy 0.2 and ADR 0022.
- **Ends with:** ROADMAP S1's exit criteria met, and the M1 and M2 checkpoints closed together.

## 1. What this slice proves

| Claim (ROADMAP §1) | Evidence this slice produces |
|---|---|
| C1. Any engine can be added without touching the core | All four engine adapters built only under `adapters/`; conformance suite 10/10 on rebuilt images; V12 passes on the final code |
| C2. Runs are complete and failures are counted | V3 and V4 on the real run, with the new status `unscorable` counted |
| C3. Results are reproducible from receipts | Two runs of the same run spec: identical attempts for the deterministic adapters and a byte-identical report (V9, V11). A golden run committed. |
| C4. Scorers are validated, not trusted | Fixtures written by the implementer and by an independent reviewer for every metric, including the two new ones; property tests; baselines and the oracle inside their bounds (V5, V6) |

What this slice does *not* claim: comparability with the field. That is C5, in S1.5. The report
says so under known limitations.

## 2. Starting point

| Part | State on `d8dbfd5` |
|---|---|
| Scorers | 1.1.0 on this branch. 1.2.0, which fixes 12 confirmed findings, is reviewed and waits on `m1-scorer-rework-2`, blocked on Q58 and Q59, now decided. |
| Policy in code | 0.1. Policy 0.2 is not implemented. |
| Metrics | `text_f1` (includes headers, footers and footnotes), `heading_f1`, `table_cell_f1`, `teds` |
| Corpus | 8 categories, python-docx only, 200 documents, generator 0.2.0, not frozen. Eight review findings open (ADR 0021). |
| Adapters | Six, all 10/10 at `7eb44aa`. Base images pinned by digest; image digests are local builds. |
| Verify | V1 to V12 with mutation tests; a synthetic run passes all twelve |
| Runs | None with the current code. There is no git remote. |
| Tests | 4,341 passed without Docker, plus ruff and pyright clean, on `52c93c7` |

## 3. Work packages

They are listed in dependency order. Packages on the same line of the graph in §3.12 can run
in parallel, each in its own git worktree, and are integrated by the orchestrator.

### WP1. Scorers 1.2.0, finished and merged

- **What:**
  - Q59 (a): find whole occurrences of every repeatable text on all readings of the output before the remaining words are read.
  - Q58 (c): set the outer marker-shaped element apart as a whole or keep it; if it is kept, judge its inner elements on their own.
  - Build both on `m1-scorer-rework-2`, then merge it into this line.
- **Evidence:**
  - The reviewer's 0.909 and 0.889 cases score 1.0.
  - No case scores lower than it does with 1.1.0 (a regression comparison over every fixture and the property tests).
  - Independent review by `scorer-reviewer`.
  - The merged state is green.

### WP2. Policy 0.2 in the scorers

- **What:**
  - Normalization §5: remove default-ignorable code points, and map U+2010 to U+2015 and U+2212 to `-`.
  - Typed list labels at the start of an item are free. The label shape is defined in one versioned place, and it also applies to a list inside a table cell.
  - Body and furniture apart (policy §2.1): `text_f1` becomes body-only. New `region_recall` and `footnote_recall`. One output occurrence serves one requirement only (A6). How output text is allocated is decision **D1**.
  - `teds` → `teds_policy`, in code, fixtures, reports and receipts.
  - Tables that share no content stay unpaired (B3), for both table metrics.
- **Versions:** normalizer, tokenizer, `text_f1`, both table metrics (pairing) and `teds_policy` are bumped. The two new metrics start at 1.0.0.
- **Evidence:**
  - Implementer fixtures and independent reviewer fixtures for every changed and new metric.
  - The property tests of SPEC §3.6 for the new metrics.
  - The reference rendering scores 1.0 on all six metrics.

### WP3. Contract, runner and statuses

- **What:**
  - **Output limits.** One versioned module and a section in the adapter documentation publish the limits on result size, nesting and table size. They are the existing constants in `scoring/grid.py` and `scoring/html_dom.py`, unchanged in value.
  - **`unscorable`.** It is assigned by `docularity score` and recorded in the score record; the attempt record stays as the runner wrote it. It scores 0 and stays in every denominator. The report gives it its own rate column, next to the failure rate (**D8**).
  - **No retries.** The statement goes into the contract documentation. A test shows that the runner never runs one attempt identity twice except by an explicit re-run.
  - **Strict run spec** (Q35).
- **Evidence:**
  - V4 recomputes with `unscorable`.
  - A new mutation test: a run that drops an unscorable attempt fails V4.
  - A strict-parsing test: `"1"` for an integer is refused.

### WP4. Corpus: repair, second producer, freeze

- **What:**
  - **Repair the ADR 0021 findings** (generator content, the agent's own decision under CLAUDE.md):
    - Item 1: enlarge the vocabulary pools, deal them per document, and add a test that caps repetition per document.
    - Item 2: topic fit.
    - Item 3: replace the near-real names with invented ones.
    - Item 4 (Q57): narrow the emoji tag to pictographs.
    - Item 5: keep footnote references after digits as deliberate stress, but cap them and give them their own tag.
    - Item 6: place mid-sentence references after a term.
    - Item 7: guard `table_section` against running out of headings.
    - Item 8: repair the `tables-merged` test.
  - **LibreOffice producer** in a pinned container (decisions **D5** and **D6**):
    - Every tree is rendered by both producers: 200 trees, 400 documents, each tagged `producer:<name>`.
    - Packages are repacked deterministically, including the timestamps and revision ids the writer adds.
    - A fidelity check reads every LibreOffice document back with the independent test reader and refuses any document that does not hold its tree's content.
  - **Version bumps:** the generator goes to 0.3.0, and both producer versions are recorded.
  - **Freeze:** `corpus validate` passes. The manifest hash is pinned in the S1 run spec. From then on, any change to a tree is a new generator version and a new run.
- **Evidence:**
  - `corpus validate` regenerates all 400 documents byte for byte.
  - The fidelity check passes on all 200 LibreOffice documents.
  - The repetition cap test passes.
  - V1 and V10 pass, with V10 re-rendering through the LibreOffice container.

### WP5. Oracle, statistics and report

- **What:**
  - **Oracle row** (**D3**). Every document's reference rendering is scored as a row of its own, named `oracle`, shown next to the baselines.
  - **Bootstrap over trees** (**D4**): the two renderings of a tree are resampled together.
  - **Report:**
    - a breakdown by producer next to the one by category;
    - the `unscorable` rate;
    - the oracle row;
    - the known limitations updated: no field-standard metrics yet, local image pins, one language pair, generated documents only.
- **Evidence:**
  - The oracle scores 1.0 on every applicable metric.
  - V6 checks it (**D3**).
  - The report regenerates byte for byte (V9).

### WP6. Reproducible adapter builds

- **What:**
  - Builds set `SOURCE_DATE_EPOCH` and turn the default provenance attestation off.
  - Base images stay pinned by digest, and every package install is locked.
  - OCI annotations go on every image: `licenses` (SPDX), `source`, `revision`, `base.digest`.
  - A rebuild of an unchanged adapter must give the same image digest on the same machine.
  - Images are published at launch (ADR 0022 C3), not in this slice.
- **Evidence:**
  - Two consecutive builds of each adapter give equal digests.
  - Conformance 10/10 for all six adapters on the rebuilt images.
  - Each engine's license is recorded in `adapter.yaml` and in the image.

### WP7. Per-instance records in Every Eval Ever form

- **What:**
  - A documented mapping from attempt and score records to Every Eval Ever's per-sample JSONL and aggregate record, which includes failed and unscorable attempts.
  - An exporter, run as `docularity export eee <run_dir>`.
  - The schema version pinned.
  - Representing failures has no field convention (the research flagged it as an upstream gap), so the mapping states its choice. Whether to raise it upstream is left to S2.
- **Evidence:** the exported records of the S1 run validate against the pinned schema (**D10**).

### WP8. The S1 run and its repetition

- **What:**
  - A run spec for 400 documents × (four engines + two baselines), with the default timeout, one repetition and all six metrics.
  - Run from a clean commit, then `score`, `report`, `verify`.
  - Then the same run spec once more.
- **Evidence:**
  - `verify` passes on both runs, V1 to V12.
  - The deterministic adapters give identical `output_sha256` across the two runs.
  - Re-scoring and re-reporting the first run gives a byte-identical report.

### WP9. The golden run

- **What:**
  - The S1 run's small files under `golden/s1/`: `run.yaml`, `run.json`, `receipt.json`, `attempts.jsonl`, `evidence.jsonl`, `scores.jsonl`, `report.json`, `report.md`, `verify.json`.
  - The engine outputs as one deterministic archive whose sha256 is committed next to them. Where the archive lives is decision **D7**.
  - A test re-scores the archived outputs and re-reports. It must reproduce the committed scores and report byte for byte, and it may change only with a scorer, policy or contract version bump.
- **Evidence:** the golden test passes. It refuses an archive whose hash differs.

### WP10. Integrity audit

- **What:** an `integrity-auditor` pass over the whole slice, aimed especially at the new parts: the body and furniture allocation, `unscorable`, the oracle, the second producer and the golden test.
- **Evidence:** every bypass it constructs becomes a mutation test plus a fix (CLAUDE.md), and the run is then repeated if the fix touches scoring or verify.

### WP11. Definition of done and README

- **What:** CLAUDE.md's definition of done checked point by point, with evidence; the README rewritten without claims the claims list does not back; the M1 and M2 checkpoint notes closed.
- **Evidence:** the checkpoint summary CLAUDE.md asks for: what was built, `pytest`, `verify`, the report, deviations, the ADRs and open questions.

### 3.12 Order

```
WP1 ──► WP2 ──┬──► WP5 ──┐
WP3 ──────────┤          │
WP4 ──────────┘          ├──► WP8 ──► WP9 ──► WP10 ──► WP11
WP6 ─────────────────────┤
WP7 ─────────────────────┘
```

- **Run in parallel from the start:** WP1, WP3, WP4, WP6 and WP7. They touch different files.
- **WP2 waits on WP1**, because both change the scorers.
- **WP5 waits on WP2 and WP4.**
- **Parallel builders:** WP4's two halves (repair and producer) and WP6 suit one builder each.
- **Independent review:** each scorer package gets its own `scorer-reviewer`.

## 4. Changes to integrity checks

These change `verify`, which is ask-first. They are listed here for approval as part of this spec.

| Check | Change | Why |
|---|---|---|
| V4 | Counts `unscorable` as a scored 0 in every denominator | B4 |
| V5 | Covers the two new metrics and the renamed `teds_policy` | Fixtures exist for every scorer in the receipt |
| V6 | Adds the oracle row (≥ 0.99 on every applicable metric) and `raw-text`'s bounds on the new metrics (**D2**) | ADR 0022 D1; SPEC §3.7 |
| V10 | Re-renders LibreOffice documents through the pinned producer container. The producer's image digest must equal the one recorded (**D6**). | The provenance of the second producer |

No check is removed or relaxed.

## 5. Out of scope

- Standard TEDS, TEDS-S, GriTS and NED (S1.5).
- Publishing images (at launch).
- A power statement, score correlations, a canary, a multiplicity policy and comparability versioning (ADR 0022, recorded for later).
- Reading order, heading order, list nesting, formatting.
- Any change to engine configurations.
- Every Eval Ever export beyond validation (S2).
- ROADMAP §5.

## 6. Decisions for the maintainer

Each one is ask-first under CLAUDE.md and comes with a recommendation. Where the field has
practice, it is cited from ADR 0022's research.

- **D1. Which output text counts for the body, a header or footer, or a footnote.**
  - **Background:** a word in the output can match the body, a header or footer, or a footnote. The policy says one occurrence serves one requirement only.
  - **Options:**
    - (a) *Recommended.* Find whole occurrences of every header, footer and footnote text first, using the repeated-text matching scorer 1.2.0 already does. Allocate them to `region_recall` and `footnote_recall`, and remove them from the output. `text_f1` then reads what is left against the body. A header text found nowhere in full gets partial `region_recall` from leftover words only after the body has taken what it needs. This credits a header only where it was reproduced as a unit, and it keeps the body score independent of whether an engine writes headers.
    - (b) Pool all words and split matches in proportion to demand. This is simpler, but a body word can then pay for a missing header.
    - (c) Score each of the three against the whole output independently. This breaks A6: a running title in the body would satisfy the header.
- **D2. `raw-text`'s bounds on the new metrics.**
  - **Background:** `raw-text` writes headers, footers and footnotes as plain lines.
  - **Options:**
    - (a) *Recommended.* At least 0.9 on both, like `text_f1`. If it falls below, the allocation of D1 is suspect.
    - (b) No bound.
- **D3. The oracle.**
  - **Background:** an adapter only receives the DOCX, so an oracle adapter would need the ground truth handed to it, which the contract forbids.
  - **Options:**
    - (a) *Recommended.* A row computed by `score` from the reference rendering. It is not an adapter and never enters `attempts.jsonl`. V6 requires ≥ 0.99 on every applicable metric. Below 1.0 is allowed only for documented floating-point summation, and the expected value is 1.0.
    - (b) An adapter given the ground truth through a separate mount, which is an exception to the contract.
- **D4. The bootstrap unit.**
  - **Background:** the two renderings of a tree are not independent samples. Resampling documents would narrow the intervals falsely (Miller 2024: clustered standard errors).
  - **Options:**
    - (a) *Recommended.* Resample trees, each carrying both renderings. The overall mean stays the mean over documents, which equals the mean over trees of the mean of their two renderings.
    - (b) Resample documents and state the dependence as a limitation.
- **D5. How LibreOffice produces a document.**
  - **Options:**
    - (a) *Recommended.* Convert the python-docx document with LibreOffice (open, then save as DOCX). LibreOffice writes the whole package with its own writer, and the fidelity check refuses any document whose content it changed. This is cheap, and it is real second software.
    - (b) Write an ODT from the tree with a new writer of ours, then convert it. That is a third writer to maintain.
    - (c) Convert from HTML. LibreOffice imports headers, footers and footnotes from HTML poorly.
- **D6. How the producer's identity is recorded.**
  - **Options:**
    - (a) *Recommended.* `producer_version` holds the LibreOffice version and the container's image digest (`7.6.4+sha256:…`). No change to the manifest schema.
    - (b) A new manifest field for the producer image, as `manifest.v2.json`.
- **D7. Where the archive of golden outputs lives.**
  - **Background:** ADR 0022 chose "outside git, pinned by hash", meaning a release asset. The repository has no remote yet.
  - **Options:**
    - (a) *Recommended for now.* The archive is kept locally in a git-ignored path. Its hash is committed, and the golden test is skipped with a stated reason when the archive is absent. It becomes a release asset once the repository has a remote, which is an outward-facing step for the maintainer.
    - (b) Create a private GitHub repository now and attach the archive as a release asset.
    - (c) Commit the archive. It is a few MB compressed, but against ADR 0022's choice.
- **D8. `unscorable` in the report.**
  - **Options:**
    - (a) *Recommended.* A column of its own, next to the failure rate. Both count as scored 0.
    - (b) Folded into the failure rate.
- **D9. Branches.**
  - **Background:** CLAUDE.md asks for a branch per milestone, and `main` holds only the spec.
  - **Options:**
    - (a) *Recommended.* Branch `s1` from `m1-contract-proven` for this slice. At S1 exit, after the checkpoint review, merge the stack into `main` with a merge commit (no force push).
    - (b) Keep working on `m1-contract-proven`.
- **D10. The Every Eval Ever schema.**
  - **Options:**
    - (a) *Recommended.* Vendor the pinned schema files into `schemas/external/` if their license allows it (to be checked). Otherwise fetch them in a test with a hash check, which is network access at test time and needs approval.
    - (b) Validate by hand, without a test.
- **D11. Closing M1.**
  - **Background:** M1's checkpoint needs a run with the final scorers.
  - **Options:**
    - (a) *Recommended.* Close M1 and M2 together at the end of this slice with the S1 run. A separate M1 run would only be repeated a few days later.
    - (b) Repeat the M1 run (25 prose documents, two engines, two baselines) after WP2 and close M1 then.

## 7. Exit criteria

S1 is done when all of these exist:

1. Scorers with policy 0.2 merged, every fixture passing, implementer and reviewer fixtures alike, and the property tests passing.
2. The corpus: 200 trees and 400 documents, frozen, validated, with its hash pinned.
3. The six adapters rebuilt reproducibly, each passing conformance 10/10.
4. The S1 run and its repetition, both passing `verify` V1 to V12, with identical attempts for the deterministic adapters and a byte-identical report.
5. The oracle at 1.0, and the baselines inside their bounds.
6. The golden run committed, and the golden test passing.
7. The integrity audit, with no unresolved bypass.
8. Every Eval Ever records validating against the pinned schema.
9. CLAUDE.md's definition of done checked point by point, the README updated, the checkpoint posted.
10. `ruff`, `pyright --strict` and `pytest` green on every commit.

## 8. Risks

- **LibreOffice may not convert some trees faithfully** (merged cells, footnotes, header slots). The fidelity check refuses such documents rather than letting them through. If more than a handful are refused, the maintainer decides between fixing the route and accepting a smaller second half. Documents are never dropped silently.
- **The allocation in D1 is new scoring logic in the area where the last two reviews found most problems.** It gets its own adversarial review before WP5 starts.
- **Run time doubles with 400 documents.** The time per document of the slowest engine has not been measured on the full corpus yet. WP8 measures it first on a sample, and the run is planned as a background job.
- **Disk space is tight on the development machine.** Rebuilt images and two full runs need checking before each step.
