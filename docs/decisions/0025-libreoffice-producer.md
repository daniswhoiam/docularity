# 0025 — LibreOffice as the second producer

- **Status:** accepted for S1 (WP4, the producer half). The questions at the end are for the maintainer.
- **Date:** 2026-12-01
- **Builds on:** decisions D5 and D6 of `docs/slices/s1-remainder.md`, ADR 0022 (C1), ADR 0003
  (deterministic corpus), ADR 0020 (V1, V10), ADR 0004 (how containers run)
- **Code:** `src/docularity/corpus/producers/odt.py` (the ODT writer),
  `src/docularity/corpus/producers/libreoffice.py` (the producer),
  `src/docularity/corpus/docx_reading.py` and `src/docularity/corpus/fidelity.py` (the fidelity
  check), `src/docularity/corpus/generator.py`, `src/docularity/corpus/validate.py`,
  `src/docularity/verify/checks/v10_provenance.py`, `producers/libreoffice/` (the image)
- **Tests:** `tests/corpus/test_odt.py`, `test_fidelity.py`, `test_libreoffice.py`,
  `test_libreoffice_docker.py` (Docker), `tests/mutation/test_v10_libreoffice.py` (partly Docker)

## Context

Every ground-truth tree is rendered by two producers (ADR 0022, C1). D5 fixes the route of the
second: our own ODT writer, then LibreOffice converts the ODT to DOCX in a pinned container, so
the two documents of a tree share nothing but their content. D6 fixes its identity:
`producer_version` holds the LibreOffice version, the writer's revision and the image digest,
and the manifest schema does not change. The spec approves one change to V10: LibreOffice
documents are re-rendered through the pinned producer container, whose digest must equal the one
recorded. The spec's first risk is that LibreOffice may not convert some trees faithfully; such
documents must be refused loudly, never dropped.

## Decisions

### 1. The ODT writer is ours, written from the OASIS specification

`odt.py` writes a tree as an ODF 1.3 text document with the standard library only (`zipfile` and
string building with escaping). It shares no code with the python-docx producer: the planning
of `docx_plan.py` is not used. What both producers share is the tree model (`tree.py`, including
`layout_table`) and `zipdet.repack`, which canonicalizes a ZIP container and knows nothing of
either markup. Choices worth recording:

- **Spaces.** ODF collapses runs of spaces and drops leading ones (Part 3, §6.1.2). A space is
  written as itself only strictly inside a text node and between two characters that are no
  spaces; every other one is a `text:s`. Whether a literal space survives can depend on what is
  around its element, and `text:s` always means exactly the spaces it counts.
- **Nested lists.** ODF gives a nested `text:list` the style of the list around it, and
  LibreOffice's DOCX export of a nested list that has a style of its own writes one `w:num` with
  restarts per paragraph, so the items of an ordered sublist all show "1." (measured: 23 of the
  25 `nested-lists` trees were refused). Every list of the tree is therefore written as a list of
  its own, with its own list style, placed at its depth by list items that hold only the next
  level (§5.3.3), right after the item it belongs to; the list it interrupted goes on with
  `text:continue-list` (§19.791). A reader sees each item at its level under its item.
- **Headers and footers** are the slots of the one master page: `style:header`,
  `style:header-first` and `style:header-left` (even pages), the same for footers, filled in the
  order default, first page, even pages. When one kind needs a first-page or even-page slot, the
  other kind gets that slot blank, as the python-docx document has it (ADR 0002). Their inline
  formatting uses automatic styles defined in `styles.xml`, because automatic styles are visible
  only in the part that defines them (§3.15.3; measured: four trees lost bold in their headers
  before this was fixed).
- **Footnotes** are `text:note` elements at their reference, with the automatic citation. The
  first paragraph of a note starts with one `text:s`, so that LibreOffice's DOCX shows the mark,
  one space and the text: ADR 0003, item 7, applied to the second producer. Without it
  LibreOffice writes the mark glued to the text.
- **Headings** are `text:h` with their outline level in LibreOffice's built-in "Heading N" styles.
  Under `render.title_style` the level-1 heading is a paragraph in the built-in "Title" style and
  every deeper heading moves up one, as in the python-docx document.
