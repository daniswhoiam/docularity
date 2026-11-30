# 0015 — Table view, `table_cell_f1` and `teds`

- **Status:** accepted for M1. Items marked **for the maintainer** read the representation policy
  where it leaves room (CLAUDE.md: ask-first); they are applied provisionally by the maintainer's
  decision of 2026-11-30 to keep going, and can be overruled.
- **Date:** 2026-11-30
- **Code:** `src/docularity/scoring/` (`grid.py`, `tables.py`, `reference.py`, `pieces.py`,
  `metrics/table_cell_f1.py`, `metrics/teds.py`), on top of `assignment.py` and `tree_edit.py`
  (ADR 0013)
- **Tests:** `tests/scoring/test_grid.py`, `test_table_cell_f1.py`, `test_teds.py`,
  `test_metric_properties.py`; fixtures in `tests/fixtures/scorers/table_cell_f1/` and `teds/`
- **Sources:** SPEC §3.5, §3.6 and §3.7; `docs/representation-policy.md` 0.1, §4, §4.1 and §5;
  the GitHub Flavored Markdown specification (tables extension) and the WHATWG HTML standard
  (table model: "forming a table", `rowspan`, `colspan`) for how a table is laid out; CSS 2.1 §17
  for the display order of row groups; X. Zhong, E. ShafieiBavani and A. Jimeno Yepes,
  "Image-based table recognition: data, model, and evaluation", ECCV 2020 (arXiv:1911.10683),
  section V, for the definition of TEDS. Only the paper was read; no implementation of TEDS and no
  other benchmark's code.

## Context

