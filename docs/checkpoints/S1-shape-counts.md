# Shape counts in the slice-1 run: Q79, Q80, Q81, Q84, Q86 and Q115

- **For:** section 8b of `docs/checkpoints/S1.md`. Six scorer questions were kept as they are on 2026-12-03, "reviewed against the slice-1 run"; these are the counts for that review.
- **Run:** the second S1 run, `20261204T044916Z-bdd49e9e`: 2,400 attempts, all `ok` (400 documents × 6 engines, one repetition). Its outputs equal those of the frozen run, hash for hash.
- **Corpus:** `corpus/corpus.json`, 400 ground-truth trees.
- **Measured:** 2026-12-04, by a read-only script. Nothing was scored again. Metric values come from the run's `scores.jsonl`.
- **Engines:** markitdown, docling, tika and xberg. The two baselines, `empty` and `raw-text`, are the last two rows of every table.

## How it was measured

- **Outputs.** Every output is read through the harness: `load_run`, then `scoring.run.read_output`, which checks each output against the hash in its attempt record.
- **The reader.** Every output is then read with the harness's own reader:
  - `project_markdown` gives the headings, the tables and the text pieces;
  - `parse_markdown` and `extract_segments` give the parsed tree and its segments;
  - the scorers' own `tables.align` pairs and fits the tables;
  - `tables.accepts` and `UnitText.spells` decide whether a cell or a heading is accepted.
- **Ground truth.** It is read through `scoring.run.load_trees` and `reference.build_reference`.
- **Blocks.** A *block* is an output block in the sense of ADR 0028 O1: a stretch of text that no block boundary interrupts, except `br`.
  - Its tokens are read with every marker-shaped element and every typed list label set apart.
  - Each block is tagged with the element it stands in: a heading, a table cell, a list item, or other.
- **Tokens.** Tokens are made by `normalize_text` and then `tokenize`, as the scorers make them.
- **Controls.** `controls.py` takes real outputs of the run and edits them so that each shape appears. Each detector fires on its edited outputs, and unedited outputs show no shape. All 18 controls pass (`controls.txt`).
  - Q79: an inline note in brackets, an inline note at its reference, a note elsewhere in its paragraph, the MultiMarkdown form `[^text]`, and a heading with its note in brackets.
  - Q80: a marker added to a heading and to a cell that have no reference.
  - Q81: an anchor value changed to a wrong one.
  - Q84: a stray paragraph that repeats a merged value, after xberg's table and after docling's table.
  - Q86: the question's own example.
  - Q115: lines in paragraphs, in list items, in cells and after a `<br>`.

### The scripts

The counts were made by scripts written for this one measurement (about 1,400 lines) and run
from a scratch directory. They are not in the repository: they were not written to its lint and
type rules. A second run gave the same results byte for byte. The method is stated with each
question below, closely enough to build the detectors again.

## Preconditions in the ground truth

| Precondition | Count |
|---|---|
| Documents with footnotes | 100 (1,294 footnotes, 1,470 note paragraphs) |
| References in paragraphs | 1,078, in 100 documents |
| References in list items | 104, in 54 documents |
| References in headings | 66, in 48 documents |
| References in table cells | 46, in 30 documents |
| Headings with text in the documents with footnotes | 66 with a reference, 1,466 without |
| Cells with text or a reference in the documents with footnotes | 46 with a reference, 5,230 without |
| Merged cells (more than one grid position) with text | 522, in 96 documents (486 distinct values per document) |
| Links into the document (`href="#…"`) | 0 (all 2,744 links point outside the document) |
| Documents with a list | 130 (10,166 list items, not counting lists inside cells) |

---

## Q79. A note written inline, but in parentheses or away from its reference

**The shape.** A footnote's text appears inside the unit that refers to it (a heading, a cell, a paragraph or a list item), but not exactly at the reference. Either it stands in brackets at the reference, or it stands somewhere else in the unit. The scorers accept an inline note only as its exact text at the reference.

**The test.** Each paragraph of each footnote (1,470 in all) is taken as a token sequence `N`. Every occurrence of `N` in every output block is classified by the rules below, in this order. A caret that starts a token is removed first, so the MultiMarkdown form `[^text]` is found too.

