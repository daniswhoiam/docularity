# 0015 — Table view, `table_cell_f1` and `teds`

- **Status:** accepted for M1, revised after the independent review of the 1.0.0 scorers (1.1.0,
  table projection 2) and after the second adversarial review (both 1.2.0, table projection 3;
  see "Rework after the second review"), and with the maintainer's decision on Q58 of 2026-12-01
  (ADR 0022 B6, a marker-shaped element inside another; still 1.2.0, never merged or used in a
  run). Items marked **for the maintainer** read the representation
  policy where it leaves room (CLAUDE.md: ask-first); they are applied provisionally by the
  maintainer's decision of 2026-11-30 to keep going, and can be overruled.
- **Date:** 2026-11-30
- **Code:** `src/docularity/scoring/` (`grid.py`, `tables.py`, `reference.py`, `pieces.py`,
  `lattice.py`, `noted.py`, `metrics/table_cell_f1.py`, `metrics/teds.py`), on top of
  `assignment.py` and `tree_edit.py` (ADR 0013)
- **Tests:** `tests/scoring/test_grid.py`, `test_table_cell_f1.py`, `test_teds.py`,
  `test_second_review.py`, `test_metric_properties.py`; fixtures in
  `tests/fixtures/scorers/table_cell_f1/` and `teds/`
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
way a browser draws tables (first free column, spans down and right, a span cut at the end of
its row group, `rowspan="0"` to the end of the group, span attributes read by HTML's rules for
parsing integers so that `"2px"` is 2, overlapping cells cut short so that a position has one
owner). The WHATWG table model ("forming a table") differs in one point: a row span that reaches
past the last row of its row group adds rows to the group. How far each cut span would reach is
kept, and the comparison reads the table both ways (see "Rows that exist only as spans"). (Up to
projection 2 this document claimed the WHATWG model while cutting.) A pipe table is an HTML table
by the time it is laid out, so the two are the same thing to every scorer. A table nested in a
cell is a table of its own, up to eight levels deep.

A layout becomes a canonical *grid*:

- **Header-ness is ignored** (maintainer decision): `th` or `td`, header row or not.
- **Entirely empty rows and columns are removed, on both sides** (maintainer decision). A
  position covered by a span holds its anchor's content for this purpose. In the ground truth a
  footnote reference is content a row holds.
- **Every position has exactly one cell:** a position no cell covers is an empty cell.
- A table without any text is not a table (on the ground-truth side, also one that holds only
  references).

The rows of a ground-truth grid (and its columns) are *hard* (a cell with text is anchored in
them), *spanned* (they hold text only through spans from above, or from the left), or *soft*
(they hold no text, only footnote references).

