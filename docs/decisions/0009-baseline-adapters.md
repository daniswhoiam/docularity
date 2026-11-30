# 0009 — Baseline adapters: `empty` and `raw-text`

- **Status:** accepted for M1
- **Date:** 2026-11-30
- **Scope:** `adapters/empty/` and `adapters/raw-text/` only. No core code depends on this decision.

## Context

SPEC §3.7 defines two baselines. They are not engines. They are reference points that tell
whether the scorers behave. `docularity verify` (V6) will check these bounds:

| Baseline | Bounds |
|---|---|
| `empty` | every metric ≤ 0.01 |
| `raw-text` | `text_f1` ≥ 0.9, `heading_f1` ≤ 0.1, `table_cell_f1` at the value the policy implies for flattened text |

Flattened text contains no table, so the implied `table_cell_f1` is 0. A baseline that leaves its
bounds means a scorer is suspect. For that verdict to mean anything, each baseline must have a
fixed, written definition that nobody tunes. This record is that definition.

Principle 1 (engine-neutral) also applies to the baselines. They run through the same adapter
contract (SPEC §3.3) as every engine, so the runner, the scorers and the report need no special
case for them.

## Sources

The meaning of every element, attribute and relationship the dump relies on is the one ECMA-376
(Office Open XML File Formats) defines:

- **Part 1, Fundamentals and Markup Language Reference**, the WordprocessingML reference: paragraphs
  and runs, run content (`w:t`, `w:tab`, `w:br`, `w:cr`, `w:noBreakHyphen`, `w:softHyphen`,
  `w:delText`, `w:instrText`, `w:sym`, `w:ptab`, the reference marks), revisions (`w:del`,
  `w:moveFrom`), footnotes and endnotes with their `w:type` values, headers and footers.
- **Part 2, Open Packaging Conventions**: the package relationships part (`_rels/.rels`), a part's
  relationships part (`<dir>/_rels/<name>.rels`), `TargetMode="External"`, and resolving a target
  against its source part.
- **Part 3, Markup Compatibility and Extensibility**: `mc:AlternateContent`, `mc:Choice` and
  `mc:Fallback`.
- **Part 4, Transitional Migration Features**: the transitional namespaces
  (`http://schemas.openxmlformats.org/...`) that the corpus producer writes.

The Python 3.12 standard library documentation covers `zipfile` and `xml.etree.ElementTree`.

## Decision

### Shared by both

1. **Same contract, same structure.** Both adapters follow the MarkItDown adapter (ADR 0005):
   - invocation `--config <name> /in/<file> /out/result.json`;
   - `unknown_config` for any config but `default`;
   - `unsupported`/`unsupported_format` for any extension but `docx`, checked case-insensitively
     before any work is done;
   - any exception becomes `status: error`, with the class name as `error.type` and the message
     cut at 2000 characters;
   - an atomic, mode-0644 `result.json`;
   - exit code 0 whenever the result file was written.

   `adapter.yaml` declares `supports: [docx]`, `nondeterministic: false`, `license: MIT` and
   `maintainers: [docularity maintainers]`.
2. **Engine identity.** The engines are `docularity empty baseline` and
   `docularity raw-text baseline`, both at version `1.0.0`. There is no installed package to read
   a version from, so the entrypoint carries the version as a constant, and a test keeps it equal
   to `engine_version`. Any change to what a baseline emits must bump that version.
3. **Image.** The image uses the same base as the MarkItDown adapter: `python:3.12.16-slim-trixie`,
   pinned by the same index digest. It also has the same environment (`HOME`, `TMPDIR` and
   `XDG_CACHE_HOME` under `/tmp`, `PYTHONDONTWRITEBYTECODE=1`) and the same user (`nobody`,
   65534:65534). Nothing is installed: the Dockerfile copies the entrypoint and sets the
   exec-form entrypoint. A test parses each entrypoint and fails if it imports anything outside
   `sys.stdlib_module_names`. Another test fails if the Dockerfile contains any instruction other
   than `FROM`, `ENV`, `COPY`, `USER`, `WORKDIR` or `ENTRYPOINT`.

### `empty`

4. For an input with a supported extension, the baseline checks that the path is a regular file
   (`Path.is_file()`, which reads only metadata). If it is, the result is `status: ok` with
   `output.content` set to `""`. If it is not, the result is `status: error` with
   `error.type: FileNotFoundError`. The content is never opened: a test makes the input unreadable
   (mode 000) and still expects `ok`.
   The file check exists so that a staging failure in the harness shows as a failure rather than
   a success.

### `raw-text`: the dump, exactly

5. **Package.** The input is opened with `zipfile`, and each XML part is parsed with
   `xml.etree.ElementTree`. Only the standard library is used.
6. **Main part.**
   - The main part is the target of the first internal relationship in `_rels/.rels` whose type is
     `http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument` and
     whose target exists in the package.
   - Failing that, it is `word/document.xml`.
   - Failing that, the dump raises `DocxPackageError` ("no main document part").
   - If the main part's root element is not `w:document` in the WordprocessingML transitional
     namespace, the dump also raises `DocxPackageError` ("not a WordprocessingML document").
