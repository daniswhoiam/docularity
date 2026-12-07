# 0040 — GriTS-Con and GriTS-Top as the official code computes them

- **Status:** accepted (S1.5 WP4, 2026-12-05); the metrics are registered (WP6), each scored
  per reference table with one F value per table in the score record. The orchestrator decided
  the open points on 2026-12-05, S15-Q14 (footnote markers in cells) is built, S15-Q16 is
  deferred; S15-Q15 (a size limit) was decided by the maintainer on 2026-12-07 and is built
  (section "Decisions and what is open")
- **Date:** 2026-12-05
- **Builds on:** ADR 0022 (B1, B2, B3), ADR 0037; questions S15-Q2, S15-Q5, S15-Q6, S15-Q10,
  S15-Q14 and S15-Q15 of `docs/slices/s1.5-questions.md`
- **Code:** `src/docularity/scoring/grits.py` (the engine), `src/docularity/scoring/grits_tables.py`
  (the reading of a document's tables), `src/docularity/scoring/metrics/grits_con.py` and
  `grits_top.py` (version 1.0.0 each); the readings of an output cell come from
  `src/docularity/scoring/cell_readings.py`, shared with `teds` (ADR 0039)

## Context

Slice S1.5 adds the field's table metrics beside docularity's own (`docs/slices/s1.5.md`, WP4).
GriTS (Smock, Pesala and Abraham, "GriTS: Grid table similarity metric for table structure
recognition", arXiv 2203.12555) compares two tables as matrices of grid cells. The paper leaves
the text similarity's normalization, the cost of a gap, the similarity of two empty cells and
the tie-breaking of the alignment open (`s1.5.md` §9). S15-Q10 decided (a): docularity computes
what the official code computes and states every difference from the paper. S15-Q5 (b) and
S15-Q6 (a) decided how a document's tables are read and paired.

## What was read

- **The paper**, arXiv 2203.12555 v1 (2022-03-23) and v3 (2023-05-23), section 3 (in v3:
  3.1 2D-LCS, 3.2 2D-MSS, 3.3 GriTS, 3.4 the factored algorithm, 3.5 the approximation bounds).
- **The official code**, github.com/microsoft/table-transformer at commit
  `16d124f616109746b7785f03085100f1f6247575` (MIT; the repository is archived), read on
  2026-12-05 under ADR 0037, fetched into a scratch directory and deleted after reading. Nothing
  was copied, ported or adapted; the structure of docularity's code is its own.
  - `src/grits.py` (SHA-256 `75c13031657252c251f5d0b483aca2601e229a06d46e60d0aa3c739418f543d7`):
    `compute_fscore` (lines 13-36), `initialize_DP` (39-55), `traceback` (58-83), `align_1d`
    (86-125), `align_2d_outer` (128-163), `factored_2dmss` (166-214), `lcs_similarity`
    (217-222), `iou` (225-236), `cells_to_grid` (239-258), `cells_to_relspan_grid` (261-285),
    `html_to_cells` (409-463), `grits_from_html` (466-497).
  - `src/eval.py` (SHA-256 `c806b289134315bbad876b51c3f577c0a84dd29d0102a2691d0d62531fcf6196`):
    `compute_metrics` (266-331) scores one table; `compute_metrics_summary` (394-423) averages
    each metric over tables with `np.mean`, unweighted (line 421 for all tables; 410 and 416
    for tables without and with spanning cells).
- **The official values** of WP1 (`tests/reference/official/`, merged on `s1.5` at `2ebbc4a`):
  52 table pairs and what `grits_from_html` returned for each, run in a container without
  network.

## Decision

Two layers, kept apart: an engine that computes exactly the official function of two grids,
and docularity's reading of a document's tables into such grids.

### Layer 1: the engine (`scoring/grits.py`)

- **Grids.** A table is a grid of positions; a spanning cell's value stands at every position
  it covers. GriTS-Con puts the cell's text there. GriTS-Top puts the cell's box relative to the
  position: `[min column − c, min row − r, max column + 1 − c, max row + 1 − r]`, so a cell
  without spans is `[0, 0, 1, 1]` (`cells_to_grid`, `cells_to_relspan_grid`).
- **Text similarity.** 1 when both texts are empty; otherwise `2m / (len1 + len2)` over
  characters, m the total size of the matching blocks of `difflib.SequenceMatcher(None,
  reference, output)` with its defaults, the reference first (`lcs_similarity`, called with the
  true cell first at `factored_2dmss` line 186). The standard library's matcher is used, so the
  values agree exactly. Its default "autojunk" makes it asymmetric: in an output of 200
  characters or more, a character occurring more than `len // 100 + 1` times cannot anchor a
  match.
- **Box similarity.** The area of the intersection over the area of the smallest box enclosing
  both, 0 when that area is 0 (`iou`, with PyMuPDF's `intersect` and `include_rect`). The
  arithmetic is a few lines of our own; no PyMuPDF.
- **Alignment.** The rows are aligned by an outer dynamic programme in which pairing reference
  row i with output row k is worth the best inner alignment of the two rows' entries, and
  skipping a row or an entry costs nothing; the columns the same way on the transposed grids
  (`factored_2dmss`, lines 194-200). Ties: pairing first, then skipping a reference line, then
  skipping an output line (`align_1d` lines 108-115, `align_2d_outer` lines 150-157); the
  boundary moves skip (`initialize_DP`); the alignment is read back from the last cell
  (`traceback`). The float additions are made in the official order.
- **Score.** The similarity summed over every aligned row pair crossed with every aligned column
  pair (lines 205-208). Precision is that sum over the output's positions, recall over the
  reference's, F their harmonic mean; precision is 1 where the output has no position, recall 1
  where the reference has none, F 0 where both are 0 (`compute_fscore`). The upper bound is the
  F of the smaller of the row and column alignment scores (lines 202-203).

### Where the official code differs from the paper

| Point | Paper (v3, section 3) | Official code | Docularity |
|---|---|---|---|
| GriTS-Con similarity | "normalized longest common subsequence" | `2m / (n1 + n2)`, m the matching blocks of `difflib` with autojunk; not symmetric | the code |
| GriTS-Top similarity | "IoU" | intersection over the enclosing box (a colspan against a rowspan: 1/4, not 1/3) | the code |
| The score | `2 Σ f / (|A| + |B|)` (eq. 6) | the harmonic mean of precision and recall, with conventions for no positions | the code; the same value wherever both grids have positions, rounding aside |
| Both grids empty | eq. 6 is 0/0 | F = 1 | the code |
| One grid empty | eq. 6 gives 0 | F = 0; precision 1 if the output is empty, recall 1 if the reference is | the code |
| Two empty cells | not stated | similarity 1 | the code |
| Cost of a gap | not stated | 0 | the code |
| Tie-breaking | not stated | as above | the code |
| Upper bound | "the lowest similarity determined when computing the optimal subsequences of rows and of columns" (3.5) | the F of `min(row score, column score)`; `compute_fscore` is called with the two counts in swapped order (line 203), which F does not depend on | the code, the call made the same way |
| Header cells | GriTS isolates structure recognition from functional analysis (3) | `th` and `td` are both cells; header information is read and not used | the same (S15-Q5 (b)) |
| Averaging | not stated | the unweighted mean over tables (`eval.py` 421) | per reference table (ADR 0022 B1); the mean is WP6's |

### Layer 2: docularity's reading (`scoring/grits_tables.py`)

- **Reference grid:** the ground truth's rows, cells and spans as the tree lays them out
  (`Table.grid()`), every row and column, empty ones included.
- **Output grid:** each table of the parsed output, pipe or HTML alike, laid out by slice 1's
  `output_layout`, that is as a browser draws it: a cell takes the first free column of its row,
  a row span reserves its columns in the rows below, row groups come header first and footer
  last, a span is cut at the end of its row group and where it would run into a position an
  earlier cell holds. The output's table view (`Candidate.tables`) holds these layouts, and the
  grid is read off them, each cell's text from the cell's own `UnitText`. Nothing is dropped or
  made canonical, and there is no policy tolerance but the one of S15-Q14 (below): a merged
  cell written without spans, or an empty header row, is a difference.
- **A position no cell covers** (a row written short) is an empty cell without spans: `""` and
  `[0, 0, 1, 1]`. This is ours: the official code's own data has no such position, and it fails
  on one (WP1: `ragged-row`, `rowspan-past-last-row`, `empty-row-middle` raise `ValueError`).
- **Cell text** is normalized as policy section 5 says, up to and including the collapsing of
  whitespace (`normalize_text`). Formatting is dropped. A line break or a block boundary inside a
  cell is a space (policy 4: "Line breaks inside a cell are treated as whitespace"); a ground-truth
  cell's paragraphs and list items are joined by spaces the same way. In an output every visible
  character counts, a typed list label included, with one exception (S15-Q14, below): in a
  document whose ground truth has footnotes, a marker-shaped element is free. An output cell
  carries the readings of its text (`cell_readings`, shared with `teds`), and the similarity
  of a pair of positions is the highest over them. In the reference a
  footnote reference adds nothing: the tree holds no text for it. (The official code joins a
  cell's text nodes with a space, `html_to_cells` line 456, so formatting inside a word changes
  its values; docularity drops formatting before comparing, as S15-Q5 (b) decided.)
- **The tables** are those of the table views: reference tables that hold text
  (`TableReference.tables`), output tables that hold text, nested ones included
  (`Candidate.tables`), in document order.
- **Pairing** is slice 1's (`compare_tables`), computed once and reused. It names for each
  reference table the output table it was paired with (`Alignment.partners`, added at
  registration; `teds` reads the same field).
- **`grits_top` depends on cell text through the pairing** (S15-Q20). It reads no text once
  two tables are paired, but tables are paired by content and a pair with nothing in common is
  not made (ADR 0022, B3): a table of the right structure that shares no cell and no token with
  its reference table stays without a partner, and the reference table scores 0.
- **A footnote's text written inline in a cell** is text and is charged in `grits_con`, as in
  `teds` (S15-Q17); only the marker is free (S15-Q14).
- **A reference table without a partner** is scored against an empty grid: F 0, precision 1,
  recall 0, bound 0, as the official code scores an empty prediction (WP1:
  `empty-prediction-table`). **An output table without a partner** is not a sample; it is
  counted, unless its cells hold nothing but marker-shaped elements in a document whose ground
  truth has footnotes: with markers free it holds no text. That is slice 1's rule, counted by
  the expression `teds` and `teds_policy` count with
  (`any(cell.text.content(markers_possible=...) for cell in grid.cells)`).
- **Applicability** is that of the other table metrics: the ground truth has a table cell with
  text.
- **The result** per metric and document is a `TableScores`: F, precision, recall and the upper
  bound per reference table in the reference's order, and the count of unpaired output tables.
  How it becomes the score record is WP6's.

## Decisions and what is open

The draft listed five open points; the orchestrator decided them on 2026-12-05.

**Kept as built, stated here as differences from the official code** (they are slice 1's
layout, and no output of the frozen slice-1 run has a span or a nested table):

- **A row span past the last row of its row group** is cut where the group ends, as a browser
  draws it. The official code extends the grid (and then fails on the uncovered positions);
  the WHATWG table model also extends it. Example: reference `A` spanning two rows beside
  `B` / `C`, output the same with `rowspan="3"`. Cut: 1.0 on both metrics. Extended, a third
  row `A` / `""`: GriTS-Con 4/5 (precision 4/6, recall 1); GriTS-Top 2/3 (the boxes of `A`
  score 2/3 at each of the two reference positions: precision (10/3)/6, recall (10/3)/4).
- **Overlapping spans in an output:** the earlier cell keeps the position and the later one is
  cut (slice 1). The official code lets the later cell overwrite. Example: `a`, `b`
  (rowspan 2) / `c` (colspan 2): here `c` covers (1, 0) only and (1, 1) holds `b`; in the
  official code (1, 1) holds `c`.
- **A nested table** is a table of its own, paired like any other, and its text is also part
  of the cell it stands in (slice 1). The official code reads the nested rows and cells into
  the outer grid.
- **The precision of a reference table without a partner** is 1, the official convention for
  an empty prediction; F is 0 either way.
- **A prediction the official code fails on:** an empty output has no table, so the reference
  table is a table without a partner (F 0); any other output is read by an HTML parser as a
  browser reads it, so WP1's `pred-not-well-formed-xml` (`New<br>York`) reads `New York` and
  scores 1.0. An uncovered position is an empty cell without spans (above).

**S15-Q15, a size limit: decided (a) by the maintainer on 2026-12-07, with a fixed value;
built.** The published pair limit `MAX_TABLE_NODE_PAIRS` (4,000,000; output limits version 2)
covers `grits_con` and `grits_top`. `grits_tables.score_tables` measures each pair before it
is compared, as the product of the two grids' positions, and refuses a pair past the limit:
the attempt is `unscorable`. A pair of the same shape whose similarity is 1 at every position
(`same_content`, `same_topology`) scores 1 on every value at any size, which is what
comparing it gives: pairing each row and column with itself reaches one per position, the
most any alignment can. The similarity asked is the measure's own. A pair within the limit is
compared as before ("Limits" has the cost).

**S15-Q14, footnote markers in cells: decided (b2), built.** The decision (S15-Q14 in
`docs/slices/s1.5-questions.md`): a marker that slice 1 treats as free in a cell (Q80: in a
document whose ground truth has footnotes, a marker-shaped element is free in any cell) is not
part of the cell's text; nothing else gets a tolerance. Before it, an output marker was text:
the reference rendering writes markers as `<sup>N</sup>`, so the oracle scored below 1 on
`grits_con` in 46 of the corpus's 372 tables (lowest 0.98889; `grits_top` reads no text and was
1.0 on all). Building it, the two findings that stopped the builder of `teds` (ADR 0039) held
here as well, and the work stopped on them:

1. **Slice 1's reading cannot be reused as it is.** Its readings of an output unit
   (`UnitText.tokens`, `content`, `extremes`) are token sequences, and they set typed list
   labels apart together with markers. GriTS-Con compares characters. What can be reused
   without changing shared code is the definition of marker-shaped (`html_dom`, carried as
   `Segment.marker`) and the condition (`markers_possible`: the ground truth has footnotes);
   the reading itself has to be written for these metrics.
2. **Read literally, the rule frees content.** A run of superscript digits is marker-shaped
   wherever it stands, so in a document with footnotes a cell `120 m²` would read `120 m`: the
   reference rendering of a one-row table `Fläche | 120 m²` scores 0.9545 (2 · 5 / 11 at that
   position). The corpus has no such cell, but the generated trees of the property tests do.

The two ways to build it, measured with a prototype (not committed) on the corpus and on the
frozen slice-1 run (its 2,400 output hashes equal those of `golden/s1`):

- **(b1) Literal:** in a document with footnotes, every marker-shaped element is left out of
  an output cell's text; typed labels stay.
- **(b2) With the ground truth in hand, as slice 1:** in such a document, an output cell
  carries its readings, each outermost marker-shaped element kept or left out (up to three one
  by one; beyond that all kept or all left out), and the similarity of a reference cell and an
  output cell is the best over the output cell's readings. With one reading it is exactly the
  official similarity, so the engine is unchanged; the readings are layer 2's.

| | Oracle, 372 tables | `120 m²` | Frozen run |
|---|---|---|---|
| (a) as built | 46 below 1, lowest 0.98889 | 1.0 | — |
| (b1) | all exactly 1.0 | 0.9545 | 44 tables move, all markitdown, all up, +0.0004 to +0.0185 |
| (b2) | all exactly 1.0 | 1.0 | the same 44 tables, by the same amounts |

No other engine's value moves under either, and `grits_top` moves nowhere.

**Decided after these findings (orchestrator, 2026-12-05): (b2), from one shared module, and
built.** An output cell carries the readings `cell_readings(cell.text, markers_possible=...)`
returns (`src/docularity/scoring/cell_readings.py`, written by the builder of `teds`, called as
it is): everything kept first; up to three marker-shaped elements, every subset set apart;
more than three, everything kept and everything set apart; typed labels stay text. For
`grits_con` the similarity of a pair of positions is the highest over the output cell's
readings (`grits_tables.closest_reading_similarity`); the engine is unchanged, and with one
reading per cell it gives every official number bit for bit (376 of 376,
`test_one_reading_per_cell_gives_the_official_values_bit_for_bit`). An output table of
marker-shaped elements only, in a document with footnotes, is not counted as unpaired, by the
call `teds` uses. `teds` and `grits_con` call the same function for the readings and the same
expression for that count, so they free the same markers.

As built:

- **The oracle** scores exactly 1.0 on `grits_con` and `grits_top` for all 372 tables of the
  corpus (`tests/scoring/test_grits_corpus_oracle.py`, the corpus regenerated from
  `golden/s1/corpus.json`), with precision and recall 1.0 and no unpaired output table.
- **`120 m²`** in a document with footnotes keeps its superscript reading and scores 1 against
  itself; written as `120 m` it scores 10/11 at that position
  (`test_content_with_the_shape_of_a_marker_stays_in_a_document_with_footnotes`).
- **The frozen run:** 44 `grits_con` values move, all markitdown (the one engine that writes
  markers in cells), all up, by +0.0004 to +0.0185; markitdown's mean `grits_con` goes from
  0.8854 to 0.8861. No other engine's value moves, no `grits_top` value moves, and no count of
  unpaired output tables changes. The tables (a row without a producer stands for both
  documents of the tree, which move alike; F before → after):

  | Document | Table | F before → after |
  |---|---|---|
  | mixed-long-000 | 0 | 0.655199 → 0.656068 |
  | mixed-long-001 (libreoffice) | 1 | 0.974507 → 0.974975 |
  | mixed-long-001 (python-docx) | 1 | 0.995885 → 1.000000 |
  | mixed-long-001 | 2 | 0.995098 → 1.000000 |
  | mixed-long-002 | 2 | 0.997619 → 1.000000 |
  | mixed-long-004 | 0 | 0.998319 → 1.000000 |
  | mixed-long-004 | 3 | 0.591890 → 0.609747 |
  | mixed-long-007 | 1 | 0.997368 → 1.000000 |
  | mixed-long-007 | 2 | 0.933333 → 0.937500 |
  | mixed-long-008 | 0 | 0.917949 → 0.933333 |
  | mixed-long-010 | 0 | 0.927296 → 0.928571 |
  | mixed-long-010 | 1 | 0.840816 → 0.857143 |
  | mixed-long-013 | 0 | 0.981481 → 1.000000 |
  | mixed-long-015 | 0 | 0.925000 → 0.933333 |
  | mixed-long-015 | 1 | 0.934066 → 0.936508 |
  | mixed-long-017 | 0 | 0.604838 → 0.605262 |
  | mixed-long-018 | 1 | 0.492118 → 0.499063 |
  | mixed-long-021 | 1 | 0.875817 → 0.888889 |
  | mixed-long-021 | 2 | 0.997585 → 1.000000 |
  | mixed-long-022 | 0 | 0.829496 → 0.830296 |
  | mixed-long-022 | 1 | 0.998780 → 1.000000 |
  | mixed-long-023 | 0 | 0.551776 → 0.552966 |
  | mixed-long-024 | 0 | 0.998447 → 1.000000 |

  That is 21 rows for both producers (42 values) and the two rows of `mixed-long-001` table 1,
  44 in all. Where precision and recall differ from F (`mixed-long-008`, `-010` table 1, `-015`
  table 0, `-021` table 1), both rise and recall reaches 1.0.
- **Against `teds`:** the same 44 tables move for `teds`, and two more: markitdown
  `mixed-long-008` (both producers), table 2. There markitdown left the merged "Vertrieb" cell
  out of rows 2 and 3, so those rows stand one column to the left, and the cell with the marker,
  `täglich 8-10 Uhr[4]`, is at (2, 5) while its reference text is at (2, 6). GriTS aligns whole
  columns: all seven stay paired as they stand, so that cell meets the reference's empty cell
  (2, 5), where every reading scores 0 and freeing the marker changes nothing. TEDS aligns the
  cells of a row as a sequence, so the shifted cell still meets its own text, and the reading
  without the marker counts there.

**S15-Q16, the limit of the readings: deferred.** Beyond three marker-shaped elements in one
cell only everything kept and everything set apart are tried, so a cell that mixes markers
with marker-shaped content can be read as neither. Example: the cell `120 m²` with three
references, written by the reference rendering as `120 m²<sup>1</sup><sup>2</sup><sup>3</sup>`,
has four elements; its readings are `120 m²123` (similarity 4/5) and `120 m` (10/11), so a 2 x 2
table holding it scores (3 + 10/11) / 4 on `grits_con`
(`test_the_limit_of_the_readings_beyond_three_marker_shaped_elements`). The corpus has no such
cell; the generated trees of the property tests do, and for them the property test holds
`grits_top` at 1 and `grits_con` in [0, 1], and 1 for every other tree.

## Validation

- **Official values.** On all 47 WP1 pairs for which the official code returned, the engine,
  fed by a test-side reading that mirrors `html_to_cells` (`tests/support/grits_official.py`),
  reproduces all eight numbers bit for bit (376 of 376; the test asks 1e-9), and so does
  GriTS-Con through the readings with one reading per cell. On the five pairs where the
  official code raises, the test states docularity's own values.
- **Hand-derived engine tests** (`tests/scoring/test_grits_engine.py`): identity, a changed cell,
  a deleted row, an added column, colspan against single cells, colspan against rowspan (1/4 at
  the position), two empty cells, empty against non-empty, the autojunk case at 200 and 199
  characters, the argument order, empty grids, and two tie cases whose official order changes
  the value (0 against 1/3; 1/4 against 0).
- **Brute force** (`tests/scoring/test_grits_bruteforce.py`): on random grids up to 3 x 3, each
  level of the alignment reaches the optimum of its factored objective, the traceback attains
  it, and the final score lies between the joint optimum's lower and upper bounds. It cannot
  tell which of several optimal alignments is chosen; the tie tests and the official values do.
- **Layer 2 fixtures** (`tests/fixtures/grits/`, 17 cases, hand-derived per-table values) and
  reading tests (`tests/scoring/test_grits_tables.py`, the markers of S15-Q14 among them);
  property tests (`tests/scoring/test_grits_properties.py`): values in [0, 1], identical tables
  1, the reference rendering of every generated tree 1 (but for the limit S15-Q16), F never
  above the bound.
- **The oracle on the corpus** (`tests/scoring/test_grits_corpus_oracle.py`): exactly 1.0 on
  both metrics for all 372 tables.
- **The corpus and the slice-1 outputs** (run `20261204T044916Z-bdd49e9e`, 2,400 attempts, 372
  reference tables per engine): mean F per table, `grits_con` / `grits_top`: docling 0.9997 /
  0.9262, markitdown 0.8861 / 0.9141, tika 0.9227 / 0.9262, xberg 0.9310 / 0.9262; `empty` and
  `raw-text` 0 / 0; the oracle 1.0 / 1.0. These meet the bounds of S15-Q8. No output table
  has a span or a nested table; 42 tables (all from one engine) have a short row.

## Limits

- **Cost.** The text similarity is computed once per distinct pair of texts and the alignment
  takes time proportional to the product of the grids' sizes. The slowest pair of the slice-1
  run (189 positions on each side) takes 0.22 s for both metrics; 1,488 pairs take 20 s in all.
  With every text distinct, GriTS-Con takes about 14 µs per pair of positions (100 x 10 against
  100 x 10: 14 s), nearly all of it in `difflib`; GriTS-Top takes 0.2 s there. An output table
  at the published limit of 200,000 positions, paired with the corpus's largest reference table
  (189 positions), would take about 9 minutes without a limit on the pair; with the published
  pair limit (S15-Q15) a pair costs at most about a minute.
- **Not standard where docularity reads differently.** The engine is the official function; the
  grids it is given are docularity's reading (normalized text, formatting dropped, browser
  layout), as S15-Q5 (b) decided.

## Alternatives

- **The paper's definitions** (LCS, intersection over union): rejected by S15-Q10.
- **Slice 1's canonical, fitted grids**: they drop empty lines and choose forms that the policy
  accepts; GriTS reads the table as written.
- **A layout of our own that mirrors `html_to_cells`** for outputs: it fails on malformed tables
  and would differ from what the pairing sees; slice 1's browser layout is used instead.
- **A pairing per metric** (S15-Q6 (c)): rejected; one pairing for all table metrics.