**Exceptions, which policy §4.1 and §2 force.** Written anchor-only, a spanned row is empty in
the output although it is a row of the document; written with spans or duplicated values it is
not. "All three ... are accepted as equally correct". And a soft row may be shown (a marker, or
the note's text inline) or left out (the marker is optional; an omitted marker leaves an entirely
empty row, which is removed). So the output and the ground truth are compared in more than one
form: an empty output row may be kept where it is paired with a spanned or soft row, and a soft
row may be left out of the ground truth (columns likewise). Every other empty row and column is
removed. (1.0.0 always kept such a row; the review showed that a stray empty row directly above a
*duplicated* span row was then kept too. 1.1.0 removed soft rows from the ground truth, so the
tree's own rendering, which shows the marker, scored 0.5; second review, finding 8.)

**Fitting** (`tables.fit`). The rows of the two tables are paired index by index after rows are
left out as just described. A form is ranked by the most matched cells, then the fewest wrong
cells, then the smallest difference in the numbers of rows and columns, then the most repeated
cells. (Before 1.2.0 the rank was matched, repeated, shape, with no wrong-cell term; it could not
differ between forms then, since every output cell with content was matched, repeated or wrong.
With soft rows a cell can also be accepted as nothing: a note written inline in a soft row, a
marker. The rework first put repeated cells second; the independent review of the rework found
a valid tree whose reference rendering then scored `teds` 2/3: a soft row holding the markers
`<sup>1</sup><sup>2</sup>`, which kept read "12", above a merged "12". Dropping the soft row
paired the markers with the merged cell's anchor and the real "12" with a covered position, as
many matched cells and one repeated more, one row off. Repeated cells count for nothing in
`table_cell_f1`, so they now only break ties.) For a given pairing of the
columns, the best pairing of the rows is found by dynamic programming over the output's rows: the
ground-truth row an output row can be paired with lies at most as many rows ahead as the ground
truth has spanned and soft rows, so this costs time proportional to the output's rows times that
number plus one, and output rows past the end of the ground truth are counted, not judged.
Columns likewise for a given pairing of the rows. A direction *has options* if the ground truth
has a soft line in it, or an empty output line can meet a spanned or soft line; a direction
without options is paired canonically whatever the other does. So when at most one direction
has options, one fitting of that direction gives the best form (and when none has, the
canonical form is the only one). When both have, rows and columns are fitted in turn until
neither changes, from two starts (rows first, columns first), and the better result is used: a
form that no change of rows alone or of columns alone improves. (1.1.0 listed the forms and
tried only two of them beyond 16, so a sanctioned mixed form with a few empty rows and columns
scored below 1.0; second review, finding 10. The rework fitted from both starts in every case,
four times per pair of tables even where nothing could differ; the independent review measured
`table_cell_f1` on a megabyte of one-cell output tables against ten ground-truth tables at 21 s,
against 2.5 s in 1.1.0; now 3.6 s.)

An empty output line kept in a form is compared as empty one-by-one cells, however its cells were
divided (a `colspan` over an empty row means nothing), so where it stands cannot matter. Among
forms of equal rank, `table_cell_f1` uses the one that leaves out the most optional lines; `teds`
is given every form of that rank the fitting found (preferring to leave lines out and preferring
to keep them, from both starts, in both readings of trailing spans) and uses the one it scores
highest (finding 11).

**Rows that exist only as spans** (finding 14, applied provisionally). An output row span that
reaches past the last row of its row group is read both ways: cut there (what a browser draws, and
1.1.0's only reading) and extended by the rows it names, as the WHATWG table model forms the table,
but never beyond the ground-truth table's number of rows. The reading that fits better is used.
So a ground truth whose last row is covered only by spans is matched by HTML that repeats its
spans with or without a trailing empty row.

**Footnotes in cells.** A ground-truth cell that holds footnote references accepts its text with
any of the notes placed inline at their references (policy §2), as headings do (ADR 0014), for
any number of references; a marker-shaped element of an output cell is kept or set apart as a
whole, and a marker-shaped element inside another is decided on its own only where the outer one
is kept (Q58: `<a href="#a1">2<sup>1</sup></a>` reads "21", "2" or nothing). The comparison is
exact (`lattice.py`, ADR 0006). A ground-truth cell without text of its
own (only references) is no unit; an output cell that holds one of its readings (a marker, the
note) is counted as nothing, at its anchor or, for a merged one, in a position it covers.

### Pairing tables (`tables.py`)

Content similarity between a ground-truth table and an output table is, in this order: the
number of matched cells of the pair, the number of sanctioned repetitions, and the Dice
coefficient of the two tables' token multisets. The pairing is the assignment that is best in
that order (ADR 0013), computed on exact integers, and the lexicographically first among equals.
Both metrics use this one pairing, computed once per document (`tables.compare_tables` keeps the
last alignment, for the same ground-truth and output objects). Until scorers 1.2.0, every one
of the `min(p, q)` pairs was kept, even one with nothing in common, and `teds` gave it credit
for structure. Since 1.3.0, a pair that shares no content (no matched cell, no repeated cell, no
token in common in any reading) is not made: decision B3 of ADR 0022, applied as ADR 0030
describes. For `table_cell_f1` that changes nothing; `teds_policy` gives such tables 0.

*Why not tokens alone* (as in 1.0.0): the duplicated form of a merged cell repeats its tokens, so
two faithfully rendered tables could be paired crosswise and score 0.125 (found by a reviewer's
fixture and by the adversarial review independently). And a pairing that does not maximize what
the metric counts lets the removal of an output table *raise* recall. With matched cells first,
no other pairing gives the document more matched cells, so it cannot.
*For the maintainer:* SPEC §3.5 says "best matching (Hungarian algorithm on content
similarity)" without defining the similarity; this is the definition used.

### `table_cell_f1` (scorer version 1.2.0)

The definition is the docstring of `metrics/table_cell_f1.py`. In short: a ground-truth unit is a
cell with text at its anchor, a merged cell being one unit. Each output cell with text is judged
by where its anchor falls: on a ground-truth anchor (matched if the text is accepted, nothing
if the ground-truth cell has no text of its own, else wrong), on a position covered by a merged
cell (a sanctioned repetition if it holds the merged cell's value, counted as nothing; else
wrong), or outside the grid (wrong). This implements
policy §4.1 literally: the anchor must contain the value, a covered cell may be empty or repeat
it, a different value there is an error, and conventions may be mixed. Documents are scored by
adding up matched, wrong and reference cells over all pairs and unmatched tables (micro-average).

**The value for flattened text (SPEC §3.7).** A plain text dump contains no table, so there is no
cell to match: `table_cell_f1` is exactly 0 for every document with a table. That is the bound
the `raw-text` baseline is checked against; the fixtures `flattened-text` in
`table_cell_f1/simple-table.yaml` and `table_cell_f1/merged-cells.yaml` define it.

### `teds` (scorer version 1.2.0)

The definition is the docstring of `metrics/teds.py`: the published measure, `1 − d / max(|Ta|,
|Tb|)`, on trees `table → tr → td` with unit insert and delete costs and a rename cost between
cells of 1 if their spans differ and otherwise the normalized Levenshtein distance of their texts.
Adjustments, each forced by the policy or by the setting:

- **No `thead`/`tbody` level**, because header rows are not scored (policy §4).
- **Cell text is compared as tokens** after policy §5, not as characters: "Text normalization (for
  all text comparisons)" ends with tokenization. The distance of two cells is 0 if the output
  cell holds a text the ground-truth cell accepts (as `table_cell_f1` decides it, exactly), and
  otherwise the smallest normalized Levenshtein distance over the ground-truth text with notes
  placed inline in every combination if the cell holds at most three references, otherwise with
  none and with all of them (`noted.MAX_DISTANCE_NOTES`), and over the output text read with
  every marker-shaped element set apart or every one kept. (1.0.0 compared every pair of up to
  64 readings per cell, which multiplied the running time by that factor; 1.1.0 still rebuilt up
  to 64 readings per word for every pair of cells, finding 9. The readings of a cell are now
  built once per cell and compared without listing them.)