1. **The block holds other text.** Take the referring unit's last ≤4 tokens before the reference and its first ≤4 tokens after it.
   - **Inline at the reference:** the tokens before end exactly where `N` starts, and the tokens after start exactly where `N` ends.
   - **Inline in brackets at the reference:** the same, with `(` or `[` (optionally followed by `^`) before `N`, and `)` or `]` after it.
   - **Inline elsewhere in the referring unit:** the tokens before or after the reference occur somewhere in the block, but not next to `N`.
2. **A block of its own.** None of the cases in rule 1 applies, and one of the following holds:
   - the block is `N` exactly;
   - the block is a contiguous part of the note's whole text;
   - at least 90% of the block's tokens (counted as a multiset) are the note's own. This lets in xberg's blocks that hold a whole note of several paragraphs with stray `*` characters.

   Such a block is then placed by the nearest earlier block that is not itself a note paragraph:
   - **directly after the text before its reference**, if that block ends with the reference's preceding tokens;
   - **elsewhere**, otherwise.
3. **Anything else:** inline, in a block whose other text is not the referring unit's.

The shape is rule 1's "in brackets" or "elsewhere".

| Engine | Note paragraphs | Own block, elsewhere | Own block, directly after the text before its reference | Inline at the reference | Inline in brackets | Inline elsewhere in the unit | Inline, other text | Not found whole | Outputs with the shape (of 100) |
|---|---|---|---|---|---|---|---|---|---|
| markitdown | 1,470 | 1,462 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| docling | 1,470 | 0 | 0 | 0 | 0 | 0 | 0 | 1,470 | 0 |
| tika | 1,470 | 92 | 1,328 | 0 | 0 | 0 | 0 | 50 | 0 |
| xberg | 1,470 | 1,351 | 7 | 0 | 0 | 0 | 0 | 112 | 0 |
| empty | 1,470 | 0 | 0 | 0 | 0 | 0 | 0 | 1,470 | 0 |
| raw-text | 1,470 | 1,462 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |

No note paragraph was found more than once in any output, so every row adds up to 1,470.

**Examples of the shape.** There are none: no engine writes a note inside the unit that refers to it, whether at the reference or anywhere else.

**Context: what "directly after" means.** This is not the shape.

- **tika.** tika writes each note as a paragraph of its own, at the point where the reference stands. Counted per footnote by its first paragraph, that is 1,010 of the 1,078 references in paragraphs, 98 of 104 in list items, 66 of 66 in headings, and 2 of 46 in table cells. The scorers read such a paragraph as a block of its own. Two cases:
  - When the reference stands in the middle of a paragraph, tika splits the paragraph around the note. In `footnotes-003-python-docx` the output reads: ``läuft inzwischen ohne Fehler durch.↵↵&#32;Übersetzung der Redaktion.↵↵&#32;Kritisch ist nur noch …``
  - When the reference stands after a heading, the note follows the heading. In `mixed-long-004-python-docx` the output reads: `### 2.1.1.1 Eskalation↵↵&#32;Nach Auskunft von Malte Lindqvist …`
- **tika with references in table cells.** I looked at two documents by hand, `mixed-long-000` and `-004`. In both, tika's table is interrupted, and the note and the rest of the row follow as paragraphs.
- **markitdown, xberg and raw-text.** Their 8, 7 and 8 occurrences "directly after" fall together by position only. Checked by hand in `mixed-long-017`: the list of notes begins right after the last body paragraph, and that paragraph ends with the reference.

**What it means for the score.** Nothing: there is no output with the shape.

**Where the detection is approximate.** A note is found only as its exact token sequence.

- **Notes not found whole.** These were docling's 1,470 (docling writes no notes), tika's 50 and xberg's 112.
  - Their cause, seen by hand: tika splits a note at stray emphasis markers; xberg leaves literal `\<u\>` tags and stray `*` in the note's first paragraph.
- **The bound** (`q79_bound.py`). For each of these paragraphs, the script searched for its first five and its last five tokens.
  - docling: 1,466 have no fragment anywhere. The other 6 fragments are body sentences that happen to share five tokens, such as `… example . org .`, checked by hand.
  - tika: 46 fragments stand in blocks of their own; 4 paragraphs have no fragment.
  - xberg: 106 fragments stand in blocks of their own, and 4 paragraphs have no fragment. The 2 remaining xberg fragments are also own blocks, checked by hand. They were flagged only because the "token after the reference" is a single `.`.
  - So no note that was missed stands inline.
- **What the test could still miss.** An inline note so altered that neither its first nor its last five tokens survive.

