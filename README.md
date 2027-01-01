<p align="center">
  <img src="docs/assets/logo.svg" alt="docularity logo" width="132">
</p>

<h1 align="center">docularity</h1>

<p align="center">
  <b>Benchmark any document-processing engine</b> on your documents or on any benchmark,<br>
  with built-in quality assurance and standardization.
</p>

<p align="center">
  <img alt="Status: pre-release" src="https://img.shields.io/badge/status-pre--release-orange">
  <a href="https://github.com/daniswhoiam/docularity/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/daniswhoiam/docularity/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white">
  <a href="https://github.com/astral-sh/ruff"><img alt="Ruff" src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json"></a>
  <img alt="Types: pyright strict" src="https://img.shields.io/badge/types-pyright%20strict-2b7489">
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#adding-an-engine">Adding an engine</a> ·
  <a href="#the-representation-policy">Policy</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="#contributing">Contributing</a>
</p>

---

docularity runs document converters in isolated containers against a corpus
with exact ground truth, scores what they return, and checks its own results
for integrity before you rely on them.

> [!NOTE]
> **Pre-release, in active development.** Slices 1 and 1.5 are built and
> reviewed: DOCX input, Markdown output, four engines and two baselines on a
> generated corpus. Slice 2 (published benchmarks scored by their own
> evaluators, with PDFs and page images as inputs) is in progress and not on
> `main` yet. There is no release, interfaces can still change, and the launch
> gate in [`ROADMAP.md`](ROADMAP.md) (section 4) is not met.

```mermaid
flowchart LR
    G["<b>corpus generate</b><br/>ground-truth trees,<br/>documents rendered from them"]
    R["<b>run</b><br/>one isolated container<br/>per attempt, no network"]
    S["<b>score</b><br/>eleven metrics,<br/>failures count"]
    P["<b>report</b><br/>every engine, every failure,<br/>with a receipt"]
    V["<b>verify</b><br/>twelve integrity checks"]
    G --> R --> S --> P --> V
```

## At a glance

| | |
|---|---|
| **Engines** | Adapters for four engines and two baselines, each a container image pinned by digest. A new engine needs one directory and no change to the core. |
| **Corpus** | 400 generated DOCX documents from 200 ground-truth trees, in eight categories, in German and English, each rendered by two producers. |
| **Metrics** | Eleven, in two families that a report never mixes: six of docularity's own, read under the representation policy, and five of the field's (normalized edit distance, TEDS, TEDS-S, GriTS-Con, GriTS-Top). |
| **Integrity** | Twelve checks in `docularity verify`. Each has tests that break a run and expect the check to fire. |
| **Reproducibility** | Every result comes with a receipt. A frozen run is scored again in the test suite and must reproduce its report byte for byte. |

`run.yaml` is the run spec: the four engines and the two baselines on the
frozen corpus of 400 documents. That run was made with the same outputs as the
three runs of slice 1, verified, and frozen under `golden/s1.5/` as a
regression test of the harness itself.

`SPEC.md` is the specification (v0.3), `docs/representation-policy.md` defines what a
faithful output is, and `ROADMAP.md` says what is claimed and what is not yet.
In particular, six of the metrics are docularity's own, and five are the
field's, computed as the field's code computes them. Those five are comparable with
published numbers **in definition only**: the corpus is generated, not
collected, and no other benchmark has scored it. `docs/metrics.md` states every
definition and every difference. This README quotes no result. A report is something you produce, with a receipt, by
running the commands below.

## Principles

1. **Engine-neutral.** Every engine runs through the same adapter contract. No
   engine is named or special-cased in the core, and a check enforces that.
2. **Every attempt counts.** Crashes, timeouts, refusals and malformed output
   score each metric's worst value and stay in every mean. The failure rate is always reported.
3. **Ground truth has provenance.** It is a document tree written by a
   registered generator; documents are rendered from it. An engine's output can
   never become ground truth.
4. **Everything is pinned.** Images by digest, the corpus by hash, scorers and
   policy by version, the harness by commit. A result comes with its receipt.
5. **Rules are code.** Each integrity rule is a check in `docularity verify`,
   and each check has tests that break a run and expect the check to fire.
6. **Reproducible.** Scoring the same attempts again reproduces the report byte
   for byte.
7. **Full disclosure.** Reports show every engine, every metric the run
   computed and every failure. There is no composite score and no winner.

## Quickstart

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), git and a running
Docker daemon with the containerd image store (the default in current Docker
Desktop), so that locally built images have a digest.