- **Tables** have real spans (`table:number-columns-spanned`, `table:number-rows-spanned`,
  `table:covered-table-cell`). Leading rows of header cells form `table:table-header-rows`
  (§9.1.12), as long as no cell of them reaches below; a header row further down cannot be one in
  ODF. Header rows are not scored (policy §4). Two adjacent tables get an empty paragraph between
  them, without which a DOCX reader shows them as one table.
- **Metadata** is fixed: generator `docularity`, dates 2026-01-01, and the revision-save id
  (`Rsid`) in the settings.

### 2. The image lives in `producers/libreoffice/`, pinned three ways

Not under `adapters/`: it is no engine, the conformance suite does not apply, and V12's list of
engine names must not include it. The directory holds the `Dockerfile`, the apt sources and the
entrypoint, and `producer.yaml`, which records the LibreOffice version and the image digest.

- Base `debian:trixie-slim`, pinned by the digest of its OCI image index
  (`sha256:8aa5a7bf…b44a0`, read from Docker Hub on 2026-12-01).
- Packages from the Debian archive frozen at `20261130T000000Z` (snapshot.debian.org), so every
  build installs the same package set; `libreoffice-writer-nogui`, `libreoffice-core-nogui` and
  `libreoffice-common` pinned to `4:25.2.3-2+deb13u12`, which is LibreOffice 25.2.3.2. No Java,
  no GUI, no other application. Logs, caches and package lists are removed.
- The image is 662 MB, runs as `nobody`, and converts with LibreOffice's documented command line,
  `soffice --headless --convert-to "docx:MS Word 2007 XML"`, with a fresh user profile on `/tmp`.
- `docularity corpus build-producer` builds the image through the harness's runtime
  (`DockerRuntime.build_image`, which WP6 makes reproducible), runs it once to check that it
  reports the recorded LibreOffice version, and pins `producer.yaml` to the content digest the
  image store gave the build, as `adapter build` pins an adapter.

### 3. Conversions run like every container of the harness

The producer runs each conversion through the `ContainerRuntime` the runner uses, so a
conversion container has exactly the shape of an engine's (ADR 0004): `--network none`,
`--read-only`, a tmpfs at `/tmp`, the ODT alone in a read-only `/in`, a fresh empty `/out`,
`--pull never`, removed afterwards. Every conversion is a fresh container. The pinned reference
is resolved once and must have the pinned digest as its image ID; the facts Docker reports
after every conversion must name that image, network `none` and a read-only root, or the
producer refuses to go on (`ProducerImageMismatchError`, `ProducerUnavailableError`). A
conversion that times out, exits non-zero or leaves anything but `input.docx` refuses the tree.
Up to four conversions run at once; each has its own container, so the bytes do not depend on it.

### 4. Repacking is the only change to LibreOffice's bytes

LibreOffice takes the document's dates from the ODT's fixed metadata, writes no revision ids for
a document nobody edited, and writes the same XML for the same ODT. Only the ZIP container varies
(entry times). It is repacked with `zipdet.repack` like python-docx's; no XML is edited.
Evidence: all 200 trees of today's corpus converted twice in fresh containers gave identical
bytes (and two full generations of the 400-document corpus gave identical manifests), and a
Docker test repeats this over 24 trees on every run.

### 5. `producer_version` and the document ids

`producer_version` is `<LibreOffice>+odt-r<writer revision>@sha256:<image digest>`, today
`25.2.3.2+odt-r1@sha256:915c4618…` (until 2026-12-03 `…@sha256:e6f3207b…`; see decision 9).
`WRITER_REVISION` covers the writer and how a conversion becomes bytes. A document made by another LibreOffice, writer or image is not re-rendered
(`rerender-skipped`), which V10 fails.

A tree is `<category>-<index:03d>`; the document a producer renders from it is
`<tree>-<producer>` (`prose-007-python-docx`, `prose-007-libreoffice`). Both producers' ids carry
the producer, so neither document is "the" tree. The manifest requires unique paths, so each
document has a ground-truth file of its own; the two files of a tree are byte-identical and both
are regenerated from the seed. `generator.tree_id(entry)` recovers the tree from any entry, which
is how WP5's bootstrap can resample trees and carry both renderings, with no schema change. The
manifest lists documents tree by tree, producers in registry order. `--size` counts trees.

