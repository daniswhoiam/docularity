# 0016 — Apache Tika adapter

- **Status:** accepted for M2 as built, on release 4.2.0. The choice of release is
  **provisional** until the maintainer confirms it (see "Options for the maintainer").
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
library, and since 4.0 its command-line application ships as a directory (a launcher jar with
`lib/` and `plugins/` beside it) rather than as one jar. It reports failures through its exit
status and standard error, not through exceptions the entrypoint could catch. And its default
output changed between release lines: XHTML in 3.x, Markdown in 4.x.

The adapter was first built on the 3.x line, 3.4.0, whose application prints XHTML by default
(commit `c1b277b`). Its builder and its independent reviewer found that this output cannot be
scored as it is (see "The 3.x line, built first and set aside"). The orchestrator then decided,
provisionally and subject to the maintainer's confirmation, to move the adapter to the latest
release, 4.2.0, run with no option. This record describes the adapter as it now is.

## Sources

All were read on 2026-11-30.

1. **Download page:** <https://tika.apache.org/download.html>.
   - "The latest release is Apache Tika 4.2.0. The 3.x line (3.4.0) remains supported and
     continues to receive bug fixes and dependency upgrades".
   - "Tika 4.x ships zip distributions, not runnable jars. tika-app, tika-server-standard and
     tika-eval-app are zip archives containing a thin launcher jar and an adjacent `lib/`
     directory. [...] Unpack the zip and run from inside it:" `unzip tika-app-4.2.0.zip -d
     tika-app-4.2.0`, `cd tika-app-4.2.0`, `java -jar tika-app-4.2.0.jar --help`.
   - "Tika 4.x requires **Java 17 or later**."
   - Links to `tika-app-4.2.0.zip` ("command-line application distribution") with its `.asc`
     and `.sha512` on `downloads.apache.org`; previous releases are kept at
     <https://archive.apache.org/dist/tika/>.
   - "Apache Tika releases are available under the Apache License, Version 2.0."
2. **Command line, 4.2.x:** <https://tika.apache.org/docs/4.2.x/using-tika/cli/index.html>.
   - "The tika-app command line interface is still in flux for 4.x; options and behavior may
     change between 4.x releases."
   - "The authoritative option list is `java -jar tika-app.jar --help`; this page mirrors that
     output and adds usage context. If the two disagree, `--help` wins".
   - "Standard — parse a single file, URL, or stdin and write the result to stdout."
   - Installation: "`tika-app` is distributed as a zip. The bare `tika-app-<version>.jar` is a
     thin launcher and fails with `NoClassDefFoundError` on its own — the parsers and supporting
     modules (including the Tika Pipes processor) live in the adjacent `lib/` directory, with
     `plugins/` beside it. The zip has no top-level directory, so unzip it into one and run from
     inside": `unzip -d tika-app-<version> tika-app-<version>.zip`, `cd tika-app-<version>`,
     `java -jar tika-app-<version>.jar [option...] [file...]`.
   - Output Formatting: "`--md` Output Markdown content (body). Default."; "`-t`, `--text`
     Output plain text content (body)."; "`-x`, `--xml` Output XHTML content."; "`-h`,
     `--html` Output HTML content."
   - Pipes mode is entered on "Two positional arguments [...] and the first is an existing
     directory", "A single `.json` argument", or any of `-i`, `-o`, `--fileList`, `-z`,
     `--extract`, `--extract-dir`, `-Z`, `-a`; "Anything else — a single file, a URL, stdin,
     `--gui` — stays in standard single-document mode."
   - Fork mode: "`-f`, `--fork` Run parsing in a forked JVM process." It is an option.
3. **Migration guide:** <https://tika.apache.org/docs/4.2.x/migration-to-4x/migrating-to-4x.html>.
   - "Java 17 or later (3.x required Java 11)."
   - "In 3.x, `tika-app-<version>.jar` was a self-contained fat jar [...] In 4.x it is a thin
     launcher that depends on the parsers, the Tika Pipes processor, and other modules living in
     an adjacent `lib/` directory." "Download `tika-app-<version>.zip` and run from inside the
     unzipped directory so `lib/` (and `plugins/`) sit alongside the jar." "If you have build
     scripts or container images that drop in just the jar, update them to unpack the zip and
     run from inside it."
   - "In 3.x the default content handler produced XHTML/XML. In 4.x the default is **Markdown**
     everywhere: `tika-app` outputs Markdown by default (was XHTML). Pass `-x`/`--xml`,
     `-h`/`--html`, or `-t`/`--text` to choose another format."
4. **FAQ:** <https://tika.apache.org/docs/4.2.x/faq.html>: "Markdown is the default content
   handler in 4.x, in `tika-app`, `tika-server`, and the pipes CLI alike."
5. **4.2.0 changes page:** <https://tika.apache.org/4.2.0/index.html>: "Tika 4.2.0 is the second
   minor release of the 4.x line." Its breaking changes concern unpack output, configuration,
   limits, dates, tika-server, OCR engines, pipes plugins and a few parsers; none changes the
   standard-mode command line or its default output.
6. **CHANGES-4.2.0.txt:** <https://downloads.apache.org/tika/4.2.0/CHANGES-4.2.0.txt>: "Release
   4.2.0 - 10/25/2026". Under 4.0.0: "Tika 4.x requires Java 17 or later [...] All published
   artifacts are compiled with --release 17 (TIKA-4685)"; "tika-app and tika-server-standard now
   ship as zip distributions with an adjacent lib/ directory [...] unzip the distribution and
   run from inside it (TIKA-4733)"; "The default content handler is now Markdown. tika-app,
   tika-server (the /tika and /rmeta endpoints) and the async/pipes CLI emit Markdown content by
   default instead of XHTML/XML [...] Request the previous format explicitly: tika-app -x/--xml
   [...] (TIKA-4663)."
7. **Release files:** <https://downloads.apache.org/tika/4.2.0/tika-app-4.2.0.zip.sha512> and the
   identical <https://archive.apache.org/dist/tika/4.2.0/tika-app-4.2.0.zip.sha512>
   (`a9966e23…652bf0f`). The zip downloaded from both hosts is byte-identical (56,034,717 bytes,
   that SHA-512, the same `Last-Modified` and `ETag`).
8. **The application's own `--help`** (4.2.0, run in the image): `usage: java -jar tika-app.jar
   [option...] [file...]`; `--md  Output Markdown content (body) (default)`; `-x  or --xml
   Output XHTML content`; `-V  or --version  Print the Apache Tika version number`; "If no file
   name or URL is specified (or the special name "-" is used), then the standard input stream is
   parsed. If no arguments were given and no input data is available, the GUI is started
   instead."
9. **Eclipse Temurin image documentation:**
   <https://github.com/docker-library/docs/blob/master/eclipse-temurin/content.md>, "Using a
   different base Image": `ENV JAVA_HOME=/opt/java/openjdk`,
   `COPY --from=eclipse-temurin:25 $JAVA_HOME $JAVA_HOME`.
10. **Image digests**, read with `docker buildx imagetools inspect` against Docker Hub:
    `eclipse-temurin:21.0.13_9-jre` is the index
    `sha256:ca73b4d3961703d6d7830a4361f49ef0478f8f28b39defc07bb72f4cc7f834f6` with
    `21.0.13_9-jre-resolute` for linux/amd64 and linux/arm64/v8. The floating `21-jre` tag points
    linux/amd64 at `21.0.13.1_2` and linux/arm64 at `21.0.13_9`; `21.0.13.1_2` has no arm64
    image. The Python base is the `python:3.12.16-slim-trixie` index digest of ADR 0005.
11. **The engine's own files**, read from the zip to explain what it does: the launcher's
    `META-INF/MANIFEST.MF` (`Main-Class: org.apache.tika.cli.TikaCLI`, `Implementation-Version:
    4.2.0`, `Java-Version: 17`, a `Class-Path` of `lib/...` entries); class file version 61
    (Java 17) in the launcher, `tika-core` and the Microsoft parser module; `log4j2.xml` (one
    console appender on standard error, root level `info`); `tika-config-default-single-file.json`,
    the configuration the command line applies to every run (for `ooxml-parser`
    `includeDeletedContent`, `includeMoveFromContent` and `extractMacros` set to true); and
    `plugins/`, which holds the file-system pipes plugin both zipped and already unpacked, with a
    `.tika-extraction-complete` marker. This is the engine under test, not a benchmark harness.
    No benchmark harness, benchmark result or evaluation script was read.
12. **For the 3.x history:** <https://tika.apache.org/3.4.0/gettingstarted.html> ("Using Tika as
    a command line utility": `-x  or --xml  Output XHTML content (default)`),
    <https://tika.apache.org/3.4.0/configuring.html>, and
    <https://downloads.apache.org/tika/3.4.0/tika-app-3.4.0.jar.sha512> (`023e7cd7…30857e81`),
    all read for commit `c1b277b`.

## Decision

1. **Release 4.2.0, provisionally.** It is the release a user gets today (source 1); the rule
   for every adapter is the engine's documented default usage at its current release; with no
   option passed, nothing about the output is chosen by us; and its documented default output is
   the format slice 1 benchmarks, read by the scorers like every other engine's output, with no
   engine-specific handling in the core. The maintainer's earlier decision ("pass the engine's
   XHTML through as-is") was made when XHTML was understood to be the application's default
   output; its substance, pass the default output through unmodified, is kept. The orchestrator
   took this decision on 2026-11-30; it stands until the maintainer confirms or overrules it.
2. **Default config = the documented standard-mode command line with no option, run from inside
   the distribution:** `cd /opt/tika/tika-app-4.2.0 && java -jar tika-app-4.2.0.jar /in/<file>`
   (sources 1 to 3). The output is Markdown because that is the default; `--md` is not passed,
   because naming it would be an option we chose (its output is byte-identical, checked), and
   `-x` is not passed, because choosing a non-default output is tuning. The application gets
   exactly one argument, the absolute path of a `.docx` file, so it stays in standard mode: no
   Pipes-mode trigger can occur (the format gate admits only `.docx`), it never reads standard
   input (which is `/dev/null` anyway) and never starts the GUI.
3. **Pass the output through exactly.** `output.content` is the application's standard output
   decoded as UTF-8, with `format: "markdown"`. Nothing is converted, stripped or reformatted.
   Output that is not valid UTF-8 cannot be passed through exactly, so it becomes
   `status: error` (`UnicodeDecodeError`) rather than a repaired text. Strict decoding also
   guarantees valid JSON for any output: control characters are escaped by the JSON writer, and
   strict UTF-8 never yields a lone surrogate.
4. **Java runtime settings that are packaging, not tuning:** `-Djava.awt.headless=true` (no
   display), `-Djava.io.tmpdir=/tmp` (the JVM default on Linux, stated because the root is
   read-only) and `-Duser.home=/tmp` (the container user's home, `/nonexistent`, does not exist).
   Outputs with and without them were byte-identical on fifteen documents. No heap size, locale,
   encoding or Tika option is set. No setting forbids network access, because neither the Tika
   documentation nor the Java runtime offers one; the harness's `--network none` does, and
   tracing shows that the conversion needs no network.
5. **Java runtime: Eclipse Temurin 21.0.13+9 JRE**, the pin of the 3.x build. 4.2.0 requires
   Java 17 or later and is compiled with `--release 17` (sources 1, 3, 6; class file version 61,
   source 11); 21 is an LTS release above that floor, and `java -version` in the image reports
   `Temurin-21.0.13+9`. It is copied into the Python base as Temurin's documentation shows
   (source 9). The exact tag `21.0.13_9-jre` is pinned because the floating `21-jre` tag resolves
   to different Java builds on amd64 and arm64 (source 10).
6. **The distribution, unpacked at build time.** A build stage downloads `tika-app-4.2.0.zip`
   from the Apache archive (which keeps every release, unlike `downloads.apache.org`), checks it
   against the published SHA-512 written into the Dockerfile, and only then unpacks it with
   Python's standard `zipfile` module into `/opt/tika/tika-app-4.2.0`: the launcher jar with
   `lib/` and `plugins/` beside it and the licence files, as the documentation describes. The
   slim base has no `unzip`, and installing one would bring an unpinned package into the build.
   The runtime stage copies that directory and runs nothing.
7. **Working directory.** By experiment, the launcher finds `lib/` through its manifest's
   `Class-Path`, which Java resolves relative to the jar: run from `/tmp` it printed the same
   bytes as from inside the distribution, on eight documents. The documentation says to run
   from inside the directory, so the entrypoint starts the application with that working
   directory; the image's `WORKDIR` stays `/tmp`. Because of it, the input is passed as an
   absolute path, which also keeps a name beginning with `-` from reading as an option. Nothing
   is written into the distribution directory (see "Verification").
8. **A Python entrypoint.** It keeps the template's structure, result writing and tests, and
   handles everything the contract asks: atomic result file with mode 0644, exit code 0 whenever
   it was written, valid JSON for any bytes, the config and format gates before the engine runs.
   A POSIX shell entrypoint could not produce valid JSON from arbitrary bytes without a JSON
   encoder; a Java entrypoint could not be tested without a Java runtime on the host.
9. **Failure mapping**, checked against 4.2.0's real failures. A non-zero exit status is an
   engine failure and never yields output (4.2.0 prints a lone newline on standard output when it
   fails). When the Java runtime printed its report of an uncaught exception (`Exception in thread
   "main" <class>: <message>`, followed by `Caused by:` lines), `error.type` is the exception's
   class name without package (`TikaException`, `ZeroByteFileException`) and `error.message` is
   the report without stack frames, cut at 2000 characters. Otherwise the type is
   `exit_status_<n>` or `signal_<n>`. An exception in the entrypoint itself (for example no Java
   runtime) is named after its class, as in the templates.
10. **`engine.version` comes from the application** (`--version`, which prints
    `Apache Tika 4.2.0`; the documented prefix is removed). It is asked on every run, also for
    unknown configs and unsupported formats, so every invocation starts Java twice. Printed text
    of another form is reported as printed, so a mismatch with `adapter.yaml` shows what ran.
11. **Standard error is relayed as it arrives** and also kept to name the failure, so the harness
    keeps the engine's log even when it stops a conversion at the timeout.
12. **`wall_ms` covers the conversion process**, Java start-up included; it is informational.
13. **Lock.** Both base images are pinned by index digest and the distribution by its SHA-512.
    The distribution carries all of the engine's dependencies in `lib/`, so nothing else is
    resolved at build time and no package manager runs.
14. **No models.** Converting a DOCX with the application loads no model and fetches nothing, so
    nothing beyond the distribution is baked in. The application looks for the OCR program
    `tesseract` when it loads its parsers; it is not installed, which leaves OCR of embedded
    images off and does not touch a DOCX's text.
15. **Runtime environment.** `HOME`, `TMPDIR` and `XDG_CACHE_HOME` are `/tmp`, the container
    runs as `nobody` (65534:65534), there is no `VOLUME`, and the entrypoint is in exec form.
16. **`nondeterministic: false`**, from the runs below; the documentation makes no claim.

## Alternatives considered

- **Stay on 3.4.0**, the runnable jar with an XHTML default. Built and conformant, then set
  aside because its output reads as empty in the projection; see the section on the 3.x line
  and option (b) below.
- **4.2.0 with `-x`** to keep XHTML. Rejected: choosing a non-default output is tuning
  (option (c) below).
- **Passing `--md` explicitly.** Rejected: it is the default, and the rule is no option at all.
  Its output is byte-identical.
- **Running the launcher from `/tmp` without changing directory.** It works (the `Class-Path`
  is resolved relative to the jar) but is not the documented way; the working directory is set
  for the application only, so the image keeps `WORKDIR /tmp` like every other adapter.
- **`unzip` from the base image's package manager.** Rejected: an unpinned package; Python's
  `zipfile` is part of the pinned base.
- **Keeping the zip in the image and unpacking it at run time.** Rejected: the root filesystem
  is read-only, and every run would repeat work the build can verify once.
- **Fork mode (`-f`).** Rejected: an option, not the default.
- **Converting or cleaning the output** (for example removing the trailing link list or the
  encoded spaces). Rejected by the rule against post-processing.
- **Reading the version from the jar's manifest** (`Implementation-Version`) instead of asking
  the application. It would save one Java start per run, but `--version` is the application's
  documented option.
- **`ADD --checksum=sha512:...`.** BuildKit could verify the download itself, but an explicit
  `sha512sum --check` against the published value is visible in the Dockerfile and works with
  any builder.
- **Verifying the PGP signature as well.** The download page asks for it; it would need `gpg`
  and the project's `KEYS` file in the build. The published SHA-512 was fetched over HTTPS from
  `downloads.apache.org` and matches the archive's copy. Left as a possible hardening step.
- **`eclipse-temurin` as the base image with Python installed from its package manager.**
  Rejected: the packages could not be pinned the way two image digests are.
- **Suppressing the logging library's host-name lookup.** Rejected: it fails at once offline,
  changes nothing in the output, and the settings for it are not part of the documented usage.
- **Running as root.** Not needed; see ADR 0004 rule 18.

## Verification

Docker 29.8.0 (Docker Desktop, containerd image store, linux/arm64). Inputs: the 25 corpus
documents as they stood at the time (`prose-000` to `prose-024`, checked against their manifest
entries), and probes written with python-docx for this purpose: a Title paragraph and Heading 1
to 6, bold, italic, bold italic, formatting inside a word, an italic run ending in a space, a
hyperlink in a paragraph and in a heading, a bold paragraph; bulleted and numbered lists nested
through `w:numPr`/`w:ilvl` and lists numbered only by style; tables with a marked header row,
without one, with a horizontal, a vertical and a two-by-two merge, with an empty row, with a `|`,
two paragraphs and bold text in cells; a header, a footer and two footnotes added to the package
by hand; German text with typographic quotes, U+00A0, U+202F, soft hyphen, U+200B and emoji with
skin tone, ZWJ and flags; Markdown-significant characters at paragraph starts and inside words,
leading spaces, a tab and two consecutive line breaks; a 10,743-word document of 20 sections with
lists and tables (about twenty pages); an embedded picture; an empty document; a title property.

- **Build.** `docularity adapter build tika` built and pinned
  `docularity/adapter-tika@sha256:bc70d19ac7be7c9415dd314fcc4c88756b7dfb9bc94a5fdc6261965c40f842d3`;
  the build checked the zip (`/tika-app-4.2.0.zip: OK`). An earlier build of the same Dockerfile
  (before two comment changes) was pinned as `sha256:bef5467d…`; both have the same image
  manifest (`sha256:deb8e9d5…`) and config (`sha256:3e248293…`) and differ only in the
  attestation manifest, which carries build timestamps, so every rebuild gets a new pin.
  `docker image inspect` reports 538,292,770 bytes: the Java runtime 165 MB, the distribution
  61 MB, Python's library 28 MB. Inside the image all 123 files under `/opt/tika/tika-app-4.2.0`
  are byte-identical to the zip's entries, `/opt/adapter/entrypoint.py` is byte-identical to
  `entrypoint.py` here, and the user is 65534.
- **Conformance:** `docularity adapter test tika` passed all ten checks on both pins.
- **Runs by hand**, each exactly as the harness runs them (`docker run --rm --network none
  --read-only --tmpfs /tmp -v <in>:/in:ro -v <out>:/out <image@digest> --config <name>
  /in/<file> /out/result.json`, the input staged alone as `input.<ext>`, mode 0444, the output
  directory fresh with mode 0777): 41 inputs, three times on each pin, 246 containers. Every
  container exited 0, every `result.json` validated with
  `docularity.adapters.contract.parse_result`, had mode 0644 and was the only file in `/out`,
  and every result named `Apache Tika` `4.2.0`.
  - Failures: 4 KB of random bytes gave `error`/`TikaException` ("Error opening OOXML file",
    caused by `NotOfficeXmlFileException` and `ZipException`), an empty file
    `error`/`ZeroByteFileException`. Unlike 3.4.0, the first 2000 bytes of a valid DOCX gave `ok`
    with an empty output (one newline), and a plain-text file named `input.docx` gave `ok`.
    `input.xyz` gave `unsupported`/`unsupported_format`, config `fancy` `error`/`unknown_config`.
  - The adapter's `output.content` was byte-identical to what the bare application printed in the
    image for the same document, without the entrypoint and without the `-D` settings: on the
    pinned image for seven documents, run from the distribution directory and from `/tmp`; on a
    scratch build of the same Dockerfile for thirteen, run from the distribution directory (and
    `prose-000` also from `/tmp`, and with `--md`). Fifteen distinct documents in all.
- **Network, processes and filesystem**, traced with `strace -f` in a throw-away image built on
  the pinned one (harness flags plus `SYS_PTRACE`), through both Java runs of the entrypoint:
  - Offline, the only network system calls are the host-name lookup of the logging library: four
    attempts on the name-service cache socket (`ENOENT`) and two DNS `connect` calls to the
    resolver (`ENETUNREACH`) per Java start, plus socket creations without a connection. With
    networking enabled (Docker's default bridge) the host name is found in `/etc/hosts` and the
    only `connect` calls are to the absent name-service cache socket: no TCP or UDP connection is
    attempted, also for documents with hyperlinks and with a picture, and the outputs equal the
    offline ones.
  - Processes: the entrypoint starts `java` twice (version, conversion). Neither starts another
    Java runtime or a server. The conversion's runtime once starts the JDK's `jspawnhelper` to
    run `tesseract`, which is not on `PATH` (seven `execve` attempts, all `ENOENT`); the helper
    exits 255 and the application logs that no text recognizer was found.
  - Files written: `/tmp/hsperfdata_nobody/<pid>` (the Java runtime's performance data, removed
    at exit), `/tmp/tika-config-<random>.json` (the built-in configuration, written, read and
    removed), and the result file in `/out` (a temporary file, then a rename). No write was
    attempted anywhere else and no call failed with `EROFS`, `EACCES` or `EPERM`. A container run
    with a writable root showed nothing in `docker diff` but the `/in` and `/out` mount points.
- **Determinism.** Each of the 41 inputs gave one result in all six containers (three per pin).
  Every run of the conformance suite's C10 agreed.
- **linux/amd64.** The same Dockerfile built for linux/amd64 (both index digests have amd64
  images, the zip is platform-neutral); its image ran seven inputs (`prose-000`, `prose-003`,
  `prose-022` and four probes, the twenty-page one among them) under emulation and gave the same
  output bytes as linux/arm64. Under emulation a container took 6.6 to 6.7 s.
- **Time** (linux/arm64, final pin, from `docker run` to exit, both Java starts included):
  conversions 1.74 to 2.79 s, median 2.05 s; `prose-003`, the largest corpus document, 1.96 to
  2.18 s; the twenty-page probe 1.94 to 2.44 s; failing inputs 1.73 to 1.95 s; an unknown config
  or format 0.61 to 0.82 s. `wall_ms` (the conversion process) was 1.09 to 1.61 s. On the first
  pin, while other work ran on the host, conversions took up to 3.97 s. All far inside the 60 s
  timeout.
- **Independent review** (same day, own probes written with python-docx: letter and roman list
  levels, a two-by-two merge, an empty row, a footnote part added to the package, a PDF header
  named `input.docx`). On the pinned image: 43 inputs three times each (129 containers, 0.69 to
  2.79 s, median 1.91 s), all valid, all identical across runs; `output.content` byte-identical
  to the bare `java -jar tika-app-4.2.0.jar` output on 38 documents, and on 5 also with a
  completely empty environment (no `LANG`, no `HOME`), so neither the `-D` settings nor the
  base image's `LANG=C.UTF-8` change the output; the 123 distribution files identical to the
  zip, the entrypoint identical to its source; `strace` and `docker diff` as above; the
  conformance suite 10 of 10. A linux/amd64 build gave identical results on 7 inputs.
- `adapters/tika/tests/test_entrypoint.py` (62 tests) checks the entrypoint with the application
  replaced in-process and, for the process handling, by a fake `java` executable: the exact
  command line and working directory, an absolute input path, `/dev/null` as standard input (with
  the test process's own standard input a pipe), relayed standard error, bytes that are not
  UTF-8, a process killed by a signal, a 3 MB output with a 3 MB log, the failure mapping on the
  4.2.0 report shape, the version, a missing runtime or distribution, the atomic result (a hidden
  temporary file in the output directory, renamed into place) and the exit codes. It ties the
  entrypoint's constants, `adapter.yaml` and the Dockerfile together: the release in the URL, the
  checksum before the unpacking, a download step that is the only `RUN` and one `&&` chain, the
  unpack target, the copied directory, the launcher's name, the environment and Java-property
  allow-lists, `WORKDIR /tmp`, a runtime stage that only copies in the runtime, the distribution
  and the entrypoint, a pinned image and the declared determinism. A sweep of 28 mutations of
  `entrypoint.py`, the Dockerfile and `adapter.yaml` (among them no working directory, a relative
  path, `--md` or `-x` added, unpacking before the check, another mirror, `JAVA_TOOL_OPTIONS`, a
  `RUN` in the runtime stage, root, a `VOLUME`) was killed completely. The independent review
  then ran 65 mutants; the 58-test suite let 12 through (a gate matching by `endswith`, a result
  written in place or with its temporary file outside `/out`, a Java option added to both the
  entrypoint and `adapter.yaml`, `|| true` after the checksum check, a second `RUN` or `COPY`
  that changes the distribution, another `WORKDIR`, `nondeterministic: true`, an unpinned image
  line), and the tests above were added for them. The one mutant left, a wrong digit in the
  checksum, only the build can catch, and does.

## Observed output and what the harness makes of it

`adapters/tika/README.md` ("Known behaviours") records how the Markdown represents each
construct. What `docularity.scoring.candidate.project_markdown` and the registered scorers make
of it, as information for the scorer owners (nothing in the adapter depends on it):

- **Text.** On the 25 corpus documents the projection finds 36,587 tokens; `text_f1` recall is
  1.0 on every document and `text_f1` is 0.987 to 1.000 (mean 0.996). Every surplus token is a
  stray emphasis marker: 354 `*` and 12 `_`, from runs whose text starts or ends with a space
  (`*another *4`), which CommonMark does not read as emphasis. On the probes nothing is lost but
  a `+` that starts a paragraph (it is not escaped, so `+ text` becomes a list item and the `+`
  its marker). The footnote paragraphs' `&#32;` is read as a space; header, footer and footnote
  text are all found.