```sh
uv sync

# 1. Build the image of the second corpus producer (LibreOffice in a pinned
#    container), then generate the corpus that run.yaml pins: 200 trees, each
#    rendered by two producers, 400 documents. The same seed always gives the
#    same bytes on the same architecture; the pinned hash is the arm64 one.
uv run docularity corpus build-producer
uv run docularity corpus generate --seed 2026 --size 200 --out corpus
uv run docularity corpus validate corpus

# 2. Build the adapter images that run.yaml names. Each build pins
#    adapters/<name>/adapter.yaml to the digest of the image it just built.
#    Commit the pins: a run records the commit of the harness, and verify
#    refuses a run made from changed files.
for name in markitdown docling tika xberg empty raw-text; do
  uv run docularity adapter build "$name"
  uv run docularity adapter test "$name"
done

# 3. Run, score, report, verify.
uv run docularity run run.yaml --jobs 4
uv run docularity score  runs/<run id>
uv run docularity report runs/<run id>
uv run docularity verify runs/<run id>

# 4. Optional: the run as Every Eval Ever records (schema 0.3.0).
uv run docularity export eee runs/<run id>
```

Expect the first pass to take a while. Every image is built without the layer
cache, and the largest engine image is about 2.4 GB. On the machine the frozen
run was made on (an Apple M2 Pro), the run itself took 16 minutes with
`--jobs 4`, scoring 40 seconds and `verify` about 3 minutes.

`run.yaml` pins the corpus by the hash of its manifest and refuses to start on
any other corpus. On an architecture other than arm64 the LibreOffice half of
the corpus has other bytes, so the hash differs there: put the hash that
`corpus generate` printed into `run.yaml` and commit it together with the pins. The corpus has 25 trees of each of the eight categories. The
second producer converts each tree with LibreOffice in a pinned container, so
generating the corpus needs Docker too. The run directory then holds:

| File | Content |
|---|---|
| `run.json`, `run.yaml` | the identity of the run and the run spec it was started with |
| `attempts.jsonl` | one record per engine x document x repetition, whatever the outcome |
| `evidence.jsonl` | what the container runtime reported about each attempt's container |
| `inputs/`, `outputs/` | the documents as the engines were given them, and each attempt's `result.json` as its adapter wrote it |
| `receipt.json` | everything the result is pinned to |
| `scores.jsonl` | one score record per attempt; failures score each metric's worst value |
| `oracle.jsonl` | the scores of each ground truth's own rendering, the `oracle` row of the report |
| `report.md`, `report.json` | the report |
| `verify.json` | the outcome of the integrity checks |

An interrupted run is resumed by running the same command with
`--run-dir runs/<run id>`. Attempts that already have a record are not repeated.

## How it works

**Corpus.** The generator builds a canonical document tree (headings,
paragraphs, lists, tables, footnotes, headers and footers). The tree is the
ground truth. Two producers each render a DOCX from it: python-docx, and our
own ODT writer whose file LibreOffice converts in a pinned container. The two
documents of a tree share their content and nothing of their markup. Eight
categories of 25 trees each: `prose`, `deep-headings`, `nested-lists`,
`tables-simple`, `tables-merged`, `footnotes`, `header-footer` and
`mixed-long`, in German and English, from half a page to about twenty pages.
`corpus validate` renders every tree again and generates every tree again from
its seed, and compares hashes both times, so a document provably comes from
its ground truth and the ground truth from the generator.

**Adapters.** One container image per engine. The harness runs each attempt as

```
docker run --network none --read-only --tmpfs /tmp \
  -v <input dir>:/in:ro -v <fresh output dir>:/out \
  <image@digest> --config <name> /in/<file> /out/result.json
```

(issued as create, start, inspect and remove, so that the harness can record
what Docker itself reports about the container) and decides the outcome itself:
`timeout` if the attempt ran past the limit, `malformed` if `result.json` is
missing or invalid, otherwise the status the adapter reported (`ok`, `error`,
`unsupported`). `docularity score` adds one more: an output that is valid but
exceeds a published limit on nesting or table size is `unscorable`. Every one
of these except `ok` scores each metric's worst value and stays in every mean.
Nothing is retried.

**Scoring.** Engine output is parsed as Markdown with embedded HTML, the way a
renderer would read it, and compared with the tree under the representation
policy. Eleven metrics in two families, which a report shows side by side and
never mixes. The **docularity metrics** read an output under the policy: every
form the policy accepts scores as the reference rendering does.