---

## Q80. Markers on headings and cells that have no reference

**The shape.** In a document with footnotes, an output heading or cell carries a marker-shaped element (as `html_dom` defines it), and its ground-truth counterpart holds no reference. The unit is accepted only because the element is set apart as a marker.

The question also names two related cases:
- a marker moved to a neighbouring cell;
- a covered cell of a merged area that holds a marker-only "value".

**The test.** In each of the 100 documents with footnotes:

- **Headings.** For every output heading that holds a marker-shaped element, the script finds the ground-truth headings it `spells`. This is heading_f1's exact comparison, with every reading open.
  - If one of those headings holds a reference, the marker stands on a referenced heading.
  - If none holds a reference, the script checks the reading with every element kept. If that reading equals the ground-truth text, the element is content. If it does not, the heading shows the shape.
- **Cells.** Tables are paired and fitted with the scorers' `align`. For every output cell that holds a marker-shaped element, the script takes the ground-truth cell that owns its position.
  - If that cell holds a reference, the marker stands on a referenced cell.
  - Otherwise, if `accepts` holds, the cell shows the shape, unless the reading with every element kept is already the cell's text. The shape has three subtypes: a neighbour holds a reference; the position is a covered position of a merged area; or neither.
  - Otherwise the cell is not accepted in any reading.

| Engine | Headings with a marker-shaped element | On a heading with a reference | Shape | Match no heading | Cells with a marker-shaped element | On a cell with a reference | Shape (any subtype) | Not accepted in any reading | Outputs with the shape (of 100) |
|---|---|---|---|---|---|---|---|---|---|
| markitdown | 62 | 61 | 0 | 1 | 46 | 42 | 0 | 4 | 0 |
| docling | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| tika | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| xberg | 66 | 66 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| empty | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| raw-text | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**The five units that were not matched**, checked by hand. Each carries its marker on a unit whose ground truth does hold a reference:

- **Four markitdown cells:** `21/06/2027[[4]]` in `mixed-long-000` (both producers) and `täglich 8–10 Uhr[[4]]` in `mixed-long-008` (both). The ground-truth cells with these texts hold fn-4. The scorers' pairing places these output cells at other positions of the ground-truth grid, because markitdown's rows are shifted.
- **One markitdown heading:** `# 2 [**Systemarchitektur**[[6]](#footnote-7)](http://example.com/…)` in `mixed-long-004-libreoffice`. Its ground truth is "2 Systemarchitektur" with fn-6. The outer link stays literal text, so the heading matches nothing.

