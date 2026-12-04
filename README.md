# docularity

Benchmark any document-processing engine on your documents or on any benchmark,
with built-in quality assurance and standardization.

docularity runs document converters in isolated containers against a corpus
with exact ground truth, scores what they return, and checks its own results
for integrity before you rely on them.

**Status:** v0.2, slice 1 (DOCX input, Markdown output), in progress. Built:
the harness, adapters for four engines and two baselines, a generator for all
eight corpus categories with two producers, six metrics and the twelve
integrity checks. `run.yaml` is the run spec of slice 1: the four engines and
the two baselines on the frozen corpus of 400 documents. Not done: the
slice's run, its golden copy and the integrity audit.
`docs/checkpoints/` says where each
milestone stands. `SPEC.md` is the specification;
`docs/representation-policy.md` defines what a faithful output is. This
repository publishes no results: a report is something you produce, with a
receipt, by running the commands below.

## Principles

1. **Engine-neutral.** Every engine runs through the same adapter contract. No
   engine is named or special-cased in the core, and a check enforces that.
2. **Every attempt counts.** Crashes, timeouts, refusals and malformed output
   score 0 and stay in every mean. The failure rate is always reported.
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

# 1. Generate the corpus that run.yaml pins: 200 trees, each rendered by two
#    producers, 400 documents. The same seed always gives the same bytes on the
#    same architecture; the pinned hash is the arm64 one.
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
```

`run.yaml` pins the corpus by the hash of its manifest and refuses to start on
any other corpus. The corpus has 25 trees of each of the eight categories. The
second producer converts each tree with LibreOffice in a pinned container, so
generating the corpus needs Docker too. The run directory then holds:

| File | Content |
|---|---|
| `run.json`, `run.yaml` | the identity of the run and the run spec it was started with |
| `attempts.jsonl` | one record per engine x document x repetition, whatever the outcome |
| `evidence.jsonl` | what the container runtime reported about each attempt's container |
| `inputs/`, `outputs/` | the documents as the engines were given them, and each attempt's `result.json` as its adapter wrote it |
| `receipt.json` | everything the result is pinned to |
| `scores.jsonl` | one score record per attempt; failures score 0 |
| `oracle.jsonl` | the scores of each ground truth's own rendering, the `oracle` row of the report |
| `report.md`, `report.json` | the report |
| `verify.json` | the outcome of the integrity checks |

An interrupted run is resumed by running the same command with
`--run-dir runs/<run id>`. Attempts that already have a record are not repeated.

## How it works

**Corpus.** The generator builds a canonical document tree (headings,
paragraphs, lists, tables, footnotes, headers and footers) and renders the DOCX
from it. The tree is the ground truth. Eight categories of 25 documents each:
`prose`, `deep-headings`, `nested-lists`, `tables-simple`, `tables-merged`,
`footnotes`, `header-footer` and `mixed-long`, in German and English, from half
a page to about twenty pages. `corpus validate` renders every tree again and
generates every tree again from its seed, and compares hashes both times, so a
document provably comes from its ground truth and the ground truth from the
generator.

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
`unsupported`).

**Scoring.** Engine output is parsed as Markdown with embedded HTML, the way a
renderer would read it, and compared with the tree under the representation
policy. Four metrics:

| Metric | What it measures |
|---|---|
| `text_f1` | precision, recall and F1 over the multiset of text tokens |
| `heading_f1` | F1 over headings matched by text, at the right level relative to each other |
| `table_cell_f1` | tables paired by content, then F1 over cells at their grid positions, spans included |
| `teds_policy` | tree-edit-distance similarity of table structure; secondary, reported alongside |

Scorers are versioned, and declared fixtures (`tests/fixtures/scorers/`) state
what each must return for perfect, equivalent and known-bad outputs. The
implementer of a scorer is never the only author of its fixtures. Every mean in
a report carries a 95 % bootstrap confidence interval over documents, and every
pair of engines a paired difference with its interval.

**Baselines.** Two adapters are not engines but checks on the scorers: `empty`
outputs nothing and must score at most 0.01 everywhere; `raw-text` dumps the
text without structure and must score at least 0.9 on `text_f1`, at most 0.1 on
`heading_f1` and 0 on `table_cell_f1`. If a baseline leaves its bounds, the
scorers are suspect and `verify` fails.

**Verify.** `docularity verify <run dir>` runs twelve checks and exits non-zero
if any fails. A check never passes because something it needs is missing.

| | Check |
|---|---|
| V1 | Corpus files and ground truth match their hashes and schema; the engines were given the pinned documents |
| V2 | Every image is pinned by digest, ran as pinned, and is what the adapter declares |
| V3 | Exactly engines x documents x repetitions attempts: none missing, none twice, none from another execution |
| V4 | Recomputing every score and aggregate from the stored outputs reproduces the report, failures included |
| V5 | The scorer fixtures pass for the scorers that scored the run |
| V6 | Both baselines ran cleanly and are within their bounds |
| V7 | Every container ran without network |
| V8 | A fresh container and output directory per attempt, and nothing writable shared between attempts |
| V9 | The receipt is complete and pins a clean commit; the report regenerates byte for byte |
| V10 | Ground truth comes from the registered generator and equals no engine output; the corpus is one generator output (one seed, complete, in order) |
| V11 | Adapters declared deterministic give the same output when a sample is converted again |
| V12 | The core contains no engine name and no engine-specific branch |

V11 starts containers, so `verify` needs Docker and the pinned images. Its
sample follows from the run; `--sample-seed N` adds a seed of your own that
whoever made the run could not have known. A run is verified with the checkout
it was made with: V2 compares it with the adapter descriptions, V5 with the
installed scorers.

What `verify` cannot show is stated too: someone who rewrites a run directory
and the checkout consistently is not caught. A run is evidence for whoever made
it and for anyone who can repeat it (`docs/decisions/0008`, `0020`).

## Adding an engine

An engine needs only a directory `adapters/<name>/`. Nothing in the core changes.

```
adapters/<name>/
  Dockerfile       bakes in the engine and every model it needs; must work offline
  adapter.yaml     name, engine, engine_version, image (pinned by digest),
                   configs (a `default` is required), supports, nondeterministic,
                   license, maintainers
  entrypoint       reads /in/<file>, writes /out/result.json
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
  release. No tuning.