| Metric | What it measures |
|---|---|
| `text_f1` | precision, recall and F1 over the multiset of body text tokens |
| `region_recall` | recall over the tokens of each distinct header and footer text |
| `footnote_recall` | recall over the tokens of the footnote texts |
| `heading_f1` | F1 over headings matched by text, at the right level relative to each other |
| `table_cell_f1` | tables paired by content, then F1 over cells at their grid positions, spans included |
| `teds_policy` | tree-edit-distance similarity of table structure, tolerant of the policy's merged-cell forms; secondary, reported alongside |

The **field-standard metrics** are computed as the field's own code computes
them, on docularity's reading of which text is body and which tables there
are. They accept none of the policy's alternative forms, except a footnote
marker in a table cell.

| Metric | What it measures |
|---|---|
| `ned` | character edit distance between the body text of the ground truth and of the output, over the longer length; tables left out; lower is better |
| `teds`, `teds_s` | Tree Edit Distance-based Similarity with cell content and on structure alone, as PubTabNet's code computes it |
| `grits_con`, `grits_top` | Grid Table Similarity of cell content and of cell topology, as the table-transformer code computes it |

Each metric says whether higher or lower is better. `ned` is the one where
lower is better: its best value is 0 and its worst 1. The four field-standard
table metrics are averaged over ground-truth tables, not over documents; a
table the output does not have scores 0, and a table the output adds is
counted and not charged. `docs/metrics.md` has every definition, its source
and each difference between the families.

Headers, footers and footnotes must appear in the output, but they are scored
by their own two metrics and are neutral in `text_f1`. Which output text
counts for which of the three is defined in `docs/decisions/0028`, together
with the shapes of output on which that definition is known to fall short
(its section 8; none occurs in the slice-1 corpus).

Scorers are versioned, and declared fixtures (`tests/fixtures/scorers/`) state
what each must return for perfect, equivalent and known-bad outputs. The
implementer of a scorer is never the only author of its fixtures. Every mean in
a report carries a 95 % bootstrap confidence interval, and every pair of
engines a paired difference with its interval. The bootstrap draws trees, each
with both of its documents, because two renderings of one tree are not
independent.

**Baselines and the oracle.** Two adapters are not engines but checks on the
scorers: `empty` outputs nothing and must stay within 0.01 of every metric's
worst value; `raw-text` dumps the text without structure and must score at
least 0.9 on `text_f1`, `region_recall` and `footnote_recall`, at most 0.1 on
`heading_f1`, 0 on `table_cell_f1` and at most 0.01 on the four field-standard
table metrics. The report also has an `oracle` row: `docularity score` renders
every ground truth by the reference renderer and scores it like an engine's
output, and it must stay within 0.01 of the best value of every metric that
applies. Ground truth never enters a container for this. If a baseline or the
oracle leaves its bounds, the scorers are suspect and `verify` fails.

**Verify.** `docularity verify <run dir>` runs twelve checks and exits non-zero
if any fails. A check never passes because something it needs is missing.

| | Check |
|---|---|
| V1 | Corpus files and ground truth match their hashes and schema; the engines were given the pinned documents |
| V2 | Every image is pinned by digest, ran as pinned, and is what the adapter declares |
| V3 | Exactly engines x documents x repetitions attempts: none missing, none twice, none from another execution |
| V4 | Recomputing every score and aggregate from the stored outputs reproduces the report, failures included, for engines, categories, producers and the oracle row |
| V5 | The scorer fixtures pass for the scorers that scored the run |
| V6 | Both baselines ran cleanly, with no failed or unscorable attempt, and are within their bounds; so is the oracle row |
| V7 | Every container ran without network |
| V8 | A fresh container and output directory per attempt, and nothing writable shared between attempts |
| V9 | The receipt is complete and pins a clean commit; the report regenerates byte for byte |
| V10 | Ground truth comes from the registered generator and equals no engine output; the corpus is one generator output (one seed, complete, in order) |
| V11 | Adapters declared deterministic give the same output when a sample is converted again; each image was built from its adapter's files as they are in the checkout |
| V12 | The core contains no engine name and no engine-specific branch |

V11 starts containers, so `verify` needs Docker and the pinned images. Its
sample follows from the run; `--sample-seed N` adds a seed of your own that
whoever made the run could not have known. A run is verified with the checkout
it was made with: V2 compares it with the adapter descriptions, V5 with the
installed scorers.

What `verify` cannot show is stated too. Someone who rewrites a run directory
and the checkout consistently is not caught. The commit a receipt names is
what the runner said. An image's record of the files it was built from can be
set by whoever builds the image by hand. A failed attempt whose records are
deleted before the run is resumed is run again. A run with a config other than
`default` passes; the config is shown in every row of the report. A run is
evidence for whoever made it and for anyone who can repeat it
(`docs/decisions/0008`, `0019`, `0020`, `0035`).

