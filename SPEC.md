# docularity — Specification

**docularity** — benchmark any document-processing engine on your documents or on any benchmark, with built-in quality assurance and standardization.

- License: MIT
- Status: v0.3, covering **slice 1** and **slice 1.5** (v0.3, 2026-12-05: the field-standard metrics, a direction for every metric, and the mean over reference tables; questions S15-Q2 to S15-Q8 and ADR 0037 to 0040. v0.2, 2026-12-01: the open questions settled in ADR 0022; clarified 2026-12-04 at the S1 checkpoint with sentences that state decisions already taken and change no behaviour, question Q107)
- Companion documents:
  - `docs/representation-policy.md` (owned by the maintainer, not by agents)
  - `docs/working-agreement.md` (the working agreement for agents)

---

## 1. Principles (non-negotiable)

1. **Engine-neutral.** The core never special-cases an engine. Every engine, including the maintainers' own, runs through the same adapter contract. No engine name appears in core code.
2. **Every attempt counts.** Crashes, timeouts, refusals and malformed output stay in every denominator and score each metric's worst value: 0, or 1 for a metric where lower is better. The failure rate is always reported.
3. **Ground truth has provenance and never comes from an engine.** The source of truth is a canonical document tree produced by a registered generator or by a human annotator, with recorded provenance. An engine's output can never become ground truth.
4. **Everything is pinned.** Engine images are pinned by digest, the corpus by content hash, and scorers, policy and spec by version. A result is only meaningful together with its receipt.
5. **Rules are code.** Every integrity rule in this spec is a check in `docularity verify`. Each check has a mutation test proving it catches the violation.
6. **Reproducible from receipts.** Re-running a receipt reproduces the attempts. Re-scoring the attempts reproduces the report byte-for-byte.
7. **Full disclosure.** Reports show every engine, every metric and every failure. There is no composite score in slice 1, and no hiding of sub-metrics.

## 2. Slice 1 scope

