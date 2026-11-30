# 0016 — Apache Tika adapter

- **Status:** accepted for M2; the release line and the projection of XHTML are open points for
  the maintainer (see the end)
- **Date:** 2026-11-30
- **Scope:** `adapters/tika/` only. No core code depends on this decision.

## Context

SPEC §2 names Apache Tika as the third engine. The contract is the one in SPEC §3.3 and
`src/docularity/adapters/contract.py`, and the adapter follows the template that
`adapters/markitdown/` (ADR 0005) and `adapters/docling/` (ADR 0010) set: one image, invoked as
`--config <name> /in/<file> /out/result.json` with networking disabled, a read-only root
filesystem and a tmpfs at `/tmp`, writing one `result.json`. Slice 1 runs only `default`
configs, meaning the engine's documented basic usage with no tuning.

Tika differs from the first two engines in three ways. It is a Java program, not a Python
library. Its command-line application prints XHTML, not Markdown; the maintainer decided on
2026-11-30 that the adapter passes that XHTML through as it is. And it reports failures through
its exit status and standard error, not through exceptions the entrypoint could catch.

## Sources

All were read on 2026-11-30.

1. **Download page:** <https://tika.apache.org/download.html>.
   - "The latest release is Apache Tika 4.2.0. The 3.x line (3.4.0) remains supported and
     continues to receive bug fixes and dependency upgrades".
   - "Tika 4.x ships zip distributions, not runnable jars. tika-app, tika-server-standard and
     tika-eval-app are zip archives containing a thin launcher jar and an adjacent lib/
     directory."
   - "Tika 3.4.0 is the current release of the 3.x line, which remains supported.
     tika-server requires Java 17 or later (since 3.4.0); tika-core, tika-app and the parsers
     run on Java 11 or later. It ships the traditional runnable jars rather than zip
     distributions."
   - Links to `tika-app-3.4.0.jar` ("runnable jar") with its `.asc` and `.sha512` on
     `downloads.apache.org`; previous releases are kept at <https://archive.apache.org/dist/tika/>.
   - "Apache Tika releases are available under the Apache License, Version 2.0."
2. **Getting Started, 3.4.0:** <https://tika.apache.org/3.4.0/gettingstarted.html>, "Using
   Tika as a command line utility":
   - "The Tika application jar (tika-app-*.jar) can be used as a command line utility for
     extracting text content and metadata from all sorts of files. This runnable jar contains all
     the dependencies it needs".
   - `usage: java -jar tika-app.jar [option...] [file|port...]`, with
     `-x  or --xml  Output XHTML content (default)`, `-V  or --version  Print the Apache Tika
     version number` and `-eX or --encoding=X  Use output encoding X`.
   - "Apache Tika will parse the file(s) specified on the command line and output the extracted
     text content or metadata to standard output. [...] If no file name or URL is specified (or
     the special name "-" is used), then the standard input stream is parsed."
3. **Configuring Tika, 3.4.0:** <https://tika.apache.org/3.4.0/configuring.html>. "Out of the
   box, Apache Tika will attempt to start with all available Detectors and Parsers, running with
   sensible defaults." It names no setting about network access.
4. **Release files:** <https://downloads.apache.org/tika/3.4.0/tika-app-3.4.0.jar.sha512> and
   the identical <https://archive.apache.org/dist/tika/3.4.0/tika-app-3.4.0.jar.sha512>
   (`023e7cd7…30857e81`); <https://downloads.apache.org/tika/3.4.0/CHANGES-3.4.0.txt>, which
   lists every release: "Release 3.4.0 - 11/20/2026"; under 3.3.2, "Port the 4.x SAX-based OOXML
   parsers to 3.x and make SAX default. The docx/pptx/xlsx/vsdx SAX parsers gain [...] inlined
   footnotes/endnotes/comments"; under 3.3.0, "Extract macros by default in tika-app's
   commandline and gui (TIKA-4472)". Both still apply to 3.4.0.
