# 0017 — Xberg adapter

- **Status:** accepted for M2
- **Date:** 2026-11-30
- **Scope:** `adapters/xberg/` only. No core code depends on this decision.

## Context

SPEC §2 names Xberg as adapter #4. It is the document-processing engine of docularity's own
maintainers, and SPEC principle 1 says that "every engine, including the maintainers' own, runs
through the same adapter contract". So this adapter follows the template that
`adapters/markitdown/` (ADR 0005) and `adapters/docling/` (ADR 0010) set, with no special
treatment in either direction: one image, invoked as `--config <name> /in/<file>
/out/result.json` with networking disabled, a read-only root filesystem and a tmpfs at `/tmp`,
writing one `result.json`; the `default` config is the engine's documented basic usage with no
tuning; the output is passed through unmodified. Nothing in the adapter was chosen because of
how it would make the engine score.

Xberg is a Rust engine with bindings for many languages. Its Python package bundles OCR, layout
detection and embedding support, whose models it downloads on first use. Whether a DOCX
conversion touches any of that had to be established.

## Sources

All were read on 2026-11-30. Only usage documentation, release metadata and the installed
package were read. The project also publishes benchmark material; none of it was opened, read
or searched (see "What was not read").

1. **PyPI:** <https://pypi.org/pypi/xberg/json> and the simple index
   <https://pypi.org/simple/xberg/>.
   - Latest release 1.5.4, uploaded 2026-11-26 08:19 UTC, not yanked; the index lists 1.0.14,
     1.1.5, 1.2.9, 1.3.0 to 1.3.9 and 1.5.4, and nothing newer.
   - `license_expression: MIT`; `requires_python: >=3.11`; no `requires_dist`.
   - Wheels `cp311-abi3` for manylinux_2_28 aarch64
     (sha256 `a65f73a68e1af18ecb66fc3ac77cca0b4655e21bd54511bb7e582535af5203fb`) and x86_64
     (sha256 `fdcaa63298f7d8b12a85a0d0754b828ec2ee952d507730f5bfce32d274394b35`), musllinux,
     macOS and Windows. The project has no PyPI description.
2. **GitHub README:** <https://github.com/xberg-io/xberg> (`main`, `README.md`).
   - Installation, Python: `pip install xberg`; for archived versions
     `--extra-index-url https://xberg-io.github.io/python-wheels/simple/`, because "PyPI keeps
     all releases in the current minor and the latest stable patch of each older minor".
   - "Output Formats (6)": Plain, Markdown, Djot, HTML, JSON, DocTags.
   - CLI: "14 commands: `extract`, `batch`, ..."; Docker: `docker pull
     ghcr.io/xberg-io/xberg:latest`; "Run in API, CLI, or MCP modes".
   - Licence: MIT.
3. **Python package README:** <https://github.com/xberg-io/xberg/tree/main/packages/python>.
   - "There are no optional extras to install. The wheel bundles the feature set for your
     platform [...] so `pip install xberg` is all you need."
   - "Basic Usage":
     ```python
     output = await extract(ExtractInput(kind="uri", uri="document.pdf"))
     document = output.results[0]

     print(document.content)
     ```
     inside an `async def main()` run with `asyncio.run(main())`.
   - Exceptions: `XbergError` (base), `ParsingError`, `ValidationError` and others.
4. **GitHub releases:** <https://api.github.com/repos/xberg-io/xberg/releases>. `v1.5.4` was
   published 2026-11-25. `v1.5.5` was published 2026-11-30 12:48 UTC as a release with no
   assets; at the time of writing it was on neither PyPI nor the archive index
   <https://xberg-io.github.io/python-wheels/simple/xberg/>, which ends at 1.5.4.
