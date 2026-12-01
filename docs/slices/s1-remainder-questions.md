# S1 remainder: questions for the maintainer

Every question raised while implementing `docs/slices/s1-remainder.md`, in one place, to be
gone through one by one. Numbering continues from the checkpoint notes (`docs/checkpoints/M1.md`
and `M2.md` end at Q62).

- **How to use it:** write the decision on the question's `Decision` line. A question is closed
  when that line is filled and the change, if any, is merged.
- **Kept up to date by** the orchestrating agent: a new question is added here when it is raised,
  not at the end of the slice.
- **Last updated:** 2026-12-01, with WP4a, WP4b and WP7 merged, WP6 and WP1 built and waiting.

## Overview

| # | From | Question | State | Blocks |
|---|---|---|---|---|
| Q63 | WP6 | What an adapter's build may see | **open, blocking** | Merging WP6; the corpus freeze |
| Q64 | WP1 | 148 values score lower than with scorers 1.1.0 | **open, blocking** | Merging WP1; then WP2 and WP3 |
| Q65 | WP1 | Markers inside a sanctioned copy and the marker budget | open, not applied | Nothing yet; wanted before WP2 ends |
| Q66 | baseline | Two version tests are red until the code implements 0.2 | applied as recommended | — |
| Q67 | WP6 | The `source` label while there is no remote | applied as recommended | — |
| Q68 | WP6 | Always building without the layer cache | applied as recommended | — |
| Q69 | WP4b | The LibreOffice half of the corpus depends on the machine's architecture | applied as recommended | — |
| Q70 | WP4b | LibreOffice headings carry outline numbering | applied as recommended | — |
| Q71 | WP7 | Every Eval Ever: publisher and evaluator relationship | applied as recommended | — |
| Q72 | WP7 | Every Eval Ever: the engine's developer in the model id | applied as recommended | — |
| Q73 | WP7 | Every Eval Ever: baselines in the export | applied as recommended | — |
| Q74 | WP7 | Every Eval Ever: the corpus has no name | applied as recommended | — |
| Q75 | WP7 | Every Eval Ever: the oracle row | applied as recommended | Decided with WP5 |

"Applied as recommended" means the recommended option is what the code does today, and that it
changes no schema, contract, metric definition or verify check. It stays open until decided.

## Blocking

### Q63. What an adapter's build may see (adapter contract)

- **From:** WP6, ADR 0026 §2 and "Open points for the maintainer" (on branch `s1-wp6`).
- **Question:** to make image digests reproducible, the build now runs from a staged copy of the
  adapter directory that leaves out `adapter.yaml`, `README.md` and `tests/`. A Dockerfile can no
  longer `COPY` those. No current adapter does. SPEC §3.3 lists what an adapter directory holds
  but not what its build sees, so this narrows the contract.
- **Options:**
  - (a) Keep the rule, and name it in SPEC §3.3 at its next revision.
  - (b) Leave out only `adapter.yaml`. Every README or test edit then changes the image digest
    and breaks the pin.
- **Field practice:** build contexts are routinely narrowed with ignore files; no benchmark
  convention on this.
- **Recommendation:** (a).
- **Applied now:** (a), on the unmerged branch.
- **Decision:**

### Q64. 148 values score lower than with scorers 1.1.0

- **From:** WP1, the regression comparison (`tests/scoring/compare_scorer_versions.py` on
  `m1-scorer-rework-2`); spec WP1, evidence line 2.
- **Question:** the spec asks that "no case scores lower than it does with 1.1.0". Over 6,348
  cases, 148 values do. All 148 are inherited from the already reviewed 1.2.0 (`e332ef3`); the
  Q58 and Q59 work lowers nothing.
  - Group A, 6 values: deliberate fixes of confirmed second-review findings, where 1.1.0 gave
    1.0 to an output it should not have (hidden content read as visible, a split marker
    element).
  - Group B, 142 values, all `text_f1`: defective outputs (a block dropped, foreign text
    appended). In the cases traced, 1.1.0 let a footnote marker stand in for a missing token.
    Median drop 0.009, largest 0.774 → 0.643.
- **Options:**
  - (a) Accept them, and read the evidence line as "no faithful output scores lower than with
    1.1.0".
  - (b) Bring back 1.1.0's search over readings, and with it the leniency the second review
    rejected.
- **Field practice:** none; internal.
- **Recommendation:** (a).
- **Applied now:** nothing is merged.
- **Decision:**

## Open, not applied

### Q65. Markers inside a sanctioned copy and the marker budget (metric definition)

- **From:** WP1.
- **Question:** a marker set apart inside a repeated merged-cell value counts against the
  existing budget of three markers per footnote, as in 1.1.0 and 1.2.0. A value spanning three
  rows, written with its marker in every cell, is four marker elements, and the fourth costs
  precision. Policy §4.1 sanctions the duplicated form, so such an output arguably deserves 1.0.
- **Options:**
  - (a) Keep the budget as it is.
  - (b) Markers inside absorbed surplus copies are free.
- **Field practice:** GriTS and RD-TableBench repeat a span's value into every covered cell;
  OmniParseBench treats markers as free; no benchmark has a marker budget.
- **Recommendation:** (b), built in WP2. To be confirmed against the reviewers' findings.
- **Applied now:** (a), unchanged behaviour.
- **Decision:**

## Applied as recommended

### Q66. Two version tests are red until the code implements 0.2

