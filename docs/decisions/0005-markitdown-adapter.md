# 0005 — MarkItDown adapter

- **Status:** accepted for M0. The image is built and `adapter.yaml` is pinned to
  `sha256:23b75b13d38baec0466958b412ddd71a5b7f153f5e58b29c7e8d22d3d7f8f8b5`, the digest of a local
  build at commit 8e41f2b with Docker Desktop on arm64 macOS. A local build's digest differs
  between machines (checkpoint M0, Q16). Only `docularity adapter test markitdown` is still
  pending (see the end).
- **Date:** 2026-11-30
- **Scope:** `adapters/markitdown/` only. No core code depends on this decision.

## Context

SPEC §2 names MarkItDown as adapter #1. SPEC §3.3 and `src/docularity/adapters/contract.py` fix
the contract: one image per engine, invoked as `--config <name> /in/<file> /out/result.json` with
networking disabled, a read-only root filesystem and a tmpfs at `/tmp`. The image writes one
`result.json`. Slice 1 runs only `default` configs, meaning the engine's documented defaults with
no tuning. CLAUDE.md allows engine usage documentation as a source and forbids porting from other
benchmark harnesses.

## Sources

All were read on 2026-11-30.

1. **Project README:** <https://github.com/microsoft/markitdown> (`main`; the latest release
   shown is v0.1.9, dated 2026-10-21). Sections used:
   - "Python API": "Basic usage in Python" is
     `md = MarkItDown(enable_plugins=False)`, `result = md.convert("test.xlsx")`,
     `print(result.markdown)`.
   - "Optional Dependencies": `[docx]` "Installs dependencies for Word files".
   - "Prerequisites": Python 3.10 through 3.14.
   - "Plugins": plugins are disabled by default.
   - "Security Considerations": `convert()` is "intentionally permissive"; call `convert_local()`
     when only local files are read; "for local-only operations, install only the optional
     dependencies that you need".
   - The repository's licence: MIT.
2. **PyPI:** <https://pypi.org/project/markitdown/> and its JSON API
   <https://pypi.org/pypi/markitdown/json>.
   - Latest release 0.1.9, uploaded 2026-10-21. No later release and no pre-release newer than it.
   - `license_expression: MIT`; `requires_python: <3.15,>=3.10`.
   - The `docx` extra requires `lxml` and `mammoth<2,>=1.12.2`.
   - The PyPI description repeats the README's Python example (`MarkItDown()`,
     `convert(...)`, `.markdown`).
3. **Base image:** Docker Hub tag listing for `library/python` and the registry manifest endpoint
   `https://registry-1.docker.io/v2/library/python/manifests/3.12.16-slim-trixie`. It returned
   `Docker-Content-Digest: sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`
   (an OCI image index covering every architecture).
4. **The engine's own code:** `markitdown/_markitdown.py` in the installed 0.1.9 wheel, read only to
   confirm how `convert()` dispatches a local path. This is the engine under test, not a
   benchmark harness.

## Decision

1. **Default config = the README's basic usage.** The entrypoint calls
   `MarkItDown(enable_plugins=False).convert(str(input_path)).markdown` and writes that string,
   unmodified, as `output.content`. `enable_plugins=False` is passed explicitly because the README
   example does, and it is also the constructor default. No LLM client, style map, Document
   Intelligence or Content Understanding endpoint is configured.
2. **Install `markitdown[docx]==0.1.9`.** This is the extra the README names for Word files.
   `[all]` would add Azure, audio, YouTube, PDF and spreadsheet dependencies, none of which a
   DOCX conversion uses. The README's own security advice is to install only the extras you need.
3. **Lock the whole dependency set.** The Dockerfile lists every package pip resolved for
   `markitdown[docx]==0.1.9` on 2026-11-30, 21 packages, the same set for linux/amd64 and
   linux/arm64. It installs them with `--no-deps --only-binary=:all: --compile` and then runs
   `pip check`. Without the lock, a rebuild could pick up a newer `mammoth` or `markdownify` and
   change the output while `engine_version` still read 0.1.9.
4. **Base image `python:3.12.16-slim-trixie`, pinned by index digest.** Python 3.12 is inside the
   supported range and is the interpreter the adapter was verified with locally (see below).
   Because the digest was resolved through the registry API, the Dockerfile needs no
   `TODO(pin-digest)`.
5. **Runtime environment.**
   - `HOME`, `TMPDIR` and `XDG_CACHE_HOME` are `/tmp`, and `PYTHONDONTWRITEBYTECODE=1` is set.
     These variables are set after the install step, so pip still compiles bytecode into the
     image.
   - The container runs as `nobody` (65534:65534), and the entrypoint is in exec form.
   - `PYTHONHASHSEED` is deliberately not set. If the engine depended on hash order, the
     determinism check should see it rather than have it masked.