- **Tables are paired first**, because an output is a whole document; a document's value is the
  sum over the pairs divided by `max(p, q)`, so an unmatched table contributes 0. In a document
  with footnotes, an output table whose cells hold nothing but marker-shaped elements is not
  counted in `q` unless it is paired: the ground truth's table that holds only a reference is no
  table, and showing its marker is "neither rewarded nor penalized" (found by the property of
  SPEC 3.6 during this rework; *for the maintainer*, see the open questions).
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
- **Two tables that are the same are recognized without computing a distance,** at any size, so
  a faithful rendering of a large table always scores 1.0.

### Footnote markers in cells

As for headings (ADR 0014): a cell containing marker-shaped elements is compared in every reading
in a document with footnotes, each element kept or set apart as a whole (an element with a space
inside, `<sup>1, 2</sup>`, is never half kept; finding 12), an element inside another only where
the outer one is kept (Q58), and as written in a document without.

## For the maintainer

1. **Positions are compared as they are.** SPEC §3.5 defines the unit as (row, col, text). A row
   dropped from the middle of a table therefore shifts every row below it, and those cells count
   as wrong and missed. *Consequence for SPEC §3.6:* "deleting content never increases recall" and
   "adding content never increases precision" hold for `table_cell_f1` under edits that leave
   the other cells of a table where they are, and for removing or adding whole tables; they are
   tested that way. They cannot hold for every edit inside a table, because deleting a spurious
   row moves the rows below it back into place
   (`test_why_the_properties_need_positions_to_stay_put`). *Alternative:* align rows and columns
   by edit distance before comparing, which changes the metric's definition. *Recommendation:*
   keep the SPEC's definition for slice 1; `teds` measures the same tables shift-tolerantly.
