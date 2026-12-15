# docularity — Roadmap

This roadmap turns `VISION.md` into a sequence of slices. Each slice proves specific claims with evidence. Slices are ordered by **architectural risk**: the promise most likely to force core changes comes first, before the core hardens around what already exists.

**How to use this document**
- A claim goes into the README only when the evidence in its row of the claims list exists.
- Every slice gets its own spec (`docs/slices/sN-*.md`) before implementation starts. The spec lists the claims it proves, what's out of scope and the open decisions.
- Each slice ends with a review checkpoint. Exit criteria are the evidence, not a feature list.

---

## 1. Claims list

| # | Claim | Evidence required | Slice | Status |
|---|---|---|---|---|
| C1 | Any engine can be added without touching the core | Conformance suite; neutrality lint (V12); ≥4 adapters built only under `adapters/` | S1 | evidence complete; checkpoint reviewed 2026-12-04 (`docs/checkpoints/S1.md`) |
| C2 | Runs are complete and failures are counted | V3/V4 checks with mutation tests | S1 | done (M1) |
| C3 | Results are reproducible from receipts | Byte-identical re-report (V9); deterministic re-run (V11) | S1 | evidence complete; checkpoint reviewed 2026-12-04 (`docs/checkpoints/S1.md`) |
| C4 | Scorers are validated, not trusted | Fixtures written by an independent reviewer; property tests; baseline bounds (V5/V6) | S1 | evidence complete; checkpoint reviewed 2026-12-04 (`docs/checkpoints/S1.md`) |
| C5 | Native results are comparable to the field | NED, TEDS, TEDS-S, GriTS reported alongside docularity metrics; deviations documented | S1.5 | evidence complete, comparable in definition (the corpus is generated); checkpoint reviewed 2026-12-07 (`docs/checkpoints/S1.5.md`) |
| C6 | Any benchmark: external benchmarks are run faithfully | Official evaluator as a pinned scorer adapter; published parity experiment within declared tolerance | S2 | planned |
| C7 | Official numbers are never blended with docularity's own views | Report schema separates them; a verify check enforces it | S2 | planned |
| C8 | Your documents: private corpora are supported | Local-only corpus mode; no document leaves the machine except to engines the user configured (verify check) | S3 | planned |
| C9 | Ground truth is quality-assured | Annotation workflow with double annotation, disagreement resolution, agreement stats; flag when all engines agree against the ground truth | S3 | planned |
| C10 | Commercial and remote engines are supported fairly | Remote adapter class; request IDs, cost, model version, repetitions recorded; separate integrity rules | S4 | planned |
| C11 | Performance comparisons are valid | Cold/warm runs, cache-off proofs, hardware parity, concurrency declared; variance reported | S5 | planned |
| C12 | Standard data and result formats | Croissant (+RAI) metadata for corpora; Every Eval Ever export | S2 / S3 | planned |
| C13 | Neutral governance | Adapter ownership model; at least one external engine maintainer has reviewed their adapter | Launch | planned |
| C14 | Meets benchmark quality best practice | BetterBench checklist self-assessment published | Launch | planned |
| C15 | A run made by someone else can be verified | To be defined with its slice spec. At least: a stated threat model, and a verifier who re-executes part of a submitted run on their own machine | Not scheduled | wanted; to be planned |

---

## 2. Slices

### S1 — Generated DOCX, native metrics *(built; checkpoint reviewed 2026-12-04)*
- **Goal:** prove the core: adapter contract, runner, receipts, scorers and verify.
- **Scope:** DOCX → Markdown. Engines: MarkItDown, Docling, Tika, Xberg. Baselines: `empty`, `raw-text`. Generated corpus of 200 trees across 8 categories, each rendered by python-docx and LibreOffice (400 docs).
- **Exit:**
  - The definition of done in `docs/working-agreement.md`.
  - V1–V12 checks with mutation tests.
  - An integrity-auditor pass with no unresolved bypasses.
  - An oracle row scoring 1.0 on every applicable metric.
  - A golden run committed: the small files in `golden/`, and the engine outputs as an archive pinned by its hash.
- **Settled (ADR 0022):**
  - Policy 0.2 is in force.
  - LibreOffice is the second producer.
  - Headers, footers and footnotes are scored apart from the body.
  - `teds` is renamed `teds_policy`.
  - The status `unscorable` is added, and the no-retry policy is stated.
  - The run spec is read strictly.
  - Builds are made reproducible now; images are published at launch.
  - Left for launch (question Q104, 2026-12-04): `verify` rebuilds each adapter image from its files and compares digests. Slice 1 compares the image's revision label with the files, which stops a mistake but not an image built by hand.

### S1.5 — Field-standard metrics for native benchmarks *(small; built; checkpoint reviewed 2026-12-07)*
- **Goal:** make native results comparable with published work.
- **Scope:**
  - Add normalized edit distance (text), TEDS and TEDS-S (tables), and GriTS-Con and GriTS-Top (cells), using the standard definitions.
  - Report TEDS per table, as the paper does.
  - Docularity's policy-tolerant variant keeps the name `teds_policy`.
  - Document every deviation between those and docularity's metrics in `docs/metrics.md`. ADR 0022 lists the known ones.