**The golden run.** `golden/s1.5/` holds the small files of the slice-1.5 run
(the same engine outputs as the slice-1 run, scored on eleven metrics), and
the engine outputs as one archive pinned by its hash (kept outside git until
there is a place to publish it; the test says so when it is absent).
`golden/outcomes/` is a small second run in which every outcome occurs. The
golden test scores the archived outputs again and must reproduce the committed
scores and report byte for byte, so a change to a scorer that moves any number
is seen. The frozen files change only together with a scorer, policy or
contract version (`docs/decisions/0033`).

The frozen report (`golden/s1.5/report.md`) names engines and holds their
scores. It is a test fixture, not a finding: the corpus is generated, every
engine ran its `default` config, and no engine's maintainers have reviewed
their adapter yet (`golden/README.md`).

## Adding an engine

An engine needs only a directory `adapters/<name>/`. Nothing in the core changes.
[`docs/adding-an-engine.md`](docs/adding-an-engine.md) is the full guide: every
requirement, and what checks it.

```
adapters/<name>/
  Dockerfile       bakes in the engine and every model it needs; must work offline
  adapter.yaml     name, engine, engine_version, image (pinned by digest),
                   configs (a `default` is required), supports, nondeterministic,
                   license, maintainers
  entrypoint.py    reads /in/<file>, writes /out/result.json
```

The entrypoint is called with `--config <name> /in/<file> /out/result.json` and
writes one file matching `schemas/result.v1.json`:

```json
{
  "schema_version": "1",
  "status": "ok",
  "output": {"format": "markdown", "content": "..."},
  "engine": {"name": "...", "version": "..."},
  "adapter_timings": {"wall_ms": 123}
}
```

Rules for adapters:

- The `default` config is the engine's documented default usage at its current
  release. No tuning. Other settings are a named config of their own, with the
  source of the settings stated in the adapter's folder; they never change
  `default`.
- The output is passed through unmodified. An adapter does not clean up or
  improve what its engine returns.
- A format the adapter does not support is answered with status `unsupported`,
  an engine failure with status `error`. The harness never skips a document.
- The container has no network, a read-only root filesystem, and may write only
  to `/tmp` and `/out`. The image declares no volume.
- An output is read and scored within published limits on its size, nesting and
  table size; an output beyond them scores each metric's worst value as
  `unscorable`. Nothing is ever
  retried. Both are stated in `docs/adapter-contract.md`.

`docularity adapter build <name>` builds and pins the image.
`docularity adapter test <name>` runs the conformance suite against the built
image: ten checks, from the descriptor and the pin over conversion, unknown
configs, unsupported formats and timeouts to offline operation, the read-only
root and determinism. The four engine adapters in `adapters/` are complete
examples; each has a decision record under `docs/decisions/` with the sources
for its default usage.

## The representation policy

`docs/representation-policy.md` is owned by the maintainer and versioned; every
score is keyed to a policy version. In short: everything visible in the document
must appear in the output, nothing may be added, and *how* content is
represented is free except where the policy says otherwise. A pipe table or an
HTML table, a merged cell written once or repeated, typographic or straight
quotes, a footnote marker in any form or none: all equally correct. Text is
compared after a fixed normalization (Unicode NFC, typographic quotes and
dashes mapped to ASCII, whitespace collapsed, case kept).

Where the policy does not decide a case, the scorers' reading is recorded in
`docs/decisions/` and listed as an open question in `docs/checkpoints/`, with
the options and a recommendation, until the maintainer decides it.

## Known limitations

Every report states its own. The ones that hold for slice 1 as a whole:

- One input format and one output format. Two DOCX producers; engines can
  behave differently on files written by other software.
- The corpus is generated, in German and English. Results say how engines
  handle documents built from the generator's templates, not documents found
  in the wild.
- The field-standard metrics are comparable with published results in
  definition only, not in data: no other benchmark has scored this corpus.
  They charge the forms a Markdown pipe table needs for merged cells, which the
  docularity metrics accept.
- No metric scores the order of tables, and only `ned` scores reading order.
- The scorers have named limits (`docs/decisions/0028`, section 8, and
  `docs/metrics.md`, section 8): shapes of output on which a faithful rendering
  does not score a metric's best value. None occurs in the
  slice-1 corpus; a corpus of other documents can hold them.
- Quality only. Latency, throughput and memory are not measured.
- Reading order, list nesting and emphasis are not scored.
- The LibreOffice half of the corpus depends on the machine's architecture;
  the hash that `run.yaml` pins is the arm64 one.