5. **Command line, 4.2.x:** <https://tika.apache.org/docs/4.2.x/using-tika/cli/index.html>,
   read only for the open point on the release line: "tika-app is distributed as a zip. The bare
   tika-app-<version>.jar is a thin launcher"; `--md  Output Markdown content (body). Default.`;
   `-x, --xml  Output XHTML content.`; "The tika-app command line interface is still in flux
   for 4.x; options and behavior may change between 4.x releases."
6. **Eclipse Temurin image documentation:**
   <https://github.com/docker-library/docs/blob/master/eclipse-temurin/content.md>, "Using a
   different base Image": `ENV JAVA_HOME=/opt/java/openjdk`,
   `COPY --from=eclipse-temurin:25 $JAVA_HOME $JAVA_HOME`.
7. **Image digests**, read with `docker buildx imagetools inspect` against Docker Hub:
   `eclipse-temurin:21.0.13_9-jre` is the index
   `sha256:ca73b4d3961703d6d7830a4361f49ef0478f8f28b39defc07bb72f4cc7f834f6` with
   `21.0.13_9-jre-resolute` for linux/amd64 and linux/arm64/v8. The floating `21-jre` tag points
   linux/amd64 at `21.0.13.1_2` and linux/arm64 at `21.0.13_9`; `21.0.13.1_2` has no arm64
   image. The Python base is the `python:3.12.16-slim-trixie` index digest of ADR 0005.
8. **The engine's own files**, read from the jar to explain what it printed: `META-INF/MANIFEST.MF`
   (`Main-Class: org.apache.tika.cli.TikaCLI`, `Implementation-Version: 3.4.0`,
   `Java-Version: 11`), `log4j2.xml` (one console appender on standard error) and
   `tika-config-default-single-file.xml`, the configuration the command line applies to every
   run (for the OOXML parser `includeDeletedContent`, `includeMoveFromContent` and
   `extractMacros` set to true). This is the engine under test, not a benchmark harness. No
   benchmark harness, benchmark result or evaluation script was read.

## Decision

1. **Release 3.4.0, the application jar.** The brief and the maintainer's decision describe the
   Tika application as a runnable jar whose documented default output is XHTML. That is the 3.x
   application; 3.4.0 (2026-11-20) is the current release of that line, which the project
   supports. The latest release, 4.2.0, ships the application as a zip with a launcher jar and
   documents Markdown as its default output (source 5). Choosing between them is left to the
   maintainer (open point 1).
2. **Default config = the documented command line with no option:**
   `java -jar tika-app.jar /in/<file>`. Without `-x` the output is still XHTML, because that is
   the default; passing no option at all is the plainest reading of "documented defaults". The
   path is the single argument, so the application parses that file and never standard input,
   which is `/dev/null` anyway.
3. **Pass the output through exactly.** `output.content` is the application's standard output
   decoded as UTF-8, with `format: "markdown"`, as the maintainer decided. Nothing is converted,
   stripped or reformatted. Output that is not valid UTF-8 cannot be passed through exactly, so
   it becomes `status: error` (`UnicodeDecodeError`) rather than a repaired text. Strict decoding
   also guarantees that the result is valid JSON for any output: control characters are escaped
   by the JSON writer, and strict UTF-8 never yields a lone surrogate.
4. **Java runtime settings that are packaging, not tuning:** `-Djava.awt.headless=true` (no
   display), `-Djava.io.tmpdir=/tmp` (the JVM default on Linux, stated because the root is
   read-only) and `-Duser.home=/tmp` (the container user's home, `/nonexistent`, does not exist
   and Java keeps caches and preferences there). Outputs with and without them were
   byte-identical on seven documents. No heap size, locale, encoding or Tika option is set. No
   setting forbids network access, because neither the Tika documentation (sources 2 and 3) nor
   the Java runtime offers one; the harness's `--network none` does, and tracing shows that the
   conversion needs no network (see "Verification").
5. **Java runtime: Eclipse Temurin 21.0.13+9 JRE**, an LTS release that tika-app 3.4.0 supports
   (Java 11 or later, source 1), copied into the Python base as Temurin's documentation shows
   (source 6). The exact tag `21.0.13_9-jre` is pinned because the floating `21-jre` tag
   resolves to different Java builds on amd64 and arm64 (source 7).
