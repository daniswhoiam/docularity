# 0028 — Body and furniture: how output text is allocated (decision D1)

- **Status:** draft for review, version 2. Version 1 (commit `7a3b1b2`) was reviewed on paper by
  two reviewers (findings: `/tmp/claude-501/d1-review/findings.md`). Version 2 answers every
  finding (§8) and needs **one amendment to decision D1** (§1), which only the maintainer can
  make (Q89). Nothing here is implemented.
- **Date:** 2026-12-01
- **Spec:** `docs/slices/s1-remainder.md` WP2 and D1; policy 0.2 §1, §2, §2.1, §4.1, §5; SPEC §3.5
  to §3.7; ADR 0022 A4 to A6, B5, B6; questions Q65, Q76, Q79, Q83 to Q87, Q89 to Q95.
- **Builds on:** `text_f1` 1.2.0 and projection 4 (`m1-scorer-rework-2`, `a5eeb24`), ADR 0006.
  "1.2.0 step (x)" means step (x) of "Choosing the reading" in the `text_f1.py` docstring.
- **Sources:** OmniDocBench, arXiv 2412.07626 v2, "Ignore handling" and "Adjacency Search Match".
  No other harness's code was read.

## 1. The amendment to D1 that version 2 proposes

**D1 as settled:** "Find whole occurrences of every header, footer and footnote text … Credit
them to `region_recall` and `footnote_recall` and **remove them from the output. `text_f1` then
reads what is left** against the body."

**Proposed:** whole occurrences of header, footer and footnote texts are still found first, but
they are only *identified*: the body has the first claim on every output token, and a header,
footer or footnote text is credited from an identified whole occurrence the body did not need.
Everything else in D1 stays: whole texts, partial credit only from tokens the body did not need,
furniture neither rewarded nor penalized in `text_f1`.

**Why.** Removing occurrences before the body is read was the single cause of most findings
(§8). A reference read as text makes a footer out of body words (`Rev.<sup>1</sup>` against a
footer "Rev. 1": the tree's own rendering scored `text_f1` 0, which the policy and verify V6 do
not allow); a header inside a duplicated merged value or a footnote written inline lost body
words; and "deleting content never raises recall" failed. With the body first, all of these
score 1.0 (§7, §8) and P1 to P5 hold in the forms of §6.

**What it costs.** A loss can land in a different metric than under version 1:

