# Every Eval Ever: how a docularity run maps onto it

- **Schema:** Every Eval Ever **0.3.0**, pinned in `src/docularity/export/eee_schema.py` and
  vendored byte for byte under `schemas/external/every_eval_ever/0.3.0/` (licence and source
  commit in `PROVENANCE.json`).
- **Command:** `docularity export eee <run_dir> [--out DIR]`. The default output directory is
  `<run_dir>/eee`.
- **Code:** `src/docularity/export/eee.py`. **Tests:** `tests/export/test_every_eval_ever.py`,
  `tests/export/test_eee_schema.py`.
- **Decision record:** ADR 0027. **Spec:** `docs/slices/s1-remainder.md`, WP7 and D10.

This document says where every field of docularity's attempt and score records goes in Every Eval
Ever (EEE), which of EEE's required fields are filled from what, what has no home, and what is
left empty. It covers failed and unscorable attempts, and where "engine + config" fits a schema
that was written for language models (ROADMAP §5).

## 1. Shape

| docularity | Every Eval Ever |
|---|---|
| one run | one aggregate record per engine of the run |
| one engine of the run (adapter + config) | one aggregate record (`<uuid>.json`) and its per-sample file (`<uuid>_samples.jsonl`) |
| one metric of the run spec | one entry of `evaluation_results[]`, if the metric applies to at least one document |
| one attempt (engine × document × repetition) | one per-sample record **for each metric that applies to the document** |

EEE asks for one per-sample record per aggregate result: "If an evaluation run reports multiple
aggregate results/metrics for the same sample, emit multiple instance records (one per aggregate
result)". So an attempt on a document that four metrics apply to has four per-sample records, one
per `evaluation_result_id`. A metric that does not apply to a document (a table metric on a
document without tables) has no score there (`value: null` in the score record), so the attempt
has no record for that metric. That matches the report, where such documents are outside the
metric's denominator (ADR 0007). Every attempt has at least one record. If no metric of the run
applied to some document, the export would stop rather than drop that attempt.

The files are laid out as EEE's datastore expects:

```
<out>/data/docularity-corpus/<adapter>/<adapter>-<engine version>/<uuid>.json
<out>/data/docularity-corpus/<adapter>/<adapter>-<engine version>/<uuid>_samples.jsonl
```

**Determinism.** The same run directory always gives byte-identical files:

- The UUID is derived from the evaluation id: the first 128 bits of its SHA-256, with the
  version-4 and variant bits set. EEE's convention is a random `uuid4()`, which would make two
  exports of one run differ. The derived value has the same form and stays unique per
  evaluation id.
- Nothing reads a clock. Both timestamps come from the receipt (§5).
- Aggregate records are written as indented JSON with sorted keys. Per-sample records are compact
  JSON with sorted keys, one per line.
- Engines follow run-spec order, attempts follow the order of the manifest and the repetitions,
  and metrics follow run-spec order.
- No path of the machine appears in any record.

Exporting again into the same directory rewrites the same files. A directory that holds anything
else is refused.

## 2. Identities