6. **Format gate before the engine.** The adapter compares the lower-cased file extension with
   `supports` (`docx`) and answers `unsupported`/`unsupported_format` for anything else without
   calling the engine. The engine itself would accept many other formats, but slice 1 declares
   DOCX only.
7. **Error mapping as the contract states.** Any `Exception` from the import, the constructor or
   `convert()` becomes `status: error`, with `error.type` set to the class name and the message
   set to `str(exc)` cut at 2000 characters. An unknown config becomes `unknown_config`.
8. **Atomic, readable result.** The JSON is written to a `mkstemp` file in `/out`, fsynced,
   made mode 0644 and renamed over `result.json`. Mode 0644 matters because the container user
   is not the host user who reads the file. The exit code is 0 whenever the file was written and
   1 if it could not be.
9. **`wall_ms` covers `convert()` only**, without the module import or the constructor (which
   loads the file-type model). It is informational.
10. **`nondeterministic: false`.** The documentation makes no claim either way. Ten probe
    documents each gave byte-identical `output.content` across seven runs with seven different
    `PYTHONHASHSEED` values.

## Alternatives considered

- **`convert_local()`, as the Security Considerations section recommends.** For a path string
  with no URI scheme, `convert()` calls `convert_local()` directly (source 4), so the output is
  identical. The basic-usage call was kept because "default" is defined as the documented basic
  usage.
- **The `markitdown` CLI** (`markitdown file.docx > out.md`). It uses the same API, but it would
  add stdout encoding handling between the engine and the result, and its errors would arrive as
  exit codes and tracebacks rather than typed exceptions.
- **`markitdown[all]`**, the README's headline install. It is rejected for the reason in
  decision 2. The DOCX converter is the same either way.
- **The upstream `Dockerfile`.** It builds from a source checkout and has its own entrypoint.
  The harness needs a pinned PyPI release and the docularity result contract.
- **Floating transitive dependencies** (pinning only `markitdown`). Rejected because of
  reproducibility (decision 3).
- **Running as root.** The engine does not need root. Root would sidestep one problem: on a Linux
  host, a freshly created output directory (typically mode 0755, owned by the host user) is not
  writable by UID 65534. The runner already takes care of that: it creates every output directory
  with mode 0777 and stages each input as mode 0444 in a 0755 directory
  (`src/docularity/runner/execute.py`). The M0 run confirmed that the container user writes
  `/out/result.json` with Docker Desktop on macOS, whose bind mounts do not enforce host
  ownership the way a Linux host does. A Linux host is still unexercised (see "Still pending").
- **Reading `adapter.yaml` inside the image** for `configs` and `supports`. That would need a
  YAML parser in the image. The two values are mirrored as constants instead and kept in step
  by hand. The conformance suite (SPEC §3.3) exercises unsupported-format handling against the
  built image.
- **`PYTHONHASHSEED=0`.** Rejected because it could mask real nondeterminism (decision 5).

## Verification without Docker

Docker was not running when this was written, so the following was done outside a container.
A run in real containers followed: `adapter build` pinned the image at commit 8e41f2b, and run
`20261130T145637Z-fcee8fbf` executed on it with every attempt `ok` (checkpoint M0).

- A scratch virtualenv with CPython 3.12.12 had the exact Dockerfile install command replayed in
  it. `pip check` reported "No broken requirements found".
- The entrypoint was run as the container runs it (`--config default <in> <out>`, empty
  environment, `HOME` in a scratch directory) on:
  - probe DOCX files covering Title and Heading 1–9, emphasis, a hyperlink, flat and multi-level
    lists, tables with horizontal and vertical merges and a marked header row, a header and a
    footer, a footnote, German and Unicode stress text, and Markdown-significant characters;
  - an upper-case `.DOCX` name, a corrupt and an empty `.docx`, a `.txt` file, a file with no
    extension, a missing input, an unknown config, and an output directory that does not exist.
- Every written `result.json` validated against `schemas/result.v1.json` and
  `docularity.adapters.contract.parse_result`. All exit codes were 0, except 1 for the missing
  output directory.
- The observed Markdown is summarised in `adapters/markitdown/README.md` under "Known
  behaviours".
- `adapters/markitdown/tests/test_entrypoint.py` checks the entrypoint's rules with the engine
  call replaced in-process: the config and format gates, the error mapping and truncation, the
  unmodified pass-through, the single atomic result file and the exit codes. It also checks that
  the entrypoint's mirrored constants, `adapter.yaml` and the Dockerfile's install pin agree.
  pytest's `testpaths` includes `adapters`, so these tests run in the default `pytest` run.

Still pending, and requiring Docker:

- `docularity adapter test markitdown` (milestone M1), which checks offline operation, the
  read-only root and timeouts inside the container.
- Writing `/out` as the non-root container user on a Linux host, where output directories are
  owned by the host user. It is confirmed only on Docker Desktop for macOS (see "Running as
  root" above).
