# Metrics

- **For:** slice S1.5, WP6 and exit criterion 3 (`docs/slices/s1.5.md`): every metric's
  definition, its source, and every difference between a docularity metric and its field
  relative.
- **State:** written on 2026-12-05. The family, the direction and whether a metric is scored
  per table are what `src/docularity/scoring/registry.py` registers; a test holds this page's
  overview table to it.
- **Sources:** SPEC §3.5 and §3.7; the docstrings under `src/docularity/scoring/`; ADRs 0006,
  0007, 0014, 0015, 0022, 0028, 0037, 0038, 0039 and 0040; questions S15-Q2 to S15-Q16 in
  `docs/slices/s1.5-questions.md`; `docs/slices/s1.5.md` §9. Each statement names its source in
  parentheses. Nothing here is taken from any other place.

## 1. Two families

docularity reports eleven metrics in two families (S15-Q7).

- **docularity metrics** read an output under the representation policy
  (`docs/representation-policy.md`, version 0.2). Every form the policy sanctions scores as the
  reference rendering does. They are `text_f1`, `region_recall`, `footnote_recall`,
  `heading_f1`, `table_cell_f1` and `teds_policy` (SPEC §3.5).
- **Field-standard metrics** compute the field's published form: for the table metrics what
  the official code computes (S15-Q10 (a)), for `ned` the form published sources state in full
  (S15-Q2 (a)). Both are computed on docularity's reading of a document's text and tables
  (S15-Q2 (a), S15-Q5 (b), S15-Q6 (a)). They have no policy tolerance, with one exception: a
  footnote marker in a table cell (S15-Q14). They are `ned`, `teds`, `teds_s`, `grits_con` and
  `grits_top`.

**The report** shows the two families side by side as two tables with the same rows in the same
order: engines, baselines and the oracle. Categories, producers and paired differences are split
the same way. The two families are never mixed in one table, and there is no composite score
(S15-Q7; SPEC §1, principle 7). The JSON report names each metric's family and direction
(S15-Q7).

**Direction.** Every score lies in [0, 1]. A similarity is best at 1 and worst at 0; a distance
is best at 0 and worst at 1. `ned` is the only distance. Each column head of the report shows
the direction with an arrow (S15-Q4, S15-Q7; `registry.py`).

**Failures.** A failed or unscorable attempt gets the metric's worst value on every metric that
applies to the document: 0 on the similarities, 1 on `ned` (S15-Q4; SPEC §1, principle 2;
`registry.score_failure`). An empty output is at the worst value of every metric as well
(S15-Q8).

**Applicability.** Whether a metric applies to a document is decided by the ground truth alone,
never by the output (ADR 0007). A metric that does not apply leaves the document out of that
metric's mean.

**Relatives.** Three docularity metrics have field-standard relatives in this slice: `text_f1`
and `ned`; `teds_policy` and `teds`, `teds_s`; `table_cell_f1` and `grits_con`, `grits_top`.
Section 6 lists every difference between them. `region_recall`, `footnote_recall` and
`heading_f1` have no relative in this slice.

## 2. Overview

| Metric | Family | Direction | Best / worst | One value per | Version | Decision records |
|---|---|---|---|---|---|---|
| `text_f1` | docularity | higher is better | 1 / 0 | document | 2.0.0 | ADR 0006, 0022 (A4, A5), 0028 |
| `region_recall` | docularity | higher is better | 1 / 0 | document | 1.0.0 | ADR 0022 (A5), 0028 |
| `footnote_recall` | docularity | higher is better | 1 / 0 | document | 1.0.0 | ADR 0022 (A5), 0028 |
| `heading_f1` | docularity | higher is better | 1 / 0 | document | 1.2.0 | ADR 0014, 0022 (A1) |
| `table_cell_f1` | docularity | higher is better | 1 / 0 | document | 1.3.0 | ADR 0015, 0022 (B2, B3) |
| `teds_policy` | docularity, secondary | higher is better | 1 / 0 | document | 1.3.0 | ADR 0015, 0022 (B1, B3) |
| `ned` | field-standard | lower is better | 0 / 1 | document | 1.0.0 | ADR 0038 |
| `teds` | field-standard | higher is better | 1 / 0 | reference table | 1.0.0 | ADR 0039 |
| `teds_s` | field-standard | higher is better | 1 / 0 | reference table | 1.0.0 | ADR 0039 |
| `grits_con` | field-standard | higher is better | 1 / 0 | reference table | 1.0.0 | ADR 0040 |
| `grits_top` | field-standard | higher is better | 1 / 0 | reference table | 1.0.0 | ADR 0040 |

The versions are the `VERSION` constants of the modules in `src/docularity/scoring/metrics/`.

- **One value per document:** the document's value is the mean over its repetitions, and the
  report's mean is taken over the documents the metric applies to (SPEC §3.5; ADR 0007).
- **One value per reference table:** the score record holds one value per reference table and
  the number of output tables without a partner. The report's mean is taken over reference
  tables, and the count of output tables without a partner is shown beside it (ADR 0022 B1;
  S15-Q6 (a); s1.5-questions, "Approval of the plan").
- **Secondary:** `teds_policy` is reported beside the others, and nothing is ranked by it
  (SPEC §3.5).

**A failed attempt on a metric scored per table** gets the worst value, 0, for every reference
table of the document: its score record holds as many zeros as the ground truth has tables, so a
failure counts for as many tables as a success would
(`MetricScore.per_table`, `registry.score_failure`; approval of the plan, 2026-12-05: "the
score record holds one value per reference table").

## 3. The docularity metrics

### `text_f1`

**Definition.** Token-level precision, recall and F1 over the multiset of body tokens (SPEC
§3.5).

- The body is the document's headings, paragraphs, list items and table cells (ADR 0028 R1;
  ADR 0038 §2). Headers, footers and footnotes are not part of it. Output text that the
  allocation (ADR 0028) reads as a header, footer or footnote is neither rewarded nor penalized
  (policy §2.1; ADR 0022 A5).
