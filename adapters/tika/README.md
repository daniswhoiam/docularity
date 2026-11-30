# Adapter: Apache Tika

This adapter runs the [Apache Tika](https://tika.apache.org/) application 3.4.0, a Java program
that detects a file's type and extracts its text and metadata, inside a docularity adapter image.
In slice 1 it converts DOCX input only. The decision record behind it is
[`docs/decisions/0016-tika-adapter.md`](../../docs/decisions/0016-tika-adapter.md).

| | |
|---|---|
| Engine | Apache Tika `3.4.0`, the application jar `tika-app-3.4.0.jar` from the Apache distribution, checked against its published SHA-512 |
| Engine licence | Apache-2.0 |
| Java runtime | Eclipse Temurin `21.0.13+9` (JRE), copied from `eclipse-temurin:21.0.13_9-jre`, pinned by digest |
| Configs | `default` |
| Supports | `docx` (lower-cased file extension) |
| Output | the engine's XHTML, passed through as `output.content` (format `markdown`) |
| Declared deterministic | yes (`nondeterministic: false`) |
| Base image | `python:3.12.16-slim-trixie`, pinned by digest (the entrypoint is Python) |
| Image size | 541,331,790 bytes (linux/arm64): the Java runtime 159 MB, the jar 62 MB |

## The `default` config

`default` is the command line the Tika documentation gives for extracting a file's content,
with no option. The 3.4.0 "Getting Started" page
(<https://tika.apache.org/3.4.0/gettingstarted.html>, "Using Tika as a command line utility",
read 2026-11-30) documents:

```
usage: java -jar tika-app.jar [option...] [file|port...]
    -x  or --xml           Output XHTML content (default)
```

and "Apache Tika will parse the file(s) specified on the command line and output the extracted
text content or metadata to standard output". The entrypoint runs exactly that:

```sh
java -Djava.awt.headless=true -Djava.io.tmpdir=/tmp -Duser.home=/tmp \
  -jar /opt/tika/tika-app.jar /in/<file>
# standard output, decoded as UTF-8, is written to result.json as output.content, unmodified
```

No Tika option is passed, so the output is XHTML, the documented default. The maintainer decided
on 2026-11-30 that this adapter passes that XHTML through as it is: the result schema knows only
the format `markdown`, Markdown allows raw HTML, and the harness's scorers parse HTML. Nothing is
converted, stripped or reformatted.

The three `-D` settings are Java runtime settings, not Tika options. They only fit the runtime
into the container: no display, and temporary files and the user's home on the `/tmp` tmpfs
(the root filesystem is read-only, and the home of the container user does not exist). The
output is byte-identical with and without them.

On every command-line run the application applies its own built-in configuration
(`tika-config-default-single-file.xml` in the jar) and says so on standard error. For DOCX it
turns on `includeDeletedContent`, `includeMoveFromContent` and `extractMacros`. That is the
application's default behaviour, not something this adapter sets; the slice 1 corpus has no
tracked changes and no macros.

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
  `Apache Tika 3.4.0`), so every invocation starts the Java runtime twice.
- The application's standard error is relayed to the entrypoint's standard error as it arrives,
  so the harness's stderr tail holds the engine's own log, also when a conversion is stopped by
  the timeout.
- Standard input is `/dev/null`: the application reads standard input only when given no file.
- `adapter_timings.wall_ms` covers the conversion process, Java start-up included. It is
  informational: the harness measures each attempt itself.

## Build and test

```sh
docularity adapter build tika   # builds the image and pins its digest in adapter.yaml
docularity adapter test tika    # runs the conformance suite against the pinned image
pytest adapters/tika/tests      # the entrypoint's rules, without Docker, Java or the engine
```

To run the image by hand, use exactly the harness's isolation flags:

```sh
docker run --rm --network none --read-only --tmpfs /tmp \
  -v "$PWD/in:/in:ro" -v "$PWD/out:/out" \
  docularity/adapter-tika@sha256:<digest> --config default /in/input.docx /out/result.json
```

The container runs as `nobody` (UID 65534). `/out` must be writable for that user and the input
must be readable by it. On a Linux host that usually means a world-writable output directory.

## Runtime environment

- Everything the image installs is pinned: both base images by index digest, the application
  jar by the SHA-512 the project publishes (the build fails on a mismatch). The jar bundles all
  of the engine's dependencies. No package manager runs.
- Converting a DOCX loads no model and downloads nothing, so nothing else is baked in. Traced
  with `strace`, a conversion opens no network connection. The only network activity is the
  logging library looking up the container's own host name at start-up: offline that lookup
  fails at once and is logged as `main ERROR Could not determine local host name` with a stack
  trace on standard error (about 2.6 KB per Java start); the conversion is unaffected.