6. **A Python entrypoint.** It keeps the template's structure, result writing and tests, and
   handles everything the contract asks: atomic result file with mode 0644, exit code 0 whenever
   it was written, valid JSON for any bytes, the config and format gates before the engine runs.
   A POSIX shell entrypoint could not produce valid JSON from arbitrary bytes without a JSON
   encoder; a Java entrypoint could not be tested without a Java runtime on the host.
7. **Failure mapping.** A non-zero exit status is an engine failure and never yields output, even
   if the application printed part of a document. When the Java runtime printed its report of an
   uncaught exception (`Exception in thread "main" <class>: <message>`, followed by `Caused by:`
   lines), `error.type` is the exception's class name without package (`TikaException`,
   `ZeroByteFileException`) and `error.message` is the report without stack frames, cut at 2000
   characters. Otherwise the type is `exit_status_<n>` or `signal_<n>`. An exception in the
   entrypoint itself (for example no Java runtime) is named after its class, as in the
   templates.
8. **`engine.version` comes from the application** (`--version`, which prints
   `Apache Tika 3.4.0`; the documented prefix is removed). It is asked on every run, also for
   unknown configs and unsupported formats, so every invocation starts Java twice. Printed text
   of another form is reported as printed, so a mismatch with `adapter.yaml` shows what ran.
9. **Standard error is relayed as it arrives** and also kept to name the failure, so the harness
   keeps the engine's log even when it stops a conversion at the timeout.
10. **`wall_ms` covers the conversion process**, Java start-up included; it is informational.
11. **Lock.** Both base images are pinned by index digest; the jar is downloaded from the Apache
    archive (which keeps every release, unlike `downloads.apache.org`) and the build fails unless
    it matches the published SHA-512, which the Dockerfile carries. The jar bundles all of the
    engine's dependencies, so nothing else is resolved at build time and no package manager runs.
12. **No models.** Converting a DOCX with the application loads no model and fetches nothing
    (see "Verification"), so nothing beyond the jar is baked in.
13. **Runtime environment.** `HOME`, `TMPDIR` and `XDG_CACHE_HOME` are `/tmp`, the container
    runs as `nobody` (65534:65534), there is no `VOLUME`, and the entrypoint is in exec form.
14. **`nondeterministic: false`**, from the runs below; the documentation makes no claim.

## Alternatives considered

- **Release 4.2.0** with its documented default (Markdown). It is the latest release, but it is
  not the runnable jar with an XHTML default that the brief and the maintainer's decision
  describe, and its command-line interface is documented as "still in flux". Open point 1.
- **4.2.0 with `-x`** to keep XHTML. Rejected: choosing a non-default output is tuning.
- **Converting the XHTML to Markdown, or removing its head.** Rejected by the maintainer's
  decision and by the rule against post-processing.
- **Reading the version from the jar's manifest** (`Implementation-Version`) instead of asking
  the application. It would save one Java start per run, but the brief asks for the
  application's documented option.
- **`ADD --checksum=sha512:...`.** BuildKit could verify the download itself, but an explicit
  `sha512sum --check` against the published value is visible in the Dockerfile and works with
  any builder.
- **Verifying the PGP signature as well.** The download page asks for it; it would need `gpg`
  and the project's `KEYS` file in the build. The published SHA-512 was fetched over HTTPS from
  `downloads.apache.org` and matches the archive's copy. Left as a possible hardening step.
- **`eclipse-temurin` as the base image with Python installed from its package manager.**
  Rejected: the packages could not be pinned the way two image digests are.
- **Suppressing the logging library's host-name lookup** (for example with a hosts file for the
  Java runtime). Rejected: it fails at once offline, changes nothing in the output, and the
  settings for it are not part of the documented usage.
- **Running as root.** Not needed; see ADR 0004 rule 18.

## Verification