- **List labels.** The labels the engine prints as text (`· `, `1\. `) are content to the
  projection: on the list probe they add 15 tokens (`·`, `1`, `2`, `.`), on the twenty-page
  probe 36.
- **Headings.** `#` to `######` are read as `h1` to `h6`. Because `Title` and `Heading 1` both
  become `h1`, a document with both cannot be matched by one level offset: `heading_f1` is 1.0
  on the 11 corpus documents without a Title paragraph and 0.5 to 0.8 on the 8 with one (mean
  0.836 over 19), each time with exactly one heading missed. A picture's file name becomes an
  extra `h1` (`# image1.png`).
- **Tables.** Pipe tables are read as tables with their text (5 of 5 on the table probe, 5 of 5
  on the twenty-page probe; the corpus has none). A horizontal merge leaves the merged row one
  cell short and moves the cells after it left, so a cell lands under a position the merge
  covers; policy §4.1 does not sanction that. A vertical merge is anchor-only, which it does
  sanction. The two-by-two merge, which ends its rows, leaves both rows one cell short without
  moving anything. The projection keeps a cell beyond the header row's width (`r3c3` in a
  four-cell row under a three-cell header row).
- **Links.** The trailing empty links (`[](https://...)`) add no text.

## The 3.x line, built first and set aside