SPEC §3.5 asks for a table view ("each table as a canonical cell grid with spans", from pipe
tables or HTML tables) and two metrics: `table_cell_f1` ("tables aligned GT ↔ output by best
matching (Hungarian algorithm on content similarity), then cell-level F1 over (row, col,
normalized text), span-aware per policy §4. Unmatched tables count fully as misses or false
positives") and `teds` (secondary). Policy §4.1 (merged cells) is marked PROPOSED and was
confirmed for implementation by the maintainer's answers of 2026-11-30.

## Decision

### Canonical grids (`grid.py`)

A table is first a *layout*: cells at anchor positions with spans. Ground-truth layouts come from
the tree. Output layouts come from every `<table>` element of the rendered output, laid out the
way the HTML table model lays tables out (first free column, spans down and right, a span never
leaves its row group, `rowspan="0"`, overlapping cells cut short so that a position has one
owner). A pipe table is an HTML table by the time it is laid out, so the two are the same thing
to every scorer. A table nested in a cell is a table of its own.

A layout becomes a canonical *grid*:

- **Header-ness is ignored** (maintainer decision): `th` or `td`, header row or not.
- **Blank rows and columns are removed, on both sides** (maintainer decision). A position covered
  by a span holds its anchor's text for this purpose.
- **Every position has exactly one cell:** a position no cell covers is an empty cell.
- A table without any text is not a table.

**One exception, which policy §4.1 forces.** A ground-truth row can hold text only through row
spans coming down from above (and a column only through column spans from its left). Written
anchor-only, such a row is blank in the output although it is a row of the document; written with
spans or with duplicated values it is not. "All three ... are accepted as equally correct", so
when an output table is fitted to its ground-truth partner, a blank row or column is kept where
the ground truth has a row or column without text of its own, and removed everywhere else.

### Pairing tables (`tables.py`)

Similarity is the Dice coefficient of the two tables' token multisets. The pairing is the
assignment with the largest total similarity (ADR 0013), computed on exact fractions, and the
lexicographically first among equals. Both metrics use this one pairing. Every one of the
`min(p, q)` pairs is kept, even one with nothing in common: for `table_cell_f1` that is the same
as leaving both unmatched, and `teds` then measures what TEDS measures, structure included.

### `table_cell_f1` (scorer version 1.0.0)

The definition is the docstring of `metrics/table_cell_f1.py`. In short: a ground-truth unit is a
cell with text at its anchor, a merged cell being one unit. Each output cell with text is judged
by where its anchor falls: on a ground-truth anchor (matched if the text is the same, else
wrong), on a position covered by a merged cell (a sanctioned repetition if it holds the merged
cell's value, counted as nothing; else wrong), or outside the grid (wrong). This implements
policy §4.1 literally: the anchor must contain the value, a covered cell may be empty or repeat
it, a different value there is an error, and conventions may be mixed. Documents are scored by
adding up matched, wrong and reference cells over all pairs and unmatched tables (micro-average).

**The value for flattened text (SPEC §3.7).** A plain text dump contains no table, so there is no
cell to match: `table_cell_f1` is exactly 0 for every document with a table. That is the bound
the `raw-text` baseline is checked against; the fixtures `flattened-text` in
`table_cell_f1/simple-table.yaml` and `table_cell_f1/merged-cells.yaml` define it.

### `teds` (scorer version 1.0.0)

The definition is the docstring of `metrics/teds.py`: the published measure, `1 − d / max(|Ta|,
|Tb|)`, on trees `table → tr → td` with unit insert and delete costs and a rename cost between
cells of 1 if their spans differ and otherwise the normalized Levenshtein distance of their texts.
Adjustments, each forced by the policy or by the setting:

- **No `thead`/`tbody` level**, because header rows are not scored (policy §4).
- **Cell text is compared as tokens** after policy §5, not as characters: "Text normalization (for
  all text comparisons)" ends with tokenization.
- **Tables are paired first**, because an output is a whole document; a document's value is the
  sum over the pairs divided by `max(p, q)`, so an unmatched table contributes 0.
- **Merged cells.** A tree edit distance on the HTML structure tells the three representations of
  policy §4.1 apart, which the policy forbids ("Scorers must treat every representation
  sanctioned here as equally correct"). So the output is rewritten with the ground truth in hand
  before the trees are built: where the output positions under a ground-truth merged cell hold
  exactly what §4.1 accepts, they become one cell with the ground truth's spans. An area that
  holds anything else stays as the engine wrote it.
- **The value is clamped at 0.** The published formula goes below 0 for tables that have little
  in common and different shapes: one row of seven cells against four rows of one cell, with no
  text in common, are 9 nodes each at distance 12 (delete the row, insert four rows, rename four
  cells, delete three), which gives −1/3. A score is a number in [0, 1], so such a pair scores 0.

### Footnote markers in cells

As for headings (ADR 0014): a cell containing marker-shaped elements is compared in every reading
in a document with footnotes, and as written in a document without.

## For the maintainer

1. **Positions are compared as they are.** SPEC §3.5 defines the unit as (row, col, text). A row
   dropped from the middle of a table therefore shifts every row below it, and those cells count
   as wrong and missed. *Consequence for SPEC §3.6:* "deleting content never increases recall" and
   "adding content never increases precision" hold for `table_cell_f1` under edits that leave the
   other cells where they are, and are tested that way; they cannot hold for every edit, because
   deleting a spurious row moves the rows below it back into place
   (`test_why_the_properties_need_positions_to_stay_put`). *Alternative:* align rows and columns
   by edit distance before comparing, which changes the metric's definition. *Recommendation:*
   keep the SPEC's definition for slice 1; `teds` measures the same tables shift-tolerantly.
2. **An output span the document does not have** costs nothing in `table_cell_f1` by itself (only
   anchors are compared; the cells it swallowed are missed) and a rename in `teds`.
3. **Limits, refused loudly.** A table that declares more than 200,000 grid positions, or a pair
   of tables whose trees have more than 4,000,000 node pairs, is not scored: scoring stops and
   names the attempt (ADR 0006, "Limits"). Whether such an attempt should instead be recorded as a
   failure is the open contract question listed there.
4. **Order of tables is not scored.** Policy §2 says tables appear "in order"; reading order is
   out of scope for slice 1 (SPEC §2), and the pairing is by content.

## Validation

- `test_grid.py`: layout by the HTML table model, canonical form, fitting.
- `test_table_cell_f1.py`, `test_teds.py`: the definitions case by case, each number derived by
  hand in the test; all sanctioned merged-cell forms score exactly 1.0 on both metrics, including
  a row made only of spans from above.
- `test_metric_properties.py`: a tree's own reference rendering scores exactly 1.0 on every
  metric over hostile trees with merged cells; empty output scores 0; applicability depends on
  the ground truth alone; the position-preserving monotonicity properties.
- Fixtures by the implementer with hand-derived bounds, and by an independent reviewer (SPEC
  §3.6).

## Known limits

- A ground-truth row or column without text of its own that an engine leaves out altogether (not
  even as empty cells) shifts what follows it.
- Token order inside a cell matters for `teds` (edit distance) and not for the pairing of tables.
- Nested tables: the inner table's text is also text of the outer cell.