- Text is normalized as policy §5 says and cut into tokens at whitespace and at Unicode
  punctuation boundaries (ADR 0006).
- `precision = matched / (matched + extra + counted marker tokens)`, `recall = matched / body
  tokens`, and F1 is their harmonic mean (`text_f1.py`).
- Free: marker elements up to an allowance of three per footnote of the ground truth (a
  reference, a label and a back-link; `3n` in all), a typed list label at the start of a list
  item (ADR 0022 A4), a header or footer written again, and a merged cell's value repeated in
  the cells it covers (`text_f1.py`, steps 2 and 3).
- Order plays no part (`text_f1.py`).

**Applies** when the body has at least one token (`text_f1.py`).

**Source.** docularity's own: SPEC §3.5; policy §2, §2.1 and §5; ADR 0006; ADR 0022 A4 to A6;
ADR 0028. No paper is its source. Its field relative is `ned`.

**Without a partner.** A body token the output lacks lowers recall. An output token the body
lacks lowers precision, unless the allocation reads it as furniture or as a sanctioned
repetition.

### `region_recall`

**Definition.** Recall over the tokens of each distinct header and footer text (SPEC §3.5;
policy §2).

- Every line of each distinct header or footer text is a requirement (ADR 0028 R2).
- A requirement credited with a whole occurrence in the output earns all its tokens. One found
  nowhere whole earns the weight of its best partial stretch under the ANLS rule at token
  level, threshold 0.5, or nothing (ADR 0028 C2; Q99, Q105).
