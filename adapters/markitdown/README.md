# Adapter: MarkItDown

This adapter runs [MarkItDown](https://github.com/microsoft/markitdown) 0.1.9, a Python library that
converts files to Markdown, inside a docularity adapter image. In slice 1 it converts DOCX input
only. The decision record behind it is
[`docs/decisions/0005-markitdown-adapter.md`](../../docs/decisions/0005-markitdown-adapter.md).

| | |
|---|---|
| Engine | MarkItDown `0.1.9`, installed from PyPI as `markitdown[docx]==0.1.9` |
| Engine licence | MIT (`LICENSE` in the GitHub repository; PyPI `license_expression`; checked 2026-12-01) |
| Configs | `default` |
| Supports | `docx` (lower-cased file extension) |
| Declared deterministic | yes (`nondeterministic: false`) |
| Base image | `python:3.12.16-slim-trixie`, pinned by digest |

## The `default` config

`default` is the call the upstream README shows under "Python API" as "Basic usage in Python"
(<https://github.com/microsoft/markitdown#python-api>, read 2026-11-30):

```python
from markitdown import MarkItDown

md = MarkItDown(enable_plugins=False)
result = md.convert("/in/<file>")
result.markdown  # written to result.json as output.content, unmodified
```

No other argument is passed. In particular no plugin, LLM client, style map, or Azure Document
Intelligence or Content Understanding endpoint is configured, so only the built-in converters run.
For a local path, `convert()` hands over to `convert_local()`, the narrower call the README's
Security Considerations section recommends for applications that read local files. Both calls
therefore produce the same conversion.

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

`engine.version` is read at run time from the installed package metadata.
`adapter_timings.wall_ms` covers the `convert()` call only, without the import and the constructor.
It is informational: the harness measures each attempt itself.

## Build and test

```sh
docularity adapter build markitdown   # builds the image reproducibly and pins its digest
docularity adapter test markitdown    # runs the conformance suite against the pinned image
pytest adapters/markitdown/tests      # the entrypoint's rules, without Docker or the engine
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
  docularity/adapter-markitdown@sha256:<digest> --config default /in/example.docx /out/result.json
```

The container runs as `nobody` (UID 65534). `/out` must be writable for that user and the input
must be readable by it. On a Linux host that usually means a world-writable output directory.

## Runtime environment

- Every Python package is pinned in `requirements.lock`, including all transitive dependencies,
  each with the SHA-256 of the file pip installs for linux/arm64 and for linux/amd64, and
  installed with `--require-hashes --no-deps` followed by `pip check`. Rebuilding the image
  therefore cannot change the converter stack while `engine_version` stays the same, not even
  through a file uploaded later for a pinned version.
- `HOME`, `TMPDIR` and `XDG_CACHE_HOME` point into `/tmp`, and `PYTHONDONTWRITEBYTECODE=1` is set.
  Bytecode is compiled at build time, hash-checked rather than timestamped (the build's
  `SOURCE_DATE_EPOCH` reaches pip through `ARG SOURCE_DATE_EPOCH`).
- The engine identifies file types with `magika`, which runs an ONNX model bundled in its wheel
  through `onnxruntime`. Nothing is downloaded at run time.
- `onnxruntime` writes a telemetry device identifier and a small database under `$HOME`, which is
  the `/tmp` tmpfs here. If `$HOME` is not writable it logs a warning to stderr and continues.
  The container has no network.

## Known behaviours

These were observed with 0.1.9 on small DOCX files written with python-docx. They are recorded
so that scorer fixtures cover what this engine emits. They are not used to tune anything.

- **Headings:** `Heading 1` to `Heading 6` become ATX headings `#` to `######`. The `Title`
  style and `Heading 7` to `Heading 9` become plain paragraphs.
- **Emphasis and links:** `**bold**`, `*italic*`, `***both***`, `[text](url)`.
- **Lists:** bullets use `*`, `+`, `-` by depth with 2-space indentation; numbered items use `1.`
  with 3-space indentation. Nesting follows the paragraph's numbering level (`w:ilvl`). A
  paragraph that refers to a level its numbering definition does not define comes out as a plain
  paragraph.
- **Tables:** GFM pipe tables.
  - A table whose first row is not marked as a header row (`w:tblHeader`) gets an empty header
    row (`|  |  |`), and every DOCX row becomes a body row.
  - A horizontal merge keeps the value in the first cell and leaves the covered cells empty.
  - The cells covered by a vertical merge are omitted, so the rest of that row moves one column
    to the left.
  - A `|` inside cell text is not escaped.
  - Paragraphs and line breaks inside a cell are joined with a space.
- **Headers and footers:** their text does not appear in the output.
- **Footnotes:** the reference becomes `[[1]](#footnote-1)`. The footnote bodies follow the body
  as an ordered list, each ending in a back-link, for example
  `1. The footnote text. [↑](#footnote-ref-1)`.
- **Escaping:** `*` and `_` in text are backslash-escaped. `#`, `[`, `]`, `` ` ``, `|`, `<`, `>`,
  `&` and `\` are not, so literal text such as `<angle>`, a paragraph starting with `# `, or
  `[a](b)` reads as Markdown or HTML syntax.
- **Whitespace:**
  - Trailing whitespace is removed from every line, and runs of three or more newlines are
    collapsed to two.
  - Runs of spaces inside a paragraph become one space, and leading spaces and tabs are dropped.
  - A line break inside a paragraph becomes a plain newline.
  - The output does not end with a newline.
- **Characters:** typographic quotes, dashes, ellipses, guillemets, umlauts, `ß`, no-break spaces
  (U+00A0, U+202F) and emoji pass through unchanged.
- **Input that is not a valid DOCX:** the engine tries its other converters. A file named `.docx`
  whose content is classified as text comes back as `ok`, with the raw bytes decoded as text. An
  empty file ends in `FileConversionException` (wrapping `BadZipFile`).
- **Determinism:** ten probe documents each gave identical output in seven runs with different
  `PYTHONHASHSEED` values.
