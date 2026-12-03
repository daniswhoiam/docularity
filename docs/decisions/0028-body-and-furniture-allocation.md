# 0028 — Body and furniture: how output text is allocated (decision D1)

- **Status:** draft, version 4. Per Q108 (b), each reviewer confirms it against their own round-3
  findings only; WP2 then codes it test-first. The search for further shapes is done by machine
  (§3.6). It is written under Q89 (c): *body first, with an intact header, footer or footnote
  shielded*. Every rule names the decision it implements (§2.7). Decided since version 3:
  - Q65 (b): markers inside an absorbed copy are free. This replaces Q65 (c).
  - Q100 "never" and Q101 "no".
  - Q102 and Q103 as drafted.
  - Q108 (b).
  - Q109 (a): a note written inline in a sanctioned copy is part of that copy.

  Still open:
  - Q105, the partial-credit rule (§7).
  - Q106, the SPEC §3.6 wording (P3).
  - Q110, the limits (§8).
  - One reading of Q65 (b) that the maintainer should confirm (§7: the back-links of freed
    references).

  Nothing here is implemented.
- **Date:** 2026-12-03
- **Spec:** `docs/slices/s1-remainder.md` WP2 and D1 as amended by Q89 (c); policy 0.2 §1, §2,
  §2.1, §4, §4.1, §5; SPEC §3.5 to §3.7; ADR 0022 A4 to A6, B3, B5, B6.
- **Reviews answered:** `docs/reviews/0028-paper-review-round-1.md`, `-round-2.md` and
  `-round-3.md`. Every round-3 finding is answered by number in §1 and §5.
- **Builds on:** `text_f1` 1.2.0 and projection 4 (`a5eeb24`, merged into `s1`), ADR 0006.
  "1.2.0 step (x)" means step (x) of "Choosing the reading" in the `text_f1.py` docstring.
- **Field practice:** §9; what I verified myself is marked. No other harness's code was read.

## 1. What changed since version 3

R1-*n* is round 3, review 1, finding *n*; R2-*x* is round 3, review 2, item *x*. Values are
`text_f1`, `region_recall`, `footnote_recall` on the finding's own case. "Was" gives the value
under version 3, or under `59af855` for G1 and G2.