- External targets in a document (a hyperlink, a picture linked to a URL, an attached template)
  are listed in the output, never fetched: with networking enabled, a listener at those URLs
  received no request, and the output was the same as offline.
- The only files written are the Java runtime's performance data (`/tmp/hsperfdata_nobody`) and
  a temporary copy of the document's embedded thumbnail (`/tmp/apache-tika-<random>.jpeg`),
  deleted before the application exits. Nothing is written outside `/tmp` and `/out`.
- One container takes 1.2 to 1.9 s from `docker run` to exit on linux/arm64, whatever the
  document size up to 35,000 words; most of that is starting Java twice.

## Known behaviours

These were observed with 3.4.0 on DOCX files written with python-docx. They are recorded so that
scorer fixtures cover what this engine emits. They are not used to tune anything.

- **Document shape:** `<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml">`,
  then a `<head>` with one `<meta>` per metadata value (core and extended properties,
  `resourceName` = `input.docx`, `X-TIKA:Parsed-By`, `Content-Length`, `Content-Type`, ...) and
  a `<title>` holding the document's title property; without one it is the empty element
  `<title/>`. Then the `<body>`, one block element per line, and `</body></html>` without a
  final newline. Empty elements are written in XML form (`<title/>`, `<td/>`, `<div .../>`).
- **Headings:** `Title` is `<h1 class="title">`, `Heading 1` to `Heading 6` are `<h1>` to
  `<h6>`, `Heading 7` to `Heading 9` are `<h6>`. `Subtitle` is `<h2 class="subtitle">`.
  `Quote` is `<p class="quote">`. Formatting and links inside headings are kept.
- **Emphasis and links:** `<b>`, `<i>`, `<b><i>`; `<a href="https://example.org/path?q=1&amp;r=2">`.
  After the body, every external link target is listed again as an empty
  `<a class="external-ref-externalResource" href="..."/>`, and the embedded thumbnail as
  `<div class="embedded" id="/docProps/thumbnail.jpeg"/>`.
- **Lists:** no list markup and no markers. Every item is a paragraph with its style as class,
  `<p class="list_Bullet">`, `<p class="list_Number">`, `<p class="list_Bullet_2">`; levels set
  through `w:ilvl` are not shown at all.
- **Tables:** `<table>` with `<tr>` and `<td>` only (no `<th>`, `<thead>` or `<tbody>`), a tab
  before every cell. A header row is not marked. Merged cells carry no `colspan` or `rowspan`:
  a horizontal merge is one cell, so the rest of that row moves left; a vertical merge leaves
  `<td/>` in the covered rows. Empty rows and columns are kept as `<td/>`. Paragraphs inside a
  cell are separated by a newline; empty paragraphs are dropped.
- **Headers and footers:** `<p class="header">Running header text</p>` first in the body,
  `<p class="footer">...</p>` last.
- **Footnotes:** the text appears where it is referenced, as
  `<div class="footnote"><p> The first footnote text.</p></div>` inside the referencing `<p>`.
  The reference marker itself is not in the output.
- **Characters:** `<`, `>` and `&` are written as `&lt;`, `&gt;` and `&amp;`. Characters outside
  the Basic Multilingual Plane are numeric references (`&#128512;` for 😀); everything else,
  including typographic quotes, umlauts, `ß`, U+00A0, U+202F, U+200D and U+FE0F, is written as
  UTF-8. Markdown-significant characters (`#`, `*`, `_`, `|`, `` ` ``, `[`, `\`) are not
  escaped.
- **Whitespace:** a line break inside a paragraph becomes a newline, two line breaks an empty
  line. Leading spaces and tabs are kept. Empty paragraphs are dropped.
- **Images** (not scored in slice 1): an embedded picture is `<p><img src="embedded:image1.png"/></p>`
  where it stands, and after the body `<div class="package-entry"><h1>image1.png</h1></div>`, an
  `h1` holding the picture's file name. A picture linked to an external URL is `<p><img/></p>`,
  with the target listed after the body as `<a class="external-ref-externalImage" href="..."/>`.
- **Input that is not a valid DOCX:** a file truncated before its core part ends in
  `TikaException` ("Couldn't find core part."), while one cut in half after its content parts
  still converts (`ok`, the body complete). Random bytes end in `TikaException` ("Error creating
  OOXML extractor", caused by `NotOfficeXmlFileException`), an empty file in
  `ZeroByteFileException`. A plain-text file named `.docx` comes back `ok`, as XHTML with the text
  in one `<p>`.
- **Determinism:** 15 probe and corpus documents each gave byte-identical output in three fresh
  containers of the pinned image, and the same output on an earlier build that differed only in
  the entrypoint. The head holds no timestamp other than the document's own properties. An amd64
  build, run under emulation, gave the same bytes for five of them.