### 6. The fidelity check is in the core, with a reader of its own

The corpus build must refuse a document that does not hold its tree, so the check cannot live
only in the tests. `tests/support/docx_text.py` cannot be reached from the core (tests are not
part of the package), relies on `assert` (gone under `python -O`), and is deliberately strict
about python-docx's markup: it refuses the formatting properties LibreOffice writes on every
paragraph. So the check got its own reader, `docx_reading.py`, written from ECMA-376 Part 1 and
sharing no code with either producer or with the test reader. It is tolerant of formatting and
strict about content: it refuses hidden or re-cased text, fields, symbols, breaks, tabs,
drawings, content controls, tracked changes, comments, endnotes with content, a second section,
rows that skip grid columns, and any relationship whose part could carry text.
`fidelity.py` compares what it reads with the tree, node by node (the rules are in its
docstring): text and inline formatting and link targets of every paragraph, heading styles and
levels, list levels and number formats and labels counting from 1 (under both readings of shared
counters), the table grid with spans and empty covered cells, footnotes at their references with
mark and space, and the page slots of headers and footers. Paragraphs that show nothing are
skipped. The first difference is the reason given.

The check runs inside `LibreOfficeProducer.render`, so generation and every re-rendering
(`corpus validate`, V10) apply it. The two readers check each other in the tests: the fidelity
check accepts every python-docx document the strict test reader proves faithful, and refuses
each of 45 single mutations of such documents.

Refusals never drop a document: generation renders every tree, collects every refusal with its
reason, removes what it wrote and raises `CorpusRefusedError` naming them all (the CLI exits 1).

### 7. Validation and V10 re-render through the container

`validate_corpus` takes the runtime a container producer runs on, and re-renders up to four
documents at once. Two problem codes are new, both errors and both V10's: `rerender-unavailable`
(no runtime, no image or no pin: nothing was shown) and `producer-image-mismatch` (the pin
resolves to, or a container ran from, another image). V10 passes its runtime to the validation,
or one that refuses every call when verify has none, so LibreOffice documents are never passed
unseen. V1 is unchanged: it never re-renders, and its exclusion of V10's codes takes the new ones.

### 8. The LibreOffice licence

LibreOffice is under the Mozilla Public Licence 2.0 (some components under other free licences,
listed in the image under `/usr/share/doc/*/copyright`). It is not a dependency of docularity's
core, which stays MIT, BSD and Apache-2.0 (SPEC §4): the core never imports or links it, it runs
as a separate program inside a container image, exactly as engines with any licence run inside
adapter images (SPEC §4). The documents it writes are produced from our MIT trees; the MPL
covers LibreOffice's own files, not what the program outputs. The image is not redistributed in
this slice; it is published, if at all, after the licence review ADR 0022 C3 requires before
any image is.

### 9. Reproducible builds of the image: not yet, and why

Two consecutive builds of the image through today's `build_image` (a plain `docker build`) give
different digests even when every layer is cached: Docker's default provenance attestation
records build-specific data in the image index. That also moved the tag once during this work, so
the image the pin named stopped resolving and the pin had to be renewed. Measured on this machine:
with `--provenance=false` a cached rebuild keeps its digest, and with `--provenance=false`,
`SOURCE_DATE_EPOCH` and `rewrite-timestamp=true` two builds **without cache** gave the same digest.
That is what WP6 adds to `build_image`; the producer image inherits it with no change here.

*Update, 2026-12-03 (ADR 0026, "The producer image"):* the image is now built by the harness's
reproducible build path, the one adapters take. `producer.yaml` is not a build input (it records
the result) and gained `license: MPL-2.0`, the image's licence label. Two builds without the
cache give one digest, so **the pin changed** from `sha256:e6f3207b…`, a plain build that no
build could give again, to `sha256:915c4618cfc7e3c56f1990b7b8eaba239df0ec4a9ce8dbba7ac22b417ba7de79`.
The Dockerfile did not change, and the LibreOffice inside is the same: all 200 LibreOffice
documents of the seed-2026 corpus are byte-identical from either image. `producer_version` (and
so the manifest hash) changes with the digest, as decision 5 says it must; it is now
`25.2.3.2+odt-r1@sha256:915c4618…`.