- The output is passed through unmodified. An adapter does not clean up or
  improve what its engine returns.
- A format the adapter does not support is answered with status `unsupported`,
  an engine failure with status `error`. The harness never skips a document.
- The container has no network, a read-only root filesystem, and may write only
  to `/tmp` and `/out`. The image declares no volume.
- An output is read and scored within published limits on its size, nesting and
  table size; an output beyond them scores 0 as `unscorable`. Nothing is ever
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

- One input format, one output format, one DOCX producer (python-docx). Engines
  can behave differently on files written by other software.
- The corpus is generated. Results say how engines handle documents built from
  the generator's templates, not documents found in the wild.
- Quality only. Latency, throughput and memory are not measured.
- Reading order, list nesting and emphasis are not scored.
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

```
src/docularity/
  corpus/      tree model, generator, categories, producer, manifest, validation
  adapters/    adapter contract, container runtime, conformance suite (no engine code)
  runner/      run spec, execution, attempts, evidence, receipt
  scoring/     projections, metrics, aggregation, bootstrap, fixture runner
  verify/      V1 to V12
  report/      report model, Markdown rendering, limitations
adapters/      one directory per engine or baseline
schemas/       doctree.v1.json, result.v1.json, manifest.v1.json, receipt.v1.json
docs/          representation-policy.md, decisions/, checkpoints/, agents/
tests/         unit tests, fixtures/scorers, mutation/ (one file per check)
```

Design decisions are recorded in `docs/decisions/`, milestone checkpoints with
their open questions in `docs/checkpoints/`. `CLAUDE.md` is the working
agreement for agents contributing to this repository.

## License

MIT. The generated corpus is MIT as well. Engines inside adapter images carry
their own licenses, recorded in each `adapter.yaml`.