| Finding | Change | Rule | Now (was) |
|---|---|---|---|
| R1-1, R2 P1-A: a reference glued after a full stop | A1 may cut any word at a token boundary of its set-apart reading, as R6 cuts unit tokens (review 1's direction; §5 says why) | O3, A1 | **1, 1, 1** (2/3, 1, 1 and 0.5, 1, 1); natural forms 1, 1 and 1, 1, 1 (E19) |
| R1-1, the edge: a separate reference as a cover filler | no local fix; recorded as limit L1 | A3, §8 | 1, 3/5, 1 (same) |
| R1-2: does an (a)+(b) claim count under (b)? | (b) is tested first, and a claim meeting it is a (b) claim. After an (a) claim, `need` falls by the qualifying reading's tokens | B2 | **1, 1** (8/10, 1) (E24) |
| R1-3, R2 P2-1: C4 multiplies a body loss | the correction applies only when `need` is 0 for every token of the text | C4 | **2/3, 1** (2/5, 1); **6/7, 1** (0.67, 1); D1 stays 26/28 (E21) |
| R1-4: X3 with the footer written twice | recorded as limit L2 (X8) | §8 | 1, 1, 1 (same) |
| R1-5, R2: the SPEC wording misses best-stretch changes | wording extended; counterexamples V9 to V12 | P3 | — |
| R1-6, R2 P1-B, author's G1 and G2: label-shaped body text | the reference side takes no labels. Body text that A2 took as a label is released, as often as the reference side has that word before that line | R6, R7, A2' | **1, –, 1** each (4/5; 10/11; 8/9; 0.25) (E20) |
| R2 P1-B: unit "1 a b", first lines "1 a" and "a b" | R6 takes no labels; `ℓ` releases the output's label | R6, R7 | **1, –, 1** (1/2 or 1) |
| R2 P1-C: a claim splits the body's own header copy | `o_λ` is counted on the final body stream | C4 | **1, 1, 1** (0.8, 1, 1); P5 holds (E22) |
| R2: a note inline in both merged copies | Q109 (a) with the mechanics fix: held footnote-only occurrences are holes in step T and C3, and neutral inside an absorbed copy | T-ii, C3 | **1, –, 1** (4/7, –, 1) (E23); E16 holds |
| R2 P2-2: a body sentence left equal to a header text with an inline note | no local fix; recorded as limit L3 (X9) | §8 | 0, 1, 0 (same) |
| R2: wildcards in R6 instead of B2 (a) | not taken; (a) stays (§5) | B2 | — |
| R2: scrambled header words credited through C2 | no fix within a multiset metric; recorded as limit L4 (X10) | §8 | 1, 1 (same) |
| R2 and R1, determinacy | B1 reads intact occurrences and labels as holes. A cut word's outside piece joins stretches on its side. C2's credit needs no choice of LCS. R6 takes no labels | B1, C2, R6 | — |
| R2: tests that need no internals | the allocation report and tests T1 to T3; a test for each property | §2.8, §3.6 | — |
| R2, round-2 finding 6, and Q105 | four candidate rules worked through on the same examples | §7 | — |
| Decision Q65 (b) | allowance `3n`; elements in absorbed copies are free; reading to confirm: their back-links too | R5, C5 | `pipe-dup-md-all-four` **1.0** (21/22 read literally) |
| Decision Q109 (a) | as above | C3 | — |

Version 3's own §1 (changes since version 2) is in git (`863ebdb`). The appendix summarizes the
earlier versions.

## 2. The definition

### 2.1 Inputs

**Reference** (the tree only):

- **R1 Units.** A *unit* is one of these, as Q87 (a) lists them:
  - a heading;
  - a paragraph;
  - a list item;
  - a whole table cell, with all its paragraphs (policy §4).

  Tokens follow policy §5; a footnote reference contributes nothing. `B` is the multiset of body
  tokens. Step T's body *words* are 1.2.0's (`run_words`).
- **R2 Requirements.** A *header/footer text* is a region with at least one token. Regions with
  equal token sequences are one *distinct* text (policy §2).
  - Its *lines* are the paragraphs of the first region that carries it (Q92).
  - The paragraphs of every further region carrying it are *copy lines* (Q98, the reading of
    "distinct").
  - A *footnote text* is a footnote with at least one token; its lines are its paragraphs.
  - A **requirement** is one line of one distinct header/footer text or footnote.
  - Requirement order: footnotes in tree order, then header/footer texts by first appearance;
    lines in order.
- **R3 Line texts.** Lines (requirements and copy lines) with equal tokens form one *line text*
  `λ`. `d_λ` is its number of requirements; each needs its own occurrence (Q94). A line text is
  *footnote-only* if no region line has it.
  - **Order `O_F`:** footnote line texts before header/footer line texts.
  - Within each group: more tokens first, then by the first line in requirement order (copy
    lines last).
- **R4 Merged values** (`text_f1` only), as 1.2.0 without regions:
  - `extra_v` = Σ (k − 1) over the merged cells holding `v`;
  - `own_v` = the non-overlapping occurrences of `v` inside single units.
- **R5 Allowance** `A = 3n`, where `n` is the number of footnotes (Q65 (b): the allowance is not
  raised; markers inside absorbed copies are free instead, C5).
- **R6 The body's own count `b_λ`.** Run A1 and A3 on every body unit's tokens: plain tokens,
  which may be cut anywhere, with nothing kept or set apart. Count the occurrences of `λ` left
  standing. **No labels on the reference side:** a unit's first word is content, as the tree
  says (round 3, R2 P1-B).
- **R7 Label-shaped body text `ℓ_{λ,w}`** (round 3, R1-6, R2 P1-B, G1, G2). For a footnote
  first-line text `λ` and a *label shape* `w`, `ℓ_{λ,w}` counts the A1 occurrences of `λ` (before
  A3) in body units that begin at the unit's second word, where either:
  - the first word is typed text with a label shape in A2's grammar, punctuation included
    (Q96, Q97), and `w` is that text; or
  - the unit's first inline is a footnote reference followed by whitespace, and `w` is
    *marker-only*.

  In S1 the second case never occurs: the generator places a reference only directly after a
  non-space character (`footnotes.py`, `unit_anchors`; `mixed_long.py`, `cell_anchors`).

**Output** (projection 4, normalized per policy 0.2):

- **O1 Blocks.** A block is a maximal stretch of text not interrupted by the start or end of an
  element in `html_dom._BLOCK`, except `br` (whitespace, policy §4). Back-links of Markdown
  footnotes stand in a block of their own. Output order: blocks, then position.
- **O2 Words.**
  - A *marker word* holds marker-shaped elements (Q76); its readings are those Q58 (c) allows.
  - Its *set-apart reading* sets every element apart.
  - A *marker-only word* has nothing outside its elements.
  - A reading gives running tokens and elements set apart; an element *kept* is read as content.
- **O3 Pieces** (round 3, R1-1, R2 P1-A). A word may be cut at a token boundary:
  - a plain word at any boundary of its tokens, as in 1.2.0;
  - a marker word at any boundary of its set-apart reading.

  Each element belongs to the token directly before it in its word, or to the word's first token
  if none precedes it. The parts of a cut word are its *pieces*; an uncut word is one piece. A
  piece cut from a marker word has its elements set apart. Words are cut only where an
  occurrence begins or ends.

### 2.2 Step A: identify

- **A1 Occurrences** (1.2.0's repeated-text matching, per block). For each line text `λ`, an
  occurrence is a run of consecutive pieces whose running tokens, on one reading, are exactly
  `λ`.
  - A plain token matches one token.
  - An uncut marker word stands for a whole stretch that one of its readings spells.
  - Cut pieces use the set-apart reading (O3).
  - An occurrence contains every piece that any of its elements reaches into.

  Occurrences are found left to right from the first token where one begins. Among candidates,
  take the one that ends first, then the one that uses the fewest pieces holding an element, then
  the one that sets apart the fewest elements, then the one that keeps earlier elements. The
  reading so chosen is the occurrence's *tentative reading*.

  **Q102:** an occurrence all of whose tokens come from kept elements of marker-only words (a
  marker-shaped occurrence of a one-token header or footer such as "1") counts only if it fills
  its block.
- **A2 Labels** (Q85 (b), as recommended; Q96 (b)). The first word of a block is the *label* of
  every occurrence of a footnote's first line that begins at the block's second word, provided
  the word has a label shape:
  - a marker-only word (its elements marker-shaped: `<sup>1</sup>`, `[^1]`, `¹`); or
  - a plain word whose text, read as plain text, is marker text of the versioned marker grammar
    (`html_dom._MARKER_TEXT`). That grammar allows:
    - a number of one to three digits, a letter, a roman numeral, or one to three of
      `* † ‡ § ¶`;
    - several of these joined by commas, semicolons or hyphens;
    - an optional opening bracket or parenthesis, and an optional closing one.

    Examples: "1", "(1)", "[1]", "1)", "*", "1,2" (Q96).

  A word made of such a shape plus punctuation characters only ("1.", `<sup>1</sup>.`, "¹)") is a
  label as a whole, punctuation included (Q97). A label belongs to its occurrence. It is never
  content and never counts toward `A` (Q95), whatever happens to the occurrence later. Three
  cases make "directly before" exact:
  - *The note is found whole and stays intact.* The word before it, if it is first in its block
    and label-shaped, is its label.
  - *The note is not intact* (dropped in A3) *or is found only in part.* There is then no
    occurrence for a label to belong to, so there is no label. Step T reads the word like any
    other word.
  - *The note's own text begins with label-shaped text* ("1990 was the first year."). A1 finds
    the occurrence first, so that text belongs to it. Only a further word before the occurrence
    can be its label (`1 1990 was …`).
- **A2' Release** (R7; this keeps Q96 (b) and Q100 "never"). For each footnote first-line text `λ`
  and label shape `w`, take the first `ℓ_{λ,w}` occurrences of `λ`, in output order, whose label
  matches `w`. A typed label matches when its text is `w`; a marker-only label matches
  "marker-only". Each of these occurrences loses that label. A released word is an ordinary word
  of its block, unless it is still the label of another occurrence. The reasoning: where the tree
  says that very word stands before that very line in the body, the word is content.
- **A3 Overlaps.** Two occurrences *overlap* if they share a token or one holds the other's
  label. In each block:
  - Suppose some non-empty set of pairwise non-overlapping occurrences, with their labels,
    contains every piece of the block except marker-only words. Then the block is a **furniture
    block**. Its *cover* is the set chosen by these criteria, in order:
    1. fewest *filler words* (marker-only words that are neither in an occurrence of the set nor
       its label);
    2. fewest kept elements;
    3. fewest occurrences;
    4. line texts earliest in `O_F`, compared position by position.

    Occurrences overlapping the cover are dropped. (Limit L1, §8: no order of criteria 1 and 2
    serves both shapes found.)
  - Otherwise, occurrences are taken in order `O_F`, left to right within a line text. One that
    overlaps an occurrence already taken is dropped.

  The occurrences left are **intact**. Dropped ones are no longer occurrences.

### 2.3 Step B: the body first, under the shield

- **B1 What the body needs.** *Outside words* are the pieces in no intact occurrence and no label.
  - Step T reads them alone. In this read, every intact occurrence and every label is a *hole*:
    it is skipped and its neighbours are adjacent, in the merged-value searches too (round 3,
    determinacy).
  - `C_out` is the running tokens of that read.
  - `need[t] = max(0, B[t] − C_out[t])`.
- **B2 Claims** (Q89 (c), Q90). For each line text `λ` in order `O_F`, go through its intact
  occurrences **without a label**, in this order: outside a furniture block first, then inside an
  output table cell first, then earlier. **An occurrence with a label belongs to its footnote and
  is never claimed** (Q100). The body *claims* an occurrence `o` when **it needs all of it**,
  tested in this order (round 3, R1-2):
  - **(b)** If fewer than `b_λ` occurrences of `λ` have been claimed under (b), and every
    tentative token of `o` is needed, `o` is claimed under (b). Example: a title equal to the
    running header.
  - **(a)** Otherwise, `o` is claimed under (a) if some other reading of its pieces gives at
    least one running token, all of them needed. If several qualify, take the one with the most
    running tokens, then 1.2.0's reading order (earlier elements kept). Example:
    `Rev.<sup>1</sup>` read with the reference set apart, beside a footer "Rev. 1". A reading that
    sets everything apart gives no token, so a footer "[1](#p1)" is never claimed this way.

  "All needed" means that each token's count is at most `need[t]`. After a claim, `need` falls by
  the tokens of the reading that qualified (the tentative reading under (b), the chosen one under
  (a)), never below 0. `claimed_λ` counts the claims under (b).
- **B3 Credit.** Go through requirements in order `O_F`, then in requirement order. Each takes one
  intact, unclaimed, uncredited occurrence of its line text, preferring:
  1. for a footnote's first line, one that is labelled;
  2. one in a furniture block;
  3. one not inside a table cell;
  4. one with the fewest kept elements;
  5. the earlier one.

  **An occurrence inside an output table cell never credits a header/footer requirement**
  (Q101). It can still be claimed (B2), held, and absorbed (C3, C4). Footnote requirements are
  not affected, since a note may be written inline in a cell.

  Q101 is accepted on a condition: every header and footer of the corpus is plain paragraphs, as
  the S1 generator writes no tables in regions. A corpus whose headers or footers contain tables
  reopens the rule.

  A requirement left without an occurrence is *uncredited*.
- **B4 Held.** Intact occurrences that are neither claimed nor credited are *held*. They keep
  their tentative reading and stay out of the body.
- **B5 The body stream** is every piece that lies in no credited or held occurrence and is not a
  label. Step T reads it once more, from scratch. The *final readings* are this reading plus the
  tentative readings of credited and held occurrences. `C` is the body stream's running tokens.

### 2.4 Step T: how the body stream is read

These are 1.2.0 steps (a) to (e), with only these changes:

- **T-i** The repeatable texts are the merged values (R4), with own count `own_v` and allowance
  `own_v + extra_v`. The reference of step (b) is the body words.
- **T-ii** Every occurrence search of step T (in B5) and of C3 skips these, and the tokens on
  either side become adjacent ("a [note] b" holds "a b"):
  - credited occurrences;
  - labels;
  - held occurrences of footnote-only line texts (Q109 (a), round 3, review 2).

  Held occurrences of other line texts stay visible to these searches as decided tokens (round
  2, review 2, finding 4; E16). A piece cut by an occurrence still counts as itself for step
  (b)'s room.
- **T-iii** Step (b)'s criteria, in this order:
  1. most words with text of their own placed;
  2. most other words placed;
  3. fewest copy slots;
  4. most *marker-only* words placed on a stretch they stand for in an occurrence taken (round
     1, review 1, F3);
  5. most elements kept;
  6. most words with text of their own placed on such a stretch;
  7. the last tie: marker words in output order, where at the first that differs, placed comes
     before not placed; then the reading that keeps an earlier element; then a body word before
     a copy slot.
- **T-iv** Step (c) finds occurrences as 1.2.0 states: decided tokens first, then those needing an
  undecided word, taken in output order up to the allowance. A1's last criterion is its last tie.
- **T-v** Typed list labels (ADR 0022 A4) are judged after step A, on body-stream words only.

### 2.5 Step C: the tally

- **C1** `matched = Σ_t min(C[t], B[t])`. The pool `P` is `C − matched` (per token) plus the
  running tokens of held occurrences.
- **C3 Merged copies** (Q83 (a)). Go through the values in R4 order.
  1. `occ_v` is the number of occurrences of `v` in all blocks on the final readings (T-ii), in
     output order, with earlier values' absorbed positions masked.
  2. `surplus_v = min(extra_v, max(0, occ_v − own_v))`.
  3. `copies_v = min(surplus_v, min over t of ⌊P[t]/v[t]⌋)`.
  4. `P −= copies_v·v`. These tokens are neutral.

  The first `own_v` occurrences are the body's. The first `copies_v` after them are the
  *absorbed copies*.

  **Q109 (a):** a held occurrence of a footnote-only line text is part of an absorbed copy if it
  lies between the copy's first and last token, or directly beside the copy in the same block.
  It then leaves `P` with the copy and is neutral. Anywhere else, a note text written again stays
  in `P` (Q93).
- **C4 Repeated header and footer lines.** Go through each region line text `λ` in order `O_F`.
  - Correction term: `K_λ = max(0, b_λ − claimed_λ − o_λ)` if `need[t] = 0` for every token `t`
    of `λ` after B2 (round 3, R1-3, R2 P2-1). Otherwise `K_λ = 0`.
  - `o_λ` counts the whole occurrences of `λ` in the final body stream (B5). They are taken
    inside blocks, on the final readings, with holes as in T-ii. Occurrences that lie inside an
    occurrence of `λ` claimed under (b) are left out (round 3, R2 P1-C).
  - `s_λ = max(0, held_λ − K_λ)`.
  - `c_λ = min(s_λ, min over t of ⌊P[t]/λ[t]⌋)`.
  - `P −= c_λ·λ`. These tokens are neutral.

  The correction keeps a held copy that is really the body's own text from passing as a header
  copy when stray tokens stood in for that text (round 1, review 1, D1). It applies only when the
  body lacks none of the text's tokens, so a damaged body text is not charged twice. Held copies
  of footnote-only line texts stay in `P` (Q93), except under Q109 (a) in C3.
- **C2 Partial credit** (Q99: the best single stretch; the rule itself is Q105, §7). Go through
  each uncredited requirement, in order `O_F`, then in requirement order.
  - A *stretch* is a run of consecutive tokens on the final readings, inside one block. It is made
    of pieces that lie in no intact occurrence (credited, held or claimed) and are no label, and it
    does not cross such a piece. The outside piece of a cut word belongs to the stretches on its
    side (round 3, determinacy).
  - The rule (Q105) gives a similarity and a threshold. The *best stretch* has the best
    similarity, then is the shortest, then the earliest.
  - `m` is the length of the longest common subsequence of the stretch `s` and the line `λ`.
    For each token type `t`, `k_t = min(P[t], s[t], λ[t])`. If `Σ k_t > m`, lower the `k_t` of
    the types whose first position in `λ` comes last, until `Σ k_t = m`. Let `c = Σ k_t`.
    This needs no choice among several longest common subsequences (round 3, determinacy).
  - If the best stretch passes the threshold, the `k_t` tokens leave `P` and are neutral, and the
    requirement is credited with a *weight*: `c` under the share rules, or `min(c, (1 − NL)·|λ|)`
    under the ANLS rule (§7). Below the threshold it gets nothing, and the stretch's tokens stay
    in `P`.
- **C5 Markers** (Q95, Q65 (b)). Elements are counted as follows.
  - An element set apart in a piece of the body stream counts.
  - These are free:
    - an element in a piece of an absorbed copy (Q65 (b));
    - an element in a piece of a credited or held occurrence (Q95);
    - every label;
    - as many back-links as there are elements freed in absorbed copies (`copy-backlinks`: the
      reading of Q65 (b) for the maintainer to confirm, §7).
  - "In a piece of" an occurrence or copy includes an element glued directly before its first
    token or directly after its last. A marker-only word standing apart beside it is not inside
    it, unless it is its label.
  - Counted elements are taken in output order. The first `A` are free; each further one adds its
    set-apart tokens to `counted`.
- **Result.**
  - `extra = |P|`.
  - `n_output = matched + extra + counted`.
  - `P = matched/n_output` (0 if `n_output = 0`), `R = matched/|B|`,
    `F1 = 2·matched/(n_output + |B|)`.
  - `region_recall` and `footnote_recall`: for each requirement, all its tokens if it is
    credited, else its C2 weight; divided by all requirement tokens of that kind.
  - Each metric applies when its reference has a token.
  - A failed attempt scores 0 on each metric that applies; an empty output scores 0, 0, 0.
  - `text_f1` is bumped in WP2; the two new metrics start at 1.0.0.

### 2.6 The terms of the decision, exactly

- **An identified whole occurrence** is an occurrence found by A1: every token of one line,
  contiguous, inside one block, on one reading of its pieces. A fragment is never one.
- **Intact** means identified and left standing by A3.
- **The body needs all of it** when B2 (b) or (a) holds. The body then takes the whole
  occurrence; otherwise it takes none of it, and a token it lacks is lost (`text_f1` recall).
- **Not intact** (a word cut out of a footer copy, a word inserted, a line split over two blocks,
  an occurrence dropped in A3): its pieces are outside words. The body uses what it needs of
  them; the rest goes to `P`, where C2 can credit it. **This is where P3 fails.** Cutting one word
  out of an intact copy hands the copy's other words to the body (V1). The maintainer accepted
  this with Q89 (c).

### 2.7 Decisions at the rules, and the parameters left

| Rule | Decision |
|---|---|
| B (the order of the whole step) | Q89 (c): body first, intact furniture shielded |
| B2 (b), `b_λ` | Q90: the body's own count comes first |
| R2, lines | Q92: line by line |
| C4, held footnote copies | Q93: a note written again costs precision |
| R3, `d_λ` | Q94: each requirement needs its own occurrence |
| C5, A2 | Q95: markers inside found furniture, and labels, are free |
| A2, typed labels | Q96 (b) |
| A2, punctuation | Q97 |
| R2, copy lines | Q98 (c), the reading of "distinct" |
| C2 | Q99: the best single stretch, zero below a threshold |
| B2, labelled | Q100 "never" |
| B3, cells | Q101 "no", with the corpus condition |
| A1, marker-only occurrences | Q102 |
| (none: no structure hint) | Q103: X2 is a known limit |
| R5, C5 | Q65 (b) |
| T-ii, C3 | Q109 (a) |
| Readings of marker words (O2, A1, T) | Q58 (c) |

Written under the log's recommendation, not yet decided (metric definitions from the WP1 review,
proposed for WP2): Q76 (marker runs, O2), Q79 (brackets around an inline note), Q83 (a) (whole
copies, C3), Q84 (`occ_v` in any block), Q85 (b) (a label is never content, A2), Q86 (step
(d) unchanged), Q87 (a) (units, R1, R6, R7). §7 lists their alternatives.

| Name | Question | Readings | Written under |
|---|---|---|---|
| `partial-rule` | Q105 | `lcs-0.5`, `lcs-0.5-two`, `lcs-0.8`, `anls-0.5` (§7) | all four worked; the maintainer's |
| `copy-backlinks` | Q65 (b), its reading | free / counted | free (recommended; §7) |

### 2.8 What the scorer reports, for the tests

Besides the metrics, the scorer returns an *allocation report*. It is deterministic and
identical for identical outputs. It holds:

- each output piece's role: outside or body stream, claimed under (a) or (b), credited (with the
  requirement), held, label, released label, absorbed (C3, C4 or Q109), C2-credited, or extra;
