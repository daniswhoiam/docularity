# Adapter: Xberg

This adapter runs [Xberg](https://github.com/xberg-io/xberg) 1.5.4, a document-extraction engine
written in Rust with bindings for many languages, inside a docularity adapter image. It uses the
Python package from PyPI. In slice 1 it converts DOCX input only. The decision record behind it is
[`docs/decisions/0017-xberg-adapter.md`](../../docs/decisions/0017-xberg-adapter.md).

Xberg is maintained by the maintainers of docularity. It runs through the same contract and the
same rules as every other engine: the documented default usage, no tuning and no post-processing.

| | |
|---|---|
| Engine | Xberg `1.5.4`, installed from PyPI as `xberg==1.5.4` (hash-checked) |
| Engine licence | MIT (`LICENSE` in the GitHub repository; PyPI `license_expression`; checked 2026-12-01) |
| Configs | `default` |
| Supports | `docx` (lower-cased file extension) |
| Declared deterministic | yes (`nondeterministic: false`) |
| Base image | `python:3.12.16-slim-trixie`, pinned by digest |
| Image size | about 477 MB (linux/arm64); the engine's wheel installs about 175 MB, including the ONNX Runtime and HEIF libraries it bundles |

## The `default` config

The Python package's README shows this as "Basic Usage"
(<https://github.com/xberg-io/xberg/tree/main/packages/python>, read 2026-11-30), inside an
`async def main()` that it runs with `asyncio.run(main())`:

```python
output = await extract(ExtractInput(kind="uri", uri="document.pdf"))
document = output.results[0]

print(document.content)
```

Without a config, `content` is plain text: "`Plain` is the default `output_format`". The Output
Formats guide (<https://docs.xberg.io/guides/output-formats/>, read 2026-11-30) selects Markdown
with one setting, `ExtractionConfig(output_format="markdown")`, and shows it with the current call
shape as `await extract(ExtractInput(kind="uri", uri="report.pdf"), config=config)` followed by
`output.results[0]`. The entrypoint makes exactly these calls on the input path:

```python
config = ExtractionConfig(output_format="markdown")
output = asyncio.run(extract(ExtractInput(kind="uri", uri="/in/<file>"), config=config))
output.results[0].content  # written to result.json as output.content, unmodified
```

Every other setting keeps its default. In particular no OCR, layout detection, content filter
(headers, footers), chunking, image extraction, language detection, token reduction, LLM or
remote service is configured, and `escape_markdown` and `use_cache` keep their defaults.

## What the entrypoint does

`entrypoint.py` is invoked as `--config <name> /in/<file> /out/result.json` and always writes
exactly one result file (schema version `1`), atomically (a temporary file in `/out`, then a
rename). Its exit code is 0 whenever that file was written.

| Situation | `status` | `error.type` |
|---|---|---|
| Extraction returned a document | `ok` | none (`output.content` is the engine's Markdown) |
| Config other than `default` | `error` | `unknown_config` |
| Extension not in `supports` | `unsupported` | `unsupported_format` |
| The engine raised | `error` | the exception's class name, for example `ParsingError`; `message` is its text, cut at 2000 characters |
| The engine returned no document | `error` | `NoResultError`; `message` lists the per-input errors the engine returned |

`engine.version` is read at run time from the installed `xberg` package metadata.
`adapter_timings.wall_ms` covers the `extract` call, without the import and without building the
input and the config. It is informational: the harness measures each attempt itself.

## Build and test

```sh
docularity adapter build xberg   # builds the image reproducibly and pins its digest
docularity adapter test xberg    # runs the conformance suite against the pinned image
pytest adapters/xberg/tests      # the entrypoint's rules, without Docker or the engine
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
  docularity/adapter-xberg@sha256:<digest> --config default /in/input.docx /out/result.json
```

The container runs as `nobody` (UID 65534). `/out` must be writable for that user and the input
must be readable by it. On a Linux host that usually means a world-writable output directory.

## Runtime environment

- `requirements.lock` holds the whole install: the wheel declares no Python dependencies, so the
  one pin `xberg==1.5.4` is the complete set. It carries the SHA-256 digests PyPI publishes for
  the linux/arm64 and linux/amd64 wheels, and the image installs it with `--require-hashes
  --no-deps` followed by `pip check`. A rebuild therefore installs exactly those files or fails.
  Bytecode is compiled at build time, hash-checked rather than timestamped (the build's
  `SOURCE_DATE_EPOCH` reaches pip through `ARG SOURCE_DATE_EPOCH`).
- Converting a DOCX with this config loads no model and downloads nothing, so no model weights are
  in the image. Importing the engine loads its bundled ONNX Runtime library, and on Docker Desktop
  for arm64 that library prints `onnxruntime cpuid_info warning: Unknown CPU vendor.
  cpuinfo_vendor value: 0` to standard error on every run. No model session is created. See the
  ADR for the evidence.
- `HOME`, `TMPDIR`, `XDG_CACHE_HOME`, `XBERG_CACHE_DIR` and `HF_HUB_CACHE` point into `/tmp`, and
  `HF_HUB_OFFLINE=1` is set, as the engine's Model Sources page describes for offline use. The
  engine's extraction cache is on by default; it writes one entry per conversion under
  `/tmp/.cache/xberg/extraction`, on the container's own tmpfs, so no attempt can see another's.
  `PYTHONDONTWRITEBYTECODE=1` is set and bytecode is compiled at build time.
- A container takes about 0.4 to 0.8 s from `docker run` to exit. The extraction itself takes 8
  to 50 ms for the corpus documents and the probes, and about 0.1 s for a 45,600-word document.

## Known behaviours

These were observed with 1.5.4 on DOCX files written with python-docx. They are recorded so
that scorer fixtures cover what this engine emits. They are not used to tune anything.

- **Headings:** both the `Title` style and `Heading 1` become `#`; `Heading n` becomes n `#` up to
  `######`, and `Heading 7` to `Heading 9` are `######` as well. `Subtitle` is a plain paragraph.
  Formatting and links inside a heading are kept: `## Heading with **bold part** and
  [<u>a link</u>](https://example.com/h)`.
- **Emphasis and links:** `**bold**`, `*italic*`, `***both***`, also inside a word
  (`Mid**word**bold`). A link is `[text](url)`. When the link's run is underlined by direct
  formatting, as python-docx writes links without a `Hyperlink` style, the text is wrapped in
  `<u>`: `[<u>Example site</u>](https://example.org/path?q=1&amp;r=2)`. `&` in a URL is written
  as `&amp;`.
- **Lists:** bullets are `- `, numbered items `1.`. Items nested through `w:ilvl` are indented by
  two spaces under a bullet and three under a number; a level-1 item of the `List Number`
  numbering comes out as a bullet. Paragraphs styled `List Bullet 2`, `List Bullet 3` or `List
  Number 2` are not nested: each run of them is a separate top-level list, and consecutive lists
  are separated by the HTML comment `<!-- end list -->`. Numbering continues across lists that
  share a numbering instance (`3. Number three` after a `List Number 2` item).
- **Tables:** GFM pipe tables, never HTML.
  - The first DOCX row always becomes the Markdown header row, whether or not it is marked as a
    header row.
  - Merged cells are anchor-only (policy 4.1, representation 2): the value stands in the top-left
    cell and the covered cells are empty, for horizontal, vertical and block merges.
  - An empty row is kept as a row of empty cells, and an empty column as empty cells.
  - `|` in a cell is written as `\|` and `<`, `>` as `\<`, `\>`; `*`, `_` and `&` are not escaped.
    Paragraphs inside a cell are joined with a space.
- **Headers and footers:** their text is not in the output. The configuration reference documents
  `include_headers` and `include_footers` as `False` by default.
- **Footnotes:** GFM footnote syntax. The reference `[^1]` is placed at the end of the paragraph
  that holds it, not where it stands in the text. The definitions follow the body, one per
  footnote in `footnotes.xml` (also footnotes nobody refers to), with the text on an indented
  line: `[^1]:` then `    The first footnote text.` A space at the start of the footnote text
  is dropped.
- **Escaping in body text:** `#`, `<`, `>`, `&`, `` ` ``, `~`, `\`, a leading `-`, `+` or `1.`
  and a `---` line are backslash-escaped, so `&amp;` in the text comes out as `\&amp;`. `*`, `_`,
  `|`, `[` and `]` are not escaped, so a paragraph starting with `* ` reads as a list item,
  `_x_` and `a*b*c` read as emphasis, and `[text](target)` reads as a link.
- **Whitespace:** a line break inside a paragraph becomes a space. Leading spaces of a paragraph
  are dropped. Empty paragraphs are dropped. Blocks are separated by one blank line and the output
  ends with a newline. A document with no content gives an empty string.
- **Characters:** typographic quotes, dashes, ellipses, guillemets, umlauts, `ß`, no-break spaces
  (U+00A0, U+202F), and emoji including skin-tone modifiers, ZWJ sequences, variation selectors
  and flags pass through unchanged.
- **Input that is not a valid DOCX:** a corrupt, an empty, a plain-text or a random-bytes file
  named `.docx` raises `ParsingError`, for example "Parsing error: DOCX parsing failed: ZIP error:
  invalid Zip archive: Could not find EOCD".
- **Determinism:** the five corpus documents, ten probes and a 45,600-word document each gave
  byte-identical output in three fresh containers of the pinned image. A linux/amd64 build of the
  same Dockerfile, run under emulation, gave the same bytes for the corpus documents, eight of
  the probes and the long document.
