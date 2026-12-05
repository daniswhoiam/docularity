# Decision records

Generated from `docs/rules.yaml` by `tests/rules/write_rules_index.py`.
Do not edit this page: change the YAML file and run the script.

Each record with its title, its status as the record states it (its opening words),
the records it names as its basis, and what it replaces.
The last column counts the rules of the [rule index](../rules.md) that cite the record.

| Record | Title | Status | Builds on | Replaces | Rules |
|---|---|---|---|---|---|
| [0001](0001-tooling-and-dependencies.md) | Tooling and dependencies | accepted (M0) | — | — | 3 |
| [0002](0002-document-tree-v1.md) | Document tree v1 | accepted for M0; items marked for the maintainer need confirmation | — | — | 1 |
| [0003](0003-deterministic-corpus.md) | Deterministic corpus generation | accepted (M0) | — | — | 4 |
| [0004](0004-runner-invocation-and-evidence.md) | Runner: container invocation, outcome rules and evidence | accepted for M0; items marked for the maintainer touch the adapter contract | — | — | 10 |
| [0005](0005-markitdown-adapter.md) | MarkItDown adapter | accepted for M0 | — | — | 1 |
| [0006](0006-text-scoring.md) | Text scoring: normalization, tokenizer, projection and `text_f1` | accepted for M0, revised after the independent M0 review | — | — | 3 |
| [0007](0007-aggregation-and-applicability.md) | Aggregation, repetitions and metrics that do not apply | accepted for M0; for the maintainer: this fills gaps in SPEC §3.5 "Aggregation" | — | — | 5 |
| [0008](0008-verify-v3-v4.md) | `verify`: framework, V3 and V4 | accepted for M0; V3 and V4 hardened in M1 after the M0 review | — | — | 4 |
| [0009](0009-baseline-adapters.md) | Baseline adapters: `empty` and `raw-text` | accepted for M1 | — | — | 3 |
| [0010](0010-docling-adapter.md) | Docling adapter | accepted for M1 | 0005 | — | 1 |
| [0011](0011-conformance-suite.md) | The adapter conformance suite | accepted for M1 | — | — | 1 |
| [0012](0012-bootstrap-intervals.md) | Bootstrap confidence intervals | accepted (M1); for the maintainer: points 1, 4 and 6 fill gaps in SPEC §3.5 | — | — | 2 |
| [0013](0013-assignment-and-tree-edit-distance.md) | Optimal assignment and tree edit distance | accepted for M1 | — | — | 1 |
| [0014](0014-heading-scoring.md) | Heading view and `heading_f1` | accepted for M1, revised after the independent review of scorer 1.0.0 (1.1.0) | — | — | 1 |
| [0015](0015-table-scoring.md) | Table view, `table_cell_f1` and `teds` | accepted for M1, revised after the independent review of the 1.0.0 scorers | 0013 | — | 4 |
| [0016](0016-tika-adapter.md) | Apache Tika adapter | accepted for M2 as built, on release 4.2.0 | 0005, 0010 | — | 1 |
| [0017](0017-xberg-adapter.md) | Xberg adapter | accepted for M2 | 0005, 0010 | — | 1 |
| [0018](0018-intervals-pairwise-and-baselines-in-the-report.md) | Confidence intervals, pairwise differences and baseline rows in the report | accepted for M1; items marked for the maintainer fill gaps in SPEC §3.5, §3.7 and §3.9 | 0007, 0008, 0012 | — | 3 |
| [0019](0019-m1-integrity-audit.md) | The M1 integrity audit: findings and what changed | accepted for M1; the three items marked for the maintainer are applied provisionally | 0004, 0008, 0018 | — | 2 |
| [0020](0020-verify-v1-v2-v5-to-v12.md) | `verify`: V1, V2 and V5 to V12 | accepted for M2; the items marked for the maintainer go beyond what SPEC §3.8 says | 0004, 0008, 0009, 0019 | — | 12 |
| [0021](0021-remaining-corpus-categories.md) | The seven remaining corpus categories | accepted for M2. The corpus is not frozen | 0002 | — | 3 |
| [0022](0022-open-questions-settled.md) | The open questions of M0 to M2, settled against field practice | accepted by the maintainer on 2026-12-01 | — | the provisional answers in docs/checkpoints/M1.md §6 and M2.md §6 | 37 |
| [0024](0024-corpus-repairs.md) | Repairing the corpus findings of ADR 0021 | accepted (WP4, first half, of the S1 remainder; `docs/slices/s1-remainder.md`) | 0021 | — | 2 |
| [0025](0025-libreoffice-producer.md) | LibreOffice as the second producer | accepted for S1 (WP4, the producer half) | 0003, 0004, 0020, 0022 | — | 5 |
| [0026](0026-reproducible-image-builds.md) | Reproducible image builds | accepted for S1 (WP6) | 0004, 0005, 0009, 0010, 0016, 0017, 0020, 0022 | — | 6 |
| [0027](0027-every-eval-ever-mapping.md) | Every Eval Ever: the pinned schema, the mapping and the exporter | accepted for S1 | 0022 | — | 1 |
| [0028](0028-body-and-furniture-allocation.md) | Body and furniture: how output text is allocated (decision D1) | accepted, version 4.8, and implemented | 0006, 0022 | — | 68 |
| [0029](0029-contract-runner-statuses.md) | Contract, runner and statuses: output limits, `unscorable`, no retries, a strict run spec, a fresh pin | accepted for S1 | 0022 | — | 15 |
| [0030](0030-policy-0-2-scorers.md) | Policy 0.2 in the scorers, first part (WP2a) | accepted | 0022, 0028 | — | 4 |
| [0031](0031-oracle-tree-bootstrap-report.md) | The oracle row, the bootstrap over trees and the report of slice 1 (WP5) | accepted for S1 | — | — | 11 |
| [0032](0032-stretch-search-speed.md) | A faster stretch search for partial credit, with the same answers (WP8) | accepted. A change of speed only | 0028 | — | 1 |
| [0033](0033-golden-run.md) | The golden run (WP9) | accepted for S1 (WP9), amended after the integrity audit of the golden run | 0022, 0031, 0032, 0035, 0036 | — | 4 |
| [0034](0034-allocation-speed.md) | Three exact speed-ups of the allocation, with the same answers (WP10 audit) | accepted. A change of speed only | 0028, 0032 | — | 1 |
| [0035](0035-s1-integrity-audit.md) | The slice-1 integrity audit: findings and what changed (WP10) | accepted for S1 | 0019, 0020, 0026, 0029, 0031, 0033, 0034 | — | 4 |
| [0036](0036-parallel-work.md) | Work on several processors: the test suite, scoring and verify | accepted (2026-12-04) | — | — | 1 |
| [0037](0037-reading-other-harnesses.md) | Other harnesses' code may be read, and is not copied | accepted (2026-12-05), decided by the maintainer | 0001 | — | 1 |
| [0038](0038-ned.md) | `ned`: the normalized edit distance of the body text | draft (S1.5 WP2), built and not registered | 0006, 0007, 0022, 0028, 0036, 0037 | — | 4 |
| [0039](0039-teds.md) | `teds` and `teds_s`: the official computation on docularity's reading of a table | draft (S1.5 WP3, 2026-12-05) | 0013, 0015, 0022, 0037 | — | 3 |
| [0040](0040-grits.md) | GriTS-Con and GriTS-Top as the official code computes them | draft (S1.5 WP4) | 0022, 0037 | — | 4 |

No record is numbered 0023: the number was never used, and no decision is missing (docs/checkpoints/S1.md, section 4).