- each requirement's credit: whole, partial with its stretch and weight, or none;
- the counted and free elements;
- per token type: `matched`, `extra`, `neutral` and `credited`.

The tests of §3.6 read it. It reports the scorer's own decisions, not hidden state.

## 3. Properties, and how WP2 tests them

The maintainer asked for P1 and P2 and accepted that P3 fails in constructed cases (Q89).

### P1. A tree's own rendering, in every accepted form, scores 1.0 on every applicable metric

**Holds, except limit L1 (§8), which the S1 generator cannot produce.** The rendering
(`reference_markdown.py`) works like this:

- (i) Every unit is a block of its own, except that a table footnote's first paragraph follows
  its label `<sup>N</sup>`. Back-links stand in a block of their own.
- (ii) Every region is written once, so a text carried by `r` regions is written `r` times;
  every footnote is written once.
- (iii) References stand only in body units, glued to the preceding character, and each
  footnote is referenced once.
- (iv) Tables use spans.

The *accepted forms* vary this: merged cells duplicated with or without their markers (policy
§4.1), notes written inline at the reference (§2), also in every duplicated copy (Q109), labels
typed or marker-shaped with punctuation (Q96, Q97), and headers written more often (P4). Read as
the tree means it (references, labels and back-links set apart, content kept), the rendering's
running tokens are `R* = B + D + S`, where `D` is the requirements' tokens and `S` the further
copies.

1. **Both sides resolve alike.**
   - **Occurrences.** On the set-apart reading, a body block's tokens are its unit's tokens. A1
     may cut every piece at every token boundary of that reading (O3), as R6 cuts unit tokens, so
     the occurrences A1 finds on that reading are R6's (round 3, R1-1).
   - **Labels.** A body unit's first word is written verbatim. Where A2 takes it as a label, R7
     counted the same `(λ, w)`, and A2' releases a label of that shape. For a typed `w` the
     release hits exactly that occurrence, since renderings write no typed labels elsewhere. For
     a marker-only `w` it may hit a table note's label instead, which swaps one marker-only word
     for another.
   - **A3.** It therefore sees label-free body blocks, as R6 sees label-free units, and treats
     them alike. A cover on the tree reading has no filler (glued references belong to a piece)
     and keeps nothing, and elsewhere both sides use `O_F`.
   - **Spurious occurrences.** Other readings can only add *spurious* occurrences (a kept
     reference spelling "Rev . 1"). On the tree reading these hold body tokens only. If one wins
     an overlap against a body occurrence, that occurrence's pieces become outside words.
   - **Furniture blocks.** In a furniture block, the tree cover (the line and its label) has no
     filler and the fewest kept elements, so it stands.
2. **The body gets `B`.** Outside words, read by step T, give body tokens only.
   - An intact occurrence in a body block holds body tokens that nothing outside supplies, so B2
     claims it: by (b), tested first, when R6 counted it (step 1); a spurious one by (a), on the
     tree reading.
   - Where B2 claims a furniture copy of the same line instead, the body's own occurrence stays
     and is credited or held in its place, with the same tokens.
   - A released word is an outside word and supplies its own token.
   - So `matched = |B|`, and `need` is 0 after B2.
3. **Every requirement is credited.** By (ii), each line text has at least `d_λ` copies in
   furniture blocks. Each claim of a copy leaves a body occurrence of the same line in its place.
4. **Nothing is extra.** `P` holds only held occurrences: the copies `S`, or body occurrences
   swapped in step 2.
   - Since `need` is 0, C4's correction applies, and `b_λ ≤ claimed_λ + o_λ`. Each body
     occurrence of `λ` is claimed under (b), or replaced by a claimed copy, or knocked out by a
     spurious occurrence. In the last case the spurious occurrence's claim puts its pieces into
     the body stream, read on the tree reading, where `λ` is contiguous and `o_λ` counts it (round
     3, R2 P1-C).
   - So `s_λ = held`, and C3 and C4 empty `P`.
   - In the duplicated form, a note written inline in a copy is neutral with it (Q109 (a), E23).
5. **Markers.**
   - Counted elements are in the body stream: one reference per footnote, and one back-link per
     Markdown note, so `2n ≤ A`.
   - These are free: labels, elements in credited or held occurrences (Q95), elements in absorbed
     copies (Q65 (b)), and their back-links (`copy-backlinks`).
   - A release or a swap replaces one set-apart element with another.