5. **Documentation site** <https://docs.xberg.io>, read through its plain-text exports
   (<https://docs.xberg.io/llms.txt>, `/_llms-txt/get-started.txt`, `/_llms-txt/guides.txt`,
   `/_llms-txt/reference.txt`). Pages used:
   - Quick Start (<https://docs.xberg.io/getting-started/quickstart/>) and Extraction Basics
     (<https://docs.xberg.io/guides/extraction/>), "Extract One Input":
     `output = await extract(ExtractInput(kind="uri", uri="document.pdf"))`,
     `print(output.results[0].content)`.
   - Output Formats (<https://docs.xberg.io/guides/output-formats/>): "`output_format` sets the
     format of the `content` field"; "Layout detection is off by default, and `Plain` is the
     default `output_format`"; the table lists "`Plain` (default) | Raw extracted text with
     minimal formatting" and "`Markdown` | Markdown-formatted content"; the example
     ```python
     config = ExtractionConfig(output_format="markdown")
     result = extract("document.pdf", config=config)
     print(result.content)  # Markdown-formatted
     ```
     and, under "Table Identity and Anchors", the same setting with the current call shape:
     `config = ExtractionConfig(output_format="markdown", table_anchors=True)`,
     `output = await extract(ExtractInput(kind="uri", uri="report.pdf"), config=config)`,
     `result = output.results[0]`.
   - CLI Usage (<https://docs.xberg.io/cli/usage/>): "`--content-format` (alias:
     `--output-format`) sets the format of extracted text content", with
     `xberg extract document.pdf --content-format plain` marked "(default)" and
     `xberg extract document.pdf --content-format markdown`.
   - Configuration Reference (<https://docs.xberg.io/reference/configuration/>):
     `ContentFilterConfig.include_headers` and `include_footers` default to `False`;
     `include_footnotes` has "No effect currently" for formats other than PDF and DOC;
     `ExtractionResult` has `results`, `errors` ("Non-fatal per-input errors") and `summary`.
   - Configuration guide (<https://docs.xberg.io/guides/configuration/>): "Automatic discovery is
     a CLI and server feature"; environment overrides are applied by `serve` and `mcp`.
   - Environment Variables (<https://docs.xberg.io/reference/environment-variables/>):
     `XBERG_CACHE_DIR` overrides the cache root (default `$XDG_CACHE_HOME/xberg/` on Linux);
     `XBERG_CACHE_ENABLED` defaults to `true`; `XBERG_OUTPUT_FORMAT` defaults to `plain`.
   - Model Sources (<https://docs.xberg.io/reference/model-sources/>): "Xberg downloads ML models
     from the HuggingFace Hub on first use"; for offline hosts "the same variables, plus offline
     mode": `XBERG_CACHE_DIR`, `HF_HUB_CACHE` and `HF_HUB_OFFLINE=1`, which "makes every Hub
     lookup local-only, so a missing model fails immediately".
   - The Python API reference (<https://docs.xberg.io/reference/api-python/>) is headed
     "v1.5.5", one patch ahead of the newest installable release.
6. **The engine's own package:** the 1.5.4 wheel for manylinux_2_28 aarch64, downloaded and
   checked against the PyPI digest above, read only to confirm what the documented calls are.
   This is the engine under test, not a benchmark harness.
   - `METADATA` has no `Requires-Dist`; the wheel holds the `xberg` Python package, the native
     module `_xberg.abi3.so` and bundled copies of ONNX Runtime 1.24.2, libheif, libde265 and
     libaom. It installs no console script.
   - `xberg/api.py`: `extract` is `async def extract(input, config=None)`.
   - `xberg/options.py`: `ExtractionConfig` defaults include `output_format = "plain"`,
     `use_cache = True`, `enable_quality_processing = True`, `escape_markdown = True`,
     `layout = None`, `ocr = None`.
7. **Base image:** the same `python:3.12.16-slim-trixie` index digest as ADRs 0005 and 0010.

### What was not read

The README links to a benchmarks page and its sponsors section mentions benchmarks; the
releases listing (source 4) contains pre-releases titled "Benchmark Results ...". None of these
was opened, and no benchmark or evaluation directory, script, configuration or result of the
project was looked at. Sections of the documentation exports that concern benchmarks were
skipped.

## Decision

1. **Default config = the documented basic usage, with Markdown selected as the content format.**
   The entrypoint builds `config = ExtractionConfig(output_format="markdown")`, calls
   `asyncio.run(extract(ExtractInput(kind="uri", uri=str(input_path)), config=config))` and
   writes `results[0].content`, unmodified, as `output.content`. Slice 1 asks every engine for
   Markdown. This engine's content format is plain text unless the caller asks otherwise, and
   the Output Formats guide gives exactly one setting for Markdown; the brief for this adapter
   names that case ("the default config is the one the documentation presents as the basic way
   to get Markdown"). The call shape (`ExtractInput(kind="uri", ...)`, `config=` by keyword,
   `results[0].content`) is the one the Python package README's Basic Usage and the guide's
   table-anchors example use. The guide's short Markdown example (`extract("document.pdf",
   config=config)` returning the document) does not match the current API, in which `extract`
   takes an `ExtractInput` and returns an envelope. No other setting is passed: no OCR, layout
   detection, content filter, chunking, image extraction, language detection, token reduction,
   LLM or remote service. The `extract` coroutine runs in a fresh event loop through
   `asyncio.run`, which is what the README's `asyncio.run(main())` does.
2. **Install the documented package, pinned and hash-checked.** `pip install xberg` is the
   documented install and the package has no extras. The wheel declares no Python dependencies,
   so `requirements.lock` holds one pin, `xberg==1.5.4`, with the SHA-256 digests PyPI
   publishes for the manylinux_2_28 aarch64 and x86_64 wheels. The Dockerfile installs it with
   `--require-hashes --no-deps --only-binary=:all: --compile`, then runs `pip check` ("No broken
   requirements found"). pip verifies the downloaded file against the digests and refuses any
   other file. The installed set is `xberg 1.5.4` plus the base image's `pip 25.0.1`.
   - **Why a lock file here.** The two earlier engine adapters list their pins on the `RUN`
     line. pip accepts `--hash` only in a requirements file, and this brief asks for downloads
     to be verified against their published checksums, so the pins moved into a file.
   - **linux/amd64.** A build of the same Dockerfile with `--platform linux/amd64` resolved the
     x86_64 wheel, accepted its digest and passed `pip check`. Run under emulation, it gave
     byte-identical output to the arm64 image for every document tried (see "Verification").
3. **Version 1.5.4.** It is the newest release on PyPI and on the project's archive index. The
   `v1.5.5` tag (source 4) had no installable files anywhere when this was written. Moving to it
   means rebuilding with a new lock; see the open points.
4. **No model weights in the image.** Converting a DOCX with this config loads no model and
   downloads nothing; the evidence is under "Verification". Layout detection, OCR and embeddings
   are off by default and are what the documented model downloads are for. If a later config or
   format needs a model, it is fetched at build time with `xberg cache warm` (or the Python
   equivalent) into `XBERG_CACHE_DIR` and `HF_HUB_CACHE`, the documented offline mechanism.
5. **Runtime environment.**
   - `HOME`, `TMPDIR` and `XDG_CACHE_HOME` are under `/tmp`. `XBERG_CACHE_DIR=/tmp/.cache/xberg`
     and `HF_HUB_CACHE=/tmp/.cache/huggingface/hub` put both of the engine's cache roots on the
     tmpfs, and `HF_HUB_OFFLINE=1` makes any Hub lookup fail at once (source 5, Model Sources).
     A run with `XBERG_CACHE_DIR` pointing elsewhere showed that the engine honours it.
   - The extraction cache (`use_cache`, on by default) is left on, because turning it off would
     be a non-default setting. It writes one entry per conversion under
     `/tmp/.cache/xberg/extraction`. Each attempt runs in a fresh container with a fresh tmpfs,
     so a cached result can never be served to another attempt.
   - No `XBERG_*` variable other than the cache root is set; in particular not
     `XBERG_OUTPUT_FORMAT`, because the config is set in the call.
   - `PYTHONDONTWRITEBYTECODE=1`, with bytecode compiled at build time. `PYTHONHASHSEED` is not
     set, as in ADR 0005.
   - The container runs as `nobody` (65534:65534); the engine needs no write access outside
     `/tmp` and `/out`. The entrypoint is in exec form. There is no `VOLUME`.
6. **Format gate, error mapping and result writing as in ADRs 0005 and 0010.** Only a
   lower-cased `docx` extension reaches the engine; anything else is
   `unsupported`/`unsupported_format`. An unknown config is `unknown_config`. Any `Exception`
   from the import, the input or config constructors or `extract` becomes `status: error` with
   the class name (for invalid DOCX files `ParsingError`) and the message cut at 2000
   characters. The result is written atomically with mode 0644, and the exit code is 0 whenever
   it was written.
7. **An envelope without a document is an error named `NoResultError`.** The documented call
   reads `results[0]`, and the envelope carries per-input errors next to the results. If
   `extract` returns no document, the adapter reports `NoResultError` with the engine's
   `error_type: message` pairs instead of a bare `IndexError`. No input tried produced that
   case: every failure raised.
8. **`wall_ms` covers the `extract` call**, without the import and without building the input
   and config objects. It is informational.
9. **`engine.version`** is read at run time from the `xberg` distribution.
10. **`nondeterministic: false`.** The documentation makes no claim either way. Every document
    tried gave byte-identical output in three fresh containers (see "Verification").

## Alternatives considered

- **The plain-text default** (`extract(...)` without a config). It is the engine's literal
  default, but its output is "raw extracted text with minimal formatting", not Markdown, and the
  slice benchmarks DOCX to Markdown. The documentation's own way to get Markdown is decision 1.
- **The `xberg` CLI** (`xberg extract document.docx --content-format markdown`). The Python
  wheel installs no CLI; the CLI ships through an install script, Homebrew, Scoop, Cargo and the
  container images. It would also add config-file discovery and stdout handling between the
  engine and the result.
- **The published container image** (`ghcr.io/xberg-io/xberg`, or `xberg-cli`). It is built
  around the CLI and the server, and the adapter needs a pinned release with the docularity
  result contract on the same pinned Python base as the other engine adapters. The PyPI wheel
  installs and runs on linux/arm64, which is what the brief prefers.
- **`XBERG_OUTPUT_FORMAT=markdown`** instead of the config argument. The environment variables
  reference documents it, but the configuration guide says environment overrides are applied by
  the server and MCP modes; the Python call takes its config as an argument.
- **Other content formats** (HTML, Djot, JSON, DocTags). Not Markdown.
- **Opt-in settings** such as `content_filter` with `include_headers`/`include_footers`,
  `table_anchors`, `escape_markdown=False`, or `use_cache=False`. All are non-default and would
  be tuning.
- **Floating or unhashed pins.** Rejected for reproducibility (decision 2).
- **Running as root.** Not needed; see ADR 0004 rule 18.

## Verification

Docker 29.8.0 (Docker Desktop, containerd image store, linux/arm64).

- `docularity adapter build xberg` built and pinned
  `docularity/adapter-xberg@sha256:cc53a7ba2b6fc3e2d1b6902b33e2f3ff1e3ee87831aefb4e452a5e05b93f86a9`.
  `docker image inspect` reports 477,006,315 bytes (about 477 MB). The engine's package takes
  145 MB and its `xberg.libs` directory 29 MB; the native module alone is 120 MB.
  `/opt/adapter/entrypoint.py` and `/opt/adapter/requirements.lock` in the image are
  byte-identical to the files here.
- `docularity adapter test xberg` passed all ten checks against the pinned image.
- Every run below used the harness's flags exactly: `docker run --rm --network none --read-only
  --tmpfs /tmp -v <in>:/in:ro -v <out>:/out <image@digest> --config <name> /in/<file>
  /out/result.json`, each input staged alone as `input.<ext>` (mode 0444) and each output
  directory fresh with mode 0777. Every `result.json` validated with
  `docularity.adapters.contract.parse_result`, had mode 0644, every container exited 0, and every
  output directory held exactly `result.json`.
- Inputs: the five corpus documents (`corpus/docs/prose-000` to `prose-004`); ten probes written
  with python-docx covering Title, Subtitle and Heading 1–9, emphasis, hyperlinks (also inside a
  heading), bulleted and numbered lists by style and nested through `w:ilvl`, tables with and
  without a marked header row, horizontal, vertical and block merges, an empty row and column,
  cells with `|`, `*`, `_`, `<b>` and two paragraphs, a header, a footer, two footnotes added to
  the package by hand, German text with typographic quotes, U+00A0, U+202F and emoji,
  Markdown-significant characters at paragraph starts and inside words, and an empty document;
  and a document of 45,600 words in 60 sections with 60 tables and 180 list items.
- Failure inputs: a truncated, an empty, a plain-text and a random-bytes `input.docx` each gave
  `status: error`, `error.type: ParsingError` (for example "Parsing error: DOCX parsing failed:
  ZIP error: invalid Zip archive: Could not find EOCD"); `input.xyz` gave
  `unsupported`/`unsupported_format`; config `fancy` gave `error`/`unknown_config`.
- **No model, no download.** A diagnostic script ran the adapter's own `run()` on the eight main
  probes inside the pinned image with the harness's flags, then reported:
  - the only Python modules of the engine loaded were `xberg`, `xberg._xberg`, `xberg.api`,
    `xberg.exceptions`, `xberg.options` and `xberg.progress`;
  - the shared libraries mapped were the native module, its bundled ONNX Runtime, libheif,
    libde265 and libaom (all linked into the native module and loaded on import; nothing new
    was mapped during extraction) and system libraries;
  - nothing had been written under `/tmp` except the extraction cache
    (`/tmp/.cache/xberg/extraction`, one entry per conversion); no Hugging Face cache, layout
    or OCR directory existed. The image contains no model files, so no inference session can
    have been created.

  The same script with networking enabled and `HF_HUB_OFFLINE` unset wrote exactly the same,
  so nothing is fetched even when it could be.
- **Determinism.** On the pinned image, the five corpus documents, the ten probes and the long
  document each ran three times in fresh containers and gave one output each; the conformance
  suite's C10 passed. A linux/amd64 build of the same Dockerfile, run under emulation, gave the
  same bytes as arm64 for the corpus documents, the eight main probes and the long document.
- **Time.** One container takes 0.36 to 0.83 s from `docker run` to exit on arm64; importing the
  engine takes about 0.16 s. `wall_ms` (the `extract` call) was 8 to 46 ms for the corpus
  documents and probes; the largest corpus document, `prose-003` (about 7,000 words), took 30
  to 46 ms inside a container run of 0.73 to 0.83 s. The 45,600-word document took 82 to 105 ms
  inside a run of 0.54 to 0.56 s. Under amd64 emulation runs took 0.84 to 1.01 s (3.7 s for the
  first). A twenty-page document is far inside the 60 s timeout.
- `adapters/xberg/tests/test_entrypoint.py` checks the entrypoint's rules with the engine
  replaced in-process, including that the `default` config makes exactly the documented calls
  and that an envelope without a document is reported with the engine's errors, and checks that
  the entrypoint's constants, `adapter.yaml`, the lock and the Dockerfile's install, offline
  settings and user agree.
- **Independent review, same day, on the pinned image.**
  - PyPI's JSON API still lists 1.5.4 as the newest release, with exactly the two digests in the
    lock. The `v1.5.5` GitHub release still has no files, and the archive index ends at 1.5.4.
    The quotes under "Sources" were checked against the pages cited.
  - `/opt/adapter/entrypoint.py` and `requirements.lock` in the image are byte-identical to the
    files here. The image history matches the Dockerfile. The installed distributions are
    `xberg 1.5.4` and `pip 25.0.1`, and the image holds no `*.onnx`, `*.safetensors`, `*.gguf`
    or `*.traineddata` file.
  - Inputs, each run three times in fresh containers with the harness's flags:
    - all 25 corpus documents (`prose-000` to `prose-024`);
    - seven new probes: Title, Subtitle and Heading 1–9; lists nested through `w:ilvl`; tables
      with a header row, with merges, with empty rows and with awkward cells; a header, a footer
      and a footnote; typographic and Markdown-significant characters; an embedded and an
      externally linked picture; an empty document; and a 40-section document with 40 tables.

    Each gave one output, and every result was valid, had mode 0644, was alone in `/out` and
    came with exit code 0. Four of the documents gave the same output with one CPU, two CPUs and
    all CPUs.
  - Network and writes. The adapter ran with networking enabled, sharing its network namespace
    with a packet sniffer. Four conversions used the image's environment and four used
    `HF_HUB_OFFLINE=0`, both picture probes among them; none sent a packet. With a writable root,
    `docker diff` showed only the `/in` and `/out` mount points. Under `/tmp`, only the extraction
    cache was written.
  - Failure inputs:
    - `ParsingError`: a truncated, an empty, a plain-text and a random-bytes `input.docx`, and a
      DOCX without `word/document.xml`.
    - `ok`: an HTML file and a plain ZIP archive named `input.docx`, and a DOCX whose
      `document.xml` is cut in half. By default the engine detects the format from the content
      and recovers what it can.
    - `unsupported`: `input.xyz` and a name without an extension. `INPUT.DOCX` converts.
  - An inline picture becomes `![Picture 1](image_0.bin)`. The alt text is the drawing's name,
    and the file name is the engine's own; no file is written. Pictures are not in slice 1.
  - A mutation sweep made 68 single changes to the entrypoint, the Dockerfile, the lock and
    `adapter.yaml`. The tests caught all but three harmless or build-time-caught changes: JSON
    written ASCII-escaped, another name for the temporary file, and a wrong hash, which pip
    refuses at build time. Three earlier survivors are now caught by added tests:
    - `wall_ms` in seconds;
    - a timer that misses `extract`, or that also covers building the input and the config;
    - a Dockerfile that copies the entrypoint somewhere its `ENTRYPOINT` does not run.
  - The conformance suite passed all ten checks again.

## Observed output

`adapters/xberg/README.md` ("Known behaviours") records how this engine's Markdown represents
each construct the probes covered, so that scorer fixtures can cover it. The points that matter
most for scoring:

- `Title` and `Heading 1` both become `#`, so the title and the first-level headings share one
  level; `Heading 2` to `Heading 6` follow as `##` to `######`, and `Heading 7` to `Heading 9`
  are capped at `######`.
- Headers and footers are absent from the output (documented default `include_headers` and
  `include_footers` = `False`). Footnotes are present as GFM footnotes; the reference marker is
  moved to the end of its paragraph.
- Merged cells are anchor-only (policy §4.1, representation 2). The first table row always
  becomes the GFM header row. Empty rows and columns are kept as empty cells.
- Link text is wrapped in `<u>` when the link run is underlined by direct formatting, which is
  how the python-docx producer writes links; lists in separate list styles are separated by
  `<!-- end list -->`. These are the only HTML the engine emitted.
- `*`, `_`, `|`, `[` and `]` in text are not escaped, so literal text such as `*clearance
  items*` (present in corpus documents `prose-001` and `prose-003`) is read as emphasis by any
  Markdown parser, and `[text](target)` as a link. `#`, `<`, `>`, `&` and line-leading list
  markers are escaped.

What the harness's own projection (`docularity.scoring.candidate.project_markdown`) made of the
outputs is recorded for the orchestrator in the adapter's hand-over notes; it was not used to
change anything here.

## Open points for the maintainer

- **One non-default setting.** The `default` config passes `output_format="markdown"`, because
  the engine's literal default content format is plain text and the documentation's way to get
  Markdown is that one setting. Options: (a) keep it, as the documented way to obtain the
  slice's output format; (b) run the literal default and score plain text as Markdown.
  Recommendation: (a).
- **Headers and footers.** They are missing from this engine's default output, so it will lose
  recall on the `header-footer` category, as Docling does (ADR 0010). That is the documented
  default; turning them on would be tuning. Recommendation: no change; the per-category report
  shows it.
- **Release 1.5.5.** It was tagged on 2026-11-30 without installable files. Options: (a) stay
  on 1.5.4 for slice 1; (b) re-pin to the newest release on PyPI right before the M2 run.
  Recommendation: (b), with the same verification (lock digests, conformance, determinism) and a
  note in this ADR, so the report does not benchmark a release that is already superseded.
- **PyPI retention.** The project removes older patch releases from PyPI once a newer minor is
  out (source 2) and keeps every file on its archive index. A rebuild of this image after that
  point fails at the download. Options: (a) leave the Dockerfile on PyPI and add the archive
  index when it is needed; (b) add the documented archive index now
  (`--extra-index-url https://xberg-io.github.io/python-wheels/simple/`); the hash pins make
  either source safe. Recommendation: (b) once the pin is final for M2, since it changes no
  installed byte.