Commit `c1b277b` holds the adapter on 3.4.0, pinned as
`docularity/adapter-tika@sha256:8f3a3fb24a743a2767436fd6ef99bd3617ff6f48d45c7ed2bc161cb9e0972ebb`
(541,331,790 bytes, linux/arm64). It ran the runnable jar `tika-app-3.4.0.jar` (from
`https://archive.apache.org/dist/tika/3.4.0/`, SHA-512 `023e7cd7…30857e81`) as
`java -jar /opt/tika/tika-app.jar /in/<file>` with no option, on the same Temurin 21 runtime,
so its output was XHTML, the 3.x default (`-x  or --xml  Output XHTML content (default)`,
source 12). It passed the conformance suite 10 of 10, an independent review and a mutation
sweep, and it was deterministic on fifteen documents. What was found:

- **The XHTML shape.** `<?xml version="1.0" encoding="UTF-8"?><html
  xmlns="http://www.w3.org/1999/xhtml">`, then a `<head>` with one `<meta>` per metadata value
  and a `<title>`, then the `<body>`, one block element per line, and `</body></html>` without a
  final newline. Empty elements are written in XML form (`<title/>`, `<td/>`). After the body,
  external link targets and the embedded thumbnail are listed as empty elements.
- **The empty title element.** Without a title property, which is how the corpus is generated,
  the head ends with `<title/>`. The projection renders the output as Markdown (head and body
  form one raw HTML block) and parses the result as HTML5, where `<title/>` is a start tag, not
  an empty element: everything after it becomes the text of an unclosed `<title>`, which is
  invisible. Every corpus document, every probe without a title property, the long document and
  the plain-text input projected to 0 tokens, 0 headings and 0 tables; a probe with a title
  property projected normally. With `<title/>` written as `<title></title>` in a throw-away copy
  (a diagnosis only), the projection read every document (930, 495, 2,998, 8,130 and 404 tokens
  for `prose-000` to `prose-004` of the corpus of that time).