- **Exit:** reference implementations are validated against known published examples, and the report shows both families of metrics.

### S2 — Any benchmark: OmniDocBench with parity *(highest architectural risk)*
- **Goal:** prove that docularity can run an external benchmark exactly as its authors define it.
- **Why now:** it forces PDF and image inputs, ground truth that isn't docularity's tree, external scorers and licensing constraints. All of these reshape the core, which is cheapest to do now.
- **Scope:**
  - **Benchmark importer:** fetch the data from the official source with hash verification. Don't redistribute it. Record the license.
  - **Scorer adapters:** the official OmniDocBench v1.6 evaluator, pinned in a container. Scorers become adapters with the same pinning and conformance rules as engines.
  - **Report layers:**
    - The official layer, exactly per protocol: Overall = mean of (1 − text NED), formula CDM and table TEDS; TEDS-S and reading-order edit reported separately.
    - A docularity layer: confidence intervals, failure rates, ground-truth error flags and policy-tolerant rescoring, clearly labeled.
  - **Parity experiment:** reproduce published numbers for at least 3 engines within a declared tolerance. Document it in the style of Harbor's parity experiments.
  - Corpora are described with Croissant metadata, and results are exported in Every Eval Ever format.
- **Exit:** C6, C7 and C12 (results side) are proven. Parity docs are published, including any engines that failed to reproduce, with an explanation.
- **Next importer after S2:** olmOCR-Bench, whose unit-test protocol stresses a different scorer shape.
- **Carried into S2 from the review of the S1.5 checkpoint** (2026-12-07), each decided on real documents:
  - Q115: a list written as paragraphs with a typed bullet. The bullet is text today.
  - The pair limit of the table metrics (S15-Q15): its value, and whether a run may set it. It is 4,000,000 pairs and fixed today; a table of 280 rows and 6 columns has 1,961 nodes.
  - Q112: `unscorable` for the whole attempt or per metric. The whole attempt today.
  - S15-Q23: the Every Eval Ever export's rows for the metrics that are averaged over tables.

### S3 — Your documents
- **Goal:** rigorous benchmarking on private, real documents.
- **Scope:**
  - **Private corpus mode:** local only. A verify check confirms documents go only to the configured engines.
  - **Annotation workflow:**
    - Ground-truth authoring against the doc tree (or a task-specific schema).
    - Double annotation, a disagreement-resolution step, and agreement statistics.
    - Recorded provenance per label: human, or prefilled by which tool.
    - Model-prefilled labels are excluded from comparisons that include that model.
  - **Ground-truth QA:** flag items where all engines agree with each other but not with the ground truth. Review queue for flagged items.
  - Sample-size guidance and clustered statistics (by sender, layout or source).
- **Exit:** C8 and C9 proven on a real corpus, and Croissant (+RAI) export for private corpora (metadata only).

### S4 — Remote and commercial engines
- **Goal:** fair comparisons that include APIs.
- **Scope:**
  - **A remote adapter class with its own contract.** Network allowed only to the declared endpoint. It records request IDs, the reported model or version, latency, cost and retries.
  - **Defaults for remote engines:** repetitions, plus a nondeterminism report.
  - **Rate-limit handling** that doesn't bias results (for example, no dropping slow documents).
  - **Separate verify rules** for remote adapters. The offline V7 rule stays intact for local adapters.
  - **Cost reporting** per page and per document, next to quality.
- **Exit:** C10 proven with at least 2 commercial APIs. Silent version changes show up as detectable drift.

### S5 — Performance
- **Goal:** valid speed and memory comparisons.
- **Scope:**
  - Cold vs. warm runs, and whether model load counts.
  - Cache-off proofs per adapter.
  - Declared concurrency and hardware profile; memory measured across the whole process tree.
  - Repeated runs with variance reported.
  - A quality-versus-speed trade-off view (Pareto chart) per document category.
- **Exit:** C11 proven. Performance runs are reproducible within declared variance on the reference hardware.

### Ongoing, in parallel — Format breadth
- XLSX, PPTX, email, HTML, archives.
- Generated corpora with exact ground truth where possible.
- Mostly adds on to the existing structure, so it suits parallel agent work (one generator or adapter per format).

### Later, not scheduled — Runs submitted by others *(wanted; to be planned)*
- **Status:** the maintainer wants this eventually (2026-12-08). It has no slice, no date and no design. Nothing below is a decision.
- **Goal:** someone outside the project runs a benchmark and submits the run, and anyone can check that run cheaply and reliably. A public board of results would stand on this.
- **Where docularity stands:** `verify` checks a run directory against itself, its corpus and the harness that verifies. It stops the mistake and the cheap cheat, not a submitter who fabricates outputs (`docs/checkpoints/S1.md` section 6; ADR 0035).
- **What carries over:**
  - Scoring needs no trust: the stored outputs are scored again and give a byte-identical report (V9).
  - A sample of attempts is converted again, and the verifier can draw it with a seed of their own (V11, `--sample-seed`).
  - Image builds are reproducible (ADR 0026).
  - A generated corpus comes from a seed, so each round can use documents nobody has seen.
