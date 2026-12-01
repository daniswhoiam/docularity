# Baseline: `raw-text`

The `raw-text` baseline is a reference point, not an engine (SPEC §3.7). It dumps the visible text
of a DOCX file as plain paragraphs, with no structure at all. `docularity verify` (V6) expects
`text_f1` ≥ 0.9, `heading_f1` ≤ 0.1, and `table_cell_f1` at the value the policy implies for
flattened text, which is 0 because flattened text contains no table. If the baseline leaves those
bounds, the scorers are suspect. The exact definition of the dump, and what it leaves out on
purpose, is in
[`docs/decisions/0009-baseline-adapters.md`](../../docs/decisions/0009-baseline-adapters.md).
**Do not make the dump smarter.** It has to stay naive to remain a baseline.

| | |
|---|---|
| Engine | `docularity raw-text baseline` `1.0.0` |
| Licence | MIT |
| Configs | `default` |
| Supports | `docx` (lower-cased file extension) |
| Declared deterministic | yes (`nondeterministic: false`) |
| Base image | `python:3.12.16-slim-trixie`, pinned by digest; nothing installed |

## The dump in short

The dump is written with the Python standard library only (`zipfile`, `xml.etree.ElementTree`).

1. **Parts, in this order:**
   - the main document part, found through the package relationships, with `word/document.xml` as
     the fallback;
   - the footnotes and the endnotes parts;
   - every header part, then every footer part.

   The parts after the main one are the ones the main part relates to, in part-name order within
   each kind.
2. **Paragraphs:** every paragraph, in document order, wherever it sits: the body, table cells,
   content controls or text boxes. A text box's paragraphs follow the paragraph that anchors the
   box.
3. **Paragraph text:** the paragraph's runs concatenated.
   - `w:t` is taken as-is, `w:tab` becomes a tab, `w:br` and `w:cr` become a newline,
     `w:noBreakHyphen` becomes U+2011 and `w:softHyphen` is dropped.
   - Deleted or moved-away revisions, field instructions and reference marks contribute nothing.
   - Of each `mc:AlternateContent`, only the first `mc:Choice` is read, or the `mc:Fallback` when
     there is no `mc:Choice`.
4. **Skipped content:** separator notes are left out. A header or footer whose text an earlier one
   already had is left out. Blank paragraphs are left out.
5. **Output:** the paragraphs, separated by one blank line. No Markdown syntax is added and nothing
   is escaped.

## What the entrypoint does

`entrypoint.py` is invoked as `--config <name> /in/<file> /out/result.json`. It always writes exactly
one result file (schema version `1`), atomically (a temporary file in `/out`, then a rename). Its
exit code is 0 whenever that file was written.

| Situation | `status` | `error.type` |
|---|---|---|
| The dump succeeded | `ok` | none (`output.content` is the dump, possibly `""`) |
| Not a ZIP archive | `error` | `BadZipFile` |
| A ZIP archive without a WordprocessingML main document part | `error` | `DocxPackageError` |
| A part that is not well-formed XML | `error` | `ParseError` |
| Config other than `default` | `error` | `unknown_config` |
| Extension not in `supports` | `unsupported` | `unsupported_format` |

Any other exception is also reported with `status` `error`. Its `error.type` is the exception's
class name, and `message` is its text, cut at 2000 characters. `engine.version` is a constant kept
equal to `engine_version` in `adapter.yaml`. `adapter_timings.wall_ms` covers the dump only and is
informational.

## Build and test

```sh
docularity adapter build raw-text   # builds the image reproducibly and pins its digest
docularity adapter test raw-text    # runs the conformance suite against the pinned image
pytest adapters/raw-text/tests      # the contract and the exact dump, without Docker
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
  docularity/adapter-raw-text@sha256:<digest> --config default /in/input.docx /out/result.json
```

The container runs as `nobody` (UID 65534), so `/out` must be writable for that user.

## Known behaviours

- Text that happens to be Markdown or HTML syntax is read as syntax by the scorers, because
  nothing is escaped. On the M0 corpus, `*clearance items*` loses its two asterisks to emphasis
  parsing. That costs `text_f1` 0.002 and 0.0001 on the two documents where it occurs. This is
  the intended naivety, not a defect to fix.
- A paragraph that starts with spaces or a tab keeps them. In Markdown that can read as an
  indented code block, which still counts as text.