2. **An output span the document does not have** costs nothing in `table_cell_f1` by itself (only
   anchors are compared; the cells it swallowed are missed) and a rename in `teds`.
3. **Limits, refused loudly.** A table that declares more than 200,000 grid positions, tables
   nested more than eight deep, or a pair of *different* tables whose trees have more than
   4,000,000 node pairs (two tables of about 280 rows and 6 columns), is not scored: scoring
   stops and names the attempt (ADR 0006, "Limits"). The tree edit distance is quadratic in the
   table size: about 0.4 s for two tables of 50 rows and 6 columns, about 15 s at the limit.
   Whether such an attempt should instead be recorded as a failure is the open contract question
   listed there; the generator keeps its tables far below the limit.
4. **Order of tables is not scored.** Policy §2 says tables appear "in order"; reading order is
   out of scope for slice 1 (SPEC §2), and the pairing is by content.
5. **Two disputes are recorded with the reviewer's cases** in
   `tests/fixtures/scorer-disputes/`: list markers typed into a pipe-table cell
   (`<br>- item`), which today are text; and the three merged-cell forms under a row offset,
   which today score differently when an invented row shifts the merged area. Both need a
   decision.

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

## Independent review

Two reviewers who had not written the scorers derived 64 (`table_cell_f1`) and 77 (`teds`) cases
by hand, in 19 `reviewer-*.yaml` files. 219 of 224 expectations agreed with the 1.0.0 scorers,
every non-trivial hand derivation included. Of the five that did not: the pairing by tokens was a
defect (fixed), footnote text inline in a cell was a sanctioned form the scorers penalized
(fixed, in both metrics), and two are the disputes named above. Four further expectations were
updated with a new hand derivation in the case description: two that the reviewers had written
for the reading in which superscript digits are content, with the value for the other reading
stated, and two whose value follows from the pairing rule.
An adversarial reviewer reported 12 findings, each checked by a third agent: 8 confirmed (the
pairing, the refusal of a faithful large table, two cost blow-ups, span attribute parsing, the
stray blank row, recall rising when a table is removed, `template` content leaking into tables),
2 by design, 2 questions. Seven of the eight are fixed with regression tests; the `template`
case is a limit of the HTML parser and is recorded in ADR 0006.

## Rework after the second review

**What was wrong (1.1.0).** A row or column holding only a footnote reference was removed from the
ground truth, so the tree's own rendering, and every output that showed the marker or the note,
shifted the table (finding 8; 0.5 and 0.7 for the rendering). Beyond 16 candidate forms only two
were tried (finding 10). Tied forms were broken by order, so an empty row lowered `teds` or not by
where it stood (finding 11). Every candidate form rebuilt and judged the whole output grid, per
ground-truth table and per metric (finding 13). `teds` rebuilt the readings of every cell for every
pair of cells (finding 9). Cells shared the reading limits of headings (findings 2, 6, 12). The
layout claimed the WHATWG table model while cutting spans (finding 14).

**What the definition is now.** Table projection 3: ground-truth grids keep soft lines; output
layouts record what cut row spans would reach. Both scorers 1.2.0: fitting as described under
"Fitting"; the alignment computed once per document; exact cell comparison; `teds` takes the best
of the tied forms, does not count marker-only output tables unless paired, and its distance
compares inline-note readings up to three references.