| In scope | Out of scope (later slices) |
|---|---|
| DOCX input → Markdown output | XLSX (slice 1b), PDF, scans, OCR |
| Generated corpus with exact ground truth | Real-world or hand-annotated corpora |
| Engines: MarkItDown (adapter #1), Docling, Apache Tika, Xberg (adapter #4) | Commercial APIs |
| Baseline adapters: `empty`, `raw-text` | Performance benchmarking (slice 2: latency, throughput, memory) |
| Metrics: text F1 (body), region recall, footnote recall, heading F1, table cell F1, `teds_policy` (secondary); from slice 1.5 the field-standard metrics NED, TEDS, TEDS-S, GriTS-Con and GriTS-Top | LLM-as-judge, reading-order metrics |
| CLI and Markdown/JSON reports | Web UI, leaderboard hosting |

## 3. Core concepts

### 3.1 Canonical document tree (ground truth)

- **JSON, validated by a versioned JSON Schema** (`schemas/doctree.v1.json`). The tree is the source of truth. The DOCX is rendered *from* it.
- **Node types (v1):**
  - `heading{level, inlines}`
  - `paragraph{inlines}`
  - `list{ordered, items[]}`, where items may nest lists
  - `table{rows[cells{inlines|blocks, rowspan, colspan, is_header}]}`
  - `footnote{id, blocks}`, referenced from inline `footnote_ref{id}`
  - `region{kind: header|footer, blocks}`
- **Inlines (v1):** `text`, `emphasis`, `strong`, `link{href}`, `footnote_ref`. Slice 1 scores text content only; formatting is carried but not scored.
- **The tree must be able to represent everything the policy says must appear in the output.**

### 3.2 Corpus and manifest

- **Generator:** `docularity corpus generate --seed N --size M`. It renders tree → DOCX and writes the tree, the DOCX and provenance.
- **Manifest** (`corpus.json`): one entry per document with these fields:
  - `id`, `path`, `sha256`, `format`, `license`, `category`, `tags`
  - `gt_path`, `gt_sha256`
  - `provenance{producer, producer_version, generator_version, seed, policy_version}`
- **Categories** (slice 1, 25 trees each, 200 trees; every tree is rendered by both producers, so 400 documents):
  - `prose`, `deep-headings`, `nested-lists`, `tables-simple`, `tables-merged`, `footnotes`, `header-footer`, `mixed-long`
- **Content:**
  - Mixed German and English text, including Unicode stress (umlauts, ß, typographic quotes, non-breaking spaces, emoji).
  - Lengths vary from one page to roughly twenty.
- **Producer diversity:**
  - Engines can behave differently on DOCX files written by different software.
  - `python-docx` is the primary producer. LibreOffice, in a pinned container, is the second.
  - Both producers render every tree, and every document is tagged with its producer. The pairs isolate the producer effect (ADR 0022).
- **License:** the generated corpus is MIT. The generator *is* the benchmark, and it must be deterministic for a given seed.

### 3.3 Adapter contract

- **Packaging:** one OCI image per engine and config, pinned by digest, in `adapters/<name>/`. Each adapter directory contains:
  - `Dockerfile`, which bakes in every model and weight. The image must run fully offline.
  - `adapter.yaml`, with these fields: `name`, `engine`, `engine_version`, `image` (with digest), `configs` (named; `default` is required), `supports` (formats), `nondeterministic` (bool), `license`, `maintainers`.
  - The entrypoint script.

  The image is built from the files of the adapter's directory without `adapter.yaml`, `README.md` and `tests/`.
- **Invocation by the harness:**
  ```
  docker run --rm --network none --read-only --tmpfs /tmp \
    -v <input_dir>:/in:ro -v <output_dir>:/out \
    <image@digest> --config <name> /in/<file> /out/result.json
  ```
- **Result JSON** (`schemas/result.v1.json`):
  ```json
  {
    "schema_version": "1",
    "status": "ok | error | unsupported",
    "output": {"format": "markdown", "content": "..."},
    "engine": {"name": "...", "version": "..."},
    "error": {"type": "...", "message": "..."},
    "adapter_timings": {"wall_ms": 123}
  }
  ```
- **The harness's own measurement is authoritative.** It records wall time, exit code and the last 4 KB of stderr. An adapter's self-reported timings are informational only.
- **Outcome rules:**
  - Hitting the timeout (default 60 s per document) means `status = timeout`, assigned by the harness.
  - A missing or invalid result.json means `status = malformed`, assigned by the harness.
  - **Output limits** (result size, nesting depth, table size) are published as part of this contract. They are defined in `src/docularity/adapters/limits.py` and published in `docs/adapter-contract.md`; their version is recorded in every scoring receipt. If an output is valid but exceeds a scoring limit, `docularity score` assigns `status = unscorable`. That status scores each metric's worst value and is reported with its own rate (ADR 0022).
  - **No retries.** docularity never retries an attempt. An infrastructure failure is fixed and the attempt is re-run. The runner runs each attempt identity once; only running the same run spec again on the run directory, after an infrastructure failure, executes an attempt that has no record.
  - **Stale pins.** `docularity run` refuses to start when an adapter's pinned image does not carry the revision of the adapter's current build inputs.
- **Configs:** reports always show the config used. `default` means the engine's documented defaults with no tuning; every engine in a result has a row in it. A row in another config stands beside that row, names the source of its settings, and is never chosen as the engine's result. Slice 1 ran only `default` configs.
- **Conformance suite:** `docularity adapter test <name>` checks the contract, schema validity, unsupported-format handling, timeout behavior, offline operation and determinism (when the adapter declares itself deterministic).

### 3.4 Run spec, runner and receipts

- **Run spec** (`run.yaml`): spec version, corpus manifest hash, engines (adapter plus config), timeout, repetitions (default 1), and the metric set. It is read strictly: a value of the wrong type is an error, never coerced. A mapping that repeats a key is an error.
- **Runner:**
  - Executes every engine × document × repetition, each in a fresh container with a fresh output directory.
  - Appends one **attempt record** per execution to `attempts.jsonl` with these fields: `run_id`, `engine`, `config`, `doc_id`, `repetition`, `status`, `output_sha256`, `wall_ms`, `exit_code`, `stderr_tail`, `started_at`, `finished_at`.
  - Supports resuming, keyed by attempt identity, so an interrupted run never duplicates or drops attempts.
- **Receipt** (`receipt.json`): run spec hash, corpus manifest hash, image digests as actually pulled, harness version (git SHA plus dirty flag), scorer versions, policy version, host info (OS, CPU, RAM, Docker version), and timestamps.

### 3.5 Scoring

- **Projections.** Both the ground-truth tree and the engine's Markdown are projected into comparable views:
  - **Text view:** a normalized token sequence (normalization per policy §5).
  - **Heading view:** an ordered list of (relative level, normalized text).
  - **Table view:** each table as a canonical cell grid with spans. Engine tables can be parsed from GFM pipe tables *or* HTML `<table>` blocks embedded in the Markdown.
- **Metrics, the docularity family (slice 1).** They read an output under the representation policy: every form the policy accepts scores as the reference rendering does.
  - `text_f1`: token-level precision, recall and F1 over the multiset of **body** tokens. Header, footer and footnote text is scored by the next two metrics, and output text that accounts for it is neutral here (policy §2.1).
  - `region_recall`: recall over the tokens of each distinct header and footer text (policy §2).
  - `footnote_recall`: recall over the tokens of the footnote texts (policy §2).
  - `heading_f1`: F1 over headings matched by normalized text, where a match also requires the correct relative level (policy §3).
  - `table_cell_f1`: tables aligned GT ↔ output by best matching (Hungarian algorithm on content similarity), then cell-level F1 over (row, col, normalized text), span-aware per policy §4. Tables that share no content stay unpaired. Unmatched tables count fully as misses or false positives. This is a strict, position-exact variant; its field relatives are `grits_con` and `grits_top`.
  - `teds_policy`: Tree Edit Distance-based Similarity on the HTML table structure, tolerant of the policy's merged-cell forms (nearest published relative: TEDS-Con). It is secondary: report it alongside, do not rank by it. Its field relatives are `teds` and `teds_s`.
- **Metrics, the field-standard family (slice 1.5).** They are computed as the field computes them, on docularity's reading of a document: which text is body (policy §2.1) and which tables there are. They accept none of the policy's alternative forms, with one exception: a footnote marker in a table cell is free in a document that has footnotes, as the oracle (§3.9) requires. `docs/metrics.md` states each definition, its source and every difference from the docularity family.
  - `ned`: the Levenshtein distance in characters between the body text of the ground truth and of the output, over the length of the longer one. The whole document in reading order, normalized per policy §5, tables left out on both sides. Lower is better.
  - `teds` and `teds_s`: Tree Edit Distance-based Similarity, with cell content and on structure alone, as PubTabNet's code computes it. Tables are read without header sections, and a table's value is not below 0.
  - `grits_con` and `grits_top`: Grid Table Similarity of cell content and of cell topology, as the table-transformer code computes it.
  - The four table metrics pair tables as `table_cell_f1` does and hold one value per ground-truth table. A ground-truth table without a partner scores 0. An output table without a partner is counted and not charged.
- **Direction.** Every metric states whether higher or lower is better. A score lies in [0, 1], so the direction fixes the metric's best and worst value. `ned` is the one metric where lower is better.
- **Failed attempts** score the worst value of every metric: 0, or 1 where lower is better.
- **Aggregation:**
  - Per document, then per category, then overall, as the mean over documents.
  - `teds`, `teds_s`, `grits_con` and `grits_top` are averaged over ground-truth tables: every table of every document the metric applies to counts once, and a failed attempt counts with the worst value for each of its document's tables.
  - Pairwise engine differences come with paired bootstrap 95% CIs: resample trees (a tree brings every document rendered from it), 10,000 resamples, fixed seed.
  - The failure rate is reported per engine and per category.
- **Versioning:** every scorer carries a version string. A change to scorer logic bumps the version.

### 3.6 Scorer validation

- **Fixtures per metric** in `tests/fixtures/scorers/`:
  - Perfect output scores the metric's best value: 1.0, or 0.0 where lower is better.
  - Each policy-sanctioned alternative representation scores the best value too (equivalence fixtures). For a field-standard metric these are the forms that leave what it reads unchanged.
  - Known-bad outputs (missing table, dropped section, shuffled heading levels, duplicated content, empty output) score inside declared bounds.
- **Property-based tests** (hypothesis):
  - Projecting a tree's own reference rendering scores the best value of every metric, outside the limits that ADR 0028 names in its §8 and the limit of the cell readings (ADR 0039, question S15-Q16).
  - In a document without headers, footers, footnotes or merged cells: deleting output never raises `text_f1` recall, and adding output whose tokens the body does not lack never raises `text_f1` precision.
  - In any document: adding or deleting a whole block whose tokens no header, footer, footnote or merged-cell text contains leaves `region_recall` and `footnote_recall` unchanged, and changes `text_f1` only as counting those tokens against the body does.
  - For any other change to an output, deleting never raises a recall and adding never raises precision under the conditions that ADR 0028 states and tests (its properties P3 and P3b, §3.7).
- **Fixture authorship:** the agent that implements a scorer must not be the only author of its fixtures (see `docs/working-agreement.md`).

### 3.7 Baselines

| Adapter | Expected behavior | Bounds (checked by `verify`) |
|---|---|---|
| `empty` | outputs nothing | every metric within 0.01 of its worst value: ≤ 0.01, and `ned` ≥ 0.99 |
| `raw-text` | plain text dump, no structure | `text_f1` ≥ 0.9; `region_recall` ≥ 0.9; `footnote_recall` ≥ 0.9; `heading_f1` ≤ 0.1; `table_cell_f1` ≤ the value the policy implies for flattened text (define it in fixtures); `teds`, `teds_s`, `grits_con` and `grits_top` ≤ 0.01; no bound on `ned` |

If a baseline leaves its bounds, the scorers are suspect and `verify` fails.

The oracle row (§3.9) must score within 0.01 of the best value of every metric that applies: at least 0.99, and at most 0.01 on `ned`. A baseline attempt that failed or is unscorable fails the check as well: the bounds were not judged.

### 3.8 `docularity verify` — integrity checks

| ID | Check |
|---|---|
| V1 | Every manifest file hash matches. Every GT file validates against the schema and matches its hash. |
| V2 | Every adapter image is referenced by digest, and the pulled digest equals the declared one. |
| V3 | Attempt completeness: exactly engines × docs × repetitions attempt records, no duplicates, none missing. |
| V4 | Denominator integrity: recomputing aggregates from `attempts.jsonl` plus scores reproduces the report, failures included, for every group the report shows: engines, categories, producers and the oracle row. A group whose records are missing fails the check. |
| V5 | Scorer fixtures pass for the scorer versions recorded in the receipt. |
| V6 | Baselines are within their bounds. |
| V7 | Adapters ran with networking disabled. |
| V8 | Isolation: a fresh container and a fresh output directory for every attempt, and no shared writable volumes between attempts. |
| V9 | The receipt is complete. The report regenerates byte-identically from receipt + attempts + scores. |
| V10 | GT provenance: every GT entry names a registered producer. No GT file equals or derives from any engine output. At minimum, check that no GT hash equals any `output_sha256`, and that producers are on an allowlist. The manifest is exactly what the generator writes for one seed, one size and its producers. |
| V11 | Determinism: for adapters declared deterministic, a sampled re-run yields identical `output_sha256`. The revision label of each image equals the hash of its adapter's build inputs in the verifying checkout. An image that cannot be resolved fails the check. |
| V12 | Neutrality lint: core packages contain no engine names or engine-specific branches. Engine names may appear only under `adapters/`. |

**Mutation tests:** for each check, a test constructs a broken run (for example a dropped failure attempt, an unpinned image, a scorer modified to be lenient, a GT file copied from engine output, network enabled, an engine-specific branch in core) and asserts that `verify` fails with that check's ID.

### 3.9 Report

- **Format:** Markdown plus JSON, generated deterministically from the receipt, attempts and scores.
- **Contents:**
  - Per-engine tables: all metrics with CIs, failure rate and unscorable rate, config and version.
  - Per-category breakdown.
  - Pairwise difference tables with CIs.
  - Baseline rows, and an oracle row: the reference rendering of every ground truth, which must score the best value of every applicable metric.
  - **Two families, never mixed.** Every one of these shows the docularity metrics and the field-standard metrics in two tables with the same rows in the same order. Each column head shows the metric's direction. Beside the table metrics that are averaged over ground-truth tables, the report counts the output tables without a partner. The JSON report names each metric's family and direction.
  - Receipt summary.
  - Known limitations.
- **No composite score and no "winner" headline.**

### 3.10 CLI

```
docularity corpus generate|validate
docularity adapter build|test <name>
docularity run <run.yaml>
docularity score <run_dir>
docularity verify <run_dir>
docularity report <run_dir>
```

## 4. Technology

- Python ≥ 3.12, managed with `uv`. Use `typer` for the CLI, `pydantic` v2 for schemas and models, `pytest` + `hypothesis` for tests, `ruff`, and `pyright` in strict mode.
- `python-docx` for generation. Docker is driven via subprocess or the Docker SDK.
- Storage: JSON and JSONL in slice 1. Parquet later if needed.
- Core dependencies must be MIT, BSD or Apache-2.0 compatible. Engines inside adapter images may carry any license; record it in `adapter.yaml`.
- Performance-critical parts may move to Rust later. Don't optimize prematurely.

## 5. Suggested repository layout

```
docularity/
  src/docularity/
    corpus/      # tree model, generator, producers, manifest
    adapters/    # contract, runner-side invocation, conformance suite (no engine code)
    runner/      # run spec, execution, attempts, receipts
    scoring/     # projections, metrics, aggregation, bootstrap
    verify/      # V1–V12
    report/
    cli.py
  adapters/      # one directory per engine/baseline: Dockerfile, adapter.yaml, entrypoint
  schemas/       # doctree.v1.json, result.v1.json, manifest.v1.json, receipt.v1.json
  docs/          # representation-policy.md, decisions/ (ADR-lite)
  tests/         # unit, fixtures/scorers, mutation/, conformance/
```

## 6. Milestones (each one ends with a STOP for review)

- **M0, walking skeleton:**
  - Tree model plus a minimal generator (5 `prose` docs).
  - The MarkItDown adapter.
  - Runner with attempts and a receipt.
  - `text_f1`.
  - A minimal report.
  - V3 and V4 with their mutation tests.
- **M1, contract proven:**
  - Adapter contract and conformance suite.
  - Second engine (Docling) plus the `empty` and `raw-text` baselines.
  - All projections and metrics with fixtures.
  - Bootstrap CIs.
- **M2, slice complete:**
  - All 4 engines and the full corpus: 200 trees, 400 documents.
  - V1–V12 with mutation tests.
  - Full report.
  - Definition of done (`docs/working-agreement.md`) satisfied.

## 7. Open decisions (owned by the maintainer)

All three open decisions of v0.1 were settled on 2026-12-01 (ADR 0022):
- Merged cells (policy §4.1) and heading levels (policy §3) are confirmed.
- A second DOCX producer (LibreOffice) is part of slice 1.
