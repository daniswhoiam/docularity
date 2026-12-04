# 0027 — Every Eval Ever: the pinned schema, the mapping and the exporter

- **Status:** accepted for S1. The questions at the end are for the maintainer.
- **Date:** 2026-12-01
- **Spec:** `docs/slices/s1-remainder.md`, WP7 and decision D10; ADR 0022, D item 3
- **Code:** `src/docularity/export/eee_schema.py`, `src/docularity/export/eee.py`, the
  `export eee` command in `src/docularity/cli.py`
- **Data:** `schemas/external/every_eval_ever/0.3.0/` (two schema files, `LICENSE`,
  `PROVENANCE.json`)
- **Mapping:** `docs/every-eval-ever.md`
- **Tests:** `tests/export/test_eee_schema.py`, `tests/export/test_every_eval_ever.py`

## Context

ADR 0022 (D item 3) takes a per-instance log format into S1, so that the slice-2 export is a
mapping rather than a redesign. D10 fixes the format to Every Eval Ever (EEE) at schema version
0.3.0, vendored and validated in a test. ROADMAP §5 asks whether "engine + config" fits a schema
written for language models.

Before anything was built, the repository's tags were listed. `v0.3.0` exists, at commit
`84c1cb66ec363d907db262778240e2c707242580`. It holds both the aggregate schema
(`every_eval_ever/schemas/eval.schema.json`) and the per-sample schema
(`every_eval_ever/schemas/instance_level_eval.schema.json`), and both declare `"version": "0.3.0"`.
The earlier tags are `v0.1.0`, `v0.2.0`, `v0.2.1`, `v0.2.2` and `v0.2.3rc1`.

Only the schema files and the project's documentation were read: the README, CONTRIBUTING, and the
Markdown references of its conversion guide. No converter, adapter, template, validator or other
code of that repository was read, and neither was any other project's exporter (CLAUDE.md).

## Decision

1. **Vendored, pinned, offline.** The two schema files and the licence (MIT) are copied byte for
   byte from the tagged commit. `PROVENANCE.json` records the source URL, path, git blob id and
   SHA-256 of each file. `EEE_SCHEMA_VERSION = "0.3.0"` and the two SHA-256 pins live in one
   module, `eee_schema.py`. The exporter refuses schema files that differ from their pins.
   Nothing is fetched at run time.

   | File | SHA-256 |
   |---|---|
   | `eval.schema.json` | `c9c6195aec8a9dfa0b2aba4924ac1aa8a184c9d8ca97cee778cb531088e39b48` |
   | `instance_level_eval.schema.json` | `b16b7fa7f0aa32763444179d94ffb2336ddb12c3fd2903835fe491666c1ff3e6` |
   | `LICENSE` | `44296778ccca3351a247e9a8889d4fc2a6a4a004259f9d7281057cc6a77423ad` |

2. **Grain.** For each engine of the run (adapter + config) there is one aggregate record and one
   per-sample JSONL. Each attempt gets one per-sample record per metric that applies to its
   document, following EEE's fan-out rule (one instance record per aggregate result). Each
   metric gets one aggregate result, if it applies to at least one document. A metric that
   applies to none is named in the aggregate instead.
3. **Failures** stay in, scored 0 as `docularity score` recorded them. Their status goes into the
   per-sample `error`, with an empty output, and they are counted in the aggregate's details.
   `unscorable` is listed already: an error with an output. Any other status stops the export.
   The full argument is in `docs/every-eval-ever.md` §6.
4. **Identity.**
   - `model_info.id` is `<adapter>/<adapter>-<engine_version>`; the config goes into the
     evaluation id, as EEE advises for variant axes.
   - The evaluation is `docularity-corpus`, with the manifest hash in `source_data`.
   - The evaluation id joins run id, run token and a digest of the scoring receipt.
5. **Determinism.** The file UUIDs are derived from the evaluation id, in UUID v4 form. Both
   timestamps come from the receipt, and the outputs are sorted.