- An occurrence inside an output table cell never credits a header or footer (Q101).
- There is no precision. A header written more than once costs nothing (policy §2: it "counts
  once, even if the engine repeats it").

**Applies** when the ground truth has a header or footer with a token (`region_recall.py`).

**Source.** docularity's own: SPEC §3.5; policy §2.1; ADR 0022 A5, which records it as a
deviation from field practice, defended for DOCX, where headers and footers are authored
content; ADR 0028.

**Without a partner.** A line found nowhere, whole or in part, earns nothing. Added text costs
nothing here.

### `footnote_recall`

**Definition.** Recall over the tokens of the footnote texts (SPEC §3.5; policy §2).

- Every paragraph of a footnote with a token is a requirement (ADR 0028 R2).
- A requirement credited with a whole occurrence (a labelled one first) earns all its tokens;
  otherwise the ANLS rule at token level, threshold 0.5, as above (ADR 0028 C2).
- A note may stand at the end, as a separate block, or inline at its reference (policy §2).
- There is no precision. A note written again outside a sanctioned copy costs `text_f1`
  precision instead (Q93).

**Applies** when the ground truth has a footnote with a token (`footnote_recall.py`).

**Source.** docularity's own: SPEC §3.5; policy §2.1; ADR 0022 A5; ADR 0028.

**Without a partner.** A note found nowhere earns nothing. Added text costs nothing here.

### `heading_f1`

**Definition.** F1 over headings matched by normalized text and relative level (SPEC §3.5;
policy §3).

- One global level offset is chosen, the one that pairs the most headings (policy §3; ADR 0022
  A1). An engine that writes every heading one level deeper loses nothing.
- Headings are paired by a maximum matching, each at most once. Order plays no part (Q4;
  ADR 0022 E).
- Some output headings are optional: paired if they can be, otherwise not counted. These are a
  header or footer text written as a heading, a heading of markers only in a document with
  footnotes, and the inline-note form of a ground-truth heading that holds only footnote
  references (`heading_f1.py`).
- A heading written as a bold paragraph is missing here; its text still counts in `text_f1`
  (policy §3).

**Applies** when the ground truth has at least one heading with text (`heading_f1.py`).

**Source.** docularity's own: SPEC §3.5; policy §3; ADR 0014; ADR 0022 A1.

**Without a partner.** A reference heading without a partner lowers recall. An output heading
without a partner that is not optional lowers precision.

### `table_cell_f1`

**Definition.** Cell-level F1 over (row, column, normalized text), span-aware (SPEC §3.5;
policy §4).

- Every table is a canonical grid: header rows are cells like any other, blank rows and columns
  are gone, and every cell sits at its anchor (`table_cell_f1.py`; `grid.py`).
- Tables are paired by an optimal assignment on content: matched cells first, then repeated
  cells, then the Dice coefficient of the token multisets. Tables that share no content stay
  unpaired (`tables.py`; ADR 0022 B3).
- Each output cell is judged by where its anchor falls: matched, wrong, or a sanctioned
  repetition. Matched and wrong cells are summed over the document's pairs
  (`table_cell_f1.py`).
- Policy tolerance: the three forms of a merged cell score the same (policy §4.1). In a
  document with footnotes a marker-shaped element is free in any cell (Q80), and a referenced
  note may stand inline in its cell. A typed list label at the start of a line in a cell may be
  set apart (ADR 0022 A4).
- Positions are compared as they are: a row dropped from the middle of a table moves every row
  below it, and those cells no longer match (`table_cell_f1.py`).

**Applies** when the ground truth has at least one table cell with text (`table_cell_f1.py`).

**Source.** docularity's own: the strict, position-exact variant SPEC §3.5 defines; policy §4
and §4.1; ADR 0015; ADR 0022 B2, which records the comparison at fixed positions as a
documented deviation. Its field relatives are `grits_con` and `grits_top`.

**Without a partner.** A reference table without a partner adds its cells with text to the
reference count, so recall falls. An output table without a partner adds its cells with content
to `wrong`, so precision falls. An output table whose cells hold only markers is no table
(ADR 0022 B7).

### `teds_policy`

**Definition.** Tree Edit Distance-based Similarity on the table structure, tolerant of the
policy's merged-cell forms (SPEC §3.5; `teds_policy.py`).

- A table in canonical form is a tree: a `table` root, one `tr` per grid row, and its cells as
  `td` leaves in column order. A cell carries its spans and its text as tokens.
- Insert and delete cost 1. A rename costs 0 between two `table` or two `tr` nodes and 1
  between nodes of different kinds. Between two cells it costs 1 if a span differs; otherwise
  0 if the reference cell accepts the output cell's text, and else the smallest Levenshtein
  distance of the token sequences over the longer length, over the readings of both cells.
- `TEDS = max(0, 1 - d / max(|Ta|, |Tb|))`, with `|T|` the number of nodes, the root included.
- Before the trees are built, a merged cell written in any form that policy §4.1 accepts is
  rewritten as one cell with the ground truth's spans.
- A document's value is `sum of TEDS over the pairs / max(p, q)`, with `p` reference tables
  and `q` output tables. The pairing is `table_cell_f1`'s; among forms that rank the same for
  `table_cell_f1`, the one with the highest TEDS is used.

**Applies** when the ground truth has at least one table that holds text (`teds_policy.py`).

**Source.** X. Zhong, E. ShafieiBavani and A. Jimeno Yepes, "Image-based table recognition:
data, model, and evaluation", ECCV 2020, arXiv:1911.10683, §V, with docularity's adjustments:
no `thead` and `tbody` level, cell text as tokens, tables paired first (`teds_policy.py`). Only
the paper was read for it (ADR 0015). Its nearest published relative is TEDS-Con, the GriTS
paper's name for TEDS without sections (SPEC §3.5; ADR 0022 B1). Its field relatives are `teds`
and `teds_s`.

**Without a partner.** A table without a partner, on either side, contributes 0 to the sum and
counts in `max(p, q)`. In a document with footnotes an output table of markers only is not
counted in `q` unless it is paired (`teds_policy.py`; ADR 0022 B7).

## 4. The field-standard metrics

### `ned`

**Definition** (S15-Q2 (a), S15-Q3 (a), S15-Q4 (a); ADR 0038):

```
ned = Levenshtein(reference text, output text) / max(len(reference text), len(output text))
```

and 0 when both texts are empty. Insertions, deletions and substitutions of single characters
cost 1 each; a character is a code point. `ned` is a distance: 0 is best, 1 is worst.

- **The reference text** is the body without tables, in document order: headings, paragraphs
  and list items. Each is normalized as policy §5 says, up to and including the collapsing of
  whitespace, and they are joined by single spaces. A footnote reference contributes nothing.
  Headers, footers, footnotes and tables are not part of it (ADR 0038 §2).
- **The output text** holds exactly the tokens that `text_f1` counts for the body, each where
  the output has it, outside tables (ADR 0038 §3). So what is free for the body in `text_f1` is
  free here: text the allocation reads as a header, footer or footnote, a typed list label at
  the start of a list item, a footnote marker within the allowance. What counts there counts
  here, for example a label typed at the start of a plain paragraph (Q115; `ned.py`).
- **Characters.** The fragments of one output word stay joined, and fragments of different words
  are separated by one space. A block boundary is one space, as a line break inside a block is
  (ADR 0038 §3).
- **Order counts.** Two swapped paragraphs "ab" and "cd" cost 4 of 5 characters, and a block
  moved elsewhere costs up to twice its length (ADR 0038 §3).
- The record holds the value, the distance and the two lengths in characters (ADR 0038 §1).
- The distance is computed with Myers' bit-vector algorithm in the global form Hyyrö gives it,
  and is tested equal to the plain dynamic programme (ADR 0038 §4; `edit_distance.py`).

**Applies** when the reference text has a character. A document of tables only has none
(ADR 0038 §1).

**Source.** There is no single standard (S15-Q2). `ned` takes the form that published sources
state in full: the character Levenshtein distance over the longer length, as in READoc (arXiv
2409.05137, App. C.3, "EDS = 1 − ED/max(|A|,|B|)" on single characters), the ICDAR
competitions RCTW-17 (arXiv 1708.09585) and LSVT (arXiv 1909.07741), and RapidFuzz's
documentation ("distance / max") (`s1.5.md` §9). OmniDocBench's evaluator uses the same unit and
divisor (github.com/opendatalab/OmniDocBench at `f814e8d`, `metrics/cal_metric.py`, as read for
`s1.5.md` §9; ADR 0038). Checked against the two published pairs with complete inputs:
"lewenstein" and "levenshtein" (distance 2) and the Hugging Face CER card (14 edits) (ADR 0038
§4).

**Without a partner.** There is no pairing. Every reference character the output lacks is a
deletion, and every output character the reference lacks is an insertion. An empty output scores
1 (ADR 0038 §5). Every output table is left out, paired or not (S15-Q11; section 7.2).

### `teds`

**Definition.** TEDS as PubTabNet's official code computes it (S15-Q10 (a); `teds_core.py`), on
docularity's reading of a table without header or body sections (S15-Q5 (b);
`teds_reading.py`), one value per reference table (S15-Q6 (a); ADR 0022 B1).

- **The tree.** A `table` node over its rows in order, each a `tr` node over its cells in order.
  There is no header or body section node, and a header cell is a `td` like any other. On tables
  without sections this is the form the GriTS paper calls TEDS-Con (S15-Q5 (b)). S15-Q5
  replaced the wording of ADR 0022 B1, "exactly as the paper defines them", by "as the official
  code computes them on tables without sections".
- **As written.** Nothing is dropped, merged, padded or made canonical. Blank rows and columns
  stay, a row without cells is a row, a short row is not padded, and a merged cell written
  without spans is a difference. A missing span is 1. An output cell's spans are those of its
  layout, as a browser lays out the table (ADR 0039, layer 2).
- **A cell's content** is its text, normalized as policy §5 says up to and including the
  collapsing of whitespace, as characters. Formatting is dropped on both sides. Paragraphs,
  list items and `<br>` inside a cell are joined by a space. In the output, all visible text
  under the cell is text, a typed list label and the text of a nested table included
  (ADR 0039, layer 2).