- **What is missing:**
  - A threat model. The SPEC does not say who is trusted.
  - Images a verifier can fetch, or rebuild to the same digest. Both are noted for launch (Q104).
  - The gaps listed in `docs/checkpoints/S1.md` section 6, for example a failure removed by deleting its records and resuming the run.
  - A rule for engines that cannot be run again with the same result: remote engines (S4) and engines that need a GPU.
  - A submission format, a review process and a way to dispute a result.
  - A rule for what may be shown: some vendors' terms forbid publishing benchmark results, and some datasets are licensed for research only.
- **Depends on:** published images (launch), and S4 for remote engines.
- **Before planning:** read how others verify submitted results, and record it in `docs/decisions/`. Starting points, seen as search results on 2026-12-07 and not yet read in full:
  - MLPerf: a submission checker, peer review among submitters, and the rule that results which cannot be replicated are not valid (<https://github.com/mlcommons/inference_policies/blob/master/inference_rules.adoc>).
  - Hugging Face: anyone submits evaluation results; a result is marked verified only when it ran on the host's infrastructure (<https://huggingface.co/docs/hub/eval-results>, read 2026-12-07).
  - The IDP Leaderboard: the operator runs every evaluation and takes no submitted runs (<https://idp-leaderboard.org/details/>, read 2026-12-07).

---

## 3. Cross-cutting tracks

### Keeping the harness from drifting (all slices)
- **Spec first:** every slice spec is written and approved before implementation.
- **Golden runs:** frozen reference runs whose reports change only with a scorer, policy or contract version bump.
- **Contract versioning:** the tree, result, adapter, run, receipt and report schemas follow semver. Compatibility tests keep old adapters passing.
- **Decision log:** architecture decision records in `docs/decisions/` for every significant choice.
- **Integrity red team:** an `integrity-auditor` pass at the end of every slice.

### Standards and conventions
| Area | Convention adopted | Where |
|---|---|---|
| Dataset metadata | Croissant 1.1 (+ RAI extension) | S2, S3 |
| Result records | Every Eval Ever schema (+ instance-level JSONL); contribute a converter | S2 |
| Imported benchmarks | Official evaluator, pinned; parity experiments | S2+ |
| Parsing metrics | NED, TEDS, TEDS-S, reading-order edit, CDM where formulas apply | S1.5, S2 |
| Benchmark quality | BetterBench checklist self-assessment | Launch |
| Statistics | Paired bootstrap CIs; clustered resampling for real corpora | S1, S3 |
| Data licensing | Fetch from source, verify hashes, never redistribute; record licenses | S2+ |
| Software | Semver, CHANGELOG, `CITATION.cff`, Zenodo DOI per release, PyPI package | Launch |

### Governance and neutrality
- Adapter ownership: `maintainers` field in `adapter.yaml`, and engine maintainers are invited to own their adapter.
- Contribution guide, code of conduct, and a documented process for disputing an adapter's configuration.
- No engine has a shortcut: any core change an engine needs goes through the spec process.

---

## 4. Pre-release and launch gate

**Pre-release (since 2026-12-15, the maintainer's decision).** The repository is public while it is being built: the code, the decisions and the evidence so far can be read by anyone. Nothing is announced, no release is tagged, and no image or package is published. A report in the repository is a test fixture and not a finding about an engine (`golden/README.md`).

**Launch.** The first release is tagged and announced once all of these hold:
- [ ] S1 and S2 complete (core proven, plus one faithfully imported benchmark with parity).
- [ ] C13: at least one external engine maintainer has reviewed their adapter.
- [ ] C14: BetterBench self-assessment published.
- [ ] README makes only claims backed by evidence in the claims list.
- [ ] Every Eval Ever export validated against their schema.
- [ ] Docs: quickstart, adding an adapter, adding a benchmark importer, representation policy, metrics reference, verify reference.
- [ ] Licensing review: MIT for docularity, each adapter's engine license recorded, no redistributed benchmark data.

---

## 5. Open questions

- **Order of S3 and S4.** Is evaluation on real documents more urgent than commercial API comparisons?
- **Does S5 (performance) need to move earlier?** It mostly adds to the existing structure, so moving it is low-risk.
- **Every Eval Ever fit.** Their schema is LLM-oriented. Can "engine + config" map onto it cleanly, or does docularity need to propose an extension? Slice 1 built the mapping (`docs/every-eval-ever.md`) and left five choices provisional: publisher and evaluator relationship, the engine's developer in the model id, baselines in the export, the corpus name, and the oracle row. They are listed with options in ADR 0027 and are decided with the S2 spec.
- **Hosting results.** Should docularity provide an optional static results site, or leave hosting entirely to users?
- **A board of submitted results and the vision.** `VISION.md` says docularity is "not a leaderboard operator" and allows no composite "winner" headlines. If C15 leads to a public board, who operates it, and does the vision change or does the board stay within it (evidence per metric, no overall rank)?
- **When C15 is planned.** Slice 2 adds scorer containers and the launch publishes images. Does either need to know now that a third party will re-execute them?