- Adapter images are built locally and pinned to the digest of that build. They
  are not published, so another machine rebuilds and pins them anew, and a run
  can be verified only where its images are.

## Development

```sh
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest            # tests that need Docker are skipped, visibly, without a daemon
```

The suite is large. On eight workers it takes about a quarter of the time. The
tests that need Docker build images under fixed names, so they run in one
process and are skipped, visibly, on workers:

```sh
uv run pytest -n 8 -m "not docker"
uv run pytest -m docker
```

`docularity score` and `docularity verify` use one process per processor
(`--jobs N` to choose). The number changes how long they take and nothing they
write: scores are the same bytes on one process and on many
(`docs/decisions/0036`).

```
src/docularity/
  corpus/      tree model, generator, categories, producer, manifest, validation
  adapters/    adapter contract, container runtime, conformance suite (no engine code)
  runner/      run spec, execution, attempts, evidence, receipt
  scoring/     projections, metrics, aggregation, bootstrap, oracle, fixture runner
  verify/      V1 to V12
  report/      report model, Markdown rendering, limitations
  export/      Every Eval Ever records
adapters/      one directory per engine or baseline
producers/     the LibreOffice image that renders half of the corpus
schemas/       doctree.v1.json, result.v1.json, manifest.v1.json, receipt.v1.json,
               external/ (the Every Eval Ever schema, vendored)
golden/        the frozen slice-1 run and the run of every outcome
docs/          representation-policy.md, metrics.md, adapter-contract.md,
               adding-an-engine.md, every-eval-ever.md, decisions/,
               and the project's own records: checkpoints/, slices/, reviews/
tests/         unit tests, fixtures/scorers, mutation/ (one file per check), golden/
```

[`CONTRIBUTING.md`](CONTRIBUTING.md) has the rules a change follows. Design
decisions are recorded in `docs/decisions/`. The checkpoints, slice plans and
reviews under `docs/` are the record of how the project was built so far; you do
not need them to use docularity or to contribute.

## Roadmap

Each slice proves specific claims with evidence, and ends with a reviewed
checkpoint. [`ROADMAP.md`](ROADMAP.md) has the claims list and the launch gate.

| Slice | What it proves | State |
|---|---|---|
| S1 | Generated DOCX, docularity's own metrics, the adapter contract and the integrity checks | built; reviewed 2026-12-04 |
| S1.5 | The field-standard metrics alongside | built; reviewed 2026-12-07 |
| S2 | Published benchmarks, run faithfully with their official evaluators | in progress |
| S3 | Your documents: private corpora, annotation, ground-truth quality assurance | planned |
| S4 | Remote and commercial engines | planned |
| S5 | Performance | planned |

## Documentation

| Document | What it holds |
|---|---|
| [`VISION.md`](VISION.md) | Why docularity exists, and what it is not |
| [`SPEC.md`](SPEC.md) | The specification: principles, schemas, the adapter contract, metrics, checks |
| [`docs/representation-policy.md`](docs/representation-policy.md) | What a faithful output is |
| [`docs/metrics.md`](docs/metrics.md) | Every metric's definition, its source, and the differences between the families |
| [`docs/adapter-contract.md`](docs/adapter-contract.md) | What an adapter must do, and the published limits |
| [`docs/adding-an-engine.md`](docs/adding-an-engine.md) | How to write an adapter, step by step |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | How to contribute, and the rules every change follows |
| [`docs/rules.md`](docs/rules.md) | Every rule of the project, with the code that implements it and the test that holds it |
| [`docs/decisions/`](docs/decisions/README.md) | The decision records, with everything that was read for them |
| [`docs/checkpoints/`](docs/checkpoints/) | The checkpoint of each milestone and slice, with its evidence |
| [`docs/commit-hashes.md`](docs/commit-hashes.md) | The present hash of each commit that an earlier record cites |

## Contributing

Contributions are welcome: an adapter for a new engine, a wrong score, a rule a
check misses, an adapter that does not run its engine the documented way.
[`CONTRIBUTING.md`](CONTRIBUTING.md) says how, and
[`docs/adding-an-engine.md`](docs/adding-an-engine.md) covers adapters. If you
maintain one of the engines, a review of its adapter and its decision record is
especially welcome; `adapter.yaml` has a `maintainers` field, and engine
maintainers are invited to own their adapter.

docularity has one maintainer and is a pre-release, so answers can take a while.
Security problems are reported privately ([`SECURITY.md`](SECURITY.md)), and the
project follows a [code of conduct](CODE_OF_CONDUCT.md).

## License

MIT. The generated corpus is MIT as well. Engines inside adapter images carry
their own licenses, recorded in each `adapter.yaml`.