No engine writes a marker-shaped element in a document without footnotes (Q86's table). So the shape cannot arise there either.

**Examples of the shape.** There are none.

**What it means for the score.** Nothing in this run.

**Where the detection is approximate.** Nowhere for headings, given heading_f1's own comparison. For cells it is exact given the scorers' pairing. A cell that the pairing puts elsewhere is counted as "not accepted"; there are 4 such cells, all checked above.

---

## Q81. A wrong value in a merged area written anchor-only

**The shape.** For a merged cell of the ground truth, the output writes the area anchor-only: a value at the anchor position, and every other position of the area empty. The anchor's value is not the cell's value.

**The test.** Tables are paired and fitted with the scorers' `align`, so the ground-truth grid and the output grid share coordinates. For every ground-truth cell that spans more than one position and has text, the output's cells over its positions are classified:

- **spans:** the output's anchor cell has the same spans;
- **anchor-only:** the anchor is a 1×1 cell with content, and every other position is a 1×1 cell without content, as the scorers use the word "content";
- **duplicated:** every position holds the anchor's text;
- **other text:** the covered cells hold other text;
- **whole area empty;**
- **outside:** the area's positions lie outside the output grid;
- **not paired:** the table has no partner.

The value counts as accepted if `accepts(ground-truth cell, output anchor)` holds. The shape is anchor-only with a value that is not accepted.

Each cell of the table reads "value accepted / value not accepted".

| Engine | Spans | Anchor-only | Duplicated | Covered cells hold other text | Whole area empty | Positions outside the output grid | Table not paired | Outputs with the shape (of 96) |
|---|---|---|---|---|---|---|---|---|
| markitdown | 0 / 0 | 314 / **2** | 0 / 0 | 174 / 4 | 0 / 28 | 0 / 0 | 0 / 0 | **2** |
| docling | 0 / 0 | 0 / 0 | 522 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 |
| tika | 0 / 0 | 454 / **4** | 0 / 0 | 46 / 0 | 0 / 14 | 0 / 4 | 0 / 0 | **2** |
| xberg | 0 / 0 | 522 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 |
| empty | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 522 | 0 |
| raw-text | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 522 | 0 |

No engine writes the HTML span form, so the run never shows the comparison Q81 is about: a wrong value costing more anchor-only than with spans.

**The six areas that show the shape, and their scores** (whole-document values from `scores.jsonl`):

| Engine | Document | Ground-truth value → output anchor | teds_policy | table_cell_f1 |
|---|---|---|---|---|
| markitdown | tables-merged-006-python-docx | Informatik → Erdkunde | 0.9361 | 0.9123 |
| markitdown | tables-merged-006-libreoffice | Informatik → Erdkunde | 0.9361 | 0.9123 |
| tika | mixed-long-000-python-docx | Event → Led by; Led by → Fee | 0.9613 | 0.9669 |
| tika | mixed-long-000-libreoffice | Event → Led by; Led by → Fee | 0.9613 | 0.9669 |

How much of each value comes from the shape cannot be read off without scoring again.

**Examples:**

- **markitdown, `tables-merged-006-python-docx`:** `| 12:05–12:50 | Chemie | Erdkunde |↵| 12:50–13:35 | Informatik | Erdkunde |↵| 13:35–14:20 |  |  |  |`. In the ground truth, "Informatik" stands in the third column and spans two rows. markitdown writes the row without the position covered from the row above, so its cells move one column left. "Erdkunde" lands on that area's anchor, with the cell below it empty.
- **markitdown, `tables-merged-006-libreoffice`:** the same table, written the same way.
- **tika, `mixed-long-000-python-docx`:** `|Month|When|Event|Led by|Fee|↵|---|---|---|---|---|↵||Date|Time||||`. In the ground truth, "When" spans two columns, and "Event", "Led by" and "Fee" each span two rows. tika's first row has one cell for "When", so "Led by" and "Fee" land on the anchors of "Event" and "Led by".
- **tika, `mixed-long-000-libreoffice`:** the same.

**Where the detection is approximate.** The detection is exact given the scorers' pairing and fitting. My hand check of all six hits:

- They come from rows whose cells are shifted against the ground truth's columns.
- None comes from a wrong value written into an area that is otherwise in place.

The test cannot tell these two causes apart on its own.

---

## Q84. A copy of a merged cell's value outside its table

**The shape.** The output holds a surplus copy of a merged cell's value outside the table, for example a stray paragraph. text_f1 absorbs such a copy, because it counts tokens wherever they stand.

**The test.** Take every ground-truth cell with text that spans k > 1 positions, and call its value `V`, as tokens. Equal values in one document are taken together.

- **Counting copies.** Copies of `V` are counted without overlap, inside single units only:
  - in the ground truth's table cells (`gt_in`), and in its units outside tables (`gt_out`): paragraphs, headings, list items, and the paragraphs of footnotes, headers and footers;
  - in the output's blocks inside table cells (`out_in`), and outside them (`out_out`).
- **The shape** needs both of the following:
  - `out_out > gt_out`: there are more copies outside tables than the ground truth has there;
  - `out_in + out_out > gt_in + gt_out`: a surplus copy exists, which is what text_f1 may absorb.
- **A stricter variant** counts only blocks that consist of `V` alone, the stray-paragraph form.

| Engine | Merged values (in 96 documents) | Values with any surplus copy | Values with more copies outside tables than the ground truth | Shape | Shape (stray paragraph only) | Outputs with the shape (of 96) |
|---|---|---|---|---|---|---|
| markitdown | 486 | 0 | 0 | 0 | 0 | 0 |
| docling | 486 | 484 | 0 | 0 | 0 | 0 |
| tika | 486 | 0 | 4 | 0 | 0 | 0 |
| xberg | 486 | 0 | 0 | 0 | 0 | 0 |
| empty | 486 | 0 | 0 | 0 | 0 | 0 |
| raw-text | 486 | 0 | 486 | 0 | 0 | 0 |

- **docling.** It writes merged values in the duplicated form. Its surplus copies all stand inside tables.
- **tika.** Its 4 values outside tables are `-` in `mixed-long-004` and `done` in `mixed-long-022`, in both producers. In each case there is one copy more outside the table and one fewer inside it, so there is no surplus. I checked `mixed-long-022` by hand: tika interrupts the table at a note, and the rest of the row (`Rhys Lambert`, `16 March 2025`, `done`) follows as paragraphs.
- **raw-text.** It writes no tables at all, and no surplus copy.

**Examples of the shape.** There are none.

**What it means for the score.** Nothing in this run.

**Where the detection is approximate.**

- **What it can miss:**
  - a copy split across two blocks;
  - a stray copy offset by a copy missing elsewhere. Such a copy is not surplus and is not absorbed either.
- **What it could wrongly include:** a value that also stands in a paragraph the engine duplicated. That did not happen, because there are no hits.
- **The control.** A stray paragraph appended after xberg's table and after docling's table is detected in both forms (`controls.py`).

---

## Q86. Which reading a nested marker-only word gets when none is faithful

**The shape.** An output word contains a marker-shaped element nested inside another, for example `<a href="#c">9-<sup>1</sup></a>`, in a document with footnotes. The question of which reading to choose arises only for such a word.

**The test.** Every output word is checked, using the scorers' own grouping of segments into whitespace-delimited words. A word shows the shape if one of its segments has a non-empty `Segment.outer`, which means the element stands inside another.

| Engine | Documents with footnotes | Words with a marker-shaped element (documents with footnotes) | The same, in other documents | Words with a nested element | Outputs with the shape (of 100) |
|---|---|---|---|---|---|
| markitdown | 100 | 2,536 | 0 | 0 | 0 |
| docling | 100 | 0 | 0 | 0 | 0 |
| tika | 100 | 0 | 0 | 0 | 0 |
| xberg | 100 | 2,460 | 0 | 0 | 0 |
| empty | 100 | 0 | 0 | 0 | 0 |
| raw-text | 100 | 0 | 0 | 0 | 0 |

**Which syntaxes the engines use** (counted on the raw Markdown):

- markitdown writes markers as `[[n]](#footnote-n)` and back-links as `[↑](#footnote-ref-n)`.
- xberg writes `[^n]`.
- No output contains `<sup>`, Unicode superscript digits, `^[`, or a MultiMarkdown inline note.
- The ground truth has no link into the document. So no faithful output would hold a nested element either.

**Examples of the shape.** There are none.

**What it means for the score.** Nothing in this run.

**Where the detection is approximate.** Nowhere: the test reads the harness's own segment structure. The control (the question's own example) is detected.