7. **Related parts.** These are the internal relationships of the main part (its
   `<dir>/_rels/<name>.rels`) of type `footnotes`, `endnotes`, `header` or `footer` (same URI
   prefix), whose target exists in the package.
   - Targets are resolved against the main part's directory. A target that starts with `/` is
     taken from the package root.
   - A relationship with `TargetMode="External"` never names a part.
   - A part that is not related is not read, even if it is in the ZIP file.
   - A relationship to a missing part is skipped.
8. **Order.** The parts are read in this order: the main part, then the footnotes parts, the
   endnotes parts, the header parts and the footer parts. Within each kind they are sorted by part
   name (code-point order).
9. **What is shown.** Two kinds of content are treated as invisible:
   - The subtree of every `w:del` (deletion) and `w:moveFrom` (moved-away text) is skipped.
   - Every `mc:AlternateContent` is replaced by the children of its first `mc:Choice`, or of its
     `mc:Fallback` when it has no `mc:Choice`. This way, a text box that Word writes twice (as a
     shape and as a VML fallback) is read once.
10. **Paragraphs.** The dump visits every `w:p` in document order (pre-order), wherever it sits:
    the body, table cells, nested tables, content controls, text boxes, notes, headers and
    footers. A paragraph nested inside another, such as a text box anchored in a paragraph, is a
    paragraph of its own. It comes right after the paragraph that anchors it, and its text is not
    part of that paragraph's text. The traversal uses an explicit stack, so deep nesting cannot
    hit the recursion limit.
11. **Paragraph text.** A paragraph's text is built from its own runs (`w:r`), in order. Each run
    contributes its children, mapped as follows:
    - `w:t`: its text, as-is;
    - `w:tab`: U+0009;
    - `w:br` (of any type) and `w:cr`: U+000A;
    - `w:noBreakHyphen`: U+2011;
    - `w:softHyphen`: nothing.

    Every other child of a run contributes nothing. That includes `w:delText`, `w:instrText`
    (field instructions), `w:footnoteRef`, `w:endnoteRef`, `w:footnoteReference`,
    `w:endnoteReference`, `w:separator`, `w:continuationSeparator`, `w:fldChar`, `w:sym` and
    drawings. Field results are ordinary runs, so a field contributes its result.
    Only children of runs count. The tab stops in `w:pPr/w:tabs` are therefore not tabs.
12. **Notes.** In a footnotes or endnotes part, the notes whose `w:type` is `separator`,
    `continuationSeparator` or `continuationNotice` are skipped.
13. **Headers and footers.** A header or footer part's text is the sequence of its non-blank
    paragraphs. A part is skipped when it is empty, or when its sequence equals that of a header
    or footer part already emitted. One set is shared by headers and footers. This mirrors policy
    §2 ("each distinct header/footer text counts once") and the text reference, which keeps one
    list of distinct region texts.
14. **Blank paragraphs.** A paragraph whose text is empty or whitespace only (Python's
    `str.strip()`) is left out. This drops a paragraph holding only a page break, which would
    otherwise yield a lone newline.
15. **Output.** The output is the remaining paragraph texts joined with `"\n\n"`. There is no
    trailing newline, so a document without visible text gives `""`. No Markdown syntax is added,
    and nothing is escaped or normalized. The output is declared as `markdown`, the only format
    the result contract has.
16. **Errors.** Each error ends as `status: error`, with the exception's class name as
    `error.type`:
    - a file that is not a ZIP archive: `BadZipFile`;
    - a part that is not well-formed XML: `ParseError`;
    - a package without a usable main part: `DocxPackageError`;
    - a missing input: `FileNotFoundError`.

## Left out on purpose

These make the dump naive. They are not defects, and adding any of them would turn the baseline
into a weak engine.

- **All structure.**
  - Paragraph and run properties are never consulted, so headings come out as plain paragraphs.
  - List markers and numbering are not rendered, because they come from `w:numPr`, not from the
    text.
  - Table cells become ordinary paragraphs.
  - Emphasis and hyperlink targets are dropped.
- **Escaping.** Text that happens to be Markdown or HTML syntax is read as syntax by the scorers.
  In the M0 corpus, `*clearance items*` loses two `*` tokens to emphasis parsing. A paragraph that
  starts with `# ` reads as a heading, and a `w:br`-separated line of `---` under text reads as a
  setext heading. Such accidents could only matter for `heading_f1` if their text also matched a
  ground-truth heading.
- **Rendered appearance.** Stored characters are emitted, not rendered ones:
  - hidden text (`w:vanish`) is included;
  - capitalisation applied by `w:caps` is not;
  - `w:sym` symbols, `w:ptab` and Office Math (`m:t`) contribute nothing.
- **Other parts.** Comments, the glossary document, document properties and image alternative
  text are not read.
- **Package variants.**
  - Strict OOXML (the `purl.oclc.org` namespaces) is refused as "not a WordprocessingML
    document" rather than dumped as empty.
  - Part names are compared exactly, although OPC allows case-insensitive and percent-encoded
    names.
  - Part names sort in code-point order, so `header10.xml` comes before `header2.xml`.
  - Headers and footers are read in part-name order, not in the order the sections reference
    them.
  - Every related header and footer part is read, including a first-page or even-page part that
    the settings (`w:titlePg`, `w:evenAndOddHeaders`) never display.