Docker 29.8.0 (Docker Desktop, containerd image store, linux/arm64).

- `docularity adapter build tika` built and pinned
  `docularity/adapter-tika@sha256:8f3a3fb24a743a2767436fd6ef99bd3617ff6f48d45c7ed2bc161cb9e0972ebb`;
  the build checked the jar (`/tika-app.jar: OK`). `docker image inspect` reports 541,331,790
  bytes: the Java runtime is 159 MB, the jar 62 MB, Python's library 31 MB. Inside the image the
  jar's SHA-512 is the published one and `/opt/adapter/entrypoint.py` is byte-identical to
  `entrypoint.py` here.
- **Conformance:** `docularity adapter test tika` passed all ten checks on the pinned image.
- **Runs by hand**, each exactly as the harness runs them (`docker run --rm --network none
  --read-only --tmpfs /tmp -v <in>:/in:ro -v <out>:/out <image@digest> --config <name>
  /in/<file> /out/result.json`, the input staged alone as `input.<ext>`, mode 0444, the output
  directory fresh with mode 0777). Every `result.json` validated with
  `docularity.adapters.contract.parse_result`, had mode 0644 and was the only file in `/out`, and
  every container exited 0.
  - Inputs: the five corpus documents; probes written with python-docx covering a Title
    paragraph and Heading 1 to 9, Subtitle and Quote, bold, italic, a hyperlink (also in a
    heading and a table cell), bulleted and numbered lists nested through `w:ilvl` and through
    `List Bullet 2`/`3` and `List Number 2`, a table with a marked header row, one without,
    horizontal, vertical and block merges, an empty row and an empty column, paragraphs inside a
    cell, a header and a footer, two footnotes added to the package by hand, German text with
    typographic quotes, U+00A0, U+202F, emoji with skin tone and ZWJ, Markdown-significant
    characters at paragraph starts and inside words, two consecutive line breaks, a table as the
    first block, an empty document and one with a title property; a 34,826-word document of 60
    sections with lists and tables.
  - Failures: a truncated DOCX gave `error`/`TikaException` ("Couldn't find core part."), 4 KB
    of random bytes `error`/`TikaException` ("Error creating OOXML extractor", caused by
    `NotOfficeXmlFileException`), an empty file `error`/`ZeroByteFileException`. A plain-text
    file named `input.docx` gave `ok` (the engine detects text and wraps it in one `<p>`).
    `input.xyz` gave `unsupported`/`unsupported_format`, config `fancy` `error`/`unknown_config`,
    an upper-case `INPUT.DOCX` `ok`.
  - The adapter's `output.content` was byte-identical to what `java -jar` printed for the same
    documents run directly in the image, without the entrypoint and without the `-D` settings.
- **Network and filesystem**, traced with `strace -f` in a throw-away image built on the pinned
  one (harness flags plus `SYS_PTRACE`), through both Java runs of the entrypoint:
  - Offline, the only network system calls are the host-name lookup of the logging library
    (`org.apache.logging.log4j.core.util.NetUtils.getHostname`): two attempts on the name-service
    cache socket (`ENOENT`) and two DNS `connect` calls to the resolver (`ENETUNREACH`), per Java
    start, plus socket creations without a connection (Java probing IPv4 and IPv6 support). No
    TCP connection is attempted. With networking enabled, the host name is found in
    `/etc/hosts`, no DNS query is made, and there is no other network call; the output was
    identical.
  - Files written: `/tmp/hsperfdata_nobody/<pid>` (the Java runtime's performance data), a
    temporary copy of the embedded thumbnail `/tmp/apache-tika-<random>.jpeg` (deleted again),
    and the result file in `/out`. No write was attempted anywhere else and no call failed with
    `EROFS` or `EACCES`.
- **Determinism.** Fifteen documents (five corpus documents, five probes, three edge probes, the
  long document and the plain-text file) each ran in three fresh containers on the pinned image,
  and on a first build that differed only in the entrypoint three more times each (the edge
  probes once): one output per document, the same on both builds. The head
  carries only the document's own properties (`dcterms:created` and `modified` come from the
  DOCX), the input's name and size, and parser class names; the temporary file's random name
  does not reach the output. Every run of the conformance suite's C10 agreed.