- **Footnote markers** (S15-Q14): in a document whose ground truth has footnotes, a
  marker-shaped element in an output cell is free. The cell is compared in readings with such
  elements kept or set apart, and the reading closest to the reference cell wins
  (`cell_readings.py`). Without footnotes a marker-shaped element is text.
- **Costs.** Insert and delete 1. A rename costs 1 when the tags differ or when both are cells
  and a span differs, and 0 for two non-cell nodes of the same tag. For two cells with equal
  spans it costs the Levenshtein distance of their character sequences over the longer length,
  0 when both are empty, and the least such cost over the output cell's readings (ADR 0039,
  layer 1).
- **Value.** `TEDS = 1 - distance / n`, with `n` the larger of the two trees' counts of rows
  plus cells, clamped at 0 per table (S15-Q13).

**Applies** when the ground truth has at least one table that holds text (`teds_reading.py`).

**Source.** Zhong, ShafieiBavani and Jimeno Yepes, ECCV 2020, arXiv:1911.10683, §III and §V.
Official code: github.com/ibm-aur-nlp/PubTabNet at `8ffde9024bd331f5a61c3c549fdf30dd3c3e43a5`,
`src/metric.py` (Apache-2.0), and `src/demo.ipynb` for its saved output (ADR 0039). Checked
against the official code: all 52 pairs of WP1, 102 values of TEDS and TEDS-S, every one
bit-equal (the 52nd pair is the official code's division by zero); PubTabNet's 20 sample pairs
and the notebook's own pair, 41 of 42 values bit-equal and one 1.1e-16 apart (ADR 0039,
"Validation").

**Without a partner.** A reference table without a partner scores 0. An output table without a
partner is not a sample: it is counted, and the count is shown beside the mean (S15-Q6 (a)). In
a document with footnotes an output table whose cells hold nothing but marker-shaped elements is
not counted (S15-Q16, "Also applied with it"; ADR 0022 B7). An output table without rows or
without text is not a table of the output's view, so it is never paired and not counted
(ADR 0039, "Decisions and what is open").

### `teds_s`

**Definition.** `teds` with every cell's content emptied on both sides and nothing else changed.
The element count `n`, the pairing and the reading of a table are those of `teds`; the pairing
still reads the cells' text (`teds_s.py`; ADR 0039). `teds_s` ≥ `teds` holds for every reference
table, and a property test holds it (ADR 0039).

**Applies** as `teds`.

**Source.** The TEDS paper does not define TEDS-S. The earliest named use found is LGPMA (arXiv
2105.06224), "TEDS-Struc" (`s1.5.md` §9). The structure-only mode of PubTabNet's official code,
at the commit above, empties every cell's content and changes nothing else; this is what the
field reports as TEDS-S (`s1.5.md` §9; ADR 0039). Checked against the official code with `teds`.

**Without a partner.** As `teds`.

### `grits_con`

**Definition.** GriTS-Con as the official code computes it (S15-Q10 (a); `grits.py`), one value
per reference table (S15-Q6 (a); ADR 0022 B1).

- **Grids.** Each position holds the text of the cell that covers it. A spanning cell's text
  stands at every position it covers.
- **Text similarity** of a reference cell and an output cell: 1 when both are empty; otherwise
  `2m / (len1 + len2)` over characters, with `m` the total size of the matching blocks of
  `difflib.SequenceMatcher(None, reference, output)` with its defaults, the reference first
  (ADR 0040, layer 1).
- **Alignment.** Rows are aligned by a dynamic programme in which pairing reference row `i` with
  output row `k` is worth the best alignment of the two rows' entries, and skipping a row or an
  entry costs nothing. Columns are aligned the same way. Ties go to pairing, then to skipping a
  reference line, then to skipping an output line (ADR 0040, layer 1).
- **Score.** The similarity is summed over every aligned row pair crossed with every aligned
  column pair. Precision is that sum over the output's positions, recall over the reference's,
  and the value is F, their harmonic mean. The record also holds precision, recall and the
  upper bound per table (ADR 0040).
- **The reading** (ADR 0040, layer 2; `grits_tables.py`). The reference grid is the ground
  truth's rows, cells and spans, every row and column, empty ones included. The output grid is
  each output table, pipe or HTML, laid out as a browser draws it. Nothing is dropped or made
  canonical. A position no cell covers is an empty cell without spans. Cell text is normalized
  as policy §5 says up to and including the collapsing of whitespace; formatting is dropped; a
  line break or block boundary inside a cell is a space. In an output every visible character
  counts, a typed list label included.
- **Footnote markers** (S15-Q14): as in `teds`. A pair of positions scores the highest
  similarity over the output cell's readings, from the same module (`cell_readings.py`).

**Applies** when the ground truth has at least one table cell with text (`grits_con.py`).

**Source.** B. Smock, R. Pesala and R. Abraham, "GriTS: Grid table similarity metric for table
structure recognition", arXiv 2203.12555, v1 (2022-03-23) and v3 (2023-05-23), §3. Official
code: github.com/microsoft/table-transformer at `16d124f616109746b7785f03085100f1f6247575` (MIT;
the repository is archived), `src/grits.py` and `src/eval.py` (ADR 0040). Checked against the
official code: on the 47 pairs of WP1 for which it returns, all eight numbers bit for bit
(376 of 376); on the 5 pairs where it raises, docularity's own values are stated by the test
(ADR 0040, "Validation").

**Without a partner.** A reference table without a partner is scored against an empty grid:
F 0, precision 1, recall 0, upper bound 0, as the official code scores an empty prediction. An
output table without a partner is not a sample; it is counted, unless its cells hold nothing but
marker-shaped elements in a document with footnotes (ADR 0040, layer 2).

### `grits_top`

**Definition.** GriTS-Top as the official code computes it (S15-Q10 (a); `grits.py`), one value
per reference table.

- **Grids.** Each position holds the box of the cell that covers it, relative to the position:
  `[min column - c, min row - r, max column + 1 - c, max row + 1 - r]`. A cell without spans
  is `[0, 0, 1, 1]` (ADR 0040, layer 1).
