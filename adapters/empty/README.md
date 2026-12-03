# Baseline: `empty`

The `empty` baseline is a reference point, not an engine (SPEC §3.7). For every supported input it
reports success with an empty output. Every metric must score it at most 0.01 (checked by
`docularity verify`, V6). If one scores it higher, that scorer rewards something other than
content and is suspect. The decision record behind both baselines is
[`docs/decisions/0009-baseline-adapters.md`](../../docs/decisions/0009-baseline-adapters.md).

| | |
|---|---|
| Engine | `docularity empty baseline` `1.0.0` |
| Licence | MIT |
| Configs | `default` |
| Supports | `docx` (lower-cased file extension) |
| Declared deterministic | yes (`nondeterministic: false`) |
| Base image | `python:3.12.16-slim-trixie`, pinned by digest; nothing installed |

## What the entrypoint does

`entrypoint.py` is invoked as `--config <name> /in/<file> /out/result.json`. It always writes exactly
one result file (schema version `1`), atomically (a temporary file in `/out`, then a rename). Its
exit code is 0 whenever that file was written.

| Situation | `status` | `error.type` |
|---|---|---|
| The input is a regular file | `ok` | none (`output.content` is `""`) |
| The input is missing or not a regular file | `error` | `FileNotFoundError` |
| Config other than `default` | `error` | `unknown_config` |
| Extension not in `supports` | `unsupported` | `unsupported_format` |

The document's content is never opened, only its metadata is checked. An unreadable file or a
file that is not a DOCX at all therefore also comes back `ok` and empty. `engine.version` is a
constant kept equal to `engine_version` in `adapter.yaml`.

## Build and test

```sh
docularity adapter build empty   # builds the image reproducibly and pins its digest
docularity adapter test empty    # runs the conformance suite against the pinned image
pytest adapters/empty/tests      # the entrypoint's rules, without Docker
```

The build is reproducible (`docs/decisions/0026-reproducible-image-builds.md`): only the
build inputs reach it (this directory without `adapter.yaml`, `README.md` and `tests/`),
`SOURCE_DATE_EPOCH` is 0, and no layer comes from the build cache, so building the same files
again gives the same digest. The image is labelled
`org.opencontainers.image.licenses=MIT`, `org.opencontainers.image.revision` (the git
tree object name of the build inputs) and `org.opencontainers.image.base.digest` (the digest
the `FROM` line pins).

To run the image by hand, use exactly the harness's isolation flags:

```sh
docker run --rm --network none --read-only --tmpfs /tmp \
  -v "$PWD/in:/in:ro" -v "$PWD/out:/out" \
  docularity/adapter-empty@sha256:<digest> --config default /in/input.docx /out/result.json
```

The container runs as `nobody` (UID 65534), so `/out` must be writable for that user.