| Case (smallest) | Version 1 | Version 2 |
|---|---|---|
| Body "a b", footer "b c"; output `a` \| `b c` | `text_f1` R 1/2; `region_recall` 1 | `text_f1` 1; `region_recall` 1/2 |
| Body "See page 2.", footer "Page 2 of 5"; output "See page." and the footer 3 times (Q83) | `text_f1` 6/7 (recall 3/4) | `text_f1` 8/11 (precision 4/7: the broken copy's "Page of 5" count); `region_recall` 1 |

A number the body lost while a repeated furniture copy holds it shows as lost precision, not
lost recall. The Q83 reviewer's corrected rule ("See page." plus the footer three times: 16/19)
expected exactly this shape; with the footer out of `text_f1`'s reference the value is 8/11.

## 2. Context

In 1.2.0 one metric scored body and furniture together, and marker-shaped words competed with
copies of header, footer and merged-cell texts in one placement; unstated tie-breaks decided
faithful outputs below 1.0 (Q64, Q88). Version 1 of this ADR took furniture out first and was
shown to fail wherever furniture and body share words. Version 2 keeps version 1's finding of
whole lines and labels, which both reviews confirmed works, and changes what happens next. Every
order and tie-break is written down; where the policy does not decide, the choice is a question
(§10) and the definition is written under its recommended option.

## 3. The definition

### 3.1 Inputs

**Reference** (the tree only):

- **R1 Body units:** every text-bearing unit of `tree.blocks` as `iter_inline_runs` yields it.
  Tokens per policy §5 (a footnote reference contributes nothing); words as 1.2.0 `run_words`.
  `B` is the multiset of body tokens.
- **R2 Requirements.** A *header/footer text* is a region with at least one token; regions with
  equal token sequences are one *distinct* text (policy §2). Its *lines* are the units of the
  first region (tree order) that carries it. Every further region carrying the same text gives
  its own units as *copy lines* (N10). A *footnote text* is a footnote with at least one token;
  its lines are its units. A **requirement** is one line of one distinct header/footer text or
  one footnote. Order: footnotes in tree order, then distinct header/footer texts by first
  appearance; lines in order.
- **R3 Line texts.** Lines (requirements and copy lines) with equal token sequences form one
  line text `λ`; `d_λ` is its number of requirements (0 for a pure copy line). `λ` is a
  *footnote line text* if a requirement is a footnote line, a *first-line text* if one is a
  footnote's first line, a *region line text* if one of its lines belongs to a region.
  **Order `O_F`:** more tokens first; then footnote line texts; then by first line in
  requirement order (copy lines after all requirements, tree order).
- **R3b The body's own count `b_λ`:** in each body unit, line texts in order `O_F`, each found
  left to right, not overlapping each other or a position found for an earlier line text in
  that unit; `b_λ` is the number found over all units (inside single units, Q87 (a)).
- **R4 Merged values** (`text_f1` only): value `v` of a merged cell covering `k` positions;
  `extra_v` = Σ (k − 1) over the merged cells holding `v`; `own_v` = Σ over body units of the
  non-overlapping left-to-right occurrences of `v` in the unit's tokens (Q87 (a)). Longest
  first, then by first appearance. `r_v` = the smallest number of footnote references in a
  merged cell holding `v`.
- **R5** `n` = number of footnotes. Marker allowance `A = 3n + 2·Σ_v copies_v·r_v` (Q65 (c);
  `copies_v` from step C3).

**Output** (projection 4, normalization of policy 0.2):

- **O1 Blocks.** Every word lies in one block: a maximal stretch of text not interrupted by the
  start or end of an element in `html_dom._BLOCK`, except `br`, which is whitespace (policy §4).
  Output order: blocks in document order, then position. (The back-links of Markdown footnotes
  stand in a block of their own.)
- **O2 Words.** A *plain word* has fixed tokens. A *marker word* holds marker-shaped elements
  (Q76 (a)); its readings are those Q58 (c) allows. A *marker-only word* has no text outside its
  elements. A reading gives running tokens and elements set apart. An element *kept* in a
  reading is read as content.
- **O3 Entries** of a block: its plain tokens and its marker words, in order.

### 3.2 Step A: identify (nothing is taken out)

- **A1 Occurrences.** For each line text `λ`, independently of all others: in each block, an
  occurrence is a run of consecutive entries whose running tokens are exactly `λ`. A plain token
  matches one token; a marker word stands for a stretch `λ[i:j]` (`j > i`) that one of its
  readings spells as a whole. It may begin or end inside a plain word at a token boundary. It
  contains every word into which any of its elements reaches (an element is decided once).
  Left to right, from the first entry where one begins, take the one that (1) ends first, (2)
  uses fewest marker words, (3) sets apart fewest elements, (4) keeps earlier elements (words in
  order, element by element, kept before set apart); continue after its end. Its reading is the
  occurrence's *tentative reading*. **N14 (b):** an occurrence whose every token comes from a
  kept element of a marker-only word counts only if it fills its block (below).
- **A2 Labels (Q85 (b)).** For an occurrence of a first-line text that begins a word: if the
  word directly before it is the *first word of its block* and is marker-only, possibly with
  punctuation characters besides its elements (N9), that word is the occurrence's *label*.
- An occurrence *fills its block* if every word of the block lies in it or is its label or a
  marker-only word. Two occurrences *overlap* if they share a position or one's label is in the
  other.

### 3.3 Step B: the body first, then credit

- **B1 What the body needs.** The *outside words* are the words in no identified occurrence and
  no label. Step T (§3.4) reads them alone; `C_out` is their running tokens.
  `need[t] = B[t] − min(B[t], C_out[t])`.
- **B2 Draw.** First, the body's own occurrences: for each line text `λ` in order `O_F`, the
  body *releases* `b_λ` of its occurrences that are neither released nor broken (all of them
  if fewer), chosen by criteria 2 to 5 below, and
  `need` falls by their tokens. (Without this, scattered foreign words could stand in for a title
  equal to a header while the title passes as a neutral header copy: review 1, D1.) Then, while
  some `need[t] > 0` and some occurrence that is neither released nor broken holds `t` on its
  tentative reading, the body releases one of them, chosen by:
  1. fewest plain tokens it would leave unneeded: Σ_t max(0, plain_o[t] − need[t]), counting
     only tokens outside kept elements;
  2. overlapping no other identified occurrence before overlapping one;
  3. not filling its block before filling it;
  4. unlabelled before labelled (N12);
  5. earlier in output order.

  Then `need[t] −= min(need[t], o[t])` for every `t`. A released occurrence and its label belong
  to the body; every occurrence that overlaps it is *broken* and is no longer a candidate.
- **B3 Credit.** Line texts in order `O_F`; for each requirement, in requirement order, the
  available occurrences of its line text are those neither released nor broken and overlapping
  no occurrence credited so far. The requirement is *credited* with the one that is:
  1. for a footnote's first line, labelled before unlabelled;
  2. filling its block before not;
  3. keeping the fewest elements;
  4. earlier in output order.

  A credited occurrence and its label leave the output. A requirement with no available
  occurrence is uncredited.
- **B4 Held.** The remaining whole occurrences, in order `O_F` then output order, are *held*,
  except one that overlaps an occurrence credited or held before it, which is broken. A held
  occurrence keeps its tentative reading and its label (set apart) and stays out of the body.
- **B5 The body stream** is every word that lies in no credited or held occurrence and is not
  the label of one. Step T reads it once more, from scratch; that reading, and the tentative
  readings of credited and held occurrences, are the *final readings*. `C` is the body stream's
  running tokens.

### 3.4 Step T: how the body stream is read

1.2.0 steps (a) to (e), with these changes and nothing else:

- **T-i** The repeatable texts are the merged values of R4 only (own count `own_v`, allowance
  `own_v + extra_v`). The reference of step (b) is the body words.
- **T-ii Holes are joined.** In every occurrence search of step T, positions not in the body
  stream are skipped and the tokens on either side are adjacent. C3 does the same with
  credited occurrences and labels only (held occurrences count there). A plain word cut by an
  occurrence keeps its other tokens and still counts as the word it was for the room of step (b).
- **T-iii Step (b)'s criteria,** in this order (a5eeb24's, with the change F3 asked for):
  1. most words with text of their own placed;
  2. most other words placed;
  3. fewest copy slots;
  4. most marker-only words placed on a stretch they stand for in an occurrence taken (moved
     up from fifth, for marker-only words only: review 1, F3);
  5. most elements kept;
  6. most words with text of their own placed on a stretch they stand for in an occurrence
     taken;
  7. last tie: the marker words in output order; at the first that differs, placed before not
     placed, then the reading keeping an earlier element, then a body word before a copy slot.