- **linux/amd64.** The same Dockerfile built for linux/amd64 (both index digests have amd64
  images, and the jar is platform-neutral); its image ran five documents under emulation and gave
  the same output bytes as linux/arm64. Under emulation a container took 5.8 to 10.1 s.
- **Time** (linux/arm64, from `docker run` to exit, both Java starts included): 1.4 to 1.8 s for
  the corpus documents, one outlier of 3.0 s; `prose-003`, the largest corpus document (6,972
  words), 1.4 to 1.6 s; the 34,826-word document (about 70 pages) 1.4 to 1.9 s; an unknown
  config or format 0.6 to 0.7 s. `wall_ms` (the conversion process) was 0.6 to 1.3 s. A
  twenty-page document is far inside the 60 s timeout.
- `adapters/tika/tests/test_entrypoint.py` (54 tests) checks the entrypoint with the application
  replaced in-process and, for the process handling, by a fake `java` executable: the exact
  command line, `/dev/null` as standard input (with the test process's own standard input a
  pipe), relayed standard error, bytes that are not UTF-8, a process killed by a signal, a 3 MB
  output with a 3 MB log, the failure mapping, the version, the atomic result and the exit codes.
  A sweep of twelve mutations of the entrypoint (inherited standard input, repaired output, kept
  version prefix, dropped `-D` settings, ignored exit status, full class name, unsanitised
  message, kept stack frames, non-atomic write, standard error not relayed, failed version call
  ignored, signal not named) was killed completely. The tests also tie the entrypoint's
  constants, `adapter.yaml` and the Dockerfile together.
