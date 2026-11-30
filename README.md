# docularity

Benchmark any document-processing engine on your documents or on any benchmark,
with built-in quality assurance and standardization.

docularity runs document converters in isolated containers against a corpus
with exact ground truth, scores what they return, and checks its own results
for integrity before you rely on them.

**Status:** v0.1, slice 1 (DOCX input, Markdown output), milestone M0 of three.
What works today is listed under [Status](#status). `SPEC.md` is the
specification; `docs/representation-policy.md` defines what a faithful output is.

## Principles

1. **Engine-neutral.** Every engine runs through the same adapter contract. No
   engine is named or special-cased in the core.
2. **Every attempt counts.** Crashes, timeouts, refusals and malformed output
   score 0 and stay in every mean. The failure rate is always reported.
3. **Ground truth has provenance.** It is a document tree written by a
   registered generator; documents are rendered from it. An engine's output can
   never become ground truth.
4. **Everything is pinned.** Images by digest, the corpus by hash, scorers and
   policy by version. A result comes with its receipt.
5. **Rules are code.** Each integrity rule is a check in `docularity verify`,
   and each check has tests that break a run and expect the check to fire.
6. **Reproducible.** Re-scoring the same attempts reproduces the report byte
   for byte.
7. **Full disclosure.** Reports show every engine, metric and failure. There is
   no composite score and no winner.

## Quickstart

Requirements: Python 3.12 or newer, [uv](https://docs.astral.sh/uv/) and a
running Docker daemon (with the containerd image store, the default in current
Docker Desktop, so that locally built images have a digest).

```sh
uv sync

# 1. Generate the corpus. The same seed always gives the same bytes.
uv run docularity corpus generate --seed 2026 --size 5 --categories prose --out corpus
uv run docularity corpus validate corpus

# 2. Build the engine image. This pins adapters/markitdown/adapter.yaml to the
#    digest of the image you just built.
uv run docularity adapter build markitdown

# 3. Run, score, report, verify.
uv run docularity run run.yaml
uv run docularity score  runs/<run id>
uv run docularity report runs/<run id>
uv run docularity verify runs/<run id>
```

`run.yaml` pins the corpus by the hash of its manifest and refuses to start on
any other corpus. The run directory then holds:

| File | Content |
|---|---|
| `attempts.jsonl` | one record per engine x document x repetition, whatever the outcome |
| `evidence.jsonl` | what Docker reported about each attempt's container (network, mounts, image) |
| `outputs/` | each attempt's `result.json` as the adapter wrote it |
| `receipt.json` | everything the result is pinned to |
| `scores.jsonl` | one score record per attempt; failures score 0 |
| `report.md`, `report.json` | the report |
| `verify.json` | the outcome of the integrity checks |

An interrupted run is resumed by running the same command with
`--run-dir runs/<run id>`. Attempts that already have a record are not repeated.

## How it works

**Corpus.** The generator builds a canonical document tree (headings,
paragraphs, lists, tables, footnotes, headers and footers) and renders the DOCX
from it. The tree is the ground truth. `corpus validate` re-renders every tree
and compares hashes, so a document provably comes from its ground truth.

**Adapters.** One container image per engine. The harness runs each attempt as

```
docker run --rm --network none --read-only --tmpfs /tmp \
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
policy. The policy says which different-looking outputs are equally correct: a
pipe table or an HTML table, a merged cell written once or repeated, typographic
or straight quotes, footnote markers in any form or none. Scorers are versioned,
and declared fixtures (`tests/fixtures/scorers/`) state what each must return
for perfect, equivalent and known-bad outputs.

**Verify.** `docularity verify` runs the integrity checks V1 to V12 of the
specification. A check that is not implemented yet is reported as
`NOT IMPLEMENTED`, never as a pass.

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

- The `default` config is the engine's documented default usage. No tuning.
- The output is passed through unmodified. An adapter does not clean up or
  improve what its engine returns.
- A format the adapter does not support is answered with status `unsupported`,
  an engine failure with status `error`. The harness never skips a document.
- The container has no network, a read-only root filesystem, and may write only
  to `/tmp` and `/out`.

`adapters/markitdown/` is a complete example. Build with
`docularity adapter build <name>`; the conformance suite
(`docularity adapter test <name>`) arrives with milestone M1.

## The representation policy

`docs/representation-policy.md` is owned by the maintainer and versioned; every
score is keyed to a policy version. In short: everything visible in the document
must appear in the output, nothing may be added, and *how* content is
represented is free except where the policy says otherwise. Text is compared
after a fixed normalization (Unicode NFC, typographic quotes and dashes mapped
to ASCII, whitespace collapsed, case kept).

## Status

| Milestone | Scope | State |
|---|---|---|
| M0, walking skeleton | tree model, generator for `prose`, one engine adapter, runner with attempts and receipt, `text_f1`, report, verify V3 and V4 | built, awaiting review |
| M1, contract proven | conformance suite, a second engine, the `empty` and `raw-text` baselines, heading and table metrics, bootstrap confidence intervals | not started |
| M2, slice complete | four engines, the full 200-document corpus in eight categories, verify V1 to V12, full report | not started |

Known limitations are stated in every report.

## Development

```sh
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest            # tests that need Docker are skipped, visibly, without a daemon
```

Design decisions are recorded in `docs/decisions/`. `CLAUDE.md` is the working
agreement for agents contributing to this repository.

## License

MIT. The generated corpus is MIT as well. Engines inside adapter images carry
their own licenses, recorded in each `adapter.yaml`.
