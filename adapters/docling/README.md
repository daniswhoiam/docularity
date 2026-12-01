# Adapter: Docling

This adapter runs [Docling](https://github.com/docling-project/docling) 2.155.0, an open-source
Python library that parses documents into its own document model and exports them, inside a
docularity adapter image. In slice 1 it converts DOCX input only. The decision record behind it
is [`docs/decisions/0010-docling-adapter.md`](../../docs/decisions/0010-docling-adapter.md).

| | |
|---|---|
| Engine | Docling `2.155.0`, installed from PyPI as `docling==2.155.0` |
| Engine licence | MIT (`LICENSE` in the GitHub repository; PyPI `license_expression`; checked 2026-12-01) |
| Configs | `default` |
| Supports | `docx` (lower-cased file extension) |
| Declared deterministic | yes (`nondeterministic: false`) |
| Base image | `python:3.12.16-slim-trixie`, pinned by digest |
| Image size | about 2.4 GB (linux/arm64), almost all of it the packages `docling` installs; PyTorch alone is about 0.7 GB |

## The `default` config

`default` is the documented basic usage. The Usage page
(<https://docling-project.github.io/docling/usage/>, read 2026-11-30) gives it as:

```python
from docling.document_converter import DocumentConverter

source = "https://arxiv.org/pdf/2408.09869"  # file path or URL
converter = DocumentConverter()
doc = converter.convert(source).document

print(doc.export_to_markdown())  # output: "### Docling Technical Report[...]"
```

The GitHub README and the PyPI page show the same calls. The entrypoint makes exactly these calls
on the input path:

```python
DocumentConverter().convert("/in/<file>").document.export_to_markdown()
# written to result.json as output.content, unmodified
```

No argument is passed to any of the three calls. In particular no format option, pipeline option,
backend option, artifacts path, enrichment, OCR setting or remote service is configured. For a
DOCX file the converter's defaults select its Word backend and its simple pipeline.

## What the entrypoint does

`entrypoint.py` is invoked as `--config <name> /in/<file> /out/result.json` and always writes
exactly one result file (schema version `1`), atomically (a temporary file in `/out`, then a
rename). Its exit code is 0 whenever that file was written.

| Situation | `status` | `error.type` |
|---|---|---|
| Conversion returned | `ok` | none (`output.content` is the engine's Markdown) |
| Config other than `default` | `error` | `unknown_config` |
| Extension not in `supports` | `unsupported` | `unsupported_format` |
| The engine raised | `error` | the exception's class name; `message` is its text, cut at 2000 characters |

`engine.version` is read at run time from the installed `docling` package metadata.
`adapter_timings.wall_ms` covers `convert()` and `export_to_markdown()`, without the import and the
constructor. It is informational: the harness measures each attempt itself.

## Build and test

```sh
docularity adapter build docling   # builds the image reproducibly and pins its digest
docularity adapter test docling    # runs the conformance suite against the pinned image
pytest adapters/docling/tests      # the entrypoint's rules, without Docker or the engine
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
  docularity/adapter-docling@sha256:<digest> --config default /in/input.docx /out/result.json
```

The container runs as `nobody` (UID 65534). `/out` must be writable for that user and the input
must be readable by it. On a Linux host that usually means a world-writable output directory.

## Runtime environment

- The install is the one the installation guide gives for Linux machines without a GPU:
  `pip install docling --extra-index-url https://download.pytorch.org/whl/cpu`. Every package is
  pinned in `requirements.lock`: `docling` and the 105 packages it depends on, directly or not
  (PyTorch and torchvision as their `+cpu` builds), each with the SHA-256 of the file pip
  installs for linux/arm64 and for linux/amd64. They are installed with
  `--require-hashes --no-deps` followed by `pip check`. Rebuilding the image therefore cannot
  change the converter stack while `engine_version` stays the same, not even through a file
  uploaded later for a pinned version.
- Converting a DOCX with the default options loads no model and downloads nothing, so no model
  weights are in the image. Importing the engine does import PyTorch (its speech-recognition
  presets check whether Apple's MPS backend is available), but no model is constructed. See the
  ADR for the evidence.
- `HOME`, `TMPDIR`, `XDG_CACHE_HOME` and `HF_HOME` point into `/tmp`, `HF_HUB_OFFLINE=1` and
  `HF_HUB_DISABLE_TELEMETRY=1` are set, and so is `PYTHONDONTWRITEBYTECODE=1`. Bytecode is
  compiled at build time, hash-checked rather than timestamped (the build's `SOURCE_DATE_EPOCH`
  reaches pip through `ARG SOURCE_DATE_EPOCH`). A conversion writes nothing under `/tmp`.
- Most of a container's run time (2.4 to 3.2 s) is the engine's import, about 2 s. Converting one
  of the corpus documents takes 20 to 95 ms.

## Known behaviours

These were observed with 2.155.0 on DOCX files written with python-docx. They are recorded so
that scorer fixtures cover what this engine emits. They are not used to tune anything.

- **Headings:** the `Title` style becomes `#`. `Heading n` becomes a heading of level n + 1
  (`Heading 1` is `##`), capped at `######`, so `Heading 5` to `Heading 9` all come out as
  `######`. A document without a `Title` paragraph has no `#` heading. `Subtitle` and `Quote`
  paragraphs are plain paragraphs. Formatting and links inside a heading are dropped and their
  text kept: `## Heading with bold part and a link`.
- **Emphasis and links:** `**bold**`, `*italic*`, `***both***`, `[text](url)`, and
  `[**Bold link**](https://example.com/b)` for a bold link. URLs are written as they are
  (`https://example.org/path?q=1&r=2`).
- **Lists:** bullets use `-`, nested by four spaces per level (`w:ilvl`). Top-level numbered items
  are `1.`, `2.`, `3.`. An item nested through `w:ilvl` inside the same numbered list becomes a
  bullet with the engine's hierarchical number in its text, `    - 1.1. Number one point one`,
  whatever that level's `lvlText` is: with `lvlText` `%2.`, where Word shows `1.`, the text still
  reads `1.1.`. An item of a separate numbered list styled `List Number 2` is instead a nested
  ordered item, `    1. One sub` under `1. One`. A line break inside an item continues on an
  unindented line after a hard break.
- **Tables:** GFM pipe tables with padded cells, never HTML.
  - The first row of the DOCX table always becomes the Markdown header row, whether or not it is
    marked as a header row. A one-row table is a header row with no body rows.
  - A merged cell's value is repeated in every cell it covers, horizontally, vertically and in a
    block: `| H-span   | H-span   | c02   | c03   |`.
  - Empty rows and columns are kept as empty cells.
  - Paragraphs inside a cell are joined with two spaces (`First para  Second para`). Bold text
    and links inside cells keep their Markdown.
  - `|` in a cell is written as `&#124;`. `_`, `*` and `<x>` in a cell are not escaped.
  - A table with a single cell comes out as a plain paragraph.
- **Headers, footers and footnotes:** none of their text is in the output, and the footnote
  reference marker is not either. The engine reads them into the furniture layer of its document
  model, which the default Markdown export leaves out.
- **Escaping in body text:** `_` becomes `\_`, also inside words (`snake\_case\_name`). `&`, `<`
  and `>` become `&amp;`, `&lt;` and `&gt;`, so literal text `&amp;` comes out as `&amp;amp;`.
  `*`, `[`, `]`, `` ` ``, `\`, `|`, `#`, `~`, `+` and `!` are not escaped, so a paragraph that
  starts with `# `, `1. ` or `- ` reads as a heading or a list item, and `*star*` reads as
  emphasis. A paragraph starting with `>` starts with `&gt;` instead.
- **Whitespace:** a line break inside a paragraph becomes a hard break (two spaces, then a
  newline). Tabs and runs of spaces are kept. Empty paragraphs are dropped. Blocks are separated
  by one blank line and the output has no trailing newline. A document with no content gives an
  empty string.
- **Characters:** typographic quotes, dashes, ellipses, guillemets, umlauts, `ß`, no-break spaces
  (U+00A0, U+202F), and emoji including skin-tone modifiers, ZWJ sequences and variation selectors
  pass through unchanged.
- **Pictures and equations** (not in the slice 1 corpus): an inline picture becomes the HTML
  comment `<!-- image -->` as a block of its own, without any model running. An Office Math
  equation becomes LaTeX between dollar signs: `Inline: $x^{2}+1$`.
- **Input that is not a valid DOCX:** a corrupt, empty or plain-text file named `.docx` ends in
  `ConversionError` ("Conversion failed for: input.docx with status: failure. Errors:
  MsWordDocumentBackend could not load document with hash ..."), and the engine logs
  `Input document input.docx is not valid.` to standard error.
- **Determinism:** ten probe and corpus documents each gave byte-identical output in five fresh
  containers, four of them on an earlier build that differed only in the entrypoint and the
  environment. On the pinned image, two corpus documents and three further probes each gave one
  output in three fresh containers, and so did the conformance suite's samples.