- **Independent review, same day, on the pinned image.**
  - The quoted documentation (sources 1, 2 and 5) says what is quoted. The SHA-512 in the
    Dockerfile equals both published copies. Both base image index digests resolve on Docker
    Hub as stated, and the floating `21-jre` tag does point amd64 and arm64 at different builds.
    Inside the image, the jar's SHA-512 is the published one, `/opt/adapter/entrypoint.py` is
    byte-identical to `entrypoint.py` here, and the user is 65534. The Java runtime lacks only
    the X11 and ALSA libraries, which a headless parse never loads.
  - `docularity adapter test tika` passed all ten checks.
  - Thirteen inputs ran three times each in fresh containers with the harness's flags: four new
    python-docx probes (headings, lists nested through `w:ilvl`, Markdown-significant characters
    including `<!--`, `<script>` and `]]>`; tables with a marked header row, an empty row and
    horizontal, vertical and block merges; header, footer and a footnote; a title property
    containing `</title>`, `&` and quotes), a probe with an embedded picture and external targets,
    a 25-section document, `prose-003`, four broken inputs, an unknown config and a `.png`. Every
    container exited 0, every result validated and had mode 0644 and was alone in `/out`, and
    each input gave one output. The output of the bare `java -jar /opt/tika/tika-app.jar
    /in/input.docx` (no `-D` settings, no entrypoint) was byte-identical to `output.content` on
    four probes.
  - Nothing is fetched: with networking enabled and a listener on the host at the URLs of a
    hyperlink, a picture linked by URL and an attached template, the listener received no
    request (a request from inside a container of the same image reached it, as a positive
    control), and the output equalled the offline one. Nothing is written to the image: a
    container run with a writable root showed no change in `docker diff` beyond the `/in` and
    `/out` mount points, and `/tmp` held only `hsperfdata_nobody` afterwards.
  - The projection result was reproduced: the four new probes, `prose-003`, the long document
    and the plain-text input give 0 tokens, 0 headings and 0 tables; the probe with a title
    property gives its body text.
  - A mutation sweep of 71 mutants of `entrypoint.py`, the Dockerfile and `adapter.yaml` left
    eight survivors. Three tests were added for the five a unit test can catch: the last Java
    report names the failure, the image sets no environment variable beyond the packaging
    settings (`JAVA_TOOL_OPTIONS`, `JDK_JAVA_OPTIONS`, `TIKA_CONFIG` or a proxy would reach the
    engine unseen), and the runtime stage only copies files onto the download stage's base. With
    three more mutants aimed at those tests, 71 of 74 are killed. The three survivors are a
    changed checksum digit (the build's `sha512sum --check` catches it) and the
    `nondeterministic` and `license` values (C10 and the download page).
  - Not repeated: the linux/amd64 build and the `strace` trace.

## Observed output and what the harness makes of it

`adapters/tika/README.md` ("Known behaviours") records how the XHTML represents each construct.
The points that matter for scoring:

- **Every corpus document loses all its text in the harness's projection.** The head ends with
  `<title/>` when the DOCX has no title property, which is how the corpus is generated.
  `docularity.scoring.candidate.project_markdown` renders the output as Markdown (the whole head
  and body form one raw HTML block, since there is no empty line) and parses the result as
  HTML5, where `<title/>` is a start tag, not an empty element: everything after it becomes the
  text of an unclosed `<title>`, which is invisible. On the five corpus documents, the probes,
  the long document and the plain-text file, the projection found 0 tokens, 0 headings and 0
  tables. A probe with a title property (`<title>Core title</title>`) projected normally.
- With `<title/>` written as `<title></title>` in a throw-away copy (a diagnosis only; the
  adapter does not and must not do this), the projection reads every document: 930, 495, 2,998,
  8,130 and 404 tokens for `prose-000` to `prose-004`, with 0, 1, 2, 3 and 1 headings (all
  `h1`); the structure probe gives 12 headings with levels `1 1 2 3 4 5 6 6 6 6 2 2` (Title and
  Heading 1 are both `h1`; Heading 7 to 9 are `h6`; Subtitle and a heading with bold text are
  `h2`), the table probe 5 tables, the long document 121 headings and 60 tables, and header,
  footer and footnote text appear in order.
- Even then, two constructs are misread. Two consecutive line breaks in a paragraph print an
  empty line, which ends the raw HTML block: the next line is read as Markdown, so
  `# after two breaks reads like a heading</p>` becomes an `h1` and a line starting with four
  spaces becomes a code block whose text includes `</p>`. And a horizontal merge leaves out the
  covered cells without a `colspan`, so the rest of the row moves left, which policy §4.1 does
  not sanction (vertical merges are anchor-only, which it does).
- For comparison only, 4.2.0 run in a throw-away image with no option prints Markdown: ATX
  headings, GFM pipe tables (the first row as header row), footnote text as paragraphs, Markdown
  characters escaped. The projection reads it directly: 8,186 tokens and 3 headings for
  `prose-003`, 12 headings on the structure probe and 5 tables on the table probe.

## Open points for the maintainer

1. **Release line.** 3.4.0 is the current release of the supported 3.x line and the runnable
   jar with an XHTML default that the brief describes; 4.2.0 is the latest release, a zip
   distribution whose documented default output is Markdown. Options: (a) keep 3.4.0; (b) switch
   to 4.2.0 with no option, so the adapter passes Markdown through (the XHTML decision then has
   nothing to apply to); (c) 4.2.0 with `-x` (tuning, not recommended). Recommendation: (b),
   because it is the release users get today and its documented default is read by the scorers
   as it is; the adapter change is the Dockerfile (zip instead of jar) and nothing else in the
   contract.
2. **XHTML in the projection.** If 3.4.0 stays, its XHTML scores 0 on every metric for every
   document without a title property, because HTML5 parsing turns `<title/>` into a title that
   swallows the body. Options: (a) accept it; (b) have the projection parse output that declares
   itself XHTML (an XML declaration or the XHTML namespace on `<html>`) as XML; (c) treat empty
   elements written in XML form as empty in the HTML parse. The adapter cannot fix it without
   post-processing. This is a change to the projection and so to metric behaviour, which is
   ask-first. Recommendation: settle point 1 first; if 3.4.0 stays, (b).