- **From:** the baseline check at the start of this work.
- **Question:** the documents were bumped to policy 0.2 and SPEC v0.2 in `d8dbfd5`, while
  `versions.py` still says 0.1 for both. `tests/test_versions.py` compares them, so two tests
  have failed since then. "Green on every commit" cannot hold literally until the code catches
  up: the policy version with WP2, the spec version when the rest of the slice lands.
- **Options:**
  - (a) Leave them red, and treat "everything passes except exactly these two" as green.
  - (b) Mark them as strict expected failures, so the suite reports green and turns red the
    moment a constant is bumped.
  - (c) Bump the constants now. Rejected: receipts would claim a version the code does not
    implement.
- **Recommendation:** (a).
- **Applied now:** (a).
- **Decision:**

### Q67. The `source` label while there is no remote

- **From:** WP6, ADR 0026 §6.
- **Question:** the OCI `source` label names where an image's source can be found. The
  repository has no remote.
- **Options:** (a) leave the label out until `[project.urls] Source` exists in `pyproject.toml`;
  (b) write an empty value.
- **Field practice:** the OCI annotation spec allows both; registries read the key once images
  are pushed.
- **Recommendation:** (a).
- **Applied now:** (a), on the unmerged branch.
- **Decision:**

### Q68. Always building without the layer cache

- **From:** WP6, ADR 0026 §1.
- **Question:** a cached build produced a different digest (a copied file keeps its time, and
  the cache key ignores it), so `docularity adapter build` always builds without the cache. A
  docling build then takes about 3.5 minutes and downloads about 1.5 GB.
- **Options:** (a) keep it; (b) add a cached development build that is never pinned.
- **Recommendation:** (a) for slice 1, since builds are rare.
- **Applied now:** (a), on the unmerged branch.
- **Decision:**

### Q69. The LibreOffice half of the corpus depends on the machine's architecture

- **From:** WP4b, ADR 0025 "Questions for the maintainer".
- **Question:** the producer image digest differs between arm64 and amd64, and LibreOffice
  writes the platform into `docProps/app.xml`, so the LibreOffice documents differ between
  architectures. The python-docx half is the same everywhere.
- **Options:**
  - (a) Accept it for S1 and disclose it with the local image pins, as for adapters.
  - (b) Replace the platform token during repacking.
  - (c) Build and run the image for one platform only.
- **Field practice:** publish images and pin them by registry digest (ADR 0022, C3).
- **Recommendation:** (a) now; (b) plus a multi-platform image pinned by its index digest when
  images are published.
- **Applied now:** (a).
- **Decision:**

### Q70. LibreOffice headings carry outline numbering

- **From:** WP4b, ADR 0025 "Questions for the maintainer".
- **Question:** LibreOffice writes every DOCX heading with its outline numbering (format
  "none", no visible label). An engine that treats any numbered paragraph as a list item could
  misread headings. The fidelity check accepts it, because nothing visible differs.
- **Options:**
  - (a) Keep it: it is the real-world difference a second producer is meant to expose.
  - (b) Avoid it with non-built-in heading styles, which also hides the headings from readers
    that look for "heading N".
- **Recommendation:** (a), named in the report's breakdown by producer (WP5).
- **Applied now:** (a).
- **Decision:**

### Q71 to Q75. Every Eval Ever export

All five are written out with options and field practice in ADR 0027, "Questions for the
maintainer", which also says where each choice lives in `src/docularity/export/eee.py` and what
a change touches. They are meant to be decided with the S2 spec.

| # | ADR 0027 | Question | Applied now | Alternative | Decision |
|---|---|---|---|---|---|
| Q71 | 1 | Publisher and evaluator relationship, both required by the schema | `unknown` / `other` | Export-time options in S2; or fields in the run spec or receipt (a schema change) | |
| Q72 | 2 | The engine's developer in the model id | `<adapter>/<adapter>-<version>` | A `developer` field in `adapter.yaml` (a contract change); or their registry (network) | |
| Q73 | 3 | Baselines in the export | Exported, marked `role: baseline` | Leave them out | |
| Q74 | 4 | The corpus has no name | `docularity-corpus` plus the manifest hash | `name` and `version` in the manifest (a schema change) | |
| Q75 | 5 | The oracle row | Not exported | Export it as an evaluation | |

## Being assessed, not yet questions

These come from the independent review of WP1 and get a number once the full reports are read
and each is sorted into "scorer defect to fix", "reviewer's mistake" or "question".

- `heading_f1`: 99 of 100 reviewer cases met. One disagreement: a run of more than three
  superscript digits is cut into marker-sized pieces, so `Report¹²³⁴` scores 1.0 where the
  reviewer derives 0.
- `table_cell_f1`: 92 of 93 met. One disagreement: a ground-truth table that holds only a
  footnote reference, written with the note inline, costs precision although policy §2 accepts
  inline notes.
- `teds`: 105 of 110 met. Five failing cases in at least three groups: an inline note in a
  merged cell that holds only a reference; a marker in a column of its own; a table of
  references only, written with the notes inline.
- `text_f1`: review still running.

## Decided during this work

For the record; none of these is open.

| Date | Decision |
|---|---|
| 2026-12-01 | WP3 stays one package and starts after WP1 is merged (not split). |
| 2026-12-01 | `docker builder prune` (build cache only) is allowed when disk space gets tight. Volumes stay off limits. |
| 2026-12-01 | `.claude/agents/*.md` is committed, for now. |