- **Box similarity:** the area of the intersection over the area of the smallest box enclosing
  both, 0 when that area is 0 (ADR 0040, layer 1).
- **Alignment and score** as `grits_con`. The grids are read as for `grits_con`. Text plays no
  part in the value (`grits_top.py`); the pairing of tables, shared with the other table
  metrics, still reads it (S15-Q6 (a)).
- A merged cell written without spans scores below 1 (`grits_top.py`).

**Applies**, **source** and **without a partner**: as `grits_con`.

## 5. Where the field-standard metrics follow the official code and not the paper

S15-Q10 (a) decided that `teds`, `teds_s`, `grits_con` and `grits_top` compute what the official
code computes wherever the code and its paper differ. Published numbers come from the code
(S15-Q10). Each difference is listed here.

### 5.1 `ned`

`ned` has neither a paper that defines it for whole documents nor an official code: there is no
single standard (S15-Q2). S15-Q10 does not apply to it. Its differences from OmniDocBench's
evaluator are listed in section 5.5.

### 5.2 `teds` and `teds_s` (ADR 0039, "Where the official code and the paper differ")

| Point | Paper (arXiv:1911.10683) | Official code, followed |
|---|---|---|
| Tree | `thead` and `tbody` under the root; `th` rewritten as `td` | whatever the HTML holds below the first `table`: a section is a node only if written; a `th` is not a cell, its text is never read, and renaming it to `td` costs 1 |
| Rename of two non-cell nodes of the same tag | 1, read literally | 0 |
| Divisor | node count of the larger tree | larger count of elements below the table: the table excluded, formatting elements inside cells included |
| Cell cost | a "similarity", divisor and empty case not stated | Levenshtein distance over the longer length; 0 for two empty cells |
| Tokens of a cell | not stated for the metric; the model's section uses characters, an HTML tag one token (`s1.5.md` §9) | one per code point and one per opening and closing tag; nothing normalized |
| Structure only (TEDS-S) | not defined | every cell's content emptied, divisor kept |
| Edge cases | not stated | empty or missing prediction scores 0; two tables without elements raise `ZeroDivisionError`; no clamp at 0 |

The official code computes the distance with APTED, docularity with the Zhang-Shasha algorithm
of `tree_edit.py`. Both minimize over the same mappings, and every official value of WP1 is
reproduced (ADR 0039, layer 1).

### 5.3 `grits_con` and `grits_top` (ADR 0040, "Where the official code differs from the paper")

| Point | Paper (arXiv 2203.12555 v3, §3) | Official code, followed |
|---|---|---|
| GriTS-Con similarity | "normalized longest common subsequence" | `2m / (n1 + n2)`, `m` the matching blocks of `difflib` with autojunk; not symmetric |
| GriTS-Top similarity | "IoU" | intersection over the smallest enclosing box: a colspan against a rowspan gives 1/4, not 1/3 |
| The score | `2 Σ f / (\|A\| + \|B\|)` (eq. 6) | the harmonic mean of precision and recall; the same value wherever both grids have positions, rounding aside |
| Both grids empty | eq. 6 is 0/0 | F = 1 |
| One grid empty | eq. 6 gives 0 | F = 0; precision 1 if the output is empty, recall 1 if the reference is |
| Two empty cells | not stated | similarity 1 |
| Cost of a gap | not stated | 0 |
| Tie-breaking | not stated | pairing, then skipping a reference line, then skipping an output line |
| Upper bound | "the lowest similarity determined when computing the optimal subsequences of rows and of columns" (§3.5) | the F of the smaller of the row and column scores |
| Header cells | structure recognition kept apart from functional analysis (§3) | `th` and `td` are both cells; header information is read and not used |
| Averaging | not stated | the unweighted mean over tables (`eval.py`, line 421) |

**Autojunk.** With `difflib`'s default "autojunk", a character that is common in an output of
200 characters or more cannot start a match. Length alone does not trigger it. Measured with
the official code: a 200-digit cell with one character changed scores 0.875, where the same
change at 199 characters scores 0.99874 (`s1.5.md` §9, as corrected by WP1). No cell of the
corpus reaches 200 characters, so the effect does not occur there (S15-Q10).

### 5.4 Where docularity's value differs from the official code's

The engines (layer 1) reproduce the official values. The differences come from docularity's
reading of a document (layer 2) and from S15-Q13.

**`teds` and `teds_s`** (ADR 0039, "Where docularity's metrics differ" and "Limits"):

| Point | Official code | docularity |
|---|---|---|
| A value below 0 | kept: one row of seven cells against a column of four sharing one cell gives −0.375 | clamped at 0 per table (S15-Q13) |
| Two tables without elements | `ZeroDivisionError` | 1 if the roots are the same, else 0; docularity's reading never builds such a tree |
| Header cells | a `th` is never read | a header cell is a cell whose text counts (S15-Q5 (b)) |
| Sections | PubTabNet's HTML has `thead` and `tbody`, which are nodes and count in `n` | none (S15-Q5 (b)) |
| Formatting in cells | `b`, `i`, `sup`, `sub` are tokens and count in `n` | dropped on both sides; `n` is rows plus cells |
| Cell text | compared raw | normalized as policy §5 says (NFC, quotes, dashes, invisible characters, whitespace) |
| Footnote markers in cells | text | free in a document with footnotes, closest reading (S15-Q14); with one reading the cost is the official one |
| Tables per sample | one cropped table | a document's tables, paired first (S15-Q6 (a)) |
| Nested table | its elements are tokens of the outer cell and count in `n` | its text is part of the outer cell, and it is an output table of its own |
| Spans | the attribute as written: `rowspan="3"` in a table of two rows reads 3 | as a browser lays them out: the same span reads 2 |

PubTabNet's own data has header sections. `teds` reads none, so a `teds` value on docularity's
corpus is not computed on the same tree shape as a value published on PubTabNet (S15-Q5).

**`grits_con` and `grits_top`** (ADR 0040, layer 2 and "Decisions and what is open"):