- **The blank-line effect.** Two consecutive line breaks in a paragraph print an empty line,
  which ends the raw HTML block: the next line is read as Markdown, so a line starting with `#`
  becomes an `h1` and a line starting with four spaces a code block whose text includes `</p>`.
- **The horizontal-merge form.** A horizontal merge leaves out the covered cells without a
  `colspan`, so the rest of the row moves left; vertical merges leave `<td/>` in the covered
  rows (anchor-only).
- Lists carried no markup or markers (`<p class="list_Bullet">`), footnote text stood inline
  inside the referencing `<p>`, and header and footer were `<p class="header">` and
  `<p class="footer">`.

The adapter cannot change any of this without post-processing, which is forbidden. To go back,
restore `adapters/tika/` from `c1b277b` (its README and this record's history describe it) and
decide how the projection reads XHTML (option (b)).

## Options for the maintainer

The release line is the maintainer's to decide; the adapter is built for (a).

- **(a) 4.2.0 with its default Markdown output, as built.** The latest release, its documented
  default, no option chosen, read by the scorers as it is. Its command-line interface is
  documented as "still in flux for 4.x", which the pin contains.
- **(b) 3.4.0 with XHTML**, the supported 3.x line. It needs a decision on how the scorers read
  output that declares itself XHTML (an XML declaration or the XHTML namespace on `<html>`):
  parse it as XML, or treat empty elements written in XML form as empty in the HTML parse.
  Either is a change to the projection and so to metric behaviour, which is ask-first.
- **(c) 4.2.0 with `-x`.** XHTML from the latest release; it chooses a non-default output, which
  the rule for default configs excludes, and leaves the same projection question as (b).

Recommendation: (a).

## Open points

1. **Confirm the release line** (the options above). Until then the decision is provisional.
2. **For the scorer owners, no decision taken here:** list labels the engine prints as text
   (`· `, `1\. `) count as surplus tokens, while policy §2 calls list markers free; emphasis
   markers CommonMark does not accept stay in the text as `*` and `_`; a horizontal merge's
   shifted cells are not a sanctioned representation; `Title` and `Heading 1` share a level.
   Whether any of these should be read differently is a policy or projection question, which is
   ask-first.