## Alternatives considered

- *Converting with LibreOffice from python-docx's DOCX* (DOCX to DOCX). The two documents would
  share python-docx's structure; D5 rules it out.
- *Writing ODT with a library* (odfpy, LGPL-2.1+ or Apache-2.0). Unnecessary for a few hundred
  lines of XML, and a core dependency; the standard library suffices.
- *Nested lists as nested `text:list` elements.* The natural ODF form; refused by the fidelity
  check because of how LibreOffice exports their numbering (decision 1).
- *One long-running container converting every document.* Faster, but one conversion could
  depend on another's state; a fresh container per conversion takes about a second and needs no
  proof of independence.
- *Normalizing LibreOffice's XML* (dates, revision ids, the application name). Not needed for
  determinism, so not done: the bytes are LibreOffice's, apart from the ZIP container.
- *Reusing `tests/support/docx_text.py`, moved into the core.* Its strictness about python-docx's
  formatting is what makes it a good test of that producer; loosened, it would test neither
  producer as well. Two independent readers that agree on python-docx documents are a better
  check than one.
- *Keeping python-docx's document ids (`prose-007`) and suffixing only LibreOffice's.* Fewer test
  changes, but one producer's document would pass for the tree.

## Sources

- OASIS, *Open Document Format for Office Applications (OpenDocument) Version 1.3*, 2021: Part 2,
  Packages (§3.3 mimetype, §4 manifest); Part 3, OpenDocument Schema (§3.1, §3.15.3, §5.1, §5.3,
  §6.1.2, §6.1.3, §6.1.7, §6.1.8, §6.3, §9.1, §9.1.5, §9.1.12, §16.10 to §16.12, §16.30, §19.791).
- Ecma International, ECMA-376, *Office Open XML File Formats*, 5th edition, Part 1 (§11.3, §17.2
  to §17.4, §17.7, §17.9 to §17.11, §17.13, §17.16).
- LibreOffice Help, "Starting LibreOffice Software With Parameters" (`--headless`,
  `--convert-to`, `-env:UserInstallation`), and the filter name "MS Word 2007 XML".
- Debian: snapshot.debian.org (the archive at a timestamp, `Check-Valid-Until: no`), the
  `libreoffice-writer-nogui` package of trixie-security.
- Docker documentation on build attestations, and BuildKit's notes on reproducible builds
  (`SOURCE_DATE_EPOCH`, `rewrite-timestamp`), as cited in ADR 0022.

## Questions for the maintainer

1. **The LibreOffice half of the corpus is pinned per machine architecture.** The image digest
   differs between linux/arm64 and linux/amd64, and LibreOffice writes its platform into
   `docProps/app.xml` (`LibreOffice/25.2.3.2$Linux_AARCH64 …`), so the DOCX bytes differ too. The
   python-docx half is the same everywhere. Options: (a) accept it for S1, disclosed with the
   local image pins (as for adapters, ADR 0004); (b) also replace the platform token in `app.xml`
   during repacking, so that only the digest differs; (c) build and run the image for one
   platform only (emulated elsewhere). Recommendation: (a) for S1, and (b) together with a
   multi-platform image pinned by its index digest when images are published, so that a corpus
   hash means the same bytes on every machine.
2. **Headings in LibreOffice's DOCX carry LibreOffice's outline numbering** (`w:numPr` in the
   heading styles, with number format `none` and no label). That is how LibreOffice writes every
   DOCX; a reader that treats any numbered paragraph as a list item could read headings as list
   items. The fidelity check accepts it because nothing visible differs. Options: (a) keep it, a
   real property of LibreOffice documents and exactly what a second producer should expose;
   (b) suppress it by giving headings non-built-in styles, which would also hide them from
   readers that look for "heading N". Recommendation: (a), and name it in the report's
   breakdown by producer when WP5 builds it.