| Point | Official code | docularity |
|---|---|---|
| Cell text | text nodes joined by a space, raw; formatting inside a word changes the value | normalized as policy §5 says; formatting dropped (S15-Q5 (b)) |
| A position no cell covers (a short row) | raises `ValueError` | an empty cell without spans: `""` and `[0, 0, 1, 1]` |
| A row span past the last row of its group | extends the grid, then fails on the uncovered positions | cut where the group ends, as a browser draws it |
| Overlapping spans | the later cell overwrites | the earlier cell keeps the position; the later one is cut |
| Nested table | its rows and cells are read into the outer grid | a table of its own, paired like any other; its text is also part of the outer cell |
| A prediction that is not well-formed XML | raises | read by an HTML parser as a browser reads it: `New<br>York` reads `New York` |
| Footnote markers in cells | text | free in a document with footnotes, closest reading (S15-Q14); with one reading the similarity is the official one |

### 5.5 Where the field-standard metrics differ from OmniDocBench's evaluator

OmniDocBench's evaluator is the field relative that S2 runs in its own container (`s1.5.md`
§1). What it does is recorded in `s1.5.md` §9 (github.com/opendatalab/OmniDocBench at
`f814e8d`, version 1.6.0).

**`ned`** (S15-Q2, S15-Q3; ADR 0038, "Field practice"):

| Point | OmniDocBench's evaluator | `ned` |
|---|---|---|
| Unit and divisor | characters, the longer length | the same |
| Direction | a distance, lower is better | the same |
| Headers, footers, page footnotes | matched first; a prediction line that matches one is discarded with it | set aside by the allocation (ADR 0028); the effect is the same (S15-Q3) |
| Predicted tables | kept out of the text pool | every output table left out (S15-Q11) |
| Matching | prediction lines matched to reference blocks first | none: the whole document's body text |
| Averaging | distances and lengths pooled per page, pages averaged | one value per document, mean over documents |
| Normalization | all whitespace and every character that is not a letter, digit or underscore removed; case kept; no Unicode normalization | policy §5 up to the collapsing of whitespace; punctuation and spacing count |
| Prediction text that matches nothing | mostly not charged | every inserted character counts |
| Both sides empty | no score | 0; `ned` does not apply where the reference text is empty |

**`teds` and `teds_s`** (ADR 0039, "From OmniDocBench's evaluator"):

| Point | OmniDocBench's evaluator | `teds`, `teds_s` |
|---|---|---|
| Header section | unwrapped on both sides, not scored | the same (S15-Q5 (b)) |
| `th` | rewritten as `td` | the same |
| Computation | PubTabNet's code, with content and structure-only | the same computation, reimplemented |
| Reference table without a prediction | 0 | the same |
| Extra predicted table | dropped, costs nothing | not a sample; counted beside the mean |
| Formatting | `sup`, `sub`, `span`, `div` and `p` removed; bold, italics and line breaks kept as tokens | every formatting element dropped; a line break is a space |
| Pairing | best matching on the edit distance of the normalized HTML, without a threshold | slice 1's pairing: tables that share no content stay unpaired (ADR 0022 B3) |
| Averaging | per page on the leaderboard; a per-table mean is also written | per reference table (ADR 0022 B1) |
| Time | by default a table whose TEDS takes longer than 120 seconds scores 0 (`src/metrics/cal_metric.py` at commit `3b9b0bb6c778`; S15-Q15) | no time bound: docularity's limits are sizes (ADR 0029). A pair of different tables whose node counts multiply to more than 4,000,000 makes the attempt `unscorable` (S15-Q15) |

## 6. Where the two families differ

### 6.1 `text_f1` and `ned`

| Point | `text_f1` | `ned` |
|---|---|---|
| Unit | tokens: policy §5, then cut at whitespace and punctuation (ADR 0006) | characters (code points), after policy §5 up to the collapsing of whitespace (S15-Q2 (a)) |
| Normalization | policy §5 | the same normalizer (S15-Q2) |
| Order | not seen: a multiset (`text_f1.py`) | seen: a moved block costs up to twice its length (ADR 0038 §3) |
| Table text | part of the body, scored | left out on both sides (S15-Q2 (a), S15-Q11) |
| Headers, footers, footnotes | set aside by the allocation | the same tokens set aside (S15-Q3 (a); ADR 0038 §3) |
| Footnote markers in the body | up to three per footnote free, further ones count | the same (ADR 0038 §3) |
| Typed list labels | free at the start of a list item; count at the start of a plain paragraph (Q115) | the same (`ned.py`) |
| A word with one character wrong | the whole token is missed and the wrong one is extra | one substitution |
| Missing text | lowers recall | deletions |
| Added text | lowers precision | insertions |
| Value | F1, the harmonic mean of precision and recall | distance over the longer length |
| Direction, worst value | higher is better, 0 | lower is better, 1 (S15-Q4) |
| Applies when | the body, tables included, has a token | the body without tables has a character |
| Mean | per document, over documents | the same |

**Order, as policy §2 asks for it.** Policy §2 asks for body text, tables and lists "in order".
No slice-1 metric scores that order (`s1.5.md` WP0). `ned` scores the order of the body text outside
tables: headings, paragraphs and list items (S15-Q2; ADR 0038 §3). What remains unscored:

- where a table stands among the text, and the order of the tables: tables are paired by content
  (Q22; ADR 0015; ADR 0022 E), and `ned` leaves them out;
- the order of headings in `heading_f1`, which compares them as multisets (Q4; ADR 0022 E);
  `ned` sees their text in order;
- headers, footers and footnotes, which may stand anywhere (policy §2).

Inside a table, every table metric sees the order of rows and columns: `table_cell_f1` compares
positions, the TEDS metrics use an ordered tree edit distance (`s1.5.md` §2), and GriTS aligns
rows and columns as sequences (ADR 0040). Reading order as a metric of its own is out of scope
(`s1.5.md` §5).

### 6.2 `teds_policy` and `teds`, `teds_s`