6. **Aggregate numbers are the report's.** The exporter calls the same aggregation (ADR 0007) and
   the same bootstrap summary (ADR 0012, ADR 0018) as `report`, and the same check that score
   records match the attempt log. The two cannot drift apart, and WP3 and WP5 changes to either
   flow into the export.
7. **Validation before writing.** Every record is validated against the pinned schema, and the
   files are checked against each other as EEE's documentation of its datastore gate describes
   (paths, checksum, row count, shared ids, score bounds). Nothing is written unless all of it
   passes. The tests validate the files on disk again, with a validator built directly from the
   vendored files.
8. **Command.** `docularity export eee <run_dir> [--out DIR]`, default `<run_dir>/eee`. It exits 0
   when the records are written and valid, 1 when a record is invalid (nothing is written), and
   2 when the run cannot be exported.
9. **No new dependency.** `jsonschema` was already a core dependency (MIT); its `Draft7Validator`
   matches the dialect both schema files declare.

## Alternatives

- **One aggregate per (engine, metric).** EEE's default grain is one log per model with all
  results inside it, and per-metric files would repeat every output across files just the same.
  Rejected.
- **No output in `output.raw`, only its hash.** The file would be several times smaller, but an
  empty or hashed `raw` misstates what the engine answered, and per-item outputs are the point of
  a per-instance log. Rejected for S1; where the records are hosted is slice 2's question.
- **Leave failures out of the per-sample file and only count them** (the reading Inspect gives
  scorer errors). Rejected: it breaks "every attempt counts" (SPEC principle 2) and the check
  that the export's counts equal `attempts.jsonl`. The `error` marker lets a consumer apply that
  reading.
- **A free-text `error`** (the adapter's message or the container's stderr). Rejected: it is long,
  may carry machine details, and has no stable vocabulary. The status is machine-readable.
- **`is_correct: false` for every record, or true whenever the attempt succeeded.** Rejected:
  `score == 1.0` is a function of the recorded score and means "matched in full".
- **A random `uuid4()` per file**, as EEE's guide does. Rejected: two exports of one run would
  differ (SPEC principle 6).
- **`retrieved_timestamp` from the clock.** Rejected for the same reason. The receipt's end time
  is used instead.
- **`model_info.id` from the image repository** (`docularity/adapter-<name>`). Rejected: it
  changes when images are published (ADR 0022, C3), carries no engine version, and names
  docularity as if it were the developer.
- **Validating only in tests.** Rejected: the S1 run must be checkable with one command, and an
  invalid record should never reach disk.

## Questions for the maintainer

**Status (2026-12-01): open, each applied as recommended.** The maintainer has seen all five and
left them provisional, and confirmed that on 2026-12-03 (questions log, Q71 to Q75). They are to be decided when the S2 spec is written, which is where
records are first submitted (ROADMAP §5). The table after the questions says where each choice
lives, so that changing one is a small edit.

1. **Who published, and how they relate to the engine.** EEE requires
   `source_organization_name` and `evaluator_relationship` (`first_party`, `third_party`,
   `collaborative` or `other`). docularity records neither, so S1 writes `unknown` and `other`.
   Options:
   - (a) keep these placeholders;
   - (b) export-time options, `--organization` and `--relationship`, which describe the
     publication rather than the run;
   - (c) fields in the run spec or receipt (a schema change).

   Field practice: EEE's automated submissions record their provenance in
   `source_metadata.additional_details`; Inspect logs carry no publisher. **Recommendation: (a)
   in S1, (b) in S2** when records are first submitted. A run is the same evidence whoever starts
   it, so it does not belong in the receipt.
2. **Engine developer and model id.** `adapter.yaml` has no field for the engine's developer, so
   `model_info.id` uses the adapter name as its namespace. Options:
   - (a) keep `<adapter>/<adapter>-<version>`;
   - (b) add a `developer` field to `adapter.yaml` (an adapter-contract change);
   - (c) resolve ids through EEE's registry (network at export time).

   Field practice: EEE resolves ids through its registry and falls back to the raw id, marked
   unverified. **Recommendation: (a) for S1; decide (b) in S2, together with the remote
   adapters of S4**, which name a vendor anyway.
