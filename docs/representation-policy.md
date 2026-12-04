# Representation Policy

- **Policy version:** 0.2
- **Owner:** the maintainer. Agents implement this policy. They do not change it.
- **Changes:** any change requires owner approval and a version bump. Every score is keyed to a policy version.

This policy defines what a *faithful* output is. Many outputs can be faithful to the same document. Scorers must treat every representation sanctioned here as equally correct.

## 1. Core principle

**Everything visible in the document must appear in the output in some faithful form.** Omitting visible content is an error. Adding content that isn't in the document is an error. *How* content is represented is free, except where this policy constrains it.

## 2. Content regions

| Element | Must appear? | Placement | Notes |
|---|---|---|---|
| Body text | yes | in order | |
| Headers / footers | yes | anywhere (top, bottom, or a marked block) | Each distinct header/footer text counts once, even if the engine repeats it. Not part of the heading sequence. A header or footer text that equals a body text (for example a running title) counts separately from it. A header and a footer with the same words are the same text, however the words are split into paragraphs. Scored on its own (§2.1). |
| Footnotes / endnotes | yes | at the end of the document or as a separate block | The reference marker in the body is optional and neither rewarded nor penalized. Inline placement of the footnote text is also accepted. Scored on its own (§2.1). |
| Tables | yes | in order | See §4. |
| Lists | yes | in order | Markers (`-`, `*`, `1.`) are free, and so is a label an engine types at the start of an item's text (a bullet, a number, a letter, a roman numeral, or a multi-level number such as `1.1.`; the exact label shape is versioned in code). Nesting is not scored in slice 1. |
| Images | not in slice 1 | n/a | Alt text comes in a later version. |
| Comments / tracked changes | not in slice 1 | n/a | The generator does not produce them. |

### 2.1 Body and furniture are scored apart

Headers, footers and footnotes must appear, but they are scored by their own metrics, not inside the body text metric. Field benchmarks treat them inconsistently: some exclude them, others penalize their presence. Scoring them apart keeps the body score comparable with the field and still shows what each engine drops. Output text that accounts for a header, footer or footnote is neither rewarded nor penalized in the body text metric.

## 3. Headings

- Heading **text** must match after normalization (§5).
- Heading **levels are scored relative to each other**, not as absolute values. An engine that maps the title to H1 and every "Heading 1" to H2 consistently is not penalized. The scorer finds the single global level offset that maximizes agreement, then compares levels after that shift.
- A heading rendered as a bold paragraph scores as a missing heading in `heading_f1`, but its text still counts in `text_f1`.

## 4. Tables

- Both GFM pipe tables and HTML `<table>` blocks inside the Markdown are accepted.
- Header rows are not scored in slice 1.
- Cell text is normalized per §5. Line breaks inside a cell are treated as whitespace.

### 4.1 Merged cells

The ground truth stores spans (`rowspan`, `colspan`). Markdown pipe tables cannot express spans, so all three of the following representations are accepted as equally correct:

1. **HTML with spans:** `<td rowspan="2">X</td>`.
2. **Anchor-only:** the value appears in the top-left cell of the span, and the other covered cells are empty.
3. **Duplicated:** the value is repeated in every covered cell.

The scorer expands every table into a full grid:
- The **anchor cell** must contain the value.
- Every **covered cell** is correct if it is empty *or* contains the same value.
- Mixing conventions within one table is accepted.

A covered cell containing a *different* value is an error.

## 5. Text normalization (for all text comparisons)

1. Strip Markdown and HTML syntax (markers, pipes, tags, link URLs). Link text is kept.
2. Unescape Markdown escapes and HTML entities.
3. Apply Unicode NFC.
4. Remove Unicode default-ignorable code points (for example the soft hyphen and the zero-width space). They are invisible, so their presence or absence cannot be an error. NFC is then applied once more, so that a letter and a combining mark that such a character separated compose.
5. Map typographic quotes and apostrophes to ASCII. Map every hyphen and dash variant (U+2010 to U+2015) and the minus sign (U+2212) to `-`. Map non-breaking and other Unicode spaces to a regular space.
6. Collapse whitespace.
7. Keep case: comparisons are case-sensitive.
8. Tokenize on whitespace and Unicode punctuation boundaries (exact tokenizer specified and versioned in code).

Formatting such as emphasis and strong is not scored in slice 1.

## 6. Changelog

- 0.2, clarified 2026-12-04 (question Q107; no rule and no score changes):
  - §2: a header and a footer with the same words are the same text, however the words are split into paragraphs.
  - §2: the rows "Images" and "Comments / tracked changes" stand in the table again; no word changed.
  - §5: NFC is applied once more after the invisible characters are removed.
- 0.2 (2026-12-01, ADR 0022):
  - §3 and §4.1 are confirmed.
  - Headers, footers and footnotes are scored apart from the body (§2.1).
  - A running title counts separately from the title heading.
  - Typed list labels are free.
  - §5 removes invisible characters and maps every dash variant and the minus sign.
- 0.1: initial draft. §3 and §4.1 are pending owner confirmation.