§4 works the shapes that broke P1 in some version: E10, E13, E14, E19, E20, E22, E23. Under
`copy-backlinks` "counted", the duplicated Markdown form with three or more copies falls short
(`pipe-dup-md-all-four`: 21/22). **Test:** see §3.6, T-P1.

### P2. A loss shows in the metric where it happened

**Statement.** Let `F` be a faithful output, scoring 1.0 on every applicable metric. Change it
once:

1. delete body tokens that lie in no intact occurrence: only `text_f1` falls;
2. delete or damage copies of a header, footer or footnote: only that metric falls;
3. add tokens found in no reference text: only `text_f1` precision falls;
4. write a footnote again outside a sanctioned copy: only `text_f1` precision falls (Q93).

**Why (1) holds.** The deleted tokens raise `need`. An intact occurrence holding them is taken
only if the body needs all of it (B2), which a lost token or word inside a sentence never makes
true, except in the exceptions below. Credits and copies are untouched. C4's correction no
longer fires when the body lacks a token of the text, so a damaged body copy of a repeated
header costs only its lost tokens (E21).

Two checks: "Results hold." with its full stop lost, beside an intact note, scores **0.8, –, 1**.
The 100-token body with five lost full stops, beside a footer on ten pages, scores **190/195**.

**Exceptions** (the loss lands elsewhere or nowhere). Each needs the body and a furniture line to
share a whole text, or a marker. §8 gives each its scope.

| # | Shape (smallest) | Scores (policy) | Cause | State |
|---|---|---|---|---|
| X1 | Title "Annual Report" equal to the running header; title lost; header written once | 1, 0 (R falls, 1) | B2 (b): the body owns the text | Q90 |
| X2 | As X1, with the header written twice | 1, 1 | the same | Q103 |
| X3 | Body word "Page" lost; footer "Page [1](#p1)" written once | 1, 0 (2/3, 1) | B2 (a) | Q110 |
| X4 | removed by Q100 | — | — | — |
| X5 | removed by Q101 | — | — | — |
| X6 | The output joins two units into one block, so a header line arises across them; header missing | the body loses the line's tokens; header credited | Q87 residual | Q87 |
| X7 | A copy damaged below the threshold | its tokens are also extra in `text_f1` | C2 | Q99, Q105 |
| X8 | X3 with the footer written twice (round 3, R1-4) | 1, 1, 1 (2/3, 1, 1) | B2 (a) | Q110 (L2) |
| X9 | Body "See the Annual Report"+ref, note "2024" inline, header "Annual Report 2024"; "See the" lost | 0, 1, 0 (2/3, 1, 1) | A3: the block is a cover | Q110 (L3) |
| X10 | Header "Annual Report 2024" dropped, its words written scrambled; body "Annual Report for 2024" | 1, 1; ANLS 1, 3/4 (8/11, 0) | C2 credits by token type | Q110 (L4) |
| X11 | A unit that begins with a separate reference, followed by a table note's first line, is lost while that note is kept | 1, –, 2/5 (2/5, –, 1) | A2' releases the note's label | Q110 (L5) |

Merged copies are no exception, but worth knowing: a body token lost while a sanctioned copy holds
it is matched from the copy, whose other tokens then count as extra. The loss stays in `text_f1`,
as precision. **Test:** T-P2.

### P3. Deleting content never raises a recall (SPEC §3.6)

**Fails, as accepted with Q89 (c).** The smallest counterexamples, one per cause:

