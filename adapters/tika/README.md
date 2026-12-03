# Adapter: Apache Tika

This adapter runs the [Apache Tika](https://tika.apache.org/) application 4.2.0, a Java program
that detects a file's type and extracts its text and metadata, inside a docularity adapter image.
In slice 1 it converts DOCX input only. The decision record behind it, including the 3.4.0
adapter that was built first and set aside, is
[`docs/decisions/0016-tika-adapter.md`](../../docs/decisions/0016-tika-adapter.md). The choice of
release is provisional until the maintainer confirms it.

| | |
|---|---|
| Engine | Apache Tika `4.2.0`, the distribution `tika-app-4.2.0.zip` from the Apache archive, checked against its published SHA-512 and unpacked in the image |
| Engine licence | Apache-2.0 (`LICENSE.txt` in the GitHub repository; the download page: "Apache Tika releases are available under the Apache License, Version 2.0."; checked 2026-12-01) |
| Java runtime | Eclipse Temurin `21.0.13+9` (JRE), copied from `eclipse-temurin:21.0.13_9-jre`, pinned by digest |
| Configs | `default` |
| Supports | `docx` (lower-cased file extension) |
| Output | the engine's Markdown, its documented default, passed through as `output.content` (format `markdown`) |
| Declared deterministic | yes (`nondeterministic: false`) |
| Base image | `python:3.12.16-slim-trixie`, pinned by digest (the entrypoint is Python) |
| Image size | 538,292,770 bytes (linux/arm64): the Java runtime 165 MB, the distribution 61 MB |

## The `default` config

`default` is the command line the Tika documentation gives for extracting a file's content, in
the application's standard single-document mode, with no option. The 4.2.x command-line page
(<https://tika.apache.org/docs/4.2.x/using-tika/cli/index.html>, read 2026-11-30) documents the
installation:

```
unzip -d tika-app-<version> tika-app-<version>.zip
cd tika-app-<version>
java -jar tika-app-<version>.jar [option...] [file...]
```

and, under "Output Formatting", `--md  Output Markdown content (body). Default.`, with `-x`,
`-h` and `-t` as the alternatives. The application's own `--help`, which that page calls
authoritative, says the same: `--md  Output Markdown content (body) (default)`. The page
describes the mode this uses as "Standard — parse a single file, URL, or stdin and write the
result to stdout." The entrypoint runs exactly that, from inside the unpacked distribution:

```sh
cd /opt/tika/tika-app-4.2.0
java -Djava.awt.headless=true -Djava.io.tmpdir=/tmp -Duser.home=/tmp \
  -jar tika-app-4.2.0.jar /in/<file>
# standard output, decoded as UTF-8, is written to result.json as output.content, unmodified
```

No Tika option is passed, so the output is Markdown, the documented default. Nothing is
converted, stripped or reformatted. The same page warns: "The tika-app command line interface is
still in flux for 4.x; options and behavior may change between 4.x releases." The pin to 4.2.0
is what keeps the behaviour fixed.

The three `-D` settings are Java runtime settings, not Tika options. They only fit the runtime
into the container: no display, and temporary files and the user's home on the `/tmp` tmpfs
(the root filesystem is read-only, and the home of the container user does not exist). The
output is byte-identical with and without them.

On every command-line run the application applies its own built-in configuration
(`tika-config-default-single-file.json` in the launcher jar) and says so on standard error ("As a
convenience, TikaCLI has turned on several non-default features [...] This is not the default
behavior in Tika generally or in tika-server."). For DOCX it turns on `includeDeletedContent`,
`includeMoveFromContent` and `extractMacros`. That is the application's default behaviour, not
something this adapter sets; the slice 1 corpus has no tracked changes and no macros.

The launcher jar finds `lib/` through the `Class-Path` of its manifest, which Java resolves
relative to the jar: run from `/tmp` it prints the same bytes as from inside the distribution.
The entrypoint runs it from inside the distribution, as documented. The application stays in standard mode:
it is given exactly one argument, a `.docx` file, and none of the options or argument shapes that
switch it into Tika Pipes mode (a `.json` file, two directories, `-i`, `-o`, `-z`, `-a`, ...).

## What the entrypoint does

`entrypoint.py` is invoked as `--config <name> /in/<file> /out/result.json` and always writes
exactly one result file (schema version `1`), atomically (a temporary file in `/out`, then a
rename) with mode 0644. Its exit code is 0 whenever that file was written.

| Situation | `status` | `error.type` |
|---|---|---|
| The application exited 0 | `ok` | none (`output.content` is everything it printed on standard output) |
| Config other than `default` | `error` | `unknown_config` |
| Extension not in `supports` | `unsupported` | `unsupported_format` |
| The application exited non-zero after the Java runtime reported an uncaught exception | `error` | the exception's class name, e.g. `TikaException`; `message` is the report without stack frames (the exception and its causes), cut at 2000 characters |
| The application exited non-zero without such a report | `error` | `exit_status_<n>`, or `signal_<n>` if it was killed |
| Its standard output is not valid UTF-8 | `error` | `UnicodeDecodeError` (output that cannot be passed through exactly is not repaired) |
| Anything else raised (e.g. no Java runtime) | `error` | the exception's class name |

- `engine.version` is asked from the application itself on every run (`--version`, which prints
  `Apache Tika 4.2.0`), so every invocation starts the Java runtime twice.
- The input is passed as an absolute path, because the application runs in its own directory.
- The application's standard error is relayed to the entrypoint's standard error as it arrives,
  so the harness's stderr tail holds the engine's own log, also when a conversion is stopped by
  the timeout.
- Standard input is `/dev/null`: the application reads standard input only when given no file.
- `adapter_timings.wall_ms` covers the conversion process, Java start-up included. It is
  informational: the harness measures each attempt itself.

## Build and test

```sh
docularity adapter build tika   # builds the image reproducibly and pins its digest
docularity adapter test tika    # runs the conformance suite against the pinned image
pytest adapters/tika/tests      # the entrypoint's rules, without Docker, Java or the engine
```

The build is reproducible (`docs/decisions/0026-reproducible-image-builds.md`): only the
build inputs reach it (this directory without `adapter.yaml`, `README.md` and `tests/`),
`SOURCE_DATE_EPOCH` is 0, and no layer comes from the build cache, so building the same files
again gives the same digest. The image is labelled
`org.opencontainers.image.licenses=Apache-2.0`, `org.opencontainers.image.revision` (the git
tree object name of the build inputs) and `org.opencontainers.image.base.digest` (the digest
the `FROM` line pins).

To run the image by hand, use exactly the harness's isolation flags:

```sh
docker run --rm --network none --read-only --tmpfs /tmp \
  -v "$PWD/in:/in:ro" -v "$PWD/out:/out" \
  docularity/adapter-tika@sha256:<digest> --config default /in/input.docx /out/result.json
```

The container runs as `nobody` (UID 65534). `/out` must be writable for that user and the input
must be readable by it. On a Linux host that usually means a world-writable output directory.

## Runtime environment

- Everything the image installs is pinned: both base images by index digest, the distribution
  by the SHA-512 the project publishes (the build fails on a mismatch, and unpacks the zip only
  after the check). The distribution carries all of the engine's dependencies in `lib/`. No
  package manager runs.
- The distribution is unpacked at build time into `/opt/tika/tika-app-4.2.0`: the launcher jar,
  `lib/`, `plugins/` (the file-system pipes plugin, shipped both zipped and already unpacked) and
  the licence files, 123 files byte-identical to the zip's entries.
- Converting a DOCX loads no model and downloads nothing, so nothing else is baked in. Traced
  with `strace`, a conversion opens no network connection. The only network activity is the
  logging library looking up the container's own host name at each Java start: offline that
  lookup fails at once and is logged as `main ERROR Could not determine local host name` with a
  stack trace on standard error (about 2.3 KB per Java start); the conversion is unaffected.
  With networking enabled the name is found in `/etc/hosts` and no TCP or UDP connection is
  attempted at all.
- External targets in a document (hyperlinks) are listed in the output, never fetched.
- The only files written are the Java runtime's performance data (`/tmp/hsperfdata_nobody`), a
  temporary copy of the built-in configuration (`/tmp/tika-config-<random>.json`, deleted again)
  and the result in `/out`. Nothing is written outside `/tmp` and `/out`; nothing at all is
  written into the distribution directory.
- One Java process per start, no fork and no server: the documented fork mode (`-f`) is an
  option and is not used. While loading its parsers, the conversion looks for the OCR program
  `tesseract` on `PATH`; it is not in the image, so the lookup fails and the application logs
  "text recognizers: none found among the loaded parsers". A DOCX's text does not depend on it.
- One container takes 1.7 to 2.8 s from `docker run` to exit on linux/arm64, whatever the
  document size up to 11,000 words; most of that is starting Java twice.

## Known behaviours

These were observed with 4.2.0 on DOCX files written with python-docx. They are recorded so that
scorer fixtures cover what this engine emits. They are not used to tune anything.

- **Document shape:** Markdown only, no metadata and no head: the title property and other
  document properties are not printed. Blocks are separated by one empty line, the output ends
  with a newline, and empty paragraphs are dropped. A document without text gives a single
  newline.
- **Headings:** `Title` and `Heading 1` both become `#`, `Heading 2` to `Heading 6` become `##`
  to `######`. A bold paragraph is a bold paragraph (`**...**`), not a heading. Links inside
  headings are kept.
- **Emphasis:** `**bold**`, `*italic*`, `**_bold italic_**`, also inside a word
  (`un**believ**able`). The markers enclose the run's text exactly, spaces included, so a run
  that ends or starts with a space gives `*another *4` or `**A **total`, which CommonMark does not
  read as emphasis: the asterisks stay in the text.
- **Links:** `[the example page](https://example.org/path?q=1&r=2)`. After the body, on a line of
  its own, every distinct external target is listed again as an empty link with no separator
  (`[](https://example.org/heading)[](https://example.org/path?q=1&r=2)`), not in document order.
- **Lists:** no Markdown list syntax and no indentation; every item is a paragraph. An item
  numbered through `w:numPr` starts with its label as text: `· ` (U+00B7) for every bulleted
  level, whatever bullet character the level defines, and for numbered levels the computed
  label in the level's own number format (`1\. `, `2\. ` for decimal levels, the dot escaped;
  `a. `, `i. ` for letter and roman levels; a deeper level restarts at 1). Nesting is not shown.
  Items numbered only through their paragraph style (`List Bullet`, `List Number`) carry no
  label at all.
- **Tables:** GFM pipe tables without padding (`|Name|Ort|Wert|`), the separator row `|---|`
  always after the first row, whether or not that row is marked as a header row. Merged cells
  carry no span: a horizontal merge is one cell, so the rest of that row moves left and the row
  is shorter than the others; a vertically covered cell is empty (anchor-only). An empty row is
  kept (`||||`). A `|` in a cell is escaped (`\|`), paragraphs inside a cell are joined with a
  space (and a trailing space), formatting in cells is kept.
- **Headers and footers:** the header text as the first paragraph, the footer text as the last
  (observed on a probe without links).
- **Footnotes:** the footnote text is inserted where it is referenced, as a paragraph of its own
  that splits the referencing paragraph in two; both the footnote paragraph and the rest of the
  referencing paragraph start with `&#32;` (an encoded space). The reference marker is not
  printed.
- **Characters:** everything is UTF-8 as it stands in the document: typographic quotes, `ß`,
  `ẞ`, U+00A0, U+202F, soft hyphens, U+200B, U+200D, U+FE0F and emoji. The only character
  references are `&#32;` and `&#9;` for a leading space or tab.
- **Escaping:** Markdown-significant characters in text are backslash-escaped (`\*`, `\_`,
  `\#`, `\>`, `\-` at a paragraph start, `1\.`, `\|`, `\<`, `\>`, `\&`, `\[`, `\]`, `` \` ``,
  `\~`, `\\`), inside words too (`snake\_case\_name`, `AT\&T`). Not escaped: `+` at a paragraph
  start (so `+ text` reads as a list item) and `===`.
- **Whitespace:** a line break inside a paragraph becomes a space, two consecutive breaks one
  space. A paragraph's leading spaces or tab are kept, the first one written as `&#32;` or
  `&#9;`, so no indented code block arises.
- **Images** (not scored in slice 1): an embedded picture is `![](embedded:image1.png)` where it
  stands, and the document ends with `# image1.png`, a level-1 heading holding the picture's file
  name.
- **Input that is not a valid DOCX:** 4 KB of random bytes end in `TikaException` ("Error opening
  OOXML file", caused by `NotOfficeXmlFileException` and `ZipException`), an empty file in
  `ZeroByteFileException`. The first 2000 bytes of a valid DOCX convert without an error to an
  empty output (one newline). A plain-text file named `.docx` comes back `ok`, its lines joined
  with spaces: the application chooses its parser by the content, not by the name. So a PDF
  header named `.docx` reaches the PDF parser and fails as `TikaException` ("TIKA-198: Illegal
  IOException from org.apache.tika.parser.pdf.PDFParser@5e4fa1da"); the `@...` is a Java
  identity hash, the same in every run seen so far but not guaranteed to be.
- **Determinism:** 41 inputs (25 corpus documents, 10 probes, the broken inputs, an unknown
  config, an unknown format) each gave one result in six fresh containers, three on each of two
  builds with the same image manifest. A linux/amd64 build, run under emulation, gave the same
  output bytes for seven of them.
