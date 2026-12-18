# Adding an engine

An engine joins docularity as one directory, `adapters/<name>/`. Nothing in the core changes,
and the engine's name appears nowhere under `src/docularity/`. This page lists everything an
adapter must do and says what checks each requirement: a conformance check (`C1` to `C10`, run
by `docularity adapter test`), a test of the suite, or review.

If you maintain the engine yourself, you are especially welcome. Put yourself in the
`maintainers` field of `adapter.yaml`; engine maintainers are invited to own their adapter.

## Before you start

- Python 3.12, [uv](https://docs.astral.sh/uv/) and `uv sync`, as in `CONTRIBUTING.md`.
- A running Docker daemon with the containerd image store, so that an image built locally
  has a digest. It is the default in current Docker Desktop. On Docker Engine, set
  `"features": {"containerd-snapshotter": true}` in `daemon.json`.
- Network access while the image is built. A run itself has none.

## 1. Copy an adapter

Copy `adapters/markitdown/` for an engine that is a Python package, or `adapters/empty/` for
the smallest possible skeleton, and rename the directory. The name is lower-case and becomes
the adapter's name everywhere.

```
adapters/<name>/
  Dockerfile          installs the engine and everything it needs; must work offline
  adapter.yaml        the description of the adapter (below)
  entrypoint.py       reads /in/<file>, writes /out/result.json (any name, any language)
  README.md           the documented usage and its sources, and what you observed
  tests/              tests of the entrypoint that need neither the engine nor Docker
```

## 2. Describe the adapter: `adapter.yaml`

| Field | What it holds | Checked by |
|---|---|---|
| `name` | the directory name | C1 |
| `engine`, `engine_version` | the engine's name and the exact release in the image | C3 compares them with what the entrypoint reports |
| `image` | `docularity/adapter-<name>@sha256:...`; `adapter build` writes the digest | C2 |
| `configs` | a `default` config is required; each has a `description`, and free-form `options` | C1 |
| `supports` | the input formats, as file extensions | C3, C6 |
| `nondeterministic` | `true` only if the engine gives different output for the same input | C10 |
| `license` | the engine's license as an SPDX expression | a test |
| `maintainers` | who answers for the adapter | C1 |

## 3. The `default` config

This is the part that decides whether a comparison is fair.

- **It is the engine's documented basic usage at the pinned release**, with no tuning. Find
  the engine's official documentation, and in the config's `description` quote the documented
  call and give its URL and the date you read it.
- **Its only source is usage documentation.** Do not take a setting, a flag or a
  post-processing step from a benchmark harness, an evaluation script or published results,
  including the engine vendor's own.
- **The output is passed through unchanged.** An adapter does not clean up, reformat or
  improve what the engine returns.

These three are checked by review; a reader can check them too, because the `description`
and the adapter's README carry the sources. An engine can have further, named configs later.
A run with a config other than `default` shows the config in every row of its report.

## 4. The entrypoint

The harness starts one fresh container per attempt:

```
docker run --network none --read-only --tmpfs /tmp \
  -v <input dir>:/in:ro -v <fresh output dir>:/out \
  <image@digest> --config <name> /in/<file> /out/result.json
```

The entrypoint writes exactly one file, `/out/result.json`, matching
`schemas/result.v1.json`:

```json
{
  "schema_version": "1",
  "status": "ok",
  "output": {"format": "markdown", "content": "..."},
  "engine": {"name": "...", "version": "..."},
  "adapter_timings": {"wall_ms": 123}
}
```

| Requirement | Checked by |
|---|---|
| A document in a supported format converts with `default`: status `ok`, exit code 0 | C3 |
| `engine.name` and `engine.version` equal `adapter.yaml`. Report the version the installed engine states, not a constant, so that a drifted image is noticed | C3 |
| Nothing but `result.json` is left in `/out`. Write it to a temporary name and rename it, so that a killed container never leaves half a file | C4 |
| A config that `adapter.yaml` does not declare gives status `error` and exit code 0. The existing adapters use the error type `unknown_config` | C5 |
| A format that `supports` does not list gives status `unsupported`. The existing adapters use the error type `unsupported_format` | C6 |
| A failure of the engine gives status `error` with the exception's type and its message, cut at 2,000 characters. The exit code is 0 whenever the result file was written | review |
| The container needs no network | C8 |
| The container writes only to `/tmp` and `/out`; the root filesystem is read-only | C9 |
| Three fresh containers give the same bytes for the same document, unless the adapter declares `nondeterministic: true`. Find out by trying, not by assuming | C10 |

The harness decides two outcomes itself: `timeout` when the attempt runs past the run's
limit, and `malformed` when `result.json` is missing, invalid or too large. Nothing is ever
retried, and an unsupported document is never skipped: every outcome counts.
`docs/adapter-contract.md` has every status and the limits on an output.

## 5. The image

| Requirement | Checked by |
|---|---|
| Every `FROM` pins its base image by digest | a test, and `adapter build` |
| A remote `ADD` carries `--checksum` | a test, and `adapter build` |
| The engine is pinned to an exact release, and so is every dependency the installer resolves (the Python adapters use a `requirements.lock` with hashes) | review |
| Everything the default usage would download at run time, such as models, is in the image | C8 |
| The container runs as a user other than root | review |
| The image declares no `VOLUME` | review |
| `HOME`, `TMPDIR` and caches point into `/tmp`, because nothing else is writable | C9 |

## 6. Build and test

```sh
uv run docularity adapter build <name>
uv run docularity adapter test <name>
```

`adapter build` builds the image from the adapter's files alone, without the layer cache and
with fixed timestamps, so that the same files give the same digest, and writes that digest
into `adapter.yaml`. `adapter test` runs the conformance suite against the image and ends
with `conformance passed`.

If you change a build input afterwards (anything in the directory except `adapter.yaml`,
`README.md` and `tests/`), build again: a run refuses to start with an image that was built
from other files.

The entrypoint's own tests run with the rest of the suite and need no container:

```sh
uv run pytest adapters/<name>
```

## 7. Open the pull request

The pull request holds the adapter directory and nothing under `src/docularity/`. Include:

- the output of `docularity adapter test <name>`;
- the sources for the `default` config, which are also in `adapter.yaml` and the README;
- what you observed about the engine's output (how it writes headings, lists, tables, merged
  cells, headers, footers and footnotes), as facts with short excerpts. The existing adapter
  READMEs have a "Known behaviours" section for this. It is recorded so that the scorers'
  fixtures cover what the engine emits, and it is never used to tune anything.

Commit the pin that your build wrote. Images are not published yet, so whoever runs the
adapter on another machine builds and pins it again. Each adapter has a decision record
under `docs/decisions/` with its sources; that record is written at merge from what your pull
request states.

If the adapter contract itself stands in the way of your engine, do not work around it in
the adapter. Open an issue: the contract is the same for every engine, and a change to it is
discussed first.

## What happens to results

A run is made by whoever runs the harness, and its report belongs to them. docularity
publishes no leaderboard and accepts no submitted results yet; `ROADMAP.md` says what is
planned. If you find that docularity runs or describes your engine wrongly, open an "engine
is run or represented wrongly" issue.