3. **Baselines in the export.** They are exported and marked `role: baseline`. Options:
   - (a) keep them;
   - (b) leave them out.

   Field practice: EEE's conversion guide treats a published random baseline as an exclusion,
   not an evaluation. **Recommendation: (a).** They are attempts of the run, and the export's
   counts must equal `attempts.jsonl`; a consumer filters on `role`.

   *Note of 2026-12-03 (questions log, Q73):* (a) goes against that guide for records that are
   submitted. The S2 decision starts from "leave baselines out of what is submitted"; a local
   export keeps them.
4. **The corpus has no name.** The manifest has no name or version field, so the export uses the
   constant `docularity-corpus` plus the manifest hash. Options:
   - (a) keep it;
   - (b) add `name` and `version` to the manifest (a schema change).

   **Recommendation: (a) while there is one native corpus.** Revisit with S3's real-document
   corpora; S2's imported benchmarks bring their own names.
5. **The oracle** (WP5). **Recommendation: not exported as an evaluation** (mapping §9).

### Where each provisional choice lives

All of it is in `src/docularity/export/eee.py`; the mapping document's section is given beside it.

| # | Choice applied | Where to change it | What a change touches |
|---|---|---|---|
| 1 | `unknown` / `other` | `SOURCE_ORGANIZATION`, `EVALUATOR_RELATIONSHIP` (mapping §5, §7) | Record content only. Option (b) adds two options to `export eee` in `cli.py`. |
| 2 | `<adapter>/<adapter>-<version>` | `model_id()` (mapping §2) | The model id, so also the evaluation id, the directory and the file names. Option (b) is an adapter-contract change and needs its own decision. |
| 3 | Baselines exported with `role: baseline` | `_aggregate_record()` sets the role; leaving them out is a filter in `build_export()` (mapping §5) | Which evaluations exist. The tests that compare counts with `attempts.jsonl` change with it. |
| 4 | `docularity-corpus` plus the manifest hash | `EVALUATION_NAME` (mapping §2) | The evaluation name, so also the evaluation id, the directory and the file names. Option (b) is a manifest-schema change and needs its own decision. |
| 5 | Oracle not exported | Nothing to change today: the exporter refuses a score record that matches no attempt (mapping §9) | Decided together with WP5, which defines where the oracle's scores are kept. |

Changing 2 or 4 gives every exported file a new name, because file names are derived from the
evaluation id. That costs nothing while no export has been published: slice 1 only validates
the export (spec §5), and the golden run does not hold one (spec WP9).

## Sources

Read on 2026-12-01. All are documentation or schema files at tag `v0.3.0`, commit
`84c1cb66ec363d907db262778240e2c707242580`:

- Tag list: https://api.github.com/repos/evaleval/every_eval_ever/tags
- Aggregate schema: https://raw.githubusercontent.com/evaleval/every_eval_ever/84c1cb66ec363d907db262778240e2c707242580/every_eval_ever/schemas/eval.schema.json
- Per-sample schema: https://raw.githubusercontent.com/evaleval/every_eval_ever/84c1cb66ec363d907db262778240e2c707242580/every_eval_ever/schemas/instance_level_eval.schema.json
- Licence: https://raw.githubusercontent.com/evaleval/every_eval_ever/84c1cb66ec363d907db262778240e2c707242580/LICENSE
- README (instance-level data, datastore layout, validation): https://github.com/evaleval/every_eval_ever/blob/84c1cb66ec363d907db262778240e2c707242580/README.md
- CONTRIBUTING (UUID naming, `evaluation_id`, timestamps, `source_type`): https://github.com/evaleval/every_eval_ever/blob/84c1cb66ec363d907db262778240e2c707242580/CONTRIBUTING.md
- Conversion guide, Markdown only (`SKILL.md`, `reference/fields.md`, `reference/instance-level.md`, `reference/gotchas.md`, `reference/datastore-gate.md`, `reference/verification.md`): https://github.com/evaleval/every_eval_ever/tree/84c1cb66ec363d907db262778240e2c707242580/.agents/skills/eee-dataset-conversion
- On Inspect and scorer errors: ADR 0022, B4, and its sources
