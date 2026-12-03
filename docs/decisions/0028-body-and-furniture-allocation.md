# 0028 — Body and furniture: how output text is allocated (decision D1)

- **Status:** draft for review, version 3. Written on the maintainer's decision Q89 (c) of
  2026-12-03: *body first, but an intact header, footer or footnote is shielded*. Also applied:
  Q90 and Q91 (settled by Q89 (c)), Q92, Q93, Q94 (as drafted), Q95 (the other reading:
  markers inside found furniture, and labels, are free), Q96 (the other reading: a label typed
  as plain text is a label), Q97 and Q98 (as drafted), Q99 (neither listed reading: partial
  credit from the best single stretch, zero below a threshold), Q100 ("never": a labelled note
  is never given to the body), Q101 ("no": a table cell never credits a header or footer) and
  Q102 and Q103 (as drafted). Still open: the threshold (Q105) and the
  SPEC §3.6 wording (Q106), both waiting for this paper review, and Q65. Nothing here is
  implemented.
- **Date:** 2026-12-03
- **Spec:** `docs/slices/s1-remainder.md` WP2 and D1 as amended by Q89 (c); policy 0.2 §1, §2,
  §2.1, §4, §4.1, §5; SPEC §3.5 to §3.7; ADR 0022 A4 to A6, B3, B5, B6.
- **Reviews answered:** `docs/reviews/0028-paper-review-round-1.md` (version 1) and
  `-round-2.md` (version 2), every finding by number in §5.
- **Builds on:** `text_f1` 1.2.0 and projection 4 (`a5eeb24`, merged into `s1`), ADR 0006.
  "1.2.0 step (x)" means step (x) of "Choosing the reading" in the `text_f1.py` docstring.
- **Field practice:** §8, with what I verified myself marked. No other harness's code was read.

## 1. What changed since version 2

- **The shield.** Version 2 let the body take any token it lacked from inside a header, footer
  or footnote, so a lost full stop was charged to an intact note (round 2, review 2, finding 1).
  Now the body takes an identified occurrence only whole, and only when it needs all of it
  (B2); otherwise the body takes the loss. The need-driven draw of version 2 is gone.
- **Overlaps are settled before the body reads anything, by one rule used on both sides** (A3):
  a block wholly covered by furniture keeps its best cover; elsewhere footnote texts come first.
  The same rule gives the body's own count `b_λ`, so the two sides cannot disagree.
- **Order of the tally:** sanctioned copies (merged values, then repeated header lines) are
  absorbed before partial credit (round 2, review 2, finding 5).
- **Labels** stay labels when the body takes their note (round 2, review 2, finding 7), and are
  free, as are markers inside found furniture (Q95). A label typed as plain text ("1", "(1)")
  is a label too (Q96).
- **Partial credit** comes from the best single stretch of output, zero below a threshold
  (Q99), not from any token the body left (round 2, review 2, finding 6).
- **A table cell is one unit** on the reference side, as Q87 (a) lists it, so a two-paragraph
  cell written with `<br>` is the body's own text (round 1, review 2, finding 2 (b)).
- Version 2's §1 (the amendment) is superseded by the decision; its text is in git
  (`6f5f9c7`).
- **After Q100 to Q103 were decided** (a separate commit on top of version 3, `863ebdb`): a
  labelled note is never claimed (B2), so exception X4 of P2 is gone and P3 gains V8; a table
  cell never credits a header or footer (B3), so limit D2 (X5) is gone; Q102 and Q103 stand as
  drafted. Values that moved: E18 and round 2, review 2, finding 7 (0.6, –, 1); round 1,
  review 2, finding 7 (2/3, –, 1); D2 (1, 0, 1).

## 2. The definition

### 2.1 Inputs

**Reference** (the tree only):

- **R1 Units.** A *unit* is a heading, a paragraph, a list item, or a whole table cell (all its
  paragraphs, policy §4), as Q87 (a) lists them. Tokens per policy §5; a footnote reference
  contributes nothing. `B` is the multiset of body tokens. Step T's body *words* are 1.2.0's
  (`run_words`).