## Alternatives considered

- **A DOCX library in the image**, such as python-docx. Rejected: the baseline must use only the
  standard library. A library's idea of "the paragraphs" would also become the definition: for
  example, `Document.paragraphs` in python-docx skips tables, notes, headers and text boxes.
- **`lxml`**. Rejected: it is a third-party package, and the standard library's ElementTree
  suffices.
- **Separating paragraphs with a single newline.** Rejected. In Markdown, consecutive lines merge
  into one paragraph. Worse, a following paragraph that reads `---` or `===` would turn the
  previous one into a setext heading. A blank line keeps paragraphs apart without adding syntax.
- **Keeping whitespace-only paragraphs.** This is the literal reading of "non-empty". Rejected:
  such paragraphs contribute no token to any metric, and keeping them would break "separated by
  one blank line" with runs of blank lines.
- **Removing duplicate header and footer text paragraph by paragraph.** Rejected: policy §2 and
  the text reference both count a region's text as one unit.
- **Reading `mc:Fallback` before `mc:Choice`.** This is what a reader that understands no
  extension would do. Rejected in favour of what current word processors display. Both branches
  normally hold the same text. The tests use different texts to pin down which branch is read.
- **`empty` not even checking that the input exists.** Rejected: a staging failure in the harness
  would then score as a successful, empty conversion.
- **Reading the engine version from somewhere at run time.** There is nothing to read it from. A
  constant plus a test that ties it to `adapter.yaml` is the same arrangement the MarkItDown
  adapter uses for its configs and formats.

## Verification

- **Tests, without Docker.**
  - `adapters/empty/tests/test_entrypoint.py` and `adapters/raw-text/tests/test_entrypoint.py`
    cover every contract rule above. They also tie the entrypoint constants, `adapter.yaml` and
    the Dockerfile together.
  - `adapters/raw-text/tests/test_dump.py` builds DOCX files with python-docx, editing the package
    by hand where python-docx has no API, and asserts the exact dump. It covers:
    - headings, bold and italic runs, a hyperlink;
    - a table with horizontal and vertical merges, a nested table, a content control;
    - text boxes (choice, fallback, both);
    - tabs, line breaks, page breaks, carriage returns, no-break and soft hyphens;
    - tracked insertions, deletions and moves, and fields;
    - footnotes and endnotes with separator notes;
    - headers and footers with duplicates;
    - German text with umlauts, no-break spaces, emoji, and Markdown-significant characters;
    - main-part resolution (renamed part with a decoy, absolute target, both fallbacks), external
      and dangling relationships, and unrelated parts;
    - a corrupt package, a package without a main part, a non-WordprocessingML main part, and
      malformed XML;
    - a derandomized property: plain paragraphs dump to themselves.

    Twelve deliberate mutations of the dump were each caught by at least one test. The
    independent review then applied 39 more, one at a time: 33 to the raw-text entrypoint and 6 to
    the empty one, covering the dump rules, the contract gates and the result writing. Each made at
    least one test fail.
- **Images.** Both images were built with `docularity adapter build <name>`. The build pinned:
  - `docularity/adapter-empty@sha256:da18baf9556aa03077df24bd575184ee6051caebc3f547424da6bcec0da2b1d5`
  - `docularity/adapter-raw-text@sha256:f88d7dd9619eb19e71b6ab25ef91d0ba1b204b073a991bd61e9efb1a7e44d8c1`

  These are digests of local builds, so they differ between machines (ADR 0004, "Locally built
  images").
- **By hand.** Each image ran with the harness's flags
  (`docker run --rm --network none --read-only --tmpfs /tmp -v <in>:/in:ro -v <out>:/out`, with
  `<out>` at mode 0777) on a copy of `corpus/docs/prose-000.docx` named `input.docx`. Results:
  - `--config default`: exit 0, only `result.json`, valid under `parse_result`.
    - `empty` gave `ok` with `""`.
    - `raw-text` gave `ok` with 4560 characters in 15 paragraphs. That output is byte-identical
      to the host-side dump and across two runs.
  - `--config fancy`: `error`/`unknown_config`.
  - `input.xyz`: `unsupported`/`unsupported_format`.
- **Conformance.** The conformance suite (`src/docularity/adapters/conformance.py`, in progress at
  the time) passed all checks C1 to C10 for both adapters when run in-process.
- **Expected V6 standing.** These were measured with `text_f1` 1.1.0 on the five M0 documents:

  | Document | `raw-text` `text_f1` |
  |---|---|
  | prose-000 | 1.0 |
  | prose-001 | 0.99798 |
  | prose-002 | 1.0 |
  | prose-003 | 0.99988 |
  | prose-004 | 1.0 |

  `empty` scored 0.0 on all five. `heading_f1` and `table_cell_f1` were not yet implemented.
  - `raw-text` emits no heading syntax except by the accidents listed above, and no table.
  - `empty` emits nothing.