---

## Q115. A list written as paragraphs with typed labels

**The shape.** An engine writes list items as plain paragraphs that begin with a typed bullet or number, such as `· item` or `1\. item`. ADR 0022 A4 makes such labels free only at the start of a list item or of a line in a cell, so here they count as text.

**The test.** This follows ADR 0030's recipe.

1. Take every `p` element of the parsed output that is not inside a list item, a table cell or a heading.
2. Split it into lines at `br` and at other block boundaries.
3. A line shows a label when its first word meets three conditions. The words are grouped by the scorers' own rules.
   - The word is running text only.
   - Its normalized form passes `labels.is_label`.
   - Another word follows it on the same line.
4. The rest of the line is then tied to a ground-truth list item of the same document, trying three ways in turn:
   - exactly;
   - by its first six tokens;
   - by a Dice coefficient of at least 0.8 between the token multisets (`q115_detail.py`).

   The lines left over were checked by hand.

| Engine | Documents with lists | List items in the ground truth | Label-led paragraph lines | Rest equals a list item | First six tokens equal | Tied by token overlap | Not tied | Outputs with the shape (of 130) | Label-led lines in documents without lists |
|---|---|---|---|---|---|---|---|---|---|
| markitdown | 130 | 10,166 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| docling | 130 | 10,166 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| tika | 130 | 10,166 | 10,168 | 9,864 | 50 | 144 | 110 | **130** | 0 |
| xberg | 130 | 10,166 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| empty | 130 | 10,166 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| raw-text | 130 | 10,166 | 592 | 0 | 0 | 0 | 592 | 0 | 1,530 |

**tika's 110 lines that are not tied**, checked by hand (listed in `q115_detail.txt`):

- **108 are list items** that hold stray emphasis characters, which push their overlap below 0.8. An example is `· Ausfallzeit höchstens vier Stunden pro** Monat**`.
- **2 are not list items.** They are `d. h. wir können früher starten. …` in `footnotes-003`, in both producers. tika splits a paragraph at a note, and the rest of the paragraph happens to begin with the label-shaped `d.`.