**Measured** (CPython 3.12, Apple silicon; before = 1.1.0, after = 1.2.0):

| Case | Before | After |
|---|---|---|
| `teds`, 40 x 6 table, six `<sup>` per cell, one cell differing | 16.4 s | 0.29 s (0.21 s without markers) |
| `teds`, 10 x 5 ground truth against 250 x 5 output with six `<sup>` per cell | 16.9 s | 0.49 s |
| `table_cell_f1`, 0.88 MB table with four empty rows, ten ground-truth tables | 51.7 s | 0.6 s |

**Limits that remain.** Where both directions of a ground-truth table have spanned or soft lines,
the fitting finds a form that no change of rows alone or of columns alone improves, from two
starts, not necessarily the best of all forms; the property test of SPEC 3.6 and the reviewers'
fuzzers of policy 4.1 forms (with empty rows and columns, mixed forms, several tables, footnote
forms in cells; about 8,700 documents, each scored in up to 31 forms) find no case where it
misses the sanctioned form. `teds` chooses
among the tied forms that the fitting found, not among every tied form, and forms tie when their
whole rank is equal (matched, wrong, shape and repeated cells), not only their value for
`table_cell_f1`. The text distance of a
cell with more than three references compares only the readings with no note and with every note
inline. `teds` on a very large output table against a small ground truth still costs what the
tree edit distance costs (about 8 s for 45,000 rows against 4, within `MAX_NODE_PAIRS`). Every
pair of a ground-truth and an output table is fitted, so many small output tables cost in
proportion to the number of ground-truth tables: a megabyte of two-row output tables against ten
ground-truth tables that each have a soft row takes about 9 s in `table_cell_f1`; without soft
or spanned lines, about 3.6 s. A footnote reference inside a link to
a fragment of the document whose text is marker-shaped made a cell whose reference rendering did
not score 1.0 (`table_cell_f1` 0.5, `teds` 0.875); decided as Q58 and lifted (ADR 0006, "Q58 and
Q59, decided"; fixture `table_cell_f1/marker-inside-a-linked-number.yaml`).

**Open questions** (for the maintainer): the trailing row span (applied provisionally as above:
read both ways, or only as a browser draws it, or only as the WHATWG model forms it); whether an
output table of markers alone should count in `teds` (applied: not unless paired); whether a wrong
value written in marker shape in a cell should cost precision (marker-wrapped-wrong-values;
today it is content only where the document has no footnotes); the two recorded disputes. How a
marker-shaped element that holds another is read was decided on 2026-12-01 (Q58, option (c)).

**Independent review of the rework.** A reviewer who had not written the rework re-ran every
reproduction script (all table findings hold, also on variations), the property of SPEC 3.6 on
48,000 fresh trees and 12,000 trees of their own generator, and wrote 36 table cases by hand
(`reviewer2-*.yaml`, all of which the scorers meet). Three repairs: the rank order above (one
property counterexample, `teds` 2/3), fitting once where a direction has no options (cost), and
the remaining limits stated above.

## Known limits

- A ground-truth row or column without text of its own that holds text through spans, and that
  an engine leaves out altogether (not even as empty cells), shifts what follows it.
- The three forms of a merged cell score the same where the merged area stands at the ground
  truth's position; an output that is wrong elsewhere (an invented row above) can separate them.
  *Correction of 2026-12-03 (questions log, Q81):* this holds only when the value is right. With
  a wrong value in the anchor, the anchor-only form is not recognized as a merged area and costs
  a span rename plus an insert in `teds_policy`, where the span form costs one rename (0.875
  against 14/15 in the reviewer's case). Kept as it is for slice 1.
- Token order inside a cell matters for `teds` (edit distance) and not for the pairing of tables.
- Nested tables: the inner table's text is also text of the outer cell.