- **T-iv Step (c)** finds occurrences as 1.2.0 states, with A1's criterion (4) as last tie:
  those among decided tokens first, then those needing an undecided word, taken in output order
  until the allowance is filled; if more than `own_v` are taken, each undecided word in one
  takes the reading that spells its stretch with fewest elements set apart, earlier kept.
- **T-v Typed list labels** (ADR 0022 A4) are judged after step A, only on words of the body
  stream at the start of an output list item.

### 3.5 Step C: the tally

- **C1 Matching.** `matched = Σ_t min(C[t], B[t])`. The pool `P` is `C − matched` (per token)
  plus the running tokens of held occurrences.
- **C2 Partial credit** (D1; N11 (a)): uncredited requirements, in order `O_F` of their line
  text and then requirement order, take each token of their line from `P` while it lasts.
  These tokens are neutral.
- **C3 Merged copies** (Q83 (a)): values in R4 order. `occ_v` = occurrences of `v` in all
  blocks on the final readings (credited occurrences and labels skipped, T-ii), left to right;
  the first `own_v` are its own, the next are surplus; positions of earlier values' surplus
  occurrences are masked.
  `surplus_v = min(extra_v, max(0, occ_v − own_v))`;
  `copies_v = min(surplus_v, min over t of ⌊P[t] / v[t]⌋)`; `P −= copies_v · v`. Neutral.
- **C4 Header and footer copies:** each region line text `λ` in order `O_F`:
  `c_λ = min(s_λ, min over t of ⌊P[t] / λ[t]⌋)` with `s_λ` its number of held occurrences;
  `P −= c_λ · λ`. Neutral. Held occurrences of footnote-only line texts are not (N4).
- **C5 Markers.** Every element set apart, wherever (body stream, credited or held occurrence,
  label), counted once in output order; the first `A` are free; each further one adds its
  set-apart tokens to `counted`.
- **Result.** `extra = |P|`; `n_output = matched + extra + counted`;
  `P = matched / n_output` (0 if `n_output = 0`), `R = matched / |B|`,
  `F1 = 2·matched / (n_output + |B|)`.

### 3.6 What the terms of the brief mean here

- **Occurrence:** inside one output block, on any reading (A1); on the reference side, inside
  one unit (`own_v`, Q87 (a)). Multi-paragraph furniture is matched line by line (N3).
- **Whole:** every token of the line, contiguous. A fragment is never an occurrence; it can only
  give partial credit (C2). An occurrence the body took from is no longer whole: all its words
  belong to the body stream, and whatever the body does not need is in `P` (extra unless C2 to
  C4 neutralize it).
- **Readings:** tentative (A1) for credited and held occurrences; a label sets everything
  apart; everything else is read by step T. Q58 (c) everywhere.