So tika writes 10,166 label-led lines that are list items, and the ground truth has 10,166 list items. The two counts are equal, but the script does not check that the lines and the items pair one to one.

- **Label shapes** among tika's 10,168 lines:
  - `·`: 5,768 lines;
  - `1\.` to `9\.`: 3,846 lines;
  - two-digit numbers `10\.` and up: 552 lines;
  - `d.`: 2 lines.
- **raw-text** writes list items without any label. Its lines are not list items; I checked a sample of them by hand:
  - headings with their typed numbers, such as `1.1 Your first day`, which is how the ground truth's heading text reads;
  - quantities such as `4.3 kg` and `100.10 EUR`.

**Examples (tika):**

- `nested-lists-002-python-docx`: `1\. Breaks [are](mailto:office@example.net) deducted automatically according to the house rules.↵↵2\. Notifications are sent by email.`
- `footnotes-000-libreoffice`: `· Herzliche Grüße aus Tübingen an alle, die diesmal nicht dabei sein konnten.↵↵· Übrig gebliebene Reste halten sich im Kühlschrank etwa zwei Tage.`
- `mixed-long-017-libreoffice`: `15\. Stimmen Sie den Termin mit dem Lagerteam ab.↵↵16\. Speichern Sie die Änderungen und schließen Sie das Fenster.`

**What it means for the score.** These figures are for tika's 130 outputs with the shape, from `scores.jsonl`.

- **text_f1:** median 0.9834, minimum 0.8653, maximum 0.9990. Precision median 0.9674.
- **The label tokens.** The labels on the 10,166 list-item lines are 14,564 tokens. The 10,058 lines tied by the script account for 14,420 of those, out of 443,446 output tokens in these outputs, or 3.3%.
- **The extra tokens.** These outputs have 20,054 extra tokens in text_f1. The labels are at most 14,564 of them. A label token such as `1` or `.` can also match a reference token that the body text left over, so the exact share cannot be read off without scoring again.

**Where the detection is approximate.**

- **Finding the lines** is exact, given the reader and `is_label`.
- **Tying a line to a list item** is approximate: exact match, the six-token prefix, and Dice ≥ 0.8. All 110 lines left over were checked by hand.
- **A list item whose own text begins with a label-shaped word** would be counted as labelled. This cannot be told apart from the output alone.

---

## What the run says about "kept as today"

**The shape occurs:**

- **Q115.** tika writes list items as paragraphs with typed labels (`·`, `n\.`) in all 130 documents with lists: 10,166 such lines, against 10,166 list items in the ground truth. No other engine does. Under the rule kept today these labels count as text: 14,564 label tokens in tika's outputs, and at most that many of its 20,054 extra tokens in text_f1.
- **Q81.** The test fires on 6 merged areas in 4 outputs: markitdown in `tables-merged-006` and tika in `mixed-long-000`, each in both producers. By hand, all six come from rows shifted against the ground truth's columns, not from a wrong value in an area that is otherwise in place. No engine writes the HTML span form, so the cost difference between the forms, which is the question itself, never arises in this run.

**The shape never occurs:**

- **Q79.** No engine writes a note inside the unit that refers to it, in brackets or otherwise. The precondition holds in 100 documents, with 1,294 references. Related, but not the shape: tika writes each note as a block of its own at the point of its reference. That splits paragraphs, follows headings, and in the table cases looked at, interrupts the table.
- **Q80.** All 128 headings and 46 cells that carry a marker-shaped element stand on a ground-truth unit with a reference. The 5 units the scorers did not match are of that kind too. There are 1,466 headings and 5,230 cells without a reference in the 100 documents with footnotes.
- **Q84.** No surplus copy of any of the 486 merged values stands outside a table.
- **Q86.** No output contains a nested marker-shaped element. The ground truth has no link into the document.

**Detections that are approximate:**

- **Q79:** notes are matched by exact token sequence. The notes not found whole were bounded by fragments, and none stands inline.
- **Q115:** lines are tied to list items by prefix and overlap, and 110 lines were checked by hand.
- **Q84:** copies are counted within single blocks, and the test has a positive control.
- **Q81 and the cells of Q80:** exact given the scorers' own table pairing. Q81's six hits were characterised by hand.

Q86 and the headings of Q80 are exact.