| EEE field | Value | From |
|---|---|---|
| `evaluation_name`, `source_data.dataset_name`, collection directory | `docularity-corpus` | constant. The manifest has no name; the corpus is identified by its hash (below). |
| `source_data.additional_details.corpus_manifest_sha256` | the manifest's SHA-256 | the run spec's pin, checked when the run is loaded |
| `model_info.id`, `model_id` | `<adapter>/<adapter>-<engine_version>` | receipt `engines[]` |
| `model_info.name` | `engine` (the engine's display name) | receipt `engines[]` |
| `evaluation_id` | `docularity-corpus/<model id>/<config>/<run_id>-<token>-<scoring>` | receipt `run_id`, `run.json` `token`, the first 8 hex digits of the SHA-256 of the receipt's `scoring` part |
| `evaluation_result_id` | the metric name, for example `text_f1` | run spec `metrics` |
| `metric_config.metric_id` | `docularity.<metric>` | run spec `metrics` |
| `sample_id` | `doc_id` | attempt record |
| `sample_hash` | EEE's documented recipe: SHA-256 of `{"raw": input.raw, "reference": input.reference}` as compact JSON with sorted keys | the manifest's document and ground-truth hashes |

The config is a variant axis. EEE's guidance keeps it out of the model id and puts it in the
evaluation id, so two configs of one adapter are two evaluations of one model, filed in one
directory. The evaluation id also carries a short digest of what scored the run. Re-scoring with
other scorers then gives a new evaluation id, and exporting the same scores again gives the same
one.

Metric names are taken from the run spec and the score records, and scorer versions from the
receipt. No list of metrics is written into the exporter, so `teds_policy`, `region_recall` and
`footnote_recall` will map without any change to it.

## 3. The per-sample record, field by field

| EEE field | Req. | docularity source | Notes |
|---|---|---|---|
| `schema_version` | yes | `EEE_SCHEMA_VERSION` | `0.3.0` |
| `evaluation_id` | yes | §2 | equals the aggregate's |
| `model_id` | yes | §2 | equals the aggregate's `model_info.id` |
| `evaluation_name` | yes | §2 | `docularity-corpus` |
| `evaluation_result_id` | no | metric name | the join key to the aggregate result |
| `sample_id` | yes | attempt `doc_id` | |
| `sample_hash` | no | §2 | the same for every engine on one document |
| `interaction_type` | yes | constant `single_turn` | one document in, one output out |
| `input.raw` | yes | manifest `sha256` of the document, as `sha256:<hex>` | the input is a binary DOCX, so it is referenced by its pinned hash and not inlined |
| `input.reference` | yes | manifest `gt_sha256`, as `[sha256:<hex>]` | the ground-truth tree, referenced by its pinned hash |
| `input.formatted`, `input.choices` | no | — | left out |
| `output.raw` | yes for `single_turn` | the stored `output.content` of `result.json` | `[content]` when the attempt produced an output, `[]` when it did not. Read from the run directory and checked against `output_sha256`. |
| `output.reasoning_trace` | no | — | left out |
| `messages` | no | — | left out (must be null for `single_turn`) |
| `answer_attribution` | yes | `output_sha256` | one entry when there is an output: `source: output.raw`, `extracted_value: sha256:<output_sha256>`, `extraction_method: whole_output`, `is_terminal: true`, `turn_idx: 0`. `[]` when there is none. |
| `evaluation.score` | yes | score record `metrics[m].value` | the metric's worst value for a failure (0 for every metric of slice 1), as recorded by `docularity score` |
| `evaluation.is_correct` | yes | `value` equals the metric's best value | 1.0 for every metric of slice 1; see §7 |
| `evaluation.num_turns`, `tool_calls_count` | no | — | left out |
| `token_usage` | no | — | left out. Engines use no tokens. |
| `performance.latency_ms` | no | attempt `wall_ms` | harness wall time of the whole container run, start-up included. It is not a performance measurement (slice 5). |
| `error` | no | the outcome's status | `null` for success; the status (`error`, `unsupported`, `timeout`, `malformed`, `unscorable`) for a failure. See §6. |
| `metadata` | no | see below | string values only |

`metadata` holds, as strings: `run_id`, `adapter`, `config`, `repetition`, `category`,
`producer`, `input_format`, `attempt_status`, `score_status`, `exit_code`, `started_at`,
`finished_at`, `output_sha256` (only when there is an output), `scorer_version`, and the metric's
`precision`, `recall` and `counts` as canonical JSON.

## 4. Where each field of docularity's records goes

**Attempt record** (`attempts.jsonl`, SPEC §3.4):

| Field | Goes to |
|---|---|
| `run_id` | per-sample `metadata.run_id`; part of `evaluation_id` |
| `engine` (the adapter) | per-sample `metadata.adapter`; `model_info.id`, `model_info.additional_details.adapter` |
| `config` | per-sample `metadata.config`; part of `evaluation_id`; `model_info.additional_details.config` |
| `doc_id` | `sample_id` |
| `repetition` | per-sample `metadata.repetition`. EEE has no field for repetitions: rows of the same document and metric differ only there. |
| `status` | `error` (§6) and `metadata.attempt_status` |
| `output_sha256` | `answer_attribution[0].extracted_value`, `metadata.output_sha256` |
| `wall_ms` | `performance.latency_ms` |
| `exit_code` | `metadata.exit_code` |
| `stderr_tail` | **not exported.** It is up to 4 KB per attempt, would repeat once per metric, and can carry details of the machine the run was on. It stays in `attempts.jsonl`. |
| `started_at`, `finished_at` | `metadata.started_at`, `metadata.finished_at` |

**Score record** (`scores.jsonl`):

| Field | Goes to |
|---|---|
| `run_id`, `engine`, `config`, `doc_id`, `repetition` | as for the attempt record. The export refuses score records that do not match the attempt log one to one. |
| `status` | `error` (§6) and `metadata.score_status` |
| `metrics[m].value` | `evaluation.score` of the row whose `evaluation_result_id` is `m`; `null` means no row |
| `metrics[m].precision`, `recall`, `counts` | `metadata.precision`, `metadata.recall`, `metadata.counts` |

**Receipt, run spec and manifest:**

| Source | Goes to |
|---|---|
| receipt `started_at` | `evaluation_timestamp` (ISO 8601) and `source_metadata.additional_details.started_at` |
| receipt `finished_at` | `retrieved_timestamp` (Unix epoch seconds, exact to the millisecond) and `source_metadata.additional_details.finished_at` |
| receipt `run_id`, `run_spec_sha256`, `corpus_manifest_sha256`, `spec_version`; `run.json` `token` | `source_metadata.additional_details` |
| receipt `engines[]`: `engine`, `engine_version`, `license`, `nondeterministic`, `image_declared`, `image_digest`, `image_id` | `model_info.name` and `model_info.additional_details` |
| receipt `harness` (the run's) | `eval_library.additional_details.run_harness_*` |
| receipt `scoring.harness` | `eval_library.version`, `eval_library.additional_details.git_sha`, `.dirty` |
| receipt `scoring.policy_version`, `scorer_versions` | `metric_config.additional_details`, per-sample `metadata.scorer_version`, `source_metadata.additional_details.policy_version` |
| receipt `scoring.component_versions`, `environment` | `eval_library.additional_details` (`component.<name>`, `package.<name>`, `python`, `unicode_data`) |
| receipt `host.container_runtime` | `generation_config.generation_args.sandbox.type` |
| receipt `host` (everything else) | **not exported** (machine details) |
| run spec `timeout_s` | `generation_args.eval_limits.time_limit` when it is a whole number of seconds; always `generation_config.additional_details.timeout_s` |
| run spec `repetitions`, the engine's `config` | `generation_config.additional_details` |
| run spec `metrics` | `evaluation_results[]`; `source_metadata.additional_details.metrics` |
| manifest per document: `sha256`, `gt_sha256`, `category`, `provenance.producer`, `format` | per-sample `input`, `metadata` |
| manifest overall: counts by category, producer, generator version, format and licence | `source_data.additional_details` |

## 5. The aggregate record, field by field

| EEE field | Req. | Filled from |
|---|---|---|
| `schema_version` | yes | `0.3.0` |
| `evaluation_id` | yes | §2 |
| `evaluation_timestamp` | no | receipt `started_at` |
| `retrieved_timestamp` | yes | receipt `finished_at`. EEE means the time the record was created. A docularity record is a function of the run directory, so its time is the run's: an export made later is the same record. |
| `source_metadata.source_name` | no | `docularity` |
| `source_metadata.source_type` | yes | `evaluation_run`: per-item outputs are what is converted |
| `source_metadata.source_organization_name` | yes | `unknown`. docularity records no publisher (question 1 of ADR 0027). |
| `source_metadata.evaluator_relationship` | yes | `other`. docularity does not record how whoever ran it relates to the engine's developer (question 1). |
| `eval_library.name`, `.version` | yes | `docularity`, the scoring harness's package version |
| `model_info.name`, `.id` | yes | §2 |
| `model_info.developer`, `inference_platform`, `inference_engine` | no | left out: no record holds the engine's developer, and the other two describe how a language model is served |
| `model_info.additional_details.deployment_type` | yes | `self_deployed`: every slice-1 adapter runs as a container that the runner starts on the operator's machine (SPEC §3.3) |
| `model_info.additional_details.model_availability` | yes | `unknown`: the field asks about model weights (§8) |
| `model_info.additional_details` (other keys) | no | `role` (`engine` or `baseline`), `adapter`, `config`, `engine_version`, `license`, `nondeterministic`, `image_declared`, `image_digest`, `image_id` |
| `evaluation_results[].evaluation_name` | yes | `docularity-corpus` |
| `evaluation_results[].source_data` | yes | `source_type: other`, `dataset_name: docularity-corpus`, and the manifest hash and tallies in `additional_details` |
| `metric_config.lower_is_better` | yes | the metric's direction in the scorer registry (S15-Q4): `false` for every metric of slice 1 |
| `metric_config.score_type`, `min_score`, `max_score`, `metric_unit` | no | `continuous`, `0`, `1`, `proportion` |
| `metric_config.metric_id`, `metric_name`, `evaluation_description` | no | `docularity.<metric>`, the metric name, and a sentence naming the scorer and policy versions, the aggregation and the value a failure scores |
| `score_details.score` | yes | the overall mean the report shows (ADR 0007): the mean over the documents the metric applies to of each document's mean over its repetitions, with failures at the metric's worst value |
| `score_details.details` | no | `n_docs`, `n_attempts`, `n_failed`, `failure_rate`, `status_counts` (canonical JSON) |
| `score_details.uncertainty.confidence_interval` | no | the report's interval: `lower`, `upper`, `confidence_level` 0.95, `method` naming the bootstrap version and seed |
| `score_details.uncertainty.num_samples`, `num_bootstrap_samples` | no | the number of documents the mean is over; the number of resamples |
| `score_details.uncertainty.standard_error`, `standard_deviation` | no | left out: the report computes neither |
| `generation_config` | no | §4 |
| `detailed_evaluation_results` | no | `format: jsonl`, `file_path` (the full datastore path of the samples file), `hash_algorithm: sha256`, `checksum`, `total_rows` |

Every docularity metric is declared `continuous` on `[0, 1]`, in the direction the scorer registry
gives it (question S15-Q4, decided (a) on 2026-12-05): higher better for every metric of slice 1.
The range is the score record's: `MetricScore.value` only holds proportions, and a failure scores
each metric's worst value (SPEC principle 2), 0 where higher is better and 1 where lower is
better. A test pins this (`test_scores_are_proportions_where_a_failure_is_at_the_worst_end`),
and others export a metric where lower is better, registered for the test only. A metric that applies to no
document of the corpus has no mean, and EEE's `score` must be a number. That metric therefore has
no result, and it is named in `source_metadata.additional_details.metrics_without_applicable_documents`
rather than dropped silently.

Per-category means are not exported as results of their own. Every per-sample record carries its
`category`, so they can be derived. EEE warns that emitting an overall result together with its
parts invites double counting.

## 6. Failures, `unscorable`, and statuses the mapping does not know

**The choice.** A failed attempt is exported like any other attempt:

- one record for every metric that applies to its document, scored the metric's worst value
  (`0.0` for every metric of slice 1), with `is_correct: false`;
- `error` holds the status: `error`, `unsupported`, `timeout` or `malformed`;
- `output.raw` is `[]` and `answer_attribution` is `[]`, because there was no output;
- the aggregate counts it in `n_attempts`, `n_failed` and `status_counts`, and its worst values
  are in the mean.

**Why.** EEE 0.3.0 has a per-sample `error` field ("Information about any error that occurred
(e.g. timeout, refusal, API error)"), but no vocabulary for it, no convention for the score of a
sample that errored, and no place in the aggregate for failure counts. Harnesses read failures
differently:

- Inspect keeps scorer errors out of its metrics and reports how many there were (ADR 0022, B4).
- docularity's SPEC (principle 2) keeps every failure in every denominator at 0.

The exported score is what `docularity score` recorded, so it is reshaped and not invented, as
EEE's own guidance asks. The `error` field marks every such row, so a consumer who wants
Inspect's reading can drop the marked rows and re-average, and nothing is lost either way. Putting
the status itself into `error`, rather than a free-text message, keeps the value machine-readable
and identical to docularity's status vocabulary. The adapter's own error message (in
`result.json`) and the container's stderr stay in the run directory. Whether to propose a
convention upstream is left to slice 2 (spec WP7).

**`unscorable`** (spec WP3). It is assigned by `docularity score` to an output that is valid but
exceeds a published scoring limit. The attempt record keeps the runner's `ok`; the score record
says `unscorable`. It is represented as a failure that has an output:

- `error: "unscorable"`, the metric's worst value as the score, `is_correct: false` on every
  applicable metric;
- `output.raw` holds the output and `answer_attribution` names it, because the attempt did
  produce one;
- `metadata.attempt_status: ok`, `metadata.score_status: unscorable`;
- it is counted in `status_counts`, so its rate (spec D8) can be read off the aggregate.

The exporter already lists `unscorable` among the failure statuses. The pairing of an `ok`
attempt with an `unscorable` score is accepted exactly when the report accepts it: the export
uses the report's own check (`check_scores_match_attempts`), so WP3's change to that check
applies to both.

**An unknown status stops the export.** A status that is neither `ok` nor a listed failure
raises an error that names it. It is never guessed at and never dropped. A test checks that
every status the score record's type allows has a representation, so widening that type without
extending the mapping fails the suite.

## 7. Where the fit is poor

ROADMAP §5 asks whether "engine + config" maps cleanly onto a schema written for language models.
It maps, but only by convention. These are the poor fits:

1. **Model identity.** `model_info.id` expects a Hugging Face `developer/model` or an API name,
   and the datastore files records under the developer. Engines have neither, and nothing in
   `adapter.yaml` names the engine's developer. docularity uses the adapter name as the namespace
   and the engine version as the model (`<adapter>/<adapter>-<version>`). That is stable and
   neutral, but it is not a developer and will not join with anyone else's record of the same
   engine. EEE resolves ids through its registry, which needs the network, so the export does
   not do it.
2. **Config.** EEE has no typed home for a named engine configuration. It goes into the
   evaluation id (EEE's advice for variant axes) and `generation_config.additional_details`.
   `generation_args` is a closed set of sampling parameters (temperature, top-p, max tokens) that
   do not apply.
3. **`model_availability`** asks whether model weights are open. Some engines have no weights at
   all. `unknown` is the only honest value of the enum, and EEE's gate warns about it. The
   engine's licence is in `additional_details`.
4. **`is_correct`** is required and binary. Every docularity metric is continuous. The export
   sets it to whether the score is the metric's best value (the output matched the ground truth
   fully under that metric): `score == 1.0` where higher is better, `score == 0.0` where lower
   is better. EEE itself says it is meaningful only for binary metrics.
5. **Input and reference.** `input.raw` and `input.reference` are strings meant to hold a prompt
   and its answers. A DOCX and a document tree are referenced by their pinned hashes instead.
6. **`answer_attribution`** assumes one answer extracted from the output. docularity's scorers
   read the whole output through projections, so the entry names the whole output by its hash.
7. **Size.** The one-record-per-metric rule repeats the full output once per applicable metric.
   On the S1 corpus that is a few copies of each output. EEE suggests not re-hosting large
   per-item data; where the records are hosted is slice 2's decision.
8. **Who ran it.** `source_organization_name` and `evaluator_relationship` are required.
   docularity records neither, by design: a run is the same evidence whoever starts it. The export
   writes `unknown` and `other` (question 1 of ADR 0027).
9. **Timestamps.** EEE's `retrieved_timestamp` is "now". docularity's is the run's end, so the
   export stays byte-identical.
10. **Repetitions** have no field. They are distinguished by `metadata.repetition`.
11. **Failure counts** have no field in the aggregate. They go into `score_details.details` of
    every result.
12. **The corpus has no name.** `docularity-corpus` plus the manifest hash identifies it. Two
    records with this name are comparable only if their `corpus_manifest_sha256` agree. EEE has
    no typed dataset version for a source of type `other`.

## 8. What has no home, and stays in the run directory

- Pairwise differences between engines, and their paired intervals. EEE records one system per
  file; a comparison is a consumer's computation.
- Per-category means and intervals (derivable from the per-sample records, §5).
- The baseline bounds of SPEC §3.7, and `verify`'s outcome. They judge the run, not an engine.
- The evidence log (`evidence.jsonl`), the container's stderr and host details.
- The report's known limitations.

Baselines (`empty`, `raw-text`) are attempts of the run, so they are exported like engines and
marked `model_info.additional_details.role: baseline`. A consumer who wants only engines filters
on it (question 2 of ADR 0027).

## 9. The oracle row (recommendation only)

The oracle (spec WP5, D3) is scored but never enters `attempts.jsonl`. **Recommendation: do not
export it as an evaluation.** It is the reference rendering of the ground truth, a check that the
scorers give 1.0 where they must. It is not a system anyone could choose, and as an EEE "model"
it would sit next to engines in every query of the datastore. EEE's own conversion guidance
treats a published random baseline as an exclusion rather than an evaluation, and the oracle is
the same kind of row at the other end. Its result belongs with the report and `verify` (V6). If
the maintainer wants ceilings in EEE, the alternative is a separate aggregate record with
`role: oracle`, outside the attempt counts. WP5 keeps the oracle's records in `oracle.jsonl`, a
file of their own (question Q119, ADR 0031), which the exporter does not read; a test says so.
The exporter still refuses any score record in `scores.jsonl` that matches no attempt, which is
the loud failure wanted.

## 10. Checking an export

`docularity export eee <run_dir>` validates every record against the pinned schema before it
writes anything. It exits 1 and writes nothing if a record is invalid, and exits 2 if the run
cannot be exported (not scored, inconsistent, schema files not the pinned ones). Besides the
schema, it checks the files against each other, as EEE's documentation of its datastore gate
describes:

- each aggregate sits at `data/<collection>/<model id>/<uuid>.json` with its samples file beside
  it;
- `file_path`, `checksum` and `total_rows` match that file;
- every per-sample record carries the aggregate's `evaluation_id` and `model_id`, and names one
  of its results;
- every score lies inside the declared bounds.

EEE's own command-line validator also resolves identities against its registry and checks
uniqueness across its datastore. Both need the network or the datastore, so they are not
reproduced here.

To validate the S1 run's export:

```
docularity export eee <run_dir> --out <empty or previous export directory>
```

Exit code 0 means every record validated against Every Eval Ever 0.3.0.
`pytest tests/export` validates the exports of synthetic runs with an independent validator built
from the vendored files.