| # | Tree | Output → after deleting | Before → after | Rule |
|---|---|---|---|---|
| V1 | body "a b", footer "b c" | `a` \| `b c` → delete "c" | `text_f1` R 1/2 → 1 | any |
| V2 | body "a b", footer "a b" | `b` \| `a b` → delete block `b` | `text_f1` R 1/2 → 1 | any |
| V3 | body "a b c", header "a c" | `a b c` → delete "b" | `region_recall` 0 → 1 | any |
| V4 | merged "a b c d" (rowspan 2), paragraph "a"+ref, note "b c d e" | both copies and the paragraph, note dropped → delete the paragraph | `footnote_recall` 0 → 3/4 (the copy is no longer absorbable, so "b c d" is free for C2) | all |
| V5 | body "z", note "a b", header "b c" | `z` \| `a b c` → delete "a" | `region_recall` 1/2 → 1 | any |
| V6 | body "Chapter 1 ends"+ref, note "Note." | `Chapter ends¹.` \| `¹ Note.` → delete "Note" | `text_f1` R 3/4 → 1 | any |
| V7 | body "z", note "a b c d" | `z` \| `a b x x x c d` → delete "x x x" | `footnote_recall` 0 → 1 (`lcs-0.8`: similarity 8/11 before); 4/7 → 1 (`anls-0.5`: `NL` 3/7 before) | `lcs-0.8`, `anls-0.5` |
| V8 | body "Results"+ref+" hold." and "Checked twice.", note "Checked twice." | `Results¹ hold.` \| `¹ Checked twice.` → delete the label | `text_f1` R 1/2 → 1 (Q100) | any |
| V9 | body "z", header "a b c d e" (round 3, R1-5) | `z` \| `a b c` \| `a b q q q c d` → delete "q q q" | `region_recall` 3/5 → 4/5 (a better stretch) | `lcs-0.5`, `lcs-0.5-two`, `anls-0.5`; for `lcs-0.8` a 10-token header with blocks of its first 8 and of its first 9 plus 2 inserted: 0.8 → 0.9 |
| V10 | note "a b c" missing (round 3, R2) | `z` \| `a b` \| `a b x y c` → delete "y" | `footnote_recall` 2/3 → 1 (share), 2/3 → 3/4 (ANLS) | all |
| V11 | note "a b c d" and header "a w" missing (round 3, R2) | `z` \| `a b` → delete "b" | `region_recall` 0 → 1/2 (the note's fragment falls below the threshold and frees "a") | `lcs-0.5` only |
| V12 | note "a b c d e f" missing | `z` \| `a b x c d e` → delete "x" | `footnote_recall` 2/3 → 5/6 (the similarity rises; no crossing, same fragment) | `anls-0.5` only |

**What can be proven.** Say a deletion *keeps the allocation* when all of these hold:

- every intact occurrence stays intact or vanishes whole;
- no label is taken or released;
- B2 claims the same occurrences;
- `copies_v` and `c_λ` do not change;
- for each uncredited requirement, the best stretch stays the same stretch, less the deleted
  tokens, and stays on the same side of the threshold; under ANLS its similarity also does not
  rise.

With readings held fixed, such a deletion never raises any recall:

- The body stream loses tokens and none comes in, so `matched` cannot rise.
- Credits draw on the same or fewer occurrences.
- `P` loses tokens and the same copies are absorbed, so C2 credits no more.

V1 to V12 each break one of these conditions.

**Proposed wording for SPEC §3.6** (Q106, the maintainer's to approve):

> Deleting output never raises `text_f1` recall, `region_recall` or `footnote_recall`, with the
> reading of every output word held fixed, unless the deletion:
>
> - creates, breaks or exposes a complete copy of a header, footer, footnote or merged-cell text;
> - changes which complete copies the body takes (removing a footnote's label can do this, since
>   a labelled note is never the body's);
> - changes how many copies count as sanctioned repetitions; or
> - for a text found nowhere whole, changes which fragment of the output is its best match,
>   moves such a fragment across the partial-credit threshold in either direction, or (under a
>   rule whose credit is a similarity) raises that fragment's similarity.
>
> ADR 0028 §3, P3, lists the smallest case of each. For a document without headers, footers,
> footnotes or merged cells, deleting output never raises `text_f1` recall.

The last clause after "or" is needed only under `anls-0.5`. **Tests:** T-P3 and T1 to T3, §3.6.

### P4. Writing a header or footer again changes no score

**Holds when `held_λ ≥ K_λ` before the copy is added**, which always holds when `K_λ = 0`.
Adding a block that holds exactly that line, spelled any way A1 finds it, makes a furniture
block whose cover is the new copy. The outside words, `need` and the claims do not change (B2 or
B3 may pick the new copy instead of an equal one, with the same tokens). Held occurrences grow by
one and `P` by `λ`, and C4 (or C3, where a merged value equals `λ`) neutralizes the new copy. Its
markers are free (Q95).

The exception is D1's shape. The body's own copy of `λ` is missing while stray tokens supply its
words, so `K_λ > 0`. Then the first `K_λ` held copies are read as the body's text, and the stray
tokens as extra. Round 3's R1-3 shape no longer fires the correction (E21). **Test:** T-P4.

### P5. A footnote's marker or label never changes a score

**Holds** for an output that holds every body word, with counted elements within `A`:

- a reference in the body is set apart by step T and counted;
- gluing it to a word or separating it changes no occurrence on the set-apart reading (O3);
- a reference moved to form a spurious occurrence is claimed by B2 (a) and set apart;
- moving a reference into a body copy of a header (round 3, R2 P1-C) changes nothing (E22);
- a label, marker or typed, is free and never content while it stands before its note, unless
  A2' releases it.

**Not covered:**

- A typed label moved away from its note is plain text again: content, so precision falls.
- In an incomplete output, a reference standing as a word can still be read as a lost body word
  (1.2.0's benefit of the doubt); a label cannot.
- Separating a reference by a space inside L1's shape changes A3's cover (§8). **Test:** T-P5.

### 3.6 How WP2 tests each property (Q108 (b))

| Test | What it checks | Needs internals? |
|---|---|---|
| T-P1 | Generated trees whose body, header, footer, footnote and merged-cell texts overlap (shared words, one text inside another, label-shaped first words, references after punctuation, overlapping note and header texts). Each tree is rendered in every accepted form (§3, P1), and every applicable metric must be 1.0. Trees in L1's shape are generated and expected at L1's values. | no |
| T-P2 | From each T-P1 output, single defects of the four kinds of P2. The metric pattern must hold; trees in an X-shape (detected from the tree) expect the listed values. | no |
| T-P3 | V1 to V12 as fixed cases. Self-consistency: random deletions whose before/after allocation reports show the allocation kept never raise a recall. | the report (§2.8) |
| T1 | Per-type identity (round 3, R2). A token type `t` that no line text and no marker-shaped element can supply (a word of two or more letters that is no roman numeral and no label shape). With readings fixed, shuffling, merging or splitting blocks leaves `matched[t] = min(R[t], B[t])`, where `R[t]` is the output's count. | the report's per-type `matched` |
| T2 | Deletions built from the rendering (round 3, R2). Delete `k` body tokens of such a type, at places where no new run of a line text arises: recall falls by exactly `k/|B|`, precision stays 1, and both furniture recalls stay 1. Delete one of several copies of a header line: nothing changes. | no |
| T3 | Conservation: matched + extra + neutral + credited equals all running tokens of the output on the final readings. | the report |
| T-P4 | Add one copy of a header or footer line to T-P1 outputs: no metric changes. | no |
| T-P5 | In T-P1 outputs, move, glue, separate or respell references and labels, with counted elements kept within `A`: no metric changes, outside L1. | no |
| Fixtures | The 185 reviewer cases (expected values as re-derived in §6), every counterexample of the three paper rounds, and E1 to E24. | no |

## 4. Worked examples

Notation:

- `|` separates blocks; `¹` is a marker-shaped element; `[1](#p1)` is a link into the document.
- Scores are `text_f1`, `region_recall`, `footnote_recall`, with "–" where a metric does not
  apply.
- Trees are the reviewers' files named in brackets.
- "Same" means the version 3 derivation still holds step for step.

| # | Case | Version 4 | Changed? |
|---|---|---|---|
| E1 | Label before, between and after copies of the footer "Page [1](#p1)" (`reviewer3-footer-vs-label`) | **1, 1, 1** | same |
| E2 | Header and footer sharing "Draft [1](#v1)", written 1 to 3 times (`reviewer4-shared-region-text`) | **1, 1, 1**; `drops-second-paragraph` 0.6, 1, 1 | same |
| E3 | `<sup>1</sup><sup>2</sup>` against the footer "Page [12](#p12)" (`reviewer5-pair-against-copy`) | **1, 1, 1**; `…-drops-sentence` 0.6, 1, 1 | same |
| E4 | Header "Draft Report" across a heading and a paragraph (`reviewer5-accidental-body`, `-rendering`) | at the top 1, 1; at the page break 1, 1; missing **1, 0**; the footnote variant 1, 1, 1 | same |
| E5 | Running title = title heading (`reviewer3-footer-repeat`) | title only: B2 (b) claims it, **1, 2/3, –**; header line and title: 1, 1, –; three times 1, 1, – | same |
| E6 | The body lost "2"; footer "Page [2](#p2) of 5" written three times | the copies are shielded; `need[2] = 1`, so no correction: **24/25, 1, –** | same |
| E7 | Note inline, at the end, missing; a label beside a lost number | 1, –, 1; 1, –, 1; in parentheses 0.8 (Q79); missing 1, –, 0; label **6/7, –, 1** | same |
| E8 | Merged "Wert" duplicated with Markdown references | the copy's reference is free (Q65 (b)): **1.0**; footnote 1 | value as under (c) |
| E9 | Header "Annual Report 2024" missing; half written; whole plus a stray half | 1, 0; half: **1, 2/3** under all four Q105 rules; whole + stray: 0.75, 1 | the 0.85 case is gone |
| E10 | `Rev.<sup>1</sup>` in a cell, footer "Rev. 1", note "Note." | B2 (b) fails (`b = 0`); (a): set apart, "Rev ." is needed: **1, 1, 1** | same |
| E11 | Cell "Draft Report" rowspan 2 duplicated; header "Draft" | **1, 1**; header after the table 1, 1 | same |
| E12 | Inline note "a b c"; header "b c" | **1, 1, 1**; header dropped 1, 0, 1 under every rule | same |
| E13 | "Draft." plus reference; header and footer "Draft" | A1 now cuts "Draft" out of `Draft.[1]`; B2 (b) claims it; C4 `K = 0`: **1, 1, 1** | mechanism (no `o_λ` needed) |
| E14 | "a b c" plus reference; note "a b"; header and footer "b c" | "b c" ends at the uncut word `c[1]`; no cover; the note comes first, as in R6: **1, 1, 1** | same |
| E15 | Letterhead "ACME" / "Berlin" on one line; "ACME Group" duplicated | **1, 1** | same |
| E16 | Cell "Draft Report<sup>1</sup>" rowspan 2 duplicated; header "Draft"; a note | cell 2's held "Draft" is a region line, so it stays visible (T-ii); the copy is found and absorbed; its `<sup>1</sup>` is free (Q65 (b)): **1, 1, 1** | **checked under Q109 (a): holds** |
| E17 | Cell "x y" duplicated; paragraph "w" plus reference; note "y z" missing | C3 before C2: **1, –, 0** | same |
| E18 | Typed labels (`reviewer4-q4-neighbours`) | `Chapter ends.` \| `1 Note.` **6/7, –, 1**; with a body sentence equal to the note **0.6, –, 1** (Q100) | same (`ℓ = 0`: "Chapter" has no label shape) |

**E19. A reference glued after a full stop** (round 3, R1-1, R2 P1-A).

- **Tree:** paragraph "a b c." plus a reference to f; f "b c"; header "a b".
- **Rendering:** `a b` | `a b c\.[^f]` | `b c` | back-link.
- **A1.** In block 2, "a b" is found, and so is "b c". The latter cuts `c.¹` after "c": the
  set-apart reading is "c .", and the element belongs to ".".
- **A3.** There is no cover, and the note comes first. So "b c" stands and "a b" is dropped, as
  in R6 (`b(note) = 1`, `b(header) = 0`).
- **B.** The outside words are "a" and the piece `.¹`, so `need` = {b, c}. B2 (b) claims block
  2's "b c" (outside a furniture block). B3 credits the note and the header from their own
  blocks.
- **Result: 1, 1, 1.**

The other cases:

- **Review 1's natural form** ("We publish the Annual Report 2024." plus a reference; footer
  "Report 2024", header "Annual Report"): **1, 1** (version 3: 10/12).
- **Review 2's** ("the final Draft." plus a reference; note "final Draft"; header "Draft."). Both
  "final Draft" (cut out of `Draft.¹`) and "Draft ." (the whole word on the set-apart reading)
  are found. The note comes first; B2 (b) claims it. **1, 1, 1** (version 3: 0.67).
- **E10** is unchanged: the footer "Rev . 1" still needs `Rev.¹` whole, on the kept reading.
- **E13:** see the table.

**E20. Label-shaped body text** (R7, A2'; round 3, R1-6, R2 P1-B, G1, G2).

- **G1.**
  - Tree: paragraph "x"+ref f; paragraph "1 Checked twice."; note f "Checked twice.".
  - `ℓ_{λ,"1"} = 1`. In the rendering, A2 takes "1" as a label and A2' releases it, so block 2
    is no furniture block.
  - B2 (b) claims its occurrence; B3 credits the note from its block. **1, –, 1** (8/9).
- **G2.**
  - Tree: cell "x"+ref t; table note t "Checked twice."; paragraph ref g + " Checked twice.";
    note g "Other.".
  - `ℓ_{λ,marker-only} = 1`. A2' releases the first marker-only label of `λ` in output order,
    the table note's.
  - B2 (b) claims that occurrence, and its `¹` is now a counted reference. The paragraph's
    labelled occurrence credits t. **1, –, 1** (0.25 under `59af855`).
- **"A note on methods."** "A" is a letter and stands before the note's first line, so
  `ℓ = 1`; it is released and claimed: **1, –, 1** (10/11).
- **"1 Results"** (a heading; note "Results"): **1, –, 1** (4/5).
- **Unit "1 a b", first lines "1 a" (f1) and "a b" (f2).**
  - R6 takes no label: "1 a" stands (f1 first in `O_F`), so `b(1 a) = 1` and `b(a b) = 0`.
    `ℓ_{a b,"1"} = 1`, counted before A3.
  - On the rendering, A2' releases the body block's "1", so A3 there matches R6: "1 a" stands.
  - B2 (b) claims it; B3 credits both notes from their blocks. **1, –, 1**.
  - Without the release, the block is covered by "a b" with its label, and the result is
    `footnote_recall` 1/2.
- **P2 side of G1:** the body paragraph dropped and the note written `¹ Checked twice.`. No typed
  "1" is labelled, so nothing is released. The loss stays in the body: **1/3, –, 1**.

**E21. C4's correction** (round 3, R1-3, R2 P2-1).

- **Heading "a b", header "a b"; output `a` | `a b` | `a b`.**
  - `need` = {b} ≠ 0, so `K = 0`. One copy is credited and one is held and neutral.
  - **2/3, 1**; the same with the header written once (P4).
- **Paragraph "x Annual Report y", header "Annual Report"; output
  `Annual Report` | `x Annual y` | `Annual Report`.**
  - `need` = {Report}, so `K = 0`. **6/7, 1** (the policy's 0.86).
- **D1** (a faithful output plus scattered "Annual", "Report").
  - The stray words supply the title's tokens, so `need` = 0 and `K = 1`. The held title is
    extra: **26/28, 1**, unchanged.

**E22. A claim splitting the body's own header copy** (round 3, R2 P1-C).

- **Tree:** cell "t p " + ref n + " q"; f2 "p 1 q", referenced from paragraph "x"; header and
  footer "t p".
- In the cell `t p ¹ q`, the spurious "p 1 q" stands (footnote first) and "t p" is dropped. B2
  (a) claims "p 1 q" with `¹` set apart.
- The final body stream reads "t p q", so `o = 1`, `K = 0`, and the held footer copy is neutral.
- **1, 1, 1** (0.8). Moving the reference elsewhere in "t p q" gives the same (P5).

**E23. A note written inline in both merged copies** (Q109 (a)).

- **Tree:** cell "a"+ref+" b", rowspan 2; note "c". Output cells `a c b` / `a c b`.
- B3 credits cell 1's "c"; cell 2's "c" is held. It is footnote-only, so it is a hole (T-ii), and
  C3 finds "a b" in both cells.
- `occ = 2`, `own = 1`, one copy absorbed. The held "c" lies inside it and is neutral. **1, –, 1**
  (version 3: 4/7, –, 1).
- With the reference at the cell's end, as the S1 generator places it (`a b c` twice), the held
  "c" stands directly beside the absorbed copy: **1, –, 1**.
- The same note written again in a paragraph still costs precision (Q93).

**E24. A claim meeting (a) and (b)** (round 3, R1-2).

- **Tree:** heading "Report " + link "1"; paragraph "Text."; header and footer
  "Report [1](#r1)". `n = 0`, `b(Report 1) = 1`.
- B2 tests (b) first on block 1: claimed under (b), and `need` = {}. B3 credits block 2; block 4
  is held. C4: `K = 0`, so it is neutral.
- **1, 1** (version 3, read as "(a)": 8/10, 1).

## 5. Every finding

### Round 3 (on version 3)

**Review 1**

| Finding | Version 4 | By |
|---|---|---|
| 1, P1: A1 cannot cut a marker word | A1 cuts as R6 does: **1, 1, 1**; natural form **1, 1** (E19) | O3, A1 |
| 1, the lower-weight edge: a separate reference as a filler | no local fix: the opposite order fails a region "Page [1](#p1)" beside a region "Page". The S1 generator cannot make it. Limit L1 | A3, §8 |
| 2, (a) or (b) | (b) first; a claim meeting (b) counts under (b): **1, 1** (E24). After (a), `need` falls by the qualifying reading's tokens | B2 |
| 3, C4 multiplies a body loss | correction only when `need` is 0 for all of `λ`: **2/3, 1**; P4 holds; D1 stays 26/28 (E21) | C4 |
| 4, X3 with the footer written twice | recorded: X8, limit L2 (1, 1, 1) | §8 |
| 5, the SPEC wording | "changes which fragment … is its best match": V9 and the wording | P3 |
| 6, "1 Results" | R7 and A2': **1, –, 1** (E20) | R7, A2' |
| Determinacy: B1 and merged values | intact occurrences and labels are holes in B1 | B1 |
| Determinacy: C2 and a cut word | the outside piece joins stretches on its side | C2 |
| Own cases (Q83 footer family 24/25, ten further cases) | unchanged (§6) | — |

**Review 2**

| Finding | Version 4 | By |
|---|---|---|
| Round-2 finding 6 at `θ` ≤ 0.8 | worked under all four Q105 rules: **1, 1** under the share rules; **1, 2/3** under ANLS (§7) | C2 |
| P1-A, the glued reference | **1, 1, 1**; real words **1, 1, 1** (E19). Review 1's direction was chosen; reasons below | O3, A1 |
| P1-B, "A note on methods." | **1, –, 1** (E20) | R7, A2' |
| P1-B, unit "1 a b" | R6 takes no labels; `ℓ` releases the output's: **1, –, 1** | R6, R7 |
| P1-C | `o_λ` on the final body stream: **1, 1, 1**; P5 holds (E22) | C4 |
| A note inline in both duplicated copies | Q109 (a) with the mechanics fix: **1, –, 1** (E23); E16 holds | T-ii, C3 |
| P2-1 | **6/7, 1** (E21) | C4 |
| P2-2 | no local rule found (below): X9, limit L3 | §8 |
| X3 and B2 (a); wildcards in R6 | not taken (below) | B2 |
| Leniency through C2 | recorded: X10, limit L4 | §8 |
| Determinacy: which LCS | none needs choosing: `c = Σ k_t` capped at `m` (C2). The example gives 4/5 when "c" is available, 3/5 when only one of "c", "d" is | C2 |
| Determinacy: R6 and labels | R6 takes none | R6 |
| Determinacy: `need` after (a) | the qualifying reading's tokens | B2 |
| Determinacy: B1 and merged values | holes | B1 |
| SPEC wording: two deletions | V10, V11; wording extended | P3 |
| Tests without internals | T1 to T3, and the report | §2.8, §3.6 |
| The threshold | §7 | C2 |

**Why A1 cuts as R6 does, and not the reverse** (point 1 of the brief):

1. **Spacing never matters.** The output side no longer depends on whether an engine glues a
   reference (`Draft.¹`) or separates it (`Draft. ¹`): the occurrences on the set-apart reading
   are the same either way. This is what P5 asks. Under the reverse fix, R6 would treat a word
   with a glued reference as one entry. The reference side would then fix the word structure
   from the tree's spacing, and an engine that writes the space differently would get a
   different allocation from the reference side's.
2. **The reference side stays plain tokens.** R6 needs no knowledge of how the rendering forms
   words.
3. **One mechanism fewer for E13.** Its body occurrence is now identified and claimed, so `o_λ`
   is left only for spurious overlaps.

On the tree reading the two sides scan alike (P1 step 1). Checked on E10, E13 (above), and both
reviewers' natural forms (E19).

**Why references are not taken as wildcards in R6:**

1. With A1 cutting as R6 does, P1-A needs no wildcards.
2. A wildcard would have to stand for any marker text. A body "Page" plus a reference would then
   count as an occurrence of every page footer "Page N". B2 (b) would also have to discount the
   wildcard token, which is (a) under another name.
3. X3 and X8 stay either way: the footer's own link "1" is content.

(a) is gated by `need` and is determinate with (b) first.

**P2-2 has no local fix.** The block `Annual Report 2024` is exactly the header text, so A3's
cover rule makes it furniture. The alternative reading (body words plus an inline note) is not a
cover. Two fixes were tried:

- *Refusing a cover that drops a footnote occurrence.* This breaks the faithful header block
  that contains a note's text.
- *Refusing it only when the note has no other occurrence.* This moves the loss onto the header
  when the note is missing.

Either way it is a lookahead whose failure is another P2 exception.

### Rounds 1 and 2

Values are re-derived under version 4; "(v4)" marks a change of mechanism or value.

**Round 1, review 1**

| Finding | Version 4 | By |
|---|---|---|
| Back-link description | back-links stand in a block of their own | O1 |
| F1: merged "Total" = header, Markdown references | B2 (b) claims a cell; B3 credits the header line; the other cell is held, and C3 absorbs it. Its `[1:1]` is free (Q95, Q65 (b)): **1, 1, 1** | B2, C3, C5 |
| F2 (i): plain footer first, cell `Page <sup>1</sup>` | B2 (a) claims the cell: **1, 1, 1** | B2 (a) |
| F2 (ii): marker omitted, footer `Page [1](#p1)` | **1, 1, 1** | A1 |
| F3: pair word after merged copies of linked "12" | **1.0** | T-iii 4 |
| D1: perfect output plus scattered "Annual", "Report" | **26/28, 1** (E21) | C4 |
| D2: duplicated merged "Total" for a missing header | **1, 0, 1** (Q101) | B3 |
| D3: title dropped, equal header written twice | **1, 1**, X2 (Q103) | B2 (b) |
| D4: footer "1" from a reference standing as a word | **1, 0, 1** (Q102) | A1 |
| Open 1 to 6 | as in version 3: holes joined; an element in several pieces belongs to one occurrence; labels only first in a block; label punctuation (Q97); the ties stated; F3's order | T-ii, A1, A2, T-iii, T-iv |

**Round 1, review 2**

| Finding | Version 4 | By |
|---|---|---|
| 1: header "Draft" inside duplicated "Draft Report" | **1, 1** (E11) | B2, B3, C3 |
| 2 (a): inline note against header "b c" | **1, 1, 1** (E12) | A3 |
| 2 (b): two-paragraph cell, header "a b" | a cell is one unit: **1, 1** | R1, B2 |
| 3 (i): "Go to [1](#s1) Checked twice." | no label; B2 (b) claims it: **1, –, 1** | A2, B2 |
| 3 (ii): `Page <sup>1</sup> of 5`, `Rev.<sup>1</sup>` | **1, 1, 1** (E10) | B2 (a) |
| 3 (iii): footer "1 Note." against `<sup>1</sup> Note.` | the cover with the label keeps nothing: **1, 1, 1** | A3 |
| 4: P2 and T6b | superseded; V4 is this tree | P3 |
| 5: P5 through N6 | **1, 1, 1** | B2 |
| 6: partial credit ignores position | one best stretch per block. The body written twice with the note dropped: "." against "Checked twice.": **1/3** at `lcs-0.5`, **0** under the other three rules (v4) | C2 |
| 7: label evidence | **2/3, –, 1** (Q100) | B2 |
| Open items | as version 3 (Q98: 1, 1; joined runs; T-v; plain labels, now with A2') | R2, T-ii, T-v, A2' |

**Round 2, review 1**

| Finding | Version 4 | By |
|---|---|---|
| Phase 1 released `b_λ` ("Draft." plus reference) | identified on the set-apart reading and claimed: **1, 1, 1** (E13, v4) | A1, B2 |
| P1 step 3 assumed the body's occurrence is identified | it now is (O3); `o_λ` remains for spurious overlaps (v4) | P1 |
| Choices 1 to 4; the two reads | as version 3 (clamp in B2; A3 once; joined; fillers counted; B5 only adds claimed words) | B2, A3, B1, B5 |

**Round 2, review 2**

| Finding | Version 4 | By |
|---|---|---|
| 1: body defects charged to furniture | **0.8, –, 1**; the 100-token case **190/195** | B2, P2 |
| 2: P1 for "a b c" plus reference | **1, 1, 1** (E14) | A3, R6 |
| 3: letterhead on one line | **1, 1** (E15) | A3, B2 |
| 4: step T and C3 see held occurrences differently | both see held region lines; held footnote-only lines are holes in both (Q109) (v4) | T-ii |
| 5: C2 before C3 | **1, –, 0** (E17) | C |
| 6: N11 (a) lenient | "Results Annual hold Report.": **1, 1** under the share rules, **1, 2/3** under ANLS (v4) | C2 |
| 7: the label stand-in | **0.6, –, 1** (E18) | B2, A2 |
| Others | as version 3 | — |

## 6. Hand check against the 185 `text_f1` reviewer cases

The cases (`tests/fixtures/scorer-review/wp1/text_f1/`) were written for one combined `text_f1`.
For each family, one faithful and one defective case were derived by hand under version 4, with
Q65 (b) and `copy-backlinks` free. No case below needs partial credit, and no unit begins with a
label-shaped word before a note's first line, so `ℓ = 0` throughout. "Reviewer" is the combined
value the cases expect.

| Family | Faithful → v4 | Defective: reviewer → v4 | Why it differs |
|---|---|---|---|
| `reviewer3-footer-repeat` | `footer-thrice-link` → 1, 1, – | `footer-thrice-drops-body-number`: 38/41 → **24/25, 1, –** | shield: the lost "2" is recall (E6) |
| `reviewer3-footer-vs-label` | `footer-twice-label-between` → 1, 1, 1 | `footer-twice-drops-sentence`: 18/22 → **8/12, 1, 1** | the body alone |
| `reviewer3-merged-colspan` | `pipe-dup-sup-all-four` → 1, –, 1; `pipe-dup-md-all-four` → 1, –, 1 | `dup-drops-body-cost`: 42/44 → **36/38, –, 1** | the body alone |
| `reviewer3-merged-link-value` | `dup-links-all-three` → 1 | `dup-plus-stray-link`: 18/19 → **18/19** | none |
| `reviewer3-merged-rowspan` | `dup-md-footnote-both` → 1, –, 1 | `dup-drops-body-word`: 48/49 → **44/45, –, 1** | the body alone |
| `reviewer3-nested-markers` | `perfect` → 1, –, 1 | `notes-dropped`: 70/82 → **1, –, 0** | to `footnote_recall` |
| `reviewer4-labels-copies` | `footer-thrice-label-between` → 1, 1, 1 | `drops-sentence-footer-thrice`: 24/27 → **8/11, 1, 1** | the body alone |
| `reviewer4-merged-nested-labels` | `dup-markdown` → 1, –, 1 | `copy-wrong-number`: 34/35 → **22/23, –, 1** | the body alone |
| `reviewer4-nested-readings` | `perfect` → 1, –, 1 | `wrong-number-set-apart`: 48/49 → **30/31, –, 1** | the body alone |
| `reviewer4-q4-neighbours` | `linked-number` → 1, –, 1 | `q4-repro-9-dash-1`: 12/14 → **8/10, –, 1** | the body alone |
| `reviewer4-shared-marker-word` | `both-twice-label-between` → 1, 1, 1 | `header-dropped`: 16/18 → **1, 1/2, 1** | to `region_recall` |
| `reviewer4-shared-region-text` | `written-thrice-label-between` → 1, 1, 1 | `drops-second-paragraph`: 0.8 → **0.6, 1, 1** | the body alone |
| `reviewer5-accidental-body` | `header-at-page-break` → 1, 1 | `header-missing`: 0.875 → **1, 0** | to `region_recall` |
| `reviewer5-accidental-footnote` | `header-twice-note-first` → 1, 1, 1 | none | — |
| `reviewer5-accidental-rendering` | `reference-rendering` → 1, 1, 1 | none | — |
| `reviewer5-label-shapes` | `label-with-backlink-between` → 1, 1, 1 | none | — |
| `reviewer5-merged-equals-header` | `dup-header-thrice-label` → 1, 1, 1 | `header-missing`: 16/17 → **1, 0, 1** | B2 (b) claims the anchor cell |
| `reviewer5-pair-against-copy` | `pair-word-footer-twice` → 1, 1, 1 | `…-drops-sentence`: 22/26 → **0.6, 1, 1** | the body alone |
| `reviewer5-title-carried-thrice` | `written-thrice-label-between` → 1, 1, 1 | `running-text-missing`: 16/18 → **1, 0, 1** | B2 (b) claims the title |

What changes from version 3:

- **C4's need condition.** It changes none of these: wherever the correction could fire, either
  `need` is 0 or `K` was 0 already.
- **A1's cuts.** These change only mechanisms.
- **Q65 (b).**
  - `pipe-dup-md-all-four` has four Markdown copies and four back-links. Under `copy-backlinks`
    "free", the three copy references and three back-links are free; `[1]` and one back-link
    count (≤ 3), giving **1.0**.
  - Read literally ("inside a copy" only), two back-links count beyond `A`, giving **21/22**.
  - The other Q65 cases have at most two Markdown copies, so they reach 1.0 under either reading.

## 7. Open parameters and worked decisions

### Q105: the partial-credit rule

C2 fixes the stretch (inside one block, outside intact occurrences and labels), the order (best,
then shortest, then earliest) and the cap (tokens still in `P`). Q105 chooses the similarity, the
threshold and the credit. There are four candidates:

| Rule | Similarity of stretch `s` to line `λ` | Passes when | Credit (the requirement's weight) |
|---|---|---|---|
| `lcs-0.5` | `2m/(|s| + |λ|)` (LCS F-measure, ROUGE-L β = 1) | ≥ 0.5 | the *share*: `c` tokens of `λ` the stretch holds (still in `P`) |
| `lcs-0.5-two` | the same | ≥ 0.5 and `m ≥ 2` (round 3, review 2) | the share |
| `lcs-0.8` | the same | ≥ 0.8 | the share |
| `anls-0.5` | `NL = lev(s, λ)/max(|s|, |λ|)`, token-level Levenshtein; best = lowest `NL` | `NL < 0.5` | the *similarity*: `min(c, (1 − NL)·|λ|)` |

The ANLS rule is Biten et al. 2019 (arXiv 1905.13648, §5): "(1 − NL) if NL < τ, 0 if NL ⩾ τ",
with τ = 0.5. I checked the formula and τ in the paper. The paper applies it to characters of
an answer string; here it is applied to tokens, which is this ADR's adaptation.

Worked examples. Each cell gives the damaged text's credit; "+k" means `k` tokens of it are
also extra in `text_f1`.

| Example | Values | `lcs-0.5` | `lcs-0.5-two` | `lcs-0.8` | `anls-0.5` |
|---|---|---|---|---|---|
| Note "Checked twice." written "Checkd twice." | `m` 2, sim 0.67; `NL` 1/3 | 2/3 +1 | 2/3 +1 | 0 +3 | 2/3 +1 |
| 8-token note, first 4 written | `m` 4, sim 0.67; `NL` 1/2 | 1/2 | 1/2 | 0 +4 | 0 +4 |
| Header "Annual Report 2024" written "Annual Report" | `m` 2, sim 0.8; `NL` 1/3 | 2/3 | 2/3 | 2/3 | 2/3 |
| The same header written "Annual Reprot 2024" | `m` 2, sim 0.67; `NL` 1/3 | 2/3 +1 | 2/3 +1 | 0 +3 | 2/3 +1 |
| A stray "." against the note "Checked twice." | `m` 1, sim 0.5; `NL` 2/3 | 1/3 | 0 +1 | 0 +1 | 0 +1 |
| A stray "Annual" against "Annual Report" | `m` 1, sim 0.67; `NL` 1/2 | 1/2 | 0 +1 | 0 +1 | 0 +1 |
| "Results Annual hold Report." against "Annual Report" (round 2, finding 6) | best "Annual hold Report": `m` 2, sim 0.8; `NL` 1/3 | 1 (1, 1) | 1 | 1 | 2/3 (1, 2/3) |

| Rule | Credit is | Floor needed? |
|---|---|---|
| `lcs-0.5` | the share | **yes**: a single stray token earns credit (1/3, 1/2 above) |
| `lcs-0.5-two` | the share | it is the floor. A one-token line can only be credited whole |
| `lcs-0.8` | the share | no: one token reaches 0.8 only against a one-token line |
| `anls-0.5` | the similarity | no: one token gives `NL < 0.5` only against a one-token line; more than half of a line must be right |

What each rule costs:

- **Share rules (`lcs-…`).** A padded stretch keeps full credit ("Annual hold Report" gives 1).
- **`lcs-0.8`.** Any one-token damage to a short line zeroes it and charges its other tokens to
  `text_f1` (X7).
- **`lcs-0.5`.** It credits strays.
- **`anls-0.5`.** It adds a P3 clause, since deleting padding raises the similarity (V12). A text
  that is exactly half written earns nothing. It is the only candidate taken as published, and
  its threshold has a source I checked.

Work: a stretch passes only if `|s| ≤ |λ|·(2 − θ)/θ` (share rules) or `|s| < 2|λ|` (ANLS), so the
search is `O(N·|λ|²)` stretches per uncredited requirement.

**Recommendation: `anls-0.5`.** It is the published rule with a published threshold and needs no
invented floor. It gives strays and half texts nothing, and it charges padding. The runner-up is
`lcs-0.5-two` (round 3, review 2's view), if the maintainer prefers the share as the credit.
None of the four changes a value in §6. The examples above are where they differ.

### Q109 (decided (a)): a note written inline in a sanctioned copy

The rule (C3) makes a held occurrence of a footnote-only text inside an absorbed copy, or
directly beside it in the same block, part of the copy, and so neutral. Two parts were needed:

- **The mechanics fix** (T-ii): held footnote-only occurrences are holes in step T and C3, so
  "a c b" holds the copy "a b". This was needed under either reading. Without it the copy is not
  recognized: 4/7 instead of (b)'s 0.8.
- **The reading itself:** E23 scores **1, –, 1**.

E16 still holds, because its held "Draft" is a region line and stays visible. A note text
written again anywhere else costs precision (Q93).

### Q65 (b): one reading to confirm (`copy-backlinks`)

Decided: "markers set apart inside an absorbed surplus copy are free". A Markdown reference in a
copy also produces a back-link in the note, which lies outside the copy. With three or more
Markdown copies, read literally, these back-links exceed `A = 3n`, and the reviewer case
`pipe-dup-md-all-four` (policy 1.0) scores 21/22.

- **Free** (recommended): as many back-links as elements were freed in absorbed copies. Every
  accepted form then scores 1.0. Back-links are counted by number, since projection 4 does not
  pair them with references. If the copies used `<sup>`, up to that many unrelated back-links go
  free, which is harmless within `A`.
- **Counted:** 21/22 for `pipe-dup-md-all-four`, and the duplicated Markdown form with three or
  more copies fails P1.

This is the maintainer's: it reads a decided metric definition.

### The others (unchanged from version 3)

| Q | Written under | Other readings: what changes |
|---|---|---|
| Q76 | a maximal superscript run is one element, marker-shaped with one to three digits | any length; or cut into pieces of three |
| Q79 | brackets around an inline note are body text (E7: 0.8) | A2 also takes a bracket pair directly around the note |
| Q83 | C3: whole copies out of `P` | copies set aside before C1; or per-token absorption |
| Q84 | `occ_v` counts any block | only output table cells |
| Q86 | 1.2.0 step (d) unchanged | the reading with the best `text_f1` |
| Q87 | `b_λ`, `ℓ_{λ,w}` and `own_v` inside units (a cell is one unit) | counted across units |

## 8. Limits, in one place (Q110)

Each limit is listed with its smallest example, its values (with the policy's value in
brackets), its scope, and why no local fix was found.

| # | Limit | Smallest example | Values (policy) | Scope | Why no local fix | State |
|---|---|---|---|---|---|---|
| L1 | P1: a reference standing apart reads as a cover filler | cell "x y " + ref, note f; regions "x y", "y 1", "x" (O_F in that order); rendering cell `x y ¹` | 1, 3/5, 1 (1, 1, 1) | needs a body unit with whitespace before a reference, and a line text that spells the preceding words plus the reference's output number. The S1 generator never puts whitespace before a reference | criterion 1 (fillers) before 2 (kept) fails this; 2 before 1 fails a footer "Page [1](#p1)" beside a header "Page". The output cannot tell a reference from a content link | new, for Q110 |
| L2 = X8 | a lost body word hidden by a repeated footer that spells it with a linked number (round 3, R1-4) | paragraph "See Page"+ref, note "N.", footer "Page [1](#p1)"; output `See¹` \| footer ×2 \| `¹ N.` | 1, 1, 1 (2/3, 1, 1) | the body's words plus a reference spell a furniture line with a marker; the line is written at least twice | (a) must claim `Page¹`-shaped occurrences for P1 (E10, F2); the footer block and a body block are alike | new, for Q110 |
| L3 = X9 | a body sentence that loses its first words and is left equal to a header text with an inline note (round 3, R2 P2-2) | paragraph "See the Annual Report"+ref, note "2024" inline, header "Annual Report 2024"; output `Annual Report 2024` \| `Annual Report 2024` | 0, 1, 0 (2/3, 1, 1) | an inline note plus the surviving body words spell exactly a header or footer line | §5: any fix is a lookahead whose failure is another exception | new, for Q110 |
| L4 = X10 | scrambled furniture words credited through the body's own similar stretch (round 3, R2) | paragraph "Annual Report for 2024", header "Annual Report 2024"; output `Annual Report for 2024` \| `2024 Report Annual` | 1, 1; ANLS 1, 3/4 (8/11, 0) | an uncredited text whose words are extra elsewhere, while body text holds a stretch similar to it | the body is matched as a multiset, so which positions are excess is not known | new, for Q110 |
| L5 = X11 | a release (A2') hits a kept note | E20's G2 tree with its paragraph lost; the table note `¹ Checked twice.` kept | 1, –, 2/5 (2/5, –, 1) | a body unit that begins with a separate reference followed by a table note's first line; the S1 generator never begins a unit with a reference | a typed `w` is matched by text; a marker-only label carries nothing to match | new, for Q110 |
| X3 | the body word "Page" lost, footer "Page [1](#p1)" written once | as L2, the footer once | 1, 0 (2/3, 1) | as L2 | as L2 | listed since version 2; for Q110 |
| X1, X2 | title equal to the running header, title lost | §3, P2 | 1, 0 / 1, 1 | title text = a header line | — | Q90, Q103 |
| X6 | units joined so a header line arises across them | §3, P2 | — | output joins units | Q87 | Q87 |
| X7 | a damaged copy below the threshold: its words are also extra | header "Annual Report 2024" written "Annual" | precision falls; the header 0 | any rule; widest at `lcs-0.8` | inherent in a threshold | Q99, Q105 |

## 9. Field practice

| Point | Source | Verified by me |
|---|---|---|
| Furniture "participates in matching but is excluded from metric calculations"; matching "merges and splits paragraphs in both GTs and Preds to achieve the best possible match"; "pairs whose similarity exceeds a specific threshold are considered as successful match" | OmniDocBench, arXiv 2412.07626 v2 | yes (2026-12-01). That block matchers never take an intact block apart is an inference |
| "We check that each page's annotations receive a perfect score when used as both the expected content and the parser output" (P1, T-P1) | ParseBench-2, arXiv 2611.17400 v1 | yes (2026-12-03) |
| Running headers and footers: "ParseBench v2.1 counts them as content. olmOCR-bench requires their omission, while OmniDocBench ignores them" | same | yes |
| Repeated content is an error ("Row repeated") (Q93) | same, appendix | yes |
| ANLS: "(1 − NL) if NL < τ, 0 if NL ⩾ τ", τ = 0.5, NL "the normalized Levenshtein distance … a value between 0 and 1" (Q105 `anls-0.5`) | Biten et al. 2019, arXiv 1905.13648 | yes (2026-12-03), from the PDF. Normalizing by the longer string is the common reading; the quoted text does not say it |
| Revising metrics against fixed targets, "with the targets fixed and the implementation free to change" (Q108 (b), §3.6) | ParseBench-2 | per the questions log; not by me |
| FinTOC titles "match at normalized Levenshtein similarity ≥ 0.85" | as reported in ParseBench-2 | yes, there; not in the original |
| ParseBench: token F1 ≥ 0.80 (`lcs-0.8`) | arXiv 2604.08538, per the questions log | no |
| The LCS F-measure (ROUGE-L), equal to 1 when both sides are equal | Lin 2004, per the questions log | no |
| BLEU's clipped counts (C3, Q83 (a)) | Papineni et al. 2002, per the questions log | no |
| Tables taken out first; "the remaining content" is text (Q101) | OmniDocBench §4.1 | checked by the orchestrator, not by me |
| No parsing benchmark states deletion monotonicity | Amigó et al. 2009; Moffat 2013, per the questions log | no |

## 10. Cost

`N` output entries, `U = |B|`, `Λ` = Σ |λ| over line texts.

- **A1 and R6:** one KMP automaton per line text over the tokens of the set-apart reading, plus
  whole-word readings of uncut marker words: `O(K·(N + U) + Λ)`.
- **R7 and A2':** linear.
- **A3:** per block, the cover is a shortest path over positions with lexicographic costs,
  linear in the block's occurrences.
- **B2 (a):** a search over the readings of an occurrence's uncut marker words, at most 64 per
  word as in 1.2.0 step (d). Beyond that, only "all kept" and "all set apart" are tried (a stated
  limit).
- **Step T:** runs twice (B1, B5), so at most twice 1.2.0's cost.
- **C:** linear, except C2: `O(N·|λ|²)` stretches per uncredited requirement, each scored in
  `O(|s|·|λ|)`.

Worst shape: as in version 2, bounded by the contract's output limits.

## 11. Where I am least sure

1. **P1 after the fixes.** O3 + R6 + R7 + A2' + A3 are argued, and checked on every shape of the
   three rounds, but not exhaustively. T-P1 is the real check (Q108 (b)). L1 is known.
2. **The release rule A2'** matches typed labels by text and marker labels by class only. The
   marker case is narrow (L5) but crude.
3. **`copy-backlinks`** reads a decided question further than its words.
4. **B2 (a)'s breadth** (X3, L2). It is gated by `need`, but any furniture copy with
   marker-shaped content whose plain words the body lost is taken.
5. **The preference orders of B2 and B3** were found by working cases, not derived.
6. **Q105.** The ANLS threshold transfers from characters to tokens only by analogy. Short lines
   make every rule coarse.
7. **The SPEC wording (Q106)** can be tested only with the allocation report (T-P3). T1 to T3
   test what can be tested without it.

## Appendix: earlier versions, in short

- **Version 1** (`7a3b1b2`) found whole lines and labels and removed them before the body was
  read. It failed P1 widely (`Rev.<sup>1</sup>` scored 0).
- **Version 2** (`6f5f9c7`) let the body take any token it lacked from any identified occurrence.
  It made deletion monotone, but charged body losses to intact furniture.
- **Version 3** (`863ebdb`, with Q100 to Q103 applied in `59af855`) is body first with the
  shield. Round 3 found:
  - three P1 shapes (a glued reference after punctuation, label-shaped body text, a claim
    splitting the body's header copy);
  - C4's correction multiplying a body loss;
  - an (a)/(b) ambiguity in B2.

  Version 4 fixes these locally and records five limits for Q110.