- **Labels and reference markers:** a label goes with its occurrence while that is credited or
  held, and is read as an ordinary word once it is released or broken. A reference marker in the
  body is read by step T (1.2.0's benefit of the doubt). Every element set apart counts toward
  `A`.

## 4. The three metrics

| Metric | Value | Applies when |
|---|---|---|
| `text_f1` | §3.5 | the body has a token |
| `region_recall` | Σ over header/footer requirements of (all its tokens if credited, else its C2 tokens) ÷ their total tokens | a distinct header/footer text exists |
| `footnote_recall` | the same over footnote requirements | a footnote has a token |

- **A6** holds by construction: every occurrence ends released, broken, credited or held; the
  body is served first (B1, B2); overlapping occurrences never both count (B3, B4); each
  requirement of a shared line needs its own occurrence (N5).
- **Each distinct text counts once:** R2, and C4 for further copies.
- Failed attempts score 0; an empty output scores 0, 0, 0. `text_f1` is bumped in WP2; the two
  new metrics start at 1.0.0.

## 5. What stays and what goes

**From 1.2.0, stays:** the projection (marker-shaped elements, Q58 nesting, reading lattices,
`spelled` on tries; a word now also carries its block); the repeated-text matching (A1 and C3);
for merged values, the B5 pre-pass on all readings, copy slots, steps (b) to (e); the allowance
of three markers per footnote; the integer F1.

**From 1.2.0, goes:** headers, footers and footnotes in `text_f1`'s reference and as repeatable
texts; `spare_words`; `in_reference` over the concatenated tokens (now `own_v` inside units);
occurrences across blocks; per-token absorption (now whole copies, Q83 (a)); labels as
competitors in the placement; the unstated output-order tie of step (b) (now T-iii 7); the
criteria order of step (b) for marker-only words (T-iii 4).

**From version 1, stays:** finding whole lines and labels (A1, A2, with labels narrowed to the
first word of a block); the body's own count `b_λ`, now used to release, not to reserve.
**Goes:** removal before the body is read (A4), masking between line texts at identification
(overlaps are settled in B2 to B4), step T6d, and partial credit after merged copies (now
before, C2). The appendix keeps version 1's steps in short.

## 6. Properties

The two lemmas below carry P1, P2 and P5. *Readings fixed* means every word keeps the reading
it has (a label counts as a reading that sets everything apart). `R` is the running tokens of
all words on the final readings; `D` the tokens of all requirements.

- **Lemma 1.** `matched = Σ_t min(B[t], R[t])`. B2 releases an occurrence holding `t` as long as
  the body still needs `t` and one exists, so after B2 either the body stream holds `B[t]`
  tokens `t`, or no credited or held occurrence holds `t` and every `t` is in the body stream.
- **Lemma 2.** Credited plus partially credited tokens of type `t` equal
  `min(R[t] − matched[t], D[t])`. Credited occurrences hold only tokens the body did not take;
  C2 runs before C3 and C4 on everything else the body did not take, greedily per token, which
  is exact for one token type.

**P1. A tree's own reference rendering scores 1.0 on all three. Holds; no limit is known.**

The rendering (`reference_markdown.py`): (i) every unit is its own block, except a table
footnote's first paragraph, which follows its label `<sup>N</sup>`; back-links stand in their own
block; (ii) every region is written once, so a text carried by `r` regions is written `r` times,
and every footnote once; (iii) references stand only in body units, each footnote referenced
once; (iv) tables use spans. Under the tree reading (references, labels, back-links set apart,
content kept) its running tokens are `R* = B + D + S`, `S` the further copies of (ii).

1. *`R = R*`.* Final readings differ from the tree reading only where a credited or held
   occurrence keeps a reference as text ("Rev.¹" read "Rev. 1") or step T sets apart content.
   If an occurrence that keeps a reference stays credited or held, B2 released another
   occurrence of the same line text in its place, one with no unneeded plain token (B2
   criterion 1). That one's token at the reference's position is then inside a kept element,
   which the body does not need and step T sets apart. The two swap one token of the same text.
2. *Recalls.* By the lemmas and `R ⊇ B + D`, `matched = |B|` and the furniture total is `|D|`, so
   every requirement gets all its tokens: `region_recall = footnote_recall = 1`.
3. *Precision.* After C2, `P = S` as a multiset. Each copy in `S` fills its own block and is
   identified; B2 releases a copy only in place of a body occurrence of the same line text,
   which then stays whole, so held occurrences of `λ` number at least the copies of `λ` in `S`,
   and C4 (or C3, where a merged value equals the text) empties `P`.
4. *Markers.* At most a reference and one label or back-link per footnote are set apart; a swap
   in step 1 trades one for another. `2n ≤ A`.

Checked by hand on every rendering in §7 and on the reviewers' trees for N6, F2 and 3 (i) to
(iii). It is the argument I am least sure of (§12).

**P2. Deleting content never raises a recall.**

- *Holds (proven), readings fixed, for any deletion:* `text_f1` recall (Lemma 1) and the sum of
  credited `region_recall` and `footnote_recall` tokens (Lemma 2) are non-increasing functions
  of `R`. No unit join, N6 reading or merged absorption can break this: C2 precedes C3.
- *Fails* for each furniture metric alone. Smallest: body "z", footnote "a b", header "b c";
  output `z` | `a b c` gives 1, 1/2, 1 (the note is credited first, the header gets "c" from
  C2); delete "a": 1, 1, 0.
- *Fails* when a deletion changes a reading. Smallest: body "Chapter 1 ends"+ref, note "Note.";
  output `Chapter ends¹.` | `¹ Note.` gives `text_f1` recall 3/4 (the label is no content);
  delete "Note": the "¹" is no longer a label, step (b) places it on "1": recall 1 (F1 8/9).
  Also, as in 1.2.0, step (b) chosen again is not proven monotone.

**P3. Adding content never raises `text_f1` precision. Holds for a block none of whose readings
holds a token of any reference text:** it holds no occurrence, spells no body word, cannot be
partial credit, so `matched` and every neutral count stay and `n_output` grows (an element it
sets apart counts or pushes a later one past `A`). Added *furniture* tokens can raise precision
by completing a copy that C4 neutralizes, by design (body "x", footer "p q": `x` | `p q` | `q`
gives P 1/2; adding "p" gives 1).

**P4. Writing a header or footer any number of times changes no score. Holds** for a block
holding exactly one region line text `λ`, written plainly or as an existing copy is written:
B1's outside words do not change, so `need` does not; B2 and B3 may pick the new copy instead of
an equal one; the held count and `P` grow by one copy of `λ`, which C4 neutralizes (or C3, if a
merged value equals `λ`, which only moves the same tokens).

**P5. A footnote's marker or label never changes a score. Holds** for an output that holds every
body word, with the marker elements within `A`. By Lemma 1 and `R ⊇ B`, recall is 1 wherever the
marker stands; a marker made into a spurious occurrence (review 2, finding 5) is released by B2
and read by step T; a label is set apart, and moved away from its note it is read by step T,
which finds no open room for it in a complete output. Not for incomplete outputs: a reference
standing as a word of its own can still be read as a missing body word (1.2.0's benefit of the
doubt); a label cannot (Q85 (b)).

## 7. Worked examples

Notation: `|` separates output blocks; `¹` is a marker-shaped element; scores are `text_f1`,
`region_recall`, `footnote_recall` ("–" where a metric does not apply). "Rel." = released in B2,
"cred." = credited in B3, "held" = B4.

**E1. A footnote label before, between and after copies of a footer "Page [1](#p1)"**
(`reviewer3-footer-vs-label`: body "Results¹ are final." "Second page text.", `|B| = 8`; footer
"Page 1"; note "Checked twice."; `A = 3`). Output (between): `Results¹ are final.` |
`Page [1](#p1)` | `Second page text.` | `¹ Checked twice.` | `Page [1](#p1)`.
A: the note in block 4 with its label; the footer in blocks 2 and 5 (link kept). B1: the body
needs nothing (blocks 1, 3 suffice). B3: note ← block 4, footer ← block 2; block 5 held. C:
matched 8, `P` = {Page, 1}, C4 neutralizes it; markers 2. **1, 1, 1**; label first or last: the
same. Reviewers' 1.0 carries over and extends to both metrics. Under Q85 (a) the label is read by
step T, spells no body word, is set apart: still 1, 1, 1.

**E2. A header and a footer sharing "Draft [1](#v1)"** (`reviewer4-shared-region-text`,
`|B| = 7`). Written once, twice, three times: one occurrence credited, the rest held and
neutralized by C4; the body needs none. **1, 1, 1** each. Known-bad `drops-second-paragraph`:
0.6, 1, 1 (reviewers' combined 0.8: the denominator is the body now).

**E3. Two references `<sup>1</sup><sup>2</sup>` against a footer "Page [12](#p12)"**
(`reviewer5-pair-against-copy`, `|B| = 7`, `A = 6`). Notes credited with their labels; footer
copies credited and held, never in the body stream; the pair word spells no body word and step
(e) sets it apart. **1, 1, 1** in all five orders; `…-drops-sentence` 0.6, 1, 1. The `a5eeb24`
regression cannot arise: no footer copy competes with the pair.

**E4. A header text that also arises across two body texts (Q87)** (`reviewer5-accidental-body`:
heading "First Draft", paragraph "Report due in May.", header "Draft Report").

| Output | Allocation | Scores |
|---|---|---|
| `Draft Report \| # First Draft \| Report due in May.` | one occurrence (blocks are not joined), cred. | 1, 1, – |
| `Draft Report \| # First Draft \| Draft Report \| Report due in May.` | cred. + held, C4 | 1, 1, – |
| `# First Draft \| Report due in May.` | none; `P` empty | 1, 0, – |

The rendering of the footnote variant (`reviewer5-accidental-rendering`): note credited (no
label), "Draft Report" credited + held, back-link set apart: **1, 1, 1** (1.2.0: 0.875).

**E5. A running title equal to the title heading (A6)** (`reviewer3-footer-repeat`: heading
"Annual Report", two paragraphs, `|B| = 13`; header "Annual Report"; footer "Page [2](#p2) of
5"; `n = 0`).
Title only: the heading is the header's only occurrence; the body needs it, B2 releases it; the
header is uncredited and `P` is empty: **1, 2/3, –**. Header line and title: B2 releases the
earlier (the header line), B3 credits the title; tokens are identical: **1, 1, –**. Three times:
one released, one credited, one held: **1, 1, –**. `running-title-missing` (combined 34/36)
moves entirely to `region_recall`.

**E6. The body lost a number a footer written three times also holds (Q83)** (tree of E5;
`footer-thrice-drops-body-number`). B1: the body needs "Annual Report" and "2". B2 releases the
header line (`b = 1`; the earlier of two equal candidates), then the first footer copy for the
"2" (all copies leave Page, of, 5 unneeded: tie, earliest). B3: header ← title, footer ← second copy; third copy held. Step T reads
the released copy's linked "2" as the body's "2". C: matched 13; `P` = {Page, of, 5} + the held
copy; C4 neutralizes one copy; extra 3. **26/29 (P 13/16, R 1), 1, –.** Version 1: 24/25. The
reviewers' Q83 (a) value 38/41 was for the combined metric; the shape (the broken copy's other
tokens count) carries over.

**E7. A note inline, at the end, missing; a label beside a lost number**
(body "Results"+ref+" are final.", `|B| = 4`, note "Checked twice.").

| Output | Allocation | Scores |
|---|---|---|
| `Results¹ are final. \| ¹ Checked twice.` | note cred. with label | 1, –, 1 |
| `Results Checked twice. are final.` | the occurrence inside block 1 is cred.; the body needs none of it | 1, –, 1 |
| `Results (Checked twice.) are final.` | cred.; under Q79 (a) "(" and ")" are extra: 8/10 | 0.8, –, 1 |
| `Results are final.` | none; `P` empty | 1, –, 0 |

`reviewer4-q4-neighbours` ("Chapter 1 ends"+ref, note "Note."), output `Chapter ends¹.` |
`¹ Note.`: Q85 (b) takes the label with the note; the body cannot have it: **6/7, –, 1**. Under
Q85 (a) step (b) places the label on "1": 1.0 (the stand-in Q85 reports).

**E8. A merged value duplicated with its marker in Markdown footnote syntax (Q65)** (cell
"Wert"+ref, rowspan 2, cells "a", "b"; `|B| = 3`; note "Geschätzt."). Output `| Wert[^1] | a |`
over `| Wert[^1] | b |`, `[^1]: Geschätzt.`. Note credited. Step T: pre-pass finds two "Wert",
the later gets a copy slot; matched 3, `P` = {Wert}; C3: `occ_v = 2`, one copy absorbed. Markers
`[1]`, `[1:1]`, ↩, ↩. Q65 (a) `A = 3`: **6/7**; (b): 1.0; (c) `A = 5`: **1.0**; footnote 1.
Merged copies are the only repeatable texts of step T; C3 counts their occurrences in the whole
output, with credited furniture skipped, so a copy whose words a header shares still counts
(E11).

**E9. A header missing, half written, and whole plus a stray half** (body "Results hold.",
header "Annual Report 2024"): `Results hold.` **1, 0**; `Annual Report | Results hold.` C2 gives
2/3, the two tokens are neutral: **1, 2/3**; `Annual Report 2024 | Results hold. | Annual Report`
the line is credited, nothing is uncredited, the stray half is extra: **0.75, 1**.

**E10. `Rev.<sup>1</sup>` against a footer "Rev. 1"** (table cell "Rev."+ref, note "Note.",
footer "Rev. 1"; rendering `Rev.<sup>1</sup>` | `<sup>1</sup> Note.` | `Rev. 1`). A: the footer
line in the cell (reference kept: Rev . 1) and in the footer block; the note in block 2 with its
label. B1: the body needs "Rev" and ".". B2: the cell leaves no unneeded plain token, the footer
block leaves "1": the cell is released. B3: footer ← footer block, note ← block 2. Step T reads
"Rev.¹" as "Rev." with the reference set apart. **1, 1, 1** (version 1: 0). Footer first, the
reference as its own word, or omitted: 1, 1, 1.

**E11. A duplicated merged value "Draft Report" against a header "Draft"** (review 2, finding 1:
one-column table, cell "Draft Report" rowspan 2; `own_v = 1`, `extra_v = 1`). Output `Draft` |
`Draft Report` | `Draft Report`. A: "Draft" in all three blocks. B2: the body needs one "Draft";
the cell occurrences do not fill their blocks: the first cell's is released. B3: the header block
fills its block: credited. B4: the second cell's "Draft" held. C: matched 2, `P` = {Report,
Draft}; C3: `occ_v = 2` (the held "Draft" counts), one copy absorbed. **1, 1**. The header after
the table, spans, anchor-only: 1, 1.

**E12. An inline note "a b c" against a header "b c"** (review 2, finding 2 (a): body "a b"+ref,
note "c", header "b c"). Output `b c` | `a b c`. A: header in both blocks, note "c" in both. B2:
the body needs "b"; both header occurrences leave "c" unneeded and overlap a note occurrence; the
second does not fill its block: released, which breaks the note's "c" there. B3: header ← block
1; the note's block-1 "c" overlaps it: the note is uncredited. C: matched 2, `P` = {c}; C2 gives
the note its "c". **1, 1, 1** (version 1: 2/3, 1, 0). The real-words form (header "Annual Report
2024", body "See the Annual Report"+ref, note "2024."): **1, 1, 1**, the note by C2.

## 8. Every finding of the two reviews

Values are for the finding's minimal case, derived by hand under version 2.

| Finding | Version 2 gives | By |
|---|---|---|
| R1, back-link block | back-links stand in a block of their own; no score depended on it | O1, P1 (i) |
| R1 F1, merged "Total" = header, Markdown references | 1, 1, 1 under Q65 (c) (12/13 under (a)): the copy is absorbed in C3 and counts in `A` | B2, C3, R5 |
| R1 F2 (i), plain footer first, cell `Page <sup>1</sup>` | 1, 1, 1: B2 releases the cell (no unneeded plain token; the footer leaves "1") | B2 1 |
| R1 F2 (ii), marker omitted, footer `Page [1](#p1)` | 1, 1, 1: no spurious occurrence; the footer is credited | A1, B3 |
| R1 F3, pair word after merged copies of linked "12" | 1.0: the copy's marker-only word wins the body word on "stands in an occurrence" | T-iii 4 |
| R1 D1, perfect output plus scattered "Annual", "Report" | 26/28, 1, –: B2 releases the header line for the title; no held copy is left to neutralize the foreign words | R3b, B2 |
| R1 D2, a duplicated merged "Total" stands in for a missing header "Total" | 1, 1, 1 (unchanged) | N13 |
| R1 D3, a body text dropped while the equal header is written twice | 1, 1 (unchanged) | N15 |
| R1 D4, footer "1" credited from a reference standing as a word | 1, 0, 1: under N14 (b) a marker-only occurrence must fill its block | A1, N14 |
| R1 open 1, holes in a block | joined: credited occurrences, labels (and, in step T, held ones) are skipped | T-ii |
| R1 open 2, an element in several words | decided once: an occurrence contains every word its elements reach | A1 |
| R1 open 3, A3 on the body's own occurrence | a label is only the first word of a block, and is released with its occurrence | A2, §3.6 |
| R1 open 4, label with punctuation | taken (N9 (b)) | A2, N9 |
| R1 open 5, tie-breaks of step (c) and C3 | stated | T-iv, C3 |
| R1 open 6, criteria order of step (b) | stated (a5eeb24's) and changed for F3 | T-iii |
| R2 1, header "Draft" inside duplicated "Draft Report" | 1, 1 (E11) | B2 3, B3 2, C3 |
| R2 2 (a), inline note against header "b c" | 1, 1, 1; real words 1, 1, 1 (E12) | B2, C2 |
| R2 2 (b), two-paragraph cell, header "a b", output `a b` \| `a<br>b` | 1, 1: `br` is whitespace; B2 releases the earlier occurrence, B3 credits the other | O1, B2, B3 |
| R2 3 (i), paragraph "Go to [1](#s1) Checked twice." | 1, –, 1: "[1](#s1)" is not first in its block, so no label; B2 releases the paragraph's occurrence (it does not fill its block), B3 credits the note | A2, B2 3 |
| R2 3 (ii), `Page <sup>1</sup> of 5` and `Rev.<sup>1</sup>` | 1, 1, 1 (E10) | B2 1 |
| R2 3 (iii), footer "1 Note." against `<sup>1</sup> Note.` | 1, 1, 1: B3 credits the footer with the footer block (fewest kept), the note with the labelled block | B3 3 |
| R2 4, P2 and T6b | C2 before C3; P2 proven in the form of §6 (`footnote_recall` stays 1/2 on deleting the paragraph: no rise) | C2, §6 |
| R2 5, P5 through N6 | 1, 1, 1: the spurious occurrence is released | B2 |
| R2 6, partial credit ignores position | kept (N11 (a)); the duplicated body still gives 1/3 to the dropped note | N11 |
| R2 7, N1 ignores label evidence | B2 releases unlabelled occurrences first and B3 credits labelled ones first; the case with only a labelled occurrence is N12: 1, –, 0 | B2 4, B3 1, N12 |
| R2 open, R2's "distinct" | copy lines (N10 (c)): the rendering of header ["a b", "c"], footer ["a", "b c"], body "w" scores 1, 1 | R2, C4 |
| R2 open, a run across a removed entry | joined: cells `a c b` / `a<sup>1</sup> b` with the merged "a b" and note "c": 1, –, 1 | T-ii |
| R2 open, typed list labels and step A | step A first: "- A. Smith." against note "A. Smith." 1, –, 1 | T-v |
| R2 open, plain labels | content (N8 (a)) | N8 |
| R2 on N3, a letterhead on one line | each line is still found; a separator between them is extra | N3 |
| R2 on N4, a note equal to a header line | its further copies are neutral (it is a region line text) | C4 |
| R2 on N7, a stray marker on a header copy | counts in `text_f1` when `A` is exceeded | C5, N7 |

## 9. Open parameters

The definition reads each under the recommended option of the questions log; the column on the
right is the sentence that changes under each other option.

| Q | Read as | Other options |
|---|---|---|
| Q65 | **(c):** R5's `A = 3n + 2·Σ_v copies_v·r_v` | **(a):** `A = 3n` (E8: 6/7; F1: 12/13). **(b):** `A = 3n`, and an element set apart inside one of the first `copies_v` surplus occurrences of `v` is not counted (leaves back-links: `pipe-dup-md-all-four` still fails). |
| Q76 | **(a):** O2: a maximal run of superscript digits (optional superscript parentheses) is one element, marker-shaped only with one to three digits | **(b):** at any length. **(c):** cut into pieces of at most three, each its own element. |
| Q79 | **(a):** brackets around an inline note are body-stream text (E7: 0.8) | **(b):** A2 adds: a bracket or parenthesis directly before an occurrence of a footnote's first line and its match directly after its last, in the same block, go with it. **(c):** as (a) here; position inside a block does not matter to these metrics. |
| Q83 | **(a):** C3 as written; for furniture the amendment of §1 settles it (body first, a broken copy's other tokens are extra) | **(b):** before C1, the tokens of `v`'s surplus occurrences leave `C`. **(c):** C3 absorbs `Σ_t min(P[t], Σ_v surplus_v·v[t])`. |
| Q84 | **(a):** `occ_v` counts occurrences in any block | **(b):** only in blocks that are output table cells. |
| Q85 | **(b):** A2, narrowed to the first word of a block (review 2, 3 (i)) | **(a):** no labels; A2 is deleted and the word is read by step T (E7: it can stand in). |
| Q86 | **(a), applied:** 1.2.0 step (d) unchanged | **(b):** step (d) takes the reading with the highest `text_f1` on the readings decided so far; ties as in (a). |
| Q87 | **(a):** `b_λ`, `own_v` inside one unit; A1 and C3 inside one block | **(b):** `b_λ` and `own_v` over the concatenated body tokens, occurrences across blocks, and the generator rejects trees where a line text or value arises across two units. **(c):** as (b) without the check. Version 2 no longer needs (a) for furniture in faithful outputs: an accidental occurrence is released by B2 because the body needs its tokens. |

## 10. Questions for the maintainer

Version 1's N1 to N7 are Q90, Q89, Q92, Q93, Q94, Q91 and Q95 in the questions log.

| # | Log | Status under version 2 |
|---|---|---|
| N1 | Q90 | Answered by the amendment: the body claims first (B2), its own count `b_λ` included. Moot once Q89 is decided. |
| N2 | Q89 | Replaced by the amendment itself (§1). The restated property is §6 P2. |
| N3 | Q92 | Unchanged: lines are matched one by one. A letterhead written on one line pays for each separator. |
| N4 | Q93 | Unchanged: further copies of a footnote-only text are extra (C4 skips them); a note equal to a header line becomes a region line text and its copies are neutral. |
| N5 | Q94 | Unchanged: each requirement needs its own occurrence. |
| N6 | Q91 | Withdrawn: P1 now holds without a limit (E10). |
| N7 | Q95 | Unchanged: markers inside found furniture count toward `A`. |

New questions (none decided by the policy; field practice is "none" unless stated):

**N8. A label typed as plain text** ("1 Checked twice.", "(1) …"). (a) Content, as every typed
marker since ADR 0006 ("Aufbau1", "[1]"): it costs precision and can stand in for a lost
number. (b) A first word of a block that matches the marker grammar of `html_dom` as plain text,
before a footnote's first line, is a label. *Recommendation:* (a) for S1; measure in the S1 run.

**N9. A label with punctuation outside its element** (`<sup>1</sup>.`, "¹)"). (a) Not a label:
the punctuation costs precision. (b) A word made of marker-shaped elements and punctuation
characters only is a label (all set apart). *Recommendation:* (b); the punctuation is the label's
typography. Written under (b).

**N10. "Distinct" header/footer texts with different paragraph splits** (header ["a b", "c"],
footer ["a", "b c"]). (a) Distinct means equal line sequences: both texts are required (an
output writing the words once loses half). (b) Equal token sequences, lines of the first region
only (version 1): the rendering scores 0.5. (c) As (b), with the other regions' lines as copy
lines whose occurrences C4 can neutralize. *Recommendation:* (c); written under (c).

**N11. Partial credit from any token the body did not need, or only from fragments** (review 2,
finding 6). (a) Any token (D1's words: "only from words the body did not need"): a duplicated
body "." gives a dropped note 1/3, and Lemma 2 holds. (b) Only tokens inside a run of at least
two consecutive tokens of the line in one block: stricter, but deleting a separator can then
create credit, so the furniture total is no longer monotone. *Field:* OmniDocBench gives partial
credit only inside matched blocks (edit distance per pair) and none to furniture.
*Recommendation:* (a).

**N12. The body needs a text whose only occurrence is labelled** (review 2, finding 7: the
output drops a body sentence equal to the note and keeps `¹ Checked twice.`). (a) The body takes
it: body "Results¹ hold." and "Checked twice.", note "Checked twice.", output `Results¹ hold.` |
`¹ Checked twice.` gives 1, –, 0. (b) A labelled occurrence is never released: 2/3, –, 1; but
deleting the label then raises `text_f1` recall, so P2 would need the label held fixed.
*Recommendation:* (a): the body claims first, and P2 holds as stated.

**N13. A merged copy equal to a header text stands in for a missing header** (review 1, D2).
(a) Accept: a bag of tokens cannot tell the copy from the header. (b) An occurrence inside an
output table cell never credits a header or footer (engines that write headers as tables would
lose them). *Recommendation:* (a), recorded as a known limit; the generator writes no header equal
to a merged value.

**N14. A one-token furniture text credited from a reference marker** (review 1, D4: footer "1").
(a) Accept (benefit of the doubt). (b) An occurrence all of whose tokens come from a kept element
of a marker-only word counts only if it fills its block. *Recommendation:* (b); a page-number
footer written alone still counts. Written under (b).

**N15. A body text dropped while the equal header text is written twice** (review 1, D3). (a)
Accept as a known limit of a bag of tokens; `heading_f1` catches it when the body text is a
heading. (b) Use output structure (a heading cannot be a header copy). *Recommendation:* (a).

## 11. Cost

`N` output entries, `W` marker words, `U = |B|`, `Λ` = Σ |λ| over line texts, `K` their number,
`S` = stretches a word can spell (at most Σ |λ|², 1.2.0's limit).

- R3b and A1: `O((U + N)·Λ)` naive; `O(K·(U + N) + Λ)` with a KMP automaton per line text for
  plain text. Without masking each line text is scanned on its own, as before.
- B1 and B5: step T twice, so at most twice 1.2.0's cost; T-iii 7 adds `W`-bit weight
  components to the placement.
- B2 to B4: the candidates holding a needed token are rescanned after each release: `O(m²)` for
  `m` occurrences, `O(m log m)` with a priority queue keyed on B2's criteria.
- C: linear in `Λ`, the number of values, and `|C|`.

Bound: `O((U + N)·Λ + S + m²)` beyond twice 1.2.0's cost. Worst shape: many long footnotes, an
output of near-copies of them (each start runs a long partial match), and a footer alternating
words and punctuation (quadratic `S`). The contract's output limits (WP3) bound `N`.

## 12. Alternatives, and where I am least sure

1. **Version 1, whole texts first** (appendix): simpler to state, but fails P1 (E10), the
   duplicated merged form (E11), the inline note (E12) and P2.
2. **Body first without identification** (match the multiset, then whole copies out of the
   excess): no labels, no positions for copies, so scattered tokens make copies and a label can
   stand in (review 2, "Body first").
3. **One joint assignment** of occurrences to body and requirements by maximum weight: removes
   the greedy orders of B2 and B3 but cannot be derived by hand.

Least sure: (1) P1's step 1 to 3 argument, checked by hand on the reviewed trees but not
exhaustively; (2) B2's criteria order, which now decides several faithful cases (E11, E12, R2
3 (i)) and was found by working cases, not derived; (3) whether two passes of step T can give a
different reading in pass 2 than B1 assumed, which the lemmas cover only with readings fixed.

## Appendix: version 1's superseded steps

Version 1 (`7a3b1b2`) found occurrences of line texts in order `O_F` with masking, took a
footnote's label, and then removed occurrences before the body was read: the first `b_λ` in
output order stayed with the body, the next `d_λ` were credited, the rest left the output
(header copies) or returned to the body (footnote copies). Step T then read what was left; a
step T6d forgave reserved header copies the body did not need; partial credit ran after merged
copies. The two reviews traced to the removal: `text_f1` 0 on `Rev.<sup>1</sup>` against a footer
"Rev. 1" (and wider: R2 3 (ii), (iii)); the duplicated merged form at 0.8 (R2 1); the inline note
at 2/3, 1, 0 (R2 2 (a)); P5 through N6 (R2 5); and P2, for which its restricted form was false
(R2 4). Its worked examples E1 to E5 and E7 to E9 give the same values under version 2; E6
moves from 24/25 to 26/29 (§1).

