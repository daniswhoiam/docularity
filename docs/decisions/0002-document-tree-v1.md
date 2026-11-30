# 0002 — Document tree v1

- **Status:** accepted for M0; items marked **for the maintainer** need confirmation
  (CLAUDE.md: the ground-truth tree schema is an ask-first topic)
- **Date:** 2026-11-30
- **Code:** `src/docularity/corpus/tree.py`, published as `schemas/doctree.v1.json`

## Context

SPEC §3.1 lists the node types and their fields but not how they hang together, nor the rules
JSON Schema cannot state. The tree has to carry everything the policy says must appear in an
output, and a document must be renderable from it deterministically.

## Decision

**Root.** `{schema_version, blocks, footnotes, regions, render}`.

- `blocks`: the body in reading order: `heading`, `paragraph`, `list`, `table`.
- `footnotes`: footnote bodies, each referenced exactly once from the body by `footnote_ref`.
- `regions`: page headers and footers.
- `render`: producer hints (see below).

**Node details beyond the SPEC's list.**

- Every node is closed (`additionalProperties: false`). `type` is required on typed nodes.
- `list.items[]` are `{inlines, sublists}`: the item's own text, then lists nested under it.
- `table.rows[]` are `{cells}`. A cell is listed once at its anchor (top-left) position; positions
  covered by a span are omitted, as in HTML. A cell has exactly one of `inlines` or `blocks`
  (paragraphs and lists); an empty cell is `inlines: []`.
- `footnote.blocks` and `region.blocks` hold paragraphs only, although SPEC §3.1 says `blocks`
  for both. **For the maintainer:** see decision 4 below.
- Heading levels are 1 to 6, the range Markdown can express.
- Text nodes may not contain control characters or line/paragraph separators. Line structure is
  expressed by blocks.
- Links may not nest, and an `href` has no whitespace.

**Semantic rules** (enforced by the model, checked by `corpus validate`): rectangular table grids
without overlapping spans; unique footnote ids; every reference resolves; every footnote is
referenced exactly once; no footnote references inside footnotes or regions; at most three regions
per kind.

**Decisions for the maintainer.**

1. **`render` hints.** The tree is the only input to a producer, so anything that changes how a
   document looks but not what it says has to live in the tree. v1 has one hint,
   `render.title_style`: render the single level-1 heading with the word processor's *Title* style
   and shift deeper headings up one built-in style. This is how the corpus gets documents that
   exercise policy §3 ("maps the title to H1 and every Heading 1 to H2"). Hints are never scored.
   *Alternative:* an implicit rule ("a lone leading level-1 heading is always a Title"), which
   needs no field but makes the common "Heading 1 as title" layout impossible to generate.
2. **Region slots by order.** The SPEC gives `region{kind, blocks}` and nothing about which pages a
   region applies to. v1 assigns regions of one kind to slots by position: first = default,
   second = first-page variant, third = even-page variant. *Alternative:* an explicit `placement`
   field on the region, which is clearer but adds a field the SPEC does not list.
   **A missing slot is blank** (added in M2, when the producer learned regions; *for the
   maintainer*, applied provisionally). A word-processing document switches first-page and
   even-page variants on for headers and footers together, so when one kind has fewer regions
   than the other, its missing slot shows nothing: with a first-page header and a single footer,
   page one has no footer. The producer writes exactly the regions the tree has and never copies
   one into another slot, because the package would then hold a text twice that the tree holds
   once. A generator that wants the same line on every page gives it as one region and no
   variants. *Alternative:* fill a missing slot with the default region.
   A consequence for generators: a default region is shown from page two on once there is a
   first-page variant, and on odd pages from page three on once there is an even-page variant.
   A document must be long enough for every region to be shown, or the tree holds text no page
   shows; the `header-footer` category guarantees the length.
3. **Levels are semantic depth, not style names.** Level 1 is the top of the document's hierarchy
   whatever style renders it. With `title_style` a document can use seven visible ranks in DOCX
   (Title + Heading 1 to 6) only if the tree had seven levels; v1 caps the tree at 6.
4. **Footnote and region bodies are paragraphs only.** SPEC §3.1 gives `footnote{id, blocks}` and
   `region{kind, blocks}` without saying which blocks. v1 allows paragraphs, so the text of every
   footnote, header and footer can be represented (policy §2 asks for the text), but a list inside
   a footnote or a header laid out as a table cannot, and the generated corpus never contains one.
   *Alternative:* allow the body block types (`paragraph`, `list`, `table`; headings make no sense
   there). That keeps every v1 tree valid but changes the published `doctree.v1.json`, the
   reference Markdown renderer (which reads a footnote's first block as a paragraph) and the
   producers. It also raises a policy question first: whether a table in a header counts towards
   `table_cell_f1` or only as header text that "counts once" (policy §2).

## Alternatives considered

- *Footnotes and regions inline in `blocks`.* Rejected: their placement in an output is free
  (policy §2), so they are not part of the reading order.
- *Cells as `blocks` only.* Simpler model, but the SPEC names both forms, and single-run cells are
  the common case.