| Point | `teds_policy` | `teds` | `teds_s` |
|---|---|---|---|
| Table as | canonical grid: blank rows and columns dropped, each cell at its anchor | rows and cells as written: blank rows stay, short rows not padded | as `teds` |
| Header section | none: header rows are not scored (policy §4) | none (S15-Q5 (b)); header cells are cells | as `teds` |
| Unit of cell text | tokens | characters | none: content emptied |
| Merged cells | the three forms of policy §4.1 accepted | spans only: anchor-only and duplicated forms are differences | as `teds` |
| Footnote markers in cells | free (Q80); a referenced note inline in its cell accepted | free, closest of the cell's readings (S15-Q14), with the limit S15-Q16; a note inline is text (ADR 0039) | content emptied, so a marker changes no value (ADR 0039) |
| Typed list labels in cells | may be set apart (ADR 0022 A4) | text (ADR 0039) | content emptied |
| Divisor | node count, the root included | rows plus cells, the table excluded | as `teds` |
| Below 0 | clamped: `max(0, ...)` is part of its definition | clamped per table (S15-Q13); the official code does not clamp | as `teds` |
| Pairing | slice 1's, with the fitted form that scores highest | slice 1's; the pair is then read as written | as `teds` |
| Reference table without a partner | 0, counts in `max(p, q)` | 0, one sample | as `teds` |
| Output table without a partner | 0, counts in `max(p, q)`, so it lowers the value | not a sample; counted beside the mean | as `teds` |
| Mean | `sum / max(p, q)` per document, then over documents | over reference tables (ADR 0022 B1) | as `teds` |

### 6.3 `table_cell_f1` and `grits_con`, `grits_top`

| Point | `table_cell_f1` | `grits_con` | `grits_top` |
|---|---|---|---|
| Table as | canonical grid: blank rows and columns dropped, each cell at its anchor | grid as written: every row and column; a spanning cell's text at every position it covers | as `grits_con`, boxes in place of text |
| Alignment | positions compared after fitting; a row dropped in the middle moves every row below | rows and columns aligned as sequences; skipping is free | as `grits_con` |
| Unit | tokens, exact match in some open reading | characters, partial credit `2m / (n1 + n2)` | boxes: intersection over the enclosing box |
| Empty cells | not units | two empty cells score 1 and their positions count | positions count |
| Header section | none; header rows are cells | none; header cells are cells | as `grits_con` |
| Merged cells | the three forms of policy §4.1 accepted | spans and the duplicated form are equal; anchor-only scores below 1 (ADR 0022 A2) | any form without spans scores below 1 |
| Footnote markers in cells | free (Q80); a referenced note inline accepted | free, closest reading (S15-Q14), with the limit S15-Q16 | text plays no part |
| Typed list labels in cells | may be set apart (ADR 0022 A4) | text (ADR 0040) | text plays no part |
| Reference table without a partner | its cells add to the reference count | F 0 (precision 1, recall 0) | as `grits_con` |
| Output table without a partner | its cells with content add to `wrong` | not a sample; counted beside the mean | as `grits_con` |
| Value recorded | precision, recall, F1 per document | F, precision, recall and upper bound per reference table | as `grits_con` |
| Mean | cells summed over a document's pairs; mean over documents | over reference tables (ADR 0022 B1) | as `grits_con` |

All six table metrics share one pairing of reference and output tables, computed once per
document (`tables.py`; S15-Q6 (a)).

## 7. What `ned` depends on

### 7.1 The allocation of body and furniture

`ned` sets aside the output text that the allocation of ADR 0028 reads as a header, footer or
footnote (S15-Q3 (a)). Its output text holds exactly the tokens that `text_f1` counts for the
body, each where the output has it (ADR 0038 §3). `ned` reads the allocation that `text_f1`,
`region_recall` and `footnote_recall` share, computed once per attempt; the allocator records
where its decisions stand in the output, and no decision reads that record (ADR 0038 §3). A test
holds the tokens of `ned`'s output text equal to those `text_f1` counts on every output of the
agreed scorer fixtures without a table cell (ADR 0038 §3).

So `ned` depends on the allocation and on its recorded limits, as `text_f1` does (S15-Q3; ADR
0038 §6):

- **L1 to L18** (ADR 0028 §8 and §8.1): shapes in which a faithful output, a tree's own
  rendering in an accepted form, scores below the policy's value, or in which a loss is hidden.
  Each has its smallest example and a scope. X3 and the decided limits X1, X2, X6 and X7 are
  listed with them.
- They were accepted as the limits of slice 1 at the S1 review (Q110). Counts per limit on real
  documents are taken in S2, or on a sample of real DOCX files before it (Q131 (b)). No corpus
  tree is inside any of them (`docs/checkpoints/S1.md`, Q110).
- The widest is L16: any document whose text holds a superscript digit or a marker-shaped link
  and which has a header, footer or footnote. A real document with "m²" and a page header is
  inside it (`docs/checkpoints/S1.md` §8c).
- `ned` adds one choice of its own on top: which copies of a repeated header line are neutral
  (S15-Q12, section 8).

OmniDocBench's evaluator reaches the same effect by another route: it matches headers, footers,
page numbers and page footnotes first and discards the prediction lines that match them
(S15-Q3).

### 7.2 Tables are left out on both sides

- **The reference text** holds no table text (S15-Q2 (a)).
- **The output text** leaves out every output table, paired with a reference table or not
  (S15-Q11, applied as built and deferred). OmniDocBench's evaluator does the same: predicted
  tables stay out of its text pool (S15-Q11).
- So a paragraph an engine writes inside a table is missing from the output text, and a layout
  table costs nothing (ADR 0038 §6). With the reference text "Alpha beta.":

  | Output | `ned` |
  |---|---|
  | "Alpha beta." written as a one-cell table | 1.0 |
  | "Alpha beta.", the reference table, and a layout table holding "7" | 0 |

### 7.3 An output that writes tables as plain text