- **R2 Requirements.** A *header/footer text* is a region with at least one token; regions with
  equal token sequences are one *distinct* text (policy §2). Its *lines* are the paragraphs of
  the first region that carries it (Q92, decided); the paragraphs of every further region
  carrying it are *copy lines* (Q98, decided: this is the reading of the policy's "distinct", so
  a header and a footer with the same words are one required text however their paragraphs are
  split, and the other region's lines are sanctioned copies). A *footnote text* is a footnote
  with at least one token; its lines are its paragraphs. A **requirement** is one line of one
  distinct header/footer text or footnote. Requirement order: footnotes in tree order, then
  header/footer texts by first appearance; lines in order.
- **R3 Line texts.** Lines (requirements and copy lines) with equal tokens form one *line text*
  `λ`; `d_λ` is its number of requirements (Q94, decided: each needs its own occurrence).
  **Order `O_F`:** footnote line texts before header/footer line texts; within each, more
  tokens first; then by the first line in requirement order (copy lines last).
- **R4 Merged values** (`text_f1` only), as 1.2.0 without regions: `extra_v` = Σ (k − 1) over
  merged cells holding `v`; `own_v` = non-overlapping occurrences of `v` inside single units.
- **R5 Allowance** `A = 3n`, `n` the number of footnotes; raised by Q65 (c) to
  `3n + 2·Σ_v copies_v·r_v` (`r_v` the smallest number of references in a merged cell holding
  `v`; `copies_v` from C3).
- **R6 The body's own count `b_λ`:** apply A3 (below) to every body unit's tokens (no marker
  words, nothing kept or set apart) and count the occurrences of `λ` left standing.

**Output** (projection 4, normalization of policy 0.2):

- **O1 Blocks.** A block is a maximal stretch of text not interrupted by the start or end of an
  element in `html_dom._BLOCK`, except `br` (whitespace, policy §4). Back-links of Markdown
  footnotes stand in a block of their own. Output order: blocks, then position.
- **O2 Words.** A *marker word* holds marker-shaped elements (Q76); its readings are those
  Q58 (c) allows. A *marker-only word* has nothing outside its elements. A reading gives running
  tokens and elements set apart; an element *kept* is read as content.

### 2.2 Step A: identify

- **A1 Occurrences** (1.2.0's repeated-text matching, per block). For each line text `λ`: a run
  of consecutive entries of one block whose running tokens are exactly `λ`; a plain token
  matches one token, a marker word stands for a whole stretch that one of its readings spells.
  It may begin or end inside a plain word at a token boundary; it contains every word that any
  of its elements reaches into. Left to right, from the first entry where one begins: the one
  that ends first, then uses fewest marker words, then sets apart fewest elements, then keeps
  earlier elements. Its reading is its *tentative reading*. **Q102 (decided):** an occurrence
  all of whose tokens come from kept elements of marker-only words (a marker-shaped occurrence
  of a one-token header or footer such as "1") counts only if it fills its block.
- **A2 Labels** (Q85 (b), Q96 (b)). The first word of a block is the *label* of an occurrence
  of a footnote's first line that begins at the block's second word, if the word has a label
  shape (an occurrence A3 drops takes its label with it):
  - a marker-only word (its elements marker-shaped, `<sup>1</sup>`, `[^1]`, `¹`); or
  - **a plain word whose text, as plain text, is marker text of the versioned marker grammar**
    (`html_dom._MARKER_TEXT`: a number of one to three digits, a letter, a roman numeral, one to
    three of `* † ‡ § ¶`, or several of these joined by commas, semicolons or hyphens, with an
    optional opening and an optional closing bracket or parenthesis: "1", "(1)", "[1]", "1)",
    "*", "1,2") (Q96, decided).

  A word made of such a shape and punctuation characters only ("1.", `<sup>1</sup>.`, "¹)") is
  a label as a whole, its punctuation included (Q97, decided). A label belongs to its
  occurrence. It is never content and never counts toward `A` (Q95), whatever happens to the
  occurrence afterwards (credited, held or claimed by the body). Three cases make "directly
  before" exact:
  - *The note is found whole and stays intact:* the word before it, if first in its block and
    label-shaped, is its label.
  - *The note is not intact* (dropped in A3) *or found only in part* (no occurrence; C2 may give
    partial credit later): there is no occurrence for a label to belong to, so no label; the
    word is read by step T like any other, and a typed "1" can then still be read as content.
    This is the one place a typed label can still stand in for a lost body number.
  - *The note's own text begins with label-shaped text* ("1990 was the first year.", "1 was
    chosen."): A1 finds the occurrence first, so that text belongs to it; only a further word
    before the occurrence can be its label (`1 1990 was …`).
- **A3 Overlaps.** Two occurrences *overlap* if they share a position or one holds the other's
  label. In each block:
  - If some non-empty set of pairwise non-overlapping occurrences, with their labels, contains
    every word of the block except marker-only words, the block is a **furniture block**. Its *cover* is the
    set with (1) fewest filler words (marker-only words that are neither in an occurrence of the
    set nor its label), (2) fewest kept elements, (3) fewest occurrences, (4) line texts earliest
    in `O_F`, compared position by position. Occurrences overlapping the cover are dropped.
  - Otherwise, occurrences are taken in order `O_F`, and left to right within a line text; one
    that overlaps an occurrence already taken is dropped.

  The occurrences left are **intact**. Dropped ones are not occurrences any more.

### 2.3 Step B: the body first, under the shield

- **B1 What the body needs.** *Outside words* are words in no intact occurrence and no label.
  Step T reads them alone; `C_out` is their running tokens; `need[t] = max(0, B[t] − C_out[t])`.
  `o_λ` counts whole occurrences of `λ` in `C_out` inside blocks, intact occurrences and labels
  skipped and their neighbours adjacent.
- **B2 Claims.** For each line text `λ` in order `O_F`, its intact occurrences without a label
  in this order: (1) outside a furniture block first, (2) inside an output table cell first,
  (3) earlier. **An occurrence with a label belongs to its footnote and is never claimed**
  (Q100, decided). The body *claims* an occurrence `o` when **it needs all of it**:
  - (a) some reading of `o`'s words other than its tentative one gives at least one running
    token, and all of them are needed (`Rev.<sup>1</sup>` read with the reference set apart
    beside a footer "Rev. 1"; a reading that sets everything apart gives no token and never
    counts, so a footer "[1](#p1)" is never claimed this way); or
  - (b) fewer than `b_λ` occurrences of `λ` have been claimed under (b), and `o`'s tentative
    tokens are all needed (a title equal to the running header).

  "All needed" means: for every token `t`, its count is at most `need[t]`. After a claim,
  `need` falls by those tokens (never below 0).
- **B3 Credit.** Requirements in order `O_F`, then requirement order. Each takes one intact,
  unclaimed, uncredited occurrence of its line text, preferring: (1) for a footnote's first
  line, labelled; (2) in a furniture block; (3) not inside a table cell; (4) fewest kept
  elements; (5) earlier. **An occurrence inside an output table cell never credits a
  header/footer requirement** (Q101, decided); it can still be claimed (B2), held, and absorbed
  (C3, C4). Footnote requirements are not affected: a note may be written inline in a cell.
  Accepted on the condition that every header and footer of the corpus is plain paragraphs (the
  S1 generator writes no tables in regions); a corpus whose headers contain tables reopens the
  rule. A requirement left without an occurrence is *uncredited*.
- **B4 Held.** Intact occurrences neither claimed nor credited are *held*: they keep their
  tentative reading and stay out of the body.
- **B5 The body stream** is every word in no credited or held occurrence and not a label. Step T
  reads it once more, from scratch. Its reading and the tentative readings of credited and held
  occurrences are the *final readings*; `C` is the body stream's running tokens.

### 2.4 Step T: how the body stream is read

1.2.0 steps (a) to (e), with only these changes:

- **T-i** Repeatable texts are the merged values (R4), own count `own_v`, allowance
  `own_v + extra_v`. The reference of step (b) is the body words.
- **T-ii** Every occurrence search of step T and of C3 skips credited occurrences and labels,
  and the tokens on either side are adjacent ("a [note] b" holds "a b"). Held occurrences stay
  visible to these searches as decided tokens, though they are not in the body stream (round 2,
  review 2, finding 4). A plain word cut by an occurrence still counts as itself for the room of
  step (b).
- **T-iii** Step (b)'s criteria, in this order: (1) most words with text of their own placed;
  (2) most other words placed; (3) fewest copy slots; (4) most *marker-only* words placed on a
  stretch they stand for in an occurrence taken (moved up from a5eeb24's fifth place: round 1,
  review 1, F3); (5) most elements kept; (6) most words with text of their own placed on such a
  stretch; (7) last tie: marker words in output order, at the first that differs placed before
  not, then the reading keeping an earlier element, then a body word before a copy slot.
- **T-iv** Step (c) finds occurrences as 1.2.0 states (decided tokens first, then those needing
  an undecided word, taken in output order up to the allowance), with A1's last criterion as
  its last tie.
- **T-v** Typed list labels (ADR 0022 A4) are judged after step A, on body-stream words only.

### 2.5 Step C: the tally

- **C1** `matched = Σ_t min(C[t], B[t])`. The pool `P` = `C − matched` (per token) plus the
  running tokens of held occurrences.
- **C3 Merged copies** (Q83 (a)), values in R4 order: `occ_v` = occurrences of `v` in all blocks
  on the final readings (T-ii), left to right, earlier values' surplus positions masked;
  `surplus_v = min(extra_v, max(0, occ_v − own_v))`;
  `copies_v = min(surplus_v, min over t of ⌊P[t]/v[t]⌋)`; `P −= copies_v·v`. Neutral.
- **C4 Repeated header and footer lines**, each region line text `λ` in order `O_F`:
  `s_λ = max(0, held_λ − max(0, b_λ − claimed_λ − o_λ))` (`claimed_λ` under B2 (b) only);
  `c_λ = min(s_λ, min over t of ⌊P[t]/λ[t]⌋)`; `P −= c_λ·λ`. Neutral. The correction keeps a
  held copy that is really the body's own text from passing as a header copy when stray tokens
  stood in for it (round 1, review 1, D1). Held copies of footnote-only line texts stay in `P`
  (Q93, decided).
- **C2 Partial credit** (D1's last sentence; Q99, decided: the best single stretch). For each
  uncredited requirement, in order `O_F` then requirement order:
  - A *stretch* is a run of consecutive tokens, on the final readings, inside one block, made of
    words that lie in no intact occurrence (credited, held or claimed) and are no label; it does
    not cross such a word.
  - For a stretch `s` and the line `λ`, `m` is the length of their longest common subsequence
    (tokens in order), and the similarity is `2m/(|s| + |λ|)` (the LCS F-measure, ROUGE-L with
    β = 1).
  - The *best stretch* has the highest similarity, then is the shortest, then the earliest.
  - If its similarity is at least `θ` (`partial-threshold`, §7), the requirement is credited
    with the tokens of that common subsequence that are still in `P`, counted per token type
    (the body and the sanctioned copies come first, so a token they used cannot be credited);
    they leave `P` and are neutral. Below `θ` it gets nothing, and the stretch's tokens stay in
    `P`.
- **C5 Markers** (Q95, decided). An element set apart in a word of the body stream counts; one
  in a word of a credited or held occurrence is free, and so is every label. "In a word of" an
  occurrence includes an element glued directly before its first token or directly after its
  last (`¹Checked`, `5¹`); a marker-only word standing apart before or after it is not inside it
  (unless it is its label). Counted elements in output order: the first `A` are free; each
  further one adds its set-apart tokens to `counted`.
- **Result.** `extra = |P|`; `n_output = matched + extra + counted`;
  `P = matched/n_output` (0 if `n_output = 0`), `R = matched/|B|`,
  `F1 = 2·matched/(n_output + |B|)`. `region_recall` and `footnote_recall`: per requirement, all
  its tokens if credited, else its C2 tokens, over all requirement tokens of that kind.
  Each metric applies when its reference has a token; a failed attempt scores 0 on each that
  applies; an empty output scores 0, 0, 0. `text_f1` is bumped in WP2; the two new metrics start
  at 1.0.0.

### 2.6 The terms of the decision, exactly

- **An identified whole occurrence** is an occurrence of A1: every token of one line,
  contiguous, inside one block, on one reading of its words. A fragment is never one.
- **Intact** means identified and left standing by A3. An occurrence whose words another
  occurrence took (an inline note inside a header-shaped run, a header line read across a
  label) is not intact.
- **The body needs all of it** when B2 (a) or (b) holds. Then the body takes the whole
  occurrence; otherwise none of it, and a token it lacks is lost (`text_f1` recall).
- **Not intact** (one word cut out of a footer copy, a word inserted, a line split over two
  blocks, an occurrence dropped in A3): its words are outside words. The body uses what it needs
  of them; the rest goes to `P`, where C2 can credit it to the furniture. **This is where P3
  fails:** cutting one word out of an intact copy hands its other words to the body (§4, P3,
  V1). The maintainer accepted this with Q89 (c).

### 2.7 Named parameters

Each open choice is one named switch; a decision changes one place.

| Name | Question | Readings | Written under |
|---|---|---|---|
| `per-line` | Q92 | line by line / whole text | line by line (decided) |
| `footnote-repeats` | Q93 | extra / neutral | extra (decided) |
| `own-occurrence` | Q94 | per requirement / one serves all | per requirement (decided) |
| `markers-in-furniture` | Q95 | counted / free | free (decided) |
| `plain-labels` | Q96 | content / label | label (decided) |
| `label-punctuation` | Q97 | label / content | label (decided) |
| `split-copies` | Q98 | copy lines / both required / first region only | copy lines (decided; the reading of "distinct") |
| `partial-credit` | Q99 | any token / best stretch | best stretch (decided) |
| `partial-threshold` | Q105 | 0.5, 0.8, 0.85 (§7) | open: the maintainer's, after this review |
| `labelled-claim` | Q100 | claimable / never | never (decided) |
| `cell-credits-region` | Q101 | yes / no | no (decided; revisited for a corpus whose headers contain tables) |
| `marker-only-fills` | Q102 | required / not | required (decided) |
| `structure-hint` | Q103 | none / headings are no copies | none (decided) |
| `marker-allowance` | Q65 | `3n` / free in copies / `+2` per copy reference | `+2` per copy reference (recommended; open) |
| Q76, Q79, Q83, Q84, Q86, Q87 | as in §7 | | as recommended |

## 3. Properties

The maintainer asked for P1 and P2 and accepted that P3 fails in constructed cases (Q89).

### P1. A tree's own reference rendering scores 1.0 on every applicable metric

**Holds; no counterexample is known.** The rendering (`reference_markdown.py`): (i) every unit
is a block of its own, except that a table footnote's first paragraph follows its label
`<sup>N</sup>`; back-links stand in a block of their own; (ii) every region is written once, so
a text carried by `r` regions is written `r` times, and every footnote once; (iii) references
stand only in body units, each footnote referenced once; (iv) tables use spans. Read as the tree
means it (references, labels and back-links set apart, content kept), its running tokens are
`R* = B + D + S`, with `D` the requirements' tokens and `S` the further copies of (ii).

1. **Both sides resolve alike.** In a body block, the occurrences A1 finds on the tree reading
   are those R6 finds in its unit (same tokens, same scan), and A3 treats them alike: a cover on
   the tree reading has no filler words, and elsewhere both sides use `O_F`. Other readings can
   only add *spurious* occurrences (a reference read as text, `Rev.<sup>1</sup>` as "Rev . 1"; a
   content element set apart). A spurious occurrence holds, on the tree reading, body tokens
   only; if it wins an overlap against a body occurrence, that one's words become outside
   words. In a furniture block the tree cover (the line and its label) has no filler and the
   fewest kept elements, so it stands: a rival cover would have to read the label as text or set
   content apart (round 1, review 2, finding 3 (iii)).
2. **The body gets `B`.** Outside words, read by step T, give body tokens only. An intact
   occurrence in a body block, or a spurious one in a table cell, holds body tokens that nothing
   outside supplies, so B2 claims it: a spurious one by (a), on the tree reading; the body's own
   by (b), since R6 counted it (step 1). Where B2 claims a furniture copy of the same line
   instead (a header line written before the equal title), the body's own occurrence stays and
   is credited or held in its place: the tokens are the same. So `matched = |B|`.
3. **Every requirement is credited.** By (ii) each line text has at least `d_λ` copies in
   furniture blocks; each claim of a copy leaves a body occurrence of the same line in its place.
4. **Nothing is extra.** `P` holds only held occurrences: the copies `S`, or body occurrences
   swapped in step 2. In C4, `b_λ ≤ claimed_λ + o_λ`, because each body occurrence of `λ` is
   claimed, replaced by a claimed copy, or not intact, and then contiguous among the outside
   words (`o_λ`: the reference glued to "Draft." makes "Draft.[1]" no occurrence, round 2,
   review 1). So `s_λ` = held, C3 and C4 empty `P`.
5. **Markers.** Counted elements are in the body stream: one reference per footnote and, for
   Markdown notes, one back-link: `2n ≤ A`. Labels and elements inside credited or held
   occurrences are free (Q95). A swap in step 2 replaces one set-apart element with another.

The shapes that broke P1 before are worked in §4: the reference at the end of a word that spells
a footer (E10), the body occurrence atomic with its reference (E13), "a b c" with note "a b" and
header and footer "b c" (E14). The faithful shapes of the reviews that are not renderings follow
from the same steps: the letterhead on one line beside a duplicated merged value (E15), the
superscript marker in every merged copy (E16). The sanctioned merged copy beside a missing note
is a P2 case (E17).

### P2. A loss shows in the metric where it happened

**Statement.** Let `F` be a faithful output (1.0 on every applicable metric). Change it once:

1. delete body tokens that lie in no intact occurrence: only `text_f1` falls;
2. delete or damage copies of a header, footer or footnote: only that metric falls;
3. add tokens found in no reference text: only `text_f1` precision falls;
4. write a footnote twice: only `text_f1` precision falls (Q93).

**Why (1) holds.** The deleted tokens raise `need`; an intact occurrence holding them is taken
only if the body needs all of it (B2), which a lost token or word inside a sentence never
makes true unless the exceptions below apply. Credits and copies are untouched. Checked on round
2, review 2, finding 1: body "Results hold.", note "Checked twice.", output `Results hold` |
`¹ Checked twice.`: the note is intact and shielded, the body loses its "." → **0.8, –, 1** (the
policy's value; version 2 gave 1, –, 2/3). The 100-token body with five lost full stops and a
12-token footer on ten pages: the footer copies are credited or held, the body loses five
tokens → `text_f1` **190/195 = 0.974** (version 2: 0.78).

**Exceptions** (the loss lands elsewhere or nowhere). Each needs the body and a furniture line to
share a whole text, or a marker:

| # | Shape (smallest) | Scores | Cause |
|---|---|---|---|
| X1 | Title "Annual Report" equal to the running header, title lost, header written once | 1, 0 (header charged) | B2 (b): the body owns the text (A6, Q90) |
| X2 | As X1 with the header written twice | 1, 1 (nothing shows) | same; a known limit (Q103, decided): `heading_f1` reports the loss when the title is a heading; reading the output's markup would contradict policy §3 |
| X3 | Body word "Page", footer "Page [1](#p1)" written once, body's "Page" lost | 1, 0 | B2 (a): set apart, the link leaves only needed tokens |
| X4 | *Removed by Q100 ("never").* Body sentence equal to a note, sentence lost, labelled note kept: now 2/3, –, 1, the loss where it happened | — | — |
| X5 | *Removed by Q101 ("no").* Merged "Total" duplicated, equal header "Total" missing: now 1, 0, 1 | — | — |
| X6 | Output joins two units into one block, so that a header line arises across them, header line missing | body loses the line's tokens, header credited | Q87 residual |
| X7 | A copy damaged so far that its best stretch stays below `θ` (header "Annual Report 2024" written "Annual" only) | its words count as extra: `text_f1` precision falls too | Q99 (decided): below the threshold a stretch earns nothing and is not neutral |

Merged copies are no exception but worth knowing: a body token lost while a sanctioned copy holds
it is matched from the copy, whose other tokens then count as extra. The loss stays in
`text_f1`, as precision.

### P3. Deleting content never raises a recall (SPEC §3.6)

**Fails, as accepted with Q89 (c).** The smallest counterexamples, one per cause:

| # | Tree | Output → after deleting | Scores before → after |
|---|---|---|---|
| V1 | body "a b", footer "b c" | `a` \| `b c` → delete "c" | `text_f1` R 1/2 → 1 (a word cut out of an intact copy reaches the body) |
| V2 | body "a b", footer "a b" | `b` \| `a b` → delete block `b` | `text_f1` R 1/2 → 1 (the body now needs all of the copy and takes it) |
| V3 | body "a b c", header "a c" | `a b c` → delete "b" | `region_recall` 0 → 1 (the deletion makes a copy) |
| V4 | merged "x y" (rowspan 2), paragraph "x"+ref, note "y z" | both copies and the paragraph, note dropped → delete the paragraph | `footnote_recall` 0 → 1/2 (the copy is no longer absorbable) |
| V5 | body "z", note "a b", header "b c" | `z` \| `a b c` → delete "a" | `region_recall` 1/2 → 1 (A3 lets the other overlap stand) |
| V6 | body "Chapter 1 ends"+ref, note "Note." | `Chapter ends¹.` \| `¹ Note.` → delete "Note" | `text_f1` R 3/4 → 1 (no note, no label: a reading changes) |
| V7 | body "z", note "a b c d", `θ` = 0.85 | `z` \| `a b x x c d` → delete "x x" | `footnote_recall` 0 → 1 (removing output between two fragments; with "x" only once, the best stretch's 8/9 = 0.89 already passes) |
| V8 | body "Results"+ref+" hold." and "Checked twice.", note "Checked twice." | `Results¹ hold.` \| `¹ Checked twice.` → delete the label | `text_f1` R 1/2 → 1, `footnote_recall` 1 → 0 (Q100: without its label the occurrence is no longer the note's, and the body takes it) |

**What can be proven.** Say a deletion *keeps the allocation* if every intact occurrence stays
intact or vanishes whole (none is created, broken or freed by A3), B2 claims the same
occurrences, and `copies_v` and `c_λ` do not change. With readings held fixed, such a deletion
never raises any recall: the body stream loses tokens and none comes in, so `matched` cannot
rise; credits draw on the same or fewer occurrences; `P` loses tokens and the same copies are
absorbed, so C2 can only find less, provided no stretch's similarity rises past `θ` (Q99:
removing output between two fragments can lift it, V7). V1 to V8 each change the allocation or
a best stretch. V8 is the cost Q100 accepted: deleting a note's label lets the body take the
note. It falls under "changes which complete copies the body takes" in the wording below, which
names it there so that a reader of the SPEC sees it.

**Proposed wording for SPEC §3.6** (Q106, the maintainer's to approve):

> Deleting output never raises `text_f1` recall, `region_recall` or `footnote_recall`, with the
> reading of every output word held fixed, unless the deletion creates, breaks or exposes a
> complete copy of a header, footer, footnote or merged-cell text, changes which complete copies
> the body takes (removing a footnote's label can do this, since a labelled note is never the
> body's), changes how many count as sanctioned repetitions, or lifts a fragment of a
> text found nowhere whole past the partial-credit threshold (ADR 0028 §3, P3, lists the
> smallest case of each). For a document without headers, footers, footnotes or merged cells,
> deleting output never raises `text_f1` recall.

The property test generates deletions, asks the scorer for its allocation before and after,
checks the deletions that keep it, and holds V1 to V8 as fixed cases.

### P4. Writing a header or footer again changes no score

**Holds** once the line is written at least once as furniture beyond the body's claims: adding a
block that holds exactly that line, spelled any way A1 finds it, makes a furniture block whose
cover is the new copy. The outside words, `need` and the claims do not change (B2 or B3 may pick
the new copy instead of an equal one: same tokens); held occurrences grow by one, `P` by `λ`, and
C4 (or C3, where a merged value equals `λ`) neutralizes it. Its markers are free (Q95), so the
version 2 condition "sets apart no element" is gone.

### P5. A footnote's marker or label never changes a score

**Holds** for an output that holds every body word, with counted elements within `A`: a
reference in the body is set apart by step T (no open room in a complete output) and counted; a
reference moved to form a spurious occurrence (`Page <sup>1</sup>` against a footer "Page 1",
round 1, review 2, finding 5) is claimed by B2 (a) and set apart; a label, marker or typed, is
free and never content while it stands before its note. Not covered: a typed label moved away
from its note is plain text again (content, so precision falls); in an incomplete output a
reference standing as a word can still be read as a lost body word (1.2.0's benefit of the
doubt), a label cannot (Q85 (b), Q96 (b)).

## 4. Worked examples

Notation: `|` separates blocks, `¹` is a marker-shaped element, `[1](#p1)` a link into the
document; scores are `text_f1`, `region_recall`, `footnote_recall`, "–" where a metric does not
apply. Trees are the reviewers' files named in brackets. "Same as v2" means the derivation of
version 2 §7 still holds step for step under the new step names.

| # | Case | Version 3 | Changed? |
|---|---|---|---|
| E1 | Label before, between, after copies of footer "Page [1](#p1)" (`reviewer3-footer-vs-label`) | Note credited with its label, footer copies credited and held, the body needs nothing: **1, 1, 1** | same as v2 |
| E2 | Header and footer sharing "Draft [1](#v1)", written 1 to 3 times (`reviewer4-shared-region-text`) | **1, 1, 1**; `drops-second-paragraph` 0.6, 1, 1 | same |
| E3 | `<sup>1</sup><sup>2</sup>` against footer "Page [12](#p12)" (`reviewer5-pair-against-copy`) | **1, 1, 1**; `…-drops-sentence` 0.6, 1, 1 | same |
| E4 | Header "Draft Report" across heading and paragraph (`reviewer5-accidental-body`, `-rendering`) | top 1, 1; at the page break 1, 1; missing **1, 0**; the footnote variant's rendering 1, 1, 1 | same |
| E5 | Running title = title heading (`reviewer3-footer-repeat`) | title only: B2 (b) claims it, **1, 2/3, –**; header line and title: B2 claims the earlier, B3 credits the other: 1, 1, –; three times 1, 1, – | same |
| E6 | Body lost "2", footer "Page [2](#p2) of 5" written three times | the copies are shielded; the body loses its "2": **24/25 = 0.96 (R 12/13), 1, –** | **changed** (v2 26/29): the loss is recall again |
| E7 | Note inline, at the end, missing; label beside a lost number | 1, –, 1; 1, –, 1; parentheses 0.8 (Q79 (a)); missing 1, –, 0; label: **6/7, –, 1** | same |
| E8 | Merged "Wert" duplicated with Markdown references (Q65) | 6/7 under Q65 (a); **1.0** under (c); footnote 1. Merged copies are body text, so Q95 does not free their markers | same |
| E9 | Header "Annual Report 2024" missing, half written, whole plus a stray half | 1, 0; half: the best stretch "Annual Report" scores 0.8, so **1, 2/3** for `θ` ≤ 0.8 and **0.75, 0** for `θ` = 0.85; whole + stray: 0.75, 1 | changed only at `θ` = 0.85 |
| E10 | `Rev.<sup>1</sup>` in a cell, footer "Rev. 1", note "Note." (rendering) | B2 (a): set apart, the reference leaves "Rev ." , which the body needs: **1, 1, 1** | same |
| E11 | Cell "Draft Report" rowspan 2 duplicated, header "Draft" (round 1, review 2, finding 1) | B2 (b) claims a cell's "Draft" (outside a furniture block), B3 credits the header block, C3 counts the held "Draft" of the other cell: **1, 1**; header after the table: 1, 1 | same |
| E12 | Inline note "a b c", header "b c" (round 1, review 2, finding 2 (a)) | A3: the block is no furniture block, the note comes first, the header occurrence there is dropped: **1, 1, 1**; header dropped **1, 0, 1** under both Q99 readings | same |

New examples, one for each shape the reviews added:

**E13. "Draft." plus reference, header and footer "Draft"** (round 2, review 1). Rendering
`Draft` | `Draft\.[^f]` | `Draft` | `[^f]: Note\.` | back-link. `b("Draft") = 1`. A1: "Draft"
in blocks 1 and 3; "Draft.[1]" spells no "Draft" on any reading, so the body's word is outside.
B1: `need` 0, `o = 1`. B3: header ← block 1; block 3 held. C4: `s = 1 − max(0, 1 − 0 − 1) = 1`,
neutral. **1, 1, 1** (version 2: 4/5). The natural form ("We read the Annual Report." plus
reference, header on every page) the same way: 1, 1.

**E14. Paragraph "a b c" + reference, note "a b", header and footer "b c"** (round 2, review 2,
finding 2). R6: the unit has no cover; `O_F` puts the note first: `b(note) = 1`,
`b(header) = 0`. Rendering `b c` | `a b c[^f]` | `b c` | `[^f]: a b` | back-link. A3 in block 2:
no cover, the note's "a b" stands, the header's "b c[1]" is dropped (its "c[1]" becomes outside).
B1: `need` {a, b}. B2 (b) claims block 2's "a b" (outside a furniture block, before the note
block). B3: note ← note block, header ← block 1; block 3 held, neutral. **1, 1, 1** (version 2:
0.75, 1, 1).

**E15. Letterhead "ACME" / "Berlin" written on one line, cell "ACME Group" rowspan 2 duplicated**
(round 2, review 2, finding 3). Output `ACME Berlin` | `ACME Group` | `ACME Group`. A3: block 1 is
a furniture block (cover {ACME, Berlin}); the cells are not. B2 (b) claims cell 1's "ACME"
(outside a furniture block first); B3 credits both lines from block 1; cell 2's "ACME" held.
C3: `occ_v = 2`, one copy absorbed (cell 2's "Group" and its held "ACME"). **1, 1** (version 2:
0.8, 1).

**E16. Cell "Draft Report<sup>1</sup>" rowspan 2 duplicated, header "Draft", a note** (round 2,
review 2, finding 4). Claims and credit as E11. Step T sees cell 2's held "Draft" (T-ii), so the
pre-pass finds "Draft Report<sup>1</sup>" there as a copy of the merged value, gives its marker
word a copy slot, and reads "Report"; C3 absorbs it. **1, 1, 1** (version 2: 0.8, 1, 1).

**E17. Cell "x y" rowspan 2 duplicated, paragraph "w" + reference, note "y z" missing** (round 2,
review 2, finding 5). C1: `P` = {x, y}. C3 before C2 absorbs the copy, so C2 finds nothing for
the note: **1, –, 0** (version 2: 6/7, –, 1/2). The cost is V4 in P3.

**E18. Typed labels** (Q96 (b)). Tree `reviewer4-q4-neighbours` ("Chapter 1 ends" + reference,
note "Note."), output `Chapter ends.` | `1 Note.`: "1" is the first word of its block, has marker
shape and stands directly before the intact note, so it is its label, free and never content;
the body loses its "1": **6/7, –, 1**. Before Q96 the typed "1" was content and stood in for the
lost number (1.0). With a body sentence equal to the note (round 2, review 2, finding 7):
`Chapter ends.` | `1 Checked twice.` gives **0.6, –, 1** (Q100, decided: the labelled note is
never given to the body; under the other reading it was 12/13, –, 0). A note that itself begins
with a number: `1990 was the first year.` has no label; `1 1990 was the first year.` has the
label "1".

## 5. Every finding of both review rounds

Values are for each finding's minimal case, derived by hand under version 3.

**Round 1 (on version 1), review 1**

| Finding | Version 3 | By |
|---|---|---|
| Back-link description | back-links stand in a block of their own (O1, P1) | — |
| F1 merged "Total" = header, Markdown references | B2 (b) claims a cell (inside a table cell first), B3 credits the header line, the other cell is held; C3 absorbs it; elements counted: `[1]` and two back-links (the held cell's `[1:1]` is free, Q95): **1, 1, 1** even under Q65 (a) | B2, C3, C5 |
| F2 (i) plain footer first, cell `Page <sup>1</sup>` | B2 (a) claims the cell; footer credited: **1, 1, 1** | B2 (a) |
| F2 (ii) marker omitted, footer `Page [1](#p1)` | no spurious occurrence; footer credited: **1, 1, 1** | A1 |
| F3 pair word after merged copies of linked "12" | **1.0** | T-iii 4 |
| D1 perfect output plus scattered "Annual", "Report" | the title is held; C4's correction keeps it from passing as a header copy: **26/28, 1** | C4 |
| D2 duplicated merged "Total" for a missing header | **1, 0, 1**: a cell never credits a header (Q101, decided); the limit is gone | B3 |
| D3 title dropped, equal header written twice | **1, 1**, a known limit (X2; Q103, decided) | B2 (b) |
| D4 footer "1" from a reference standing as a word | the occurrence does not fill its block: **1, 0, 1** (Q102, decided) | A1 |
| Open 1, holes in a block | joined (T-ii) | T-ii |
| Open 2, an element in several words | decided once: an occurrence contains every word its elements reach | A1 |
| Open 3, a label on the body's own occurrence | a label is only the first word of a block (round 1, review 2, 3 (i) gives 1, –, 1) | A2 |
| Open 4, a label with punctuation | a label as a whole, punctuation included (Q97, decided): `<sup>1</sup>. Note.` scores 1, –, 1 | A2 |
| Open 5, the ties of step (c) and of C3 | stated | T-iv, C3 |
| Open 6, the order of step (b)'s criteria | stated, with F3's change | T-iii |

**Round 1, review 2**

| Finding | Version 3 | By |
|---|---|---|
| 1 header "Draft" inside duplicated "Draft Report" | **1, 1** (E11) | B2, B3, C3 |
| 2 (a) inline note against header "b c" | **1, 1, 1**; real words 1, 1, 1 (E12) | A3 |
| 2 (b) two-paragraph cell, header "a b", output `a b` \| `a<br>b` | a cell is one unit, so `b = 1`; B2 (b) claims one occurrence, B3 credits the other: **1, 1** | R1, B2 |
| 3 (i) "Go to [1](#s1) Checked twice." | no label (not first in its block); B2 (b) claims the paragraph's occurrence (outside a furniture block): **1, –, 1** | A2, B2 |
| 3 (ii) `Page <sup>1</sup> of 5`, `Rev.<sup>1</sup>` | **1, 1, 1** (E10) | B2 (a) |
| 3 (iii) footer "1 Note." against `<sup>1</sup> Note.` | A3's cover: the note with its label has fewer kept elements: **1, 1, 1** | A3 |
| 4 P2 and T6b | superseded: P3 is given up; V4 is this tree | P3 |
| 5 P5 through N6 | B2 (a) claims the moved reference's occurrence: **1, 1, 1** | B2 |
| 6 partial credit ignores position | Q99 decided: one best stretch inside one block. The body written twice with the note dropped: the best stretch "." scores 2/4: footnote **1/3** at `θ` = 0.5, **0** at 0.8 and 0.85 | C2 |
| 7 label evidence | the labelled note is never given to the body (Q100, decided): tree body "Results"+ref+" hold." and "Checked twice.", note "Checked twice."; output `Results¹ hold.` \| `¹ Checked twice.` gives **2/3, –, 1** | B2 |
| Open: "distinct" with different splits | copy lines (Q98, decided): the rendering of header ["a b", "c"], footer ["a", "b c"], body "w" scores **1, 1** | R2, C4 |
| Open: a run across a removed entry | joined: cells `a c b` / `a<sup>1</sup> b` give **1, –, 1** | T-ii |
| Open: typed list labels and step A | step A first: "- A. Smith." **1, –, 1** | T-v |
| Open: plain labels | labels (Q96 (b)), E18 | A2 |
| Properties: P4's "roles shift between identical copies" | P4 now argues from the furniture block of the new copy | P4 |
| On N2 | C3 now precedes C2; the property is restated (P3) | C, P3 |
| On N3 | a letterhead on one line still pays for a separator between its lines (Q92 as decided) | — |
| On N4 | a note equal to a header line is a region line text in C4, so its repeats are neutral | C4 |
| On N6 | P1 holds without a limit | P1 |
| On N7 | Q95 decided: such a marker is free | C5 |
| Body first | version 3 is the middle path the review proposed, plus the shield | B |

**Round 2 (on version 2), review 1**

| Finding | Version 3 | By |
|---|---|---|
| Phase 1 released `b_λ` whatever the body needed ("Draft." plus reference) | no forced release; `o_λ` in C4: **1, 1, 1** (E13); natural form 1, 1 | B2, C4 |
| P1 step 3 assumed the body's occurrence is identified | P1 step 4 counts unidentified ones through `o_λ` | P1 |
| Choice 1, the clamp | stated in B2 | B2 |
| Choice 2, breaking after any release | overlaps are settled once, in A3, before any claim | A3 |
| Choice 3, adjacency in B1 | joined (B1, T-ii) | B1 |
| Choice 4, marker-only words as filler | A3's cover counts them and prefers fewer | A3 |
| The two reads | B5 only adds claimed words; no loss found | B5 |

**Round 2, review 2**

| Finding | Version 3 | By |
|---|---|---|
| 1 body defects charged to furniture | shielded: **0.8, –, 1**; the 100-token case **190/195** | B2, P2 |
| 2 P1 ("a b c" + reference) | **1, 1, 1** (E14) | A3, R6 |
| 3 letterhead on one line, duplicated "ACME Group" | **1, 1** (E15) | A3, B2 |
| 4 step T and C3 see held occurrences differently | both see them (T-ii): **1, 1, 1** (E16) | T-ii |
| 5 C2 before C3 | C3 first: **1, –, 0** (E17) | C |
| 6 N11 (a) lenient | Q99 decided; re-derived in §7: "Results Annual hold Report." **1, 1** for `θ` ≤ 0.8, **0.75, 0** for 0.85; E12 with the header dropped **1, 0, 1** for every `θ` | A3, C2 |
| 7 N12 (a) and the label stand-in | the label is never content and the labelled note never the body's: **0.6, –, 1** (E18; Q100, decided) | B2, A2 |
| P2, the per-token statement | no longer true: the shield can leave a needed token unused; this is why P3 fails | P3 |
| On N8 | a typed label is a label (Q96 (b)), so the note's block is a furniture block | A2, A3 |
| On N13 | C3 now precedes C2, and Q101 "no" removes D2 | B3 |
| On N15 | X2, a known limit (Q103, decided) | — |

## 6. Hand check against the 185 `text_f1` reviewer cases

The cases (`tests/fixtures/scorer-review/wp1/text_f1/`) were written for one combined
`text_f1`. Per family, one faithful and one defective case, derived by hand under version 3
(Q65 (c); Q100 and Q101 as decided, which change none of these cases; every candidate `θ`: no
case below needs partial credit, the best stretches found hold only tokens the body needs).
"Reviewer" is the combined value they expect.

| Family | Faithful case → v3 | Defective case: reviewer → v3 | Why it differs |
|---|---|---|---|
| `reviewer3-footer-repeat` | `footer-thrice-link` → 1, 1, – | `footer-thrice-drops-body-number`: 38/41 → **24/25, 1, –** | shield: the lost "2" is recall, not three extra tokens (E6) |
| `reviewer3-footer-vs-label` | `footer-twice-label-between` → 1, 1, 1 | `footer-twice-drops-sentence`: 18/22 → **8/12, 1, 1** | `text_f1`'s reference is the body alone |
| `reviewer3-merged-colspan` | `pipe-dup-sup-all-four` → 1, –, 1 | `dup-drops-body-cost`: 42/44 → **36/38, –, 1** | body alone; same Q83 (a) shape |
| `reviewer3-merged-link-value` | `dup-links-all-three` → 1 | `dup-plus-stray-link`: 18/19 → **18/19** | none (no furniture) |
| `reviewer3-merged-rowspan` | `dup-md-footnote-both` → 1, –, 1 | `dup-drops-body-word`: 48/49 → **44/45, –, 1** | body alone |
| `reviewer3-nested-markers` | `perfect` → 1, –, 1 | `notes-dropped`: 70/82 → **1, –, 0** | the loss moves entirely to `footnote_recall` |
| `reviewer4-labels-copies` | `footer-thrice-label-between` → 1, 1, 1 | `drops-sentence-footer-thrice`: 24/27 → **8/11, 1, 1** | body alone; footer copies shielded |
| `reviewer4-merged-nested-labels` | `dup-markdown` → 1, –, 1 | `copy-wrong-number`: 34/35 → **22/23, –, 1** | body alone |
| `reviewer4-nested-readings` | `perfect` → 1, –, 1 | `wrong-number-set-apart`: 48/49 → **30/31, –, 1** | body alone |
| `reviewer4-q4-neighbours` | `linked-number` → 1, –, 1 | `q4-repro-9-dash-1`: 12/14 → **8/10, –, 1** | body alone (Q86 unchanged) |
| `reviewer4-shared-marker-word` | `both-twice-label-between` → 1, 1, 1 | `header-dropped`: 16/18 → **1, 1/2, 1** | the loss moves to `region_recall` |
| `reviewer4-shared-region-text` | `written-thrice-label-between` → 1, 1, 1 | `drops-second-paragraph`: 0.8 → **0.6, 1, 1** | body alone |
| `reviewer5-accidental-body` | `header-at-page-break` → 1, 1 | `header-missing`: 0.875 → **1, 0** | moves to `region_recall` |
| `reviewer5-accidental-footnote` | `header-twice-note-first` → 1, 1, 1 | none in the file | — |
| `reviewer5-accidental-rendering` | `reference-rendering` → 1, 1, 1 | none | — |
| `reviewer5-label-shapes` | `label-with-backlink-between` → 1, 1, 1 | none | — |
| `reviewer5-merged-equals-header` | `dup-header-thrice-label` → 1, 1, 1 | `header-missing`: 16/17 → **1, 0, 1** | B2 (b) claims the anchor cell; moves to `region_recall` |
| `reviewer5-pair-against-copy` | `pair-word-footer-twice` → 1, 1, 1 | `…-drops-sentence`: 22/26 → **0.6, 1, 1** | body alone |
| `reviewer5-title-carried-thrice` | `written-thrice-label-between` → 1, 1, 1 | `running-text-missing`: 16/18 → **1, 0, 1** | B2 (b) claims the title (X1 does not apply: the running text, not the title, is missing) |

- **Faithful cases.** Every faithful case derived reaches 1.0 on each applicable metric,
  including the five Q65 cases under Q65 (c). Under Q65 (a) those five still fail: Q95 frees
  markers inside furniture, not inside merged copies, which are body text.
- **Defective cases.** None reaches 1.0 everywhere. Values differ from the reviewers' for two
  reasons only: the body alone is `text_f1`'s denominator, and a furniture loss now shows in its
  own metric. The single change of shape is the Q83 footer family: the reviewers' corrected rule
  (match the multiset, then whole copies from the excess) charged the lost "2" to precision;
  under the shield it is recall, as P2 wants.

## 7. Open parameters

### Q99: partial credit from the best single stretch (decided), and its threshold

The rule is C2. The choices inside it, and why:

- **Inside one block.** Occurrences are found inside blocks and lines are matched one by one
  (Q92), so a stretch is too. *Alternative:* allow adjacent blocks, as OmniDocBench merges
  adjacent paragraphs to find a match (§8); a note split over two paragraphs would then be
  credited whole, at the price of a search over block pairs.
- **The longest common subsequence of tokens**, not a bag of tokens: a stretch holds the text's
  words in order, so "Report Annual" is no stretch of "Annual Report". Similarity is its
  F-measure (ROUGE-L, β = 1), so a stretch padded with other words scores lower; credit is the
  share of the text the stretch holds. *Alternatives:* token F1 over bags (ParseBench's measure,
  order-blind), or normalized character edit distance (OmniDocBench's; finer than tokens, which
  every other count here uses).
- **With the shield.** Stretches never run through an intact occurrence (credited, held or
  claimed) or a label, and only tokens still in `P` are credited: what the body needed, what a
  sanctioned copy absorbed and what an earlier requirement took cannot be credited again. The
  best stretch is chosen first and then capped, so a stretch of body text can be best and earn
  nothing (E12 with the header dropped).

**The threshold `θ` (`partial-threshold`, Q105) is the maintainer's, after this review.**
Candidates, with their sources (§8 says which I verified):

| `θ` | Source | Kind of similarity there |
|---|---|---|
| 0.5 | DocVQA's ANLS, "the usual 0.5 edit-distance threshold" | normalized edit distance per answer |
| 0.8 | ParseBench, attribution at token F1 ≥ 0.80 (not verified) | token F1 |
| 0.85 | FinTOC, titles "match at normalized Levenshtein similarity ≥ 0.85" | normalized edit distance per title |

None measures what C2 measures, so the numbers transfer only loosely. Consequences (scores:
the metric of the damaged text, then `text_f1` where it changes):

| Example | Best stretch | `θ` = 0.5 | 0.8 | 0.85 |
|---|---|---|---|---|
| A note with a typo: "Checked twice." written "Checkd twice." | "Checkd twice ." `m` = 2, 4/6 = 0.67 | 2/3 | 0; 3 extra tokens | 0; 3 extra |
| A note cut in half: 8 tokens, the first 4 written | `m` = 4, 8/12 = 0.67 | 4/8 | 0; 4 extra | 0; 4 extra |
| A header with one word lost: "Annual Report 2024" written "Annual Report" | `m` = 2, 4/5 = 0.8 | 2/3 | 2/3 | 0; 2 extra |
| Round 2, review 2, finding 6: "Results Annual hold Report." against header "Annual Report" | "Annual hold Report", `m` = 2, 4/5 = 0.8 | 1, 1 | 1, 1 | 0, `text_f1` 0.75 |
| Round 1, review 2, finding 6: the body written twice, note "Checked twice." dropped | ".", `m` = 1, 2/4 = 0.5 | 1/3 | 0 | 0 |
| E12 with the header dropped | "b", 2/3, but "b" is the body's | 0 (1, 0, 1) | 0 | 0 |

Short texts suffer most: one typo in a ten-token note leaves 9/10 tokens and similarity 0.9,
credited at every candidate. **Accepted costs:** below `θ` a damaged copy earns nothing and its
words count as extra in `text_f1` (P2, X7); removing output between two fragments can lift a
stretch past `θ` and raise a recall (P3, V7); the threshold is a constant, where ADR 0022 B3
avoided one for table pairing. Work: only stretches of at most `|λ|·(2 − θ)/θ` tokens can reach
`θ`, so the search is `O(N·|λ|²/θ)` per uncredited requirement.

### Q101 (`cell-credits-region`): decided "no"

An occurrence inside an output table cell never credits a header/footer requirement (B3); it can
still be claimed (B2), held and neutralized (C3, C4). D2: a duplicated merged "Total" no longer
stands in for a missing header "Total": **1, 0, 1** (it was 1, 1, 1 under "yes"), so limit D2
and P2's exception X5 are gone. Footnote requirements are unaffected: a note written inline in a
cell still credits. **Cost:** an output that writes a running header as a table row gets no
credit for it (no `text_f1` cost: the copy is held and neutral). P1 is untouched: the rendering
writes no furniture in tables. **Condition on record:** every header and footer of this corpus
is plain paragraphs (the S1 generator writes none as a table), so the rule costs nothing here;
when a corpus has headers or footers that contain tables, the rule is revisited.

### Q100 (`labelled-claim`): decided "never"

An occurrence with a label belongs to its footnote and is never given to the body (B2). P2's
exception X4 is gone: a body sentence equal to a note, lost from the body while the labelled
note is kept, now costs the body, not the note (**2/3, –, 1**; E18: **0.6, –, 1**, which was
12/13, –, 0 under "claimable"). **Accepted cost:** deleting the label can raise `text_f1`
recall, since the occurrence is then unlabelled and the body may claim it (P3, V8: R 1/2 → 1,
`footnote_recall` 1 → 0). The proposed SPEC wording (Q106) names it under "changes which
complete copies the body takes".

### The others

| Q | Written under | Other readings: what changes |
|---|---|---|
| Q65 | `+2` per copy reference (R5) | `3n`: E8 6/7; "free in absorbed copies": back-links still count |
| Q76 | a maximal superscript run is one element, marker-shaped with one to three digits | any length; or cut into pieces of three |
| Q79 | brackets around an inline note are body text (E7: 0.8) | A2 also takes a bracket pair directly around the note; or anywhere in the cell (same as the first here) |
| Q83 | C3: whole copies out of `P` (merged values only; furniture is settled by the shield) | set copies aside before C1; or per-token absorption |
| Q84 | `occ_v` counts any block | only output table cells |
| Q86 | 1.2.0 step (d) unchanged | the reading with the best `text_f1` |
| Q87 | `b_λ`, `own_v` inside units (a cell is one unit); occurrences inside blocks | count across units, with or without a generator check |
| Q102 (decided as drafted) | a marker-shaped occurrence of a one-token header/footer counts only if it fills its block (A1) | not required: D4 gives 1, 1, 1 |
| Q103 (decided as drafted) | no structure hint: X2 is a known limit, and `heading_f1` reports the loss when the dropped text is a heading | a heading in the output is never a header copy; rejected because using the output's markup contradicts policy §3 (a heading written as a paragraph still counts in `text_f1`) |

## 8. Field practice

| Point | Source | Verified by me |
|---|---|---|
| Furniture "participates in matching but is excluded from metric calculations"; matching "merges and splits paragraphs in both GTs and Preds to achieve the best possible match"; "pairs whose similarity exceeds a specific threshold are considered as successful match" | OmniDocBench, arXiv 2412.07626 v2, "Ignore handling", "Adjacency Search Match" | yes (2026-12-01). That block matchers never take an intact block apart to fill another is an inference from this, not a quote |
| "We check that each page's annotations receive a perfect score when used as both the expected content and the parser output" (P1) | ParseBench-2, arXiv 2611.17400 v1 | yes (2026-12-03) |
| Running headers and footers: "ParseBench v2.1 counts them as content. olmOCR-bench requires their omission, while OmniDocBench ignores them" | same | yes |
| Repeated content is an error ("Row repeated", a major error) (Q93) | same, appendix tables | yes |
| Span credit only above a similarity threshold: DocVQA ANLS "with the usual 0.5 edit-distance threshold"; FinTOC titles "match at normalized Levenshtein similarity ≥ 0.85" (Q99) | as described in ParseBench-2's appendix | yes, there; not in the original papers |
| ParseBench: token F1 ≥ 0.80 (a candidate `θ`) | arXiv 2604.08538, per the questions log | no |
| The LCS F-measure (ROUGE-L), equal to 1 when both sides are equal (C2's similarity) | Lin 2004; per the questions log for "1 when X = Y" | no |
| BLEU's clipped counts: "a reference word should be considered exhausted after a matching candidate word is identified" (C3, Q83 (a)) | Papineni et al. 2002, per the questions log | no |
| Tables are taken out before text is matched, so text inside a table never meets a text unit (Q101) | OmniDocBench, per the questions log | no |
| No parsing benchmark states deletion monotonicity; constraint violations are treated as documented trade-offs | Amigó et al. 2009; Moffat 2013, per the questions log | no |

## 9. Cost

`N` output entries, `U = |B|`, `Λ` = Σ |λ| over line texts, `m` intact occurrences.

- A1 and R6: `O((N + U)·Λ)` naive, `O(K·(N + U) + Λ)` with a KMP automaton per line text.
- A3: per block, the cover is a shortest path over positions with lexicographic costs
  (fillers, kept elements, occurrences, `O_F`): linear in the block's occurrences.
- B2 (a): a search over the readings of an occurrence's marker words, at most 64 per word as in
  1.2.0 step (d), beyond that all kept and all set apart only (a stated limit).
- Step T runs twice (B1, B5): at most twice 1.2.0's cost.
- C: linear, except C2's best stretch: `O(N·|λ|²/θ)` per uncredited requirement (§7).

Worst shape: as in version 2 (long notes, near-copies of them, a footer alternating words and
punctuation), bounded by the contract's output limits.

## 10. Where I am least sure

1. **P1, step 1**: that A3 on the output and R6 on the units agree on the rendering's tree
   reading, with spurious occurrences competing in A3. Argued and checked on every reviewed
   shape, not exhaustively.
2. **B2 (a) is broad** (X3): any furniture copy with marker-shaped content whose other words the
   body lost is taken. The narrower alternative counts the body's own reference-spelled
   occurrences (references as wildcards in R6), at the price of more machinery.
3. **The preference orders of B2 and B3** (furniture block, table cell) were found by working
   cases (E11, E14, E15, F1), not derived.
4. **The threshold (Q105)** decides three of the six examples in §7, and two reviewed cases sit
   exactly on 0.8; the candidate values measure other similarities than C2's, so none
   transfers cleanly.
5. **The proposed SPEC wording (Q106)** is conditional; a property test can check it only if
   the scorer reports its allocation (intact set, claims, absorbed copies).

## Appendix: versions 1 and 2, in short

- **Version 1** (`7a3b1b2`) found whole lines and labels, then removed them before the body was
  read. It failed P1 widely (`Rev.<sup>1</sup>` scored 0), the duplicated merged form and the
  inline note.
- **Version 2** (`6f5f9c7`) let the body take any token it lacked from any identified occurrence
  (a need-driven draw) and released `b_λ` occurrences up front. It kept P1 in most shapes and
  made deletion monotone, but charged body losses to intact furniture (round 2, review 2,
  finding 1), released the body's own count blindly (round 2, review 1) and broke two faithful
  shapes (E14, E15). Q89 (c) chose the shield over its monotonicity.