Such an output writes each table's text as body text. The reference text holds no table text, so
every character of a flattened table is an insertion, and `ned` rises with the share of a
document that is table (S15-Q8). The other metrics see the same output differently:

- `text_f1` counts table cells as body, so the flattened text matches (`raw-text` is bound to
  `text_f1` ≥ 0.9, SPEC §3.7).
- The output has no table, so every reference table is without a partner: `teds`, `teds_s`,
  `grits_con` and `grits_top` score 0 on every table (`raw-text` is bound to ≤ 0.01, S15-Q8).

Measured on the 2,400 outputs of a run of the slice-1 run spec, scored outside the registry and
not the golden run's records (ADR 0038 §5): the `raw-text` baseline has a mean `ned` of 0.0938,
0.2499 on the 150 documents with tables and 0.0001 on the 250 without. For this reason
`raw-text` has no bound on `ned`; its value is reported. The maintainer kept it without a
bound at the checkpoint, on 2026-12-07, with these values (S15-Q8).

## 8. Stated limits

Questions deferred or open in this slice, with what is built today:

| Question | State | What is built today |
|---|---|---|
| S15-Q9 (Q77): a reference table that holds only footnote references, written by an engine with the notes inline | deferred 2026-12-04; no corpus tree holds such a table, so no score of any run changes | Such a table has no units and no tokens, so it is never paired (S15-Q9); it is not a table of the reference's table view (`reference.py`). An output that writes its notes inline as a table has an output table without a partner: `table_cell_f1` counts its cells as wrong and `teds_policy` counts it in `q` (S15-Q9, "today"); the field-standard table metrics count it beside the mean (S15-Q6 (a)). The two reviewer cases stay on the not-met list. When taken up, the recommendation is A1 with B1 |
| S15-Q11: `ned` and output text inside a table without a partner | applied as built and deferred; no slice-1 output has more tables than its ground truth | Every output table is left out of `ned`'s output text (section 7.2) |
| S15-Q12: which copies of a header line are neutral in `ned` when the allocation makes some of them neutral | deferred; occurs in no output of the slice-1 run and no agreed fixture | The last copies in output order are neutral, so the earliest are counted. Example (ADR 0038 §6): 14/39 as built, 23/39 the other way |
| S15-Q16: a cell with more than three marker-shaped elements, in `teds`, `teds_s` and `grits_con` | deferred; no corpus cell has the shape; about 8% of the hostile generated trees with footnotes in the property tests do | Up to three elements: every subset is set apart in turn, at most 8 readings. More than three: two readings, all kept and all set apart. A cell that mixes markers with marker-shaped content can then be read in neither: the reference rendering of a cell holding two references, a link whose text is "1" and a superscript "²" (reference text "1²") scores 0.9375 on `teds` |
| S15-Q15: a published size limit for `teds`, `teds_s`, `grits_con` and `grits_top` | decided 2026-12-07: (a), the existing limit of 4,000,000 pairs, with a fixed value; built (output limits version 2) | A pair of different tables past the limit makes its attempt `unscorable`; the same table scores 1 at any size. No pair of the run is near the limit (the largest is 189 by 189 positions). For real documents the limit is about 2,000 nodes or positions on each side: a table of 280 rows and 6 columns has 1,961 nodes (`docs/adapter-contract.md`; ADR 0039, ADR 0040) |
| S15-Q22: an output table in a document whose ground truth has no table that holds text | deferred 2026-12-05; no output of the slice-1 run writes one | Not counted among the output tables without a partner: the table metrics do not apply to the document, so its record holds no value and no count. `text_f1` charges the table's text as extra tokens; `ned` leaves it out (S15-Q11) |
| S15-Q21: which copies of a merged-cell value `ned` sets aside when a table is written as paragraphs | deferred 2026-12-05; the one run attempt it touches has the same value under the alternative | The first occurrences in output order are the body's own and the next are set aside. Where the flattened table stands before body text with the same word, a word of that text is set aside (32/57 in the reviewer's case, 23/56 the other way; ADR 0038 §6) |
| S15-Q17: a footnote's text written inline in a table cell, in `teds`, `teds_s` and `grits_con` | applied as built 2026-12-05 | Charged as text: policy §2 accepts the placement and the docularity table metrics read it apart, but the field-standard family tolerates only the marker (S15-Q14). `Nord (Geschätzt.)` against `Nord` gives its table 191/204 on `teds` |
| S15-Q18: a row span written past its row group, in `teds` and `teds_s` | applied as built 2026-12-05 | Read as a browser lays it out: the span is cut at the end of the row group, where the official code reads the written attribute (ADR 0039, "Limits") |
| S15-Q19: the order of tables | stated 2026-12-05 | No metric scores it. Every table metric pairs reference and output tables by content, `text_f1` compares tokens as a multiset, and `ned` leaves tables out, so a table written in another place costs nothing |
| S15-Q20: `grits_top` and `teds_s` depend on cell text through the pairing | stated 2026-12-05 | Tables are paired by content, and a pair with nothing in common is not made (ADR 0022 B3). A table of the right structure that shares no cell and no token with its reference table stays without a partner, and the reference table scores 0 on every table metric. "Text plays no part" holds once a pair is made |

Other limits stated in the decision records:

- **`teds`, `teds_s`:** a nested table and spans read as laid out (section 5.4; ADR 0039,
  "Limits"). Neither occurs in the frozen slice-1 run.
- **`grits_con`, `grits_top`:** a row span past its row group, overlapping spans and a nested
  table are read as a browser draws them, not as the official code does (section 5.4; ADR 0040).
  No output of the frozen slice-1 run has a span or a nested table; 42 of its output tables, all
  from one engine, have a short row, read as empty cells (ADR 0040, "Validation").
- **`ned`:** a marker element that the allocation counts in a word cut on a reading (O3) is
  written after the piece it is given to; no output of the slice-1 run has one. The distance
  needs one integer of the shorter text's length per character the two texts share: about a
  megabyte for a document's alphabet, much more for texts of thousands of distinct characters
  (ADR 0038 §6).
