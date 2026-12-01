# 0028 — Body and furniture: how output text is allocated (decision D1)

- **Status:** draft for review. Nothing here is implemented. It is written to be attacked on paper
  before WP2 codes it (Q88 (c)). The open parameters (§6) and new questions (§7) are the
  maintainer's.
- **Date:** 2026-12-01
- **Spec:** `docs/slices/s1-remainder.md` WP2 and decision D1; policy 0.2 §1, §2, §2.1, §4.1, §5;
  SPEC §3.5 to §3.7; ADR 0022 A5, A6, B5, B6
- **Builds on:** `text_f1` 1.2.0 and projection 4 (`m1-scorer-rework-2`, `a5eeb24`): the module
  docstrings of `metrics/text_f1.py`, `pieces.py`, `lattice.py`, `html_dom.py`, `reference.py`,
  and ADR 0006. "1.2.0 step (x)" below means step (x) of "Choosing the reading" in the
  `text_f1.py` docstring.
- **Oracle:** the 185 hand-derived reviewer cases in `/tmp/claude-501/wp1-review/text_f1/`
  (`reviewer3-*` to `reviewer5-*`), read, not changed.
- **Sources:** OmniDocBench, arXiv 2412.07626 v2, sections "Ignore handling" and "Adjacency
  Search Match" (read 2026-12-01). No other harness's code was read.

## Context

In 1.2.0 one metric, `text_f1`, scores body, headers, footers and footnotes together. Marker-shaped
words (references, labels, linked numbers) compete in one placement with copies of header,
footer and merged-cell texts. In three review rounds an unstated tie-break or counting rule
decided some faithful outputs below 1.0 (Q64, Q87, Q88). Decision D1 replaces that part:
whole header, footer and footnote texts are found and taken out first, and `text_f1` reads only
what is left against the body. This ADR states D1 as a procedure that a reader can run by hand.
Every order and tie-break is written down. Where D1 or the policy leaves a choice open, the
choice is named and listed as a question (§7).

## 1. The definition

### 1.1 Inputs

**Reference** (from the tree only; it never sees engine output):

- **R1 Body units.** Every text-bearing unit of `tree.blocks` as `iter_inline_runs` yields it: a
  heading, a paragraph, a list item, or one paragraph of a table cell. Each unit has tokens
  (policy §5; a footnote reference contributes nothing) and words (`run_words`, as in 1.2.0).
  `B` is the multiset of all body tokens, `|B|` its size. The body words are counted the same way.
- **R2 Requirements.** A *header/footer text* is a region that has at least one token. Regions
  with equal token sequences are one text (policy §2: "each distinct header/footer text counts
  once"). A *footnote text* is the text of a footnote that has at least one token. Each such text
  has *lines*: its units in order, with empty ones dropped. A **requirement** is one line of one
  distinct header/footer text or of one footnote. Requirements are ordered by footnotes in tree
  order, then distinct header/footer texts in order of first appearance in `tree.regions`.
  Within one text, lines keep their order.
- **R3 Line texts.** Requirements with equal token sequences form one line text `λ`. `d_λ` is the
  number of its requirements. `λ` is a *footnote line text* if one of its requirements is a
  footnote line, and a *first-line text* if one is the first line of a footnote. It is a *region
  line text* if one is a header/footer line. **Order `O_F`:** more tokens first; on equal length,
  footnote line texts first; then by the line text's first requirement in requirement order.
  `O_F` is a total order.
- **R4 The body's own count `b_λ`.** In each body unit, the line texts are looked for in order
  `O_F`. Each one is found left to right, and an occurrence may not overlap another occurrence
  or a position already found for an earlier line text in the same unit. `b_λ` is the number
  found over all units. Occurrences are counted *inside single units* (Q87 (a)).
- **R5 Merged values** (`text_f1` only). These are the repeatable texts of 1.2.0 without the
  regions:
  - The value `v` of a merged cell that covers `k` positions.
  - `extra_v` is the sum of `k − 1` over the merged cells that hold `v`.
  - `own_v` is the sum, over body units, of the non-overlapping left-to-right occurrences of `v`
    in the unit's tokens. Q87 (a) applies; 1.2.0 counted over the concatenation.
  - Values are taken longest first, then in order of first appearance in the tree.
- **R6 Markers.** `n` is the number of footnotes. The marker allowance is `A = 3n` (Q65, §6).

**Output** (projection 4 with the normalization of policy 0.2):

- **O1 Blocks.** The visible text is a sequence of words, and every word lies in one *block*. A
  block is a maximal stretch of text that the start or end of an element the projection treats
  as a block (`html_dom._BLOCK`) does not interrupt. `br` is the exception: it counts as
  whitespace (policy §4). *Output order* means blocks in document order, then position within
  the block.
- **O2 Words and readings.** A *plain word* has fixed tokens. A *marker word* holds one or more
  marker-shaped elements (Q76, §6). Its readings are the ones Q58 (c) allows: each outermost
  element is kept or set apart, and inside a kept element each inner element is decided on its
  own. A *marker-only word* has no text outside its elements. A reading gives running tokens and
  the elements it sets apart. An element whose text holds whitespace reaches into several words,
  as in 1.2.0.
- **O3 Entries.** The entries of a block are its plain tokens and its undecided marker words, in
  order.

### 1.2 Step A: whole occurrences of furniture lines

Step A is done once for each line text `λ`, in order `O_F`.

- **A1 Scan.** This is 1.2.0's repeated-text matching (B5), restricted to one block.
  - In each block, an *occurrence* of `λ` is a run of consecutive unmasked entries whose
    concatenation is exactly `λ`:
    - a plain token matches one token of `λ`;
    - an undecided marker word stands for a stretch `λ[i:j]` (`j > i`) when one of its readings
      spells that stretch as a whole, meaning its running tokens equal `λ[i:j]`.
  - An occurrence may begin or end inside a plain word, at a token boundary. A marker word is
    always wholly inside an occurrence.
  - Occurrences are found left to right. At the first entry where one begins, the scan takes the
    occurrence that, in this order of preference:
    1. ends first;
    2. uses the fewest marker words;
    3. sets apart the fewest elements;
    4. keeps earlier elements. The words are compared in order, element by element; kept comes
       before set apart.

    The scan then continues after that occurrence. From one start, these four criteria give
    exactly one occurrence.
- **A2 Decide and mask.** Each marker word in an occurrence takes the reading chosen in A1. Every
  position of every occurrence found is *masked*. Later line texts, and A3, do not see masked
  positions.
- **A3 Label (Q85 (b)).** This applies when `λ` is a first-line text. For each occurrence of `λ`,
  if both conditions hold:
  - the occurrence's first entry begins a word;
  - the word directly before it, in the same block, is an undecided and unmasked marker-only
    word;

  then that word is the footnote's *label*. All its elements are set apart, and it is masked. A
  label is never content.
- **A4 Roles.** Let `o_1 … o_k` be the occurrences of `λ` in output order. Each occurrence gets
  exactly one role:
  - **Reserved:** `o_1 … o_min(k, b_λ)`. They stay in the body stream with their readings. These
    are the body's own occurrences (A6). Which of the `k` occurrences they are does not change
    any token count.
  - **Credited:** the next `min(d_λ, max(0, k − b_λ))`. They go to the requirements of `λ` in
    requirement order, one each, and leave the output.
  - **Surplus:** the rest. If `λ` is a region line text, they leave the output and count nowhere
    (policy §2: repeated headers and footers count once). Otherwise they stay in the body stream
    (N4).

### 1.3 Step T: `text_f1` reads the body stream

The **body stream** is every output word except those in credited occurrences, those in surplus
occurrences that left the output, and labels.

- Words decided in step A count as plain words from here on.
- A plain word that a removed occurrence cut keeps its other tokens as running text. For the room
  of step (b), it still counts as the word it was.

1.2.0 steps (a) to (e) then read the body stream, with these changes and nothing else:

- **T-i Repeatable texts.** The repeatable texts are the merged values of R5 only, with
  `own_v` from R5 and allowance `own_v + extra_v`. Occurrences are found as in 1.2.0: those among
  decided tokens first, then those that need an undecided word. Each lies inside one block. The
  B5 pre-pass on all readings stays, and so do copy slots and the placement criteria of step (b).
- **T-ii The reference of step (b)** is the body words.
- **T-iii The last tie of step (b) is stated, not left to the algorithm.** Among placements that
  are equal on step (b)'s five criteria, the marker words are compared in output order. At the
  first word where two placements differ, the preferred placement:
  1. places the word rather than not;
  2. if both place it, uses the reading that keeps an earlier element, compared element by
     element with kept before set apart;
  3. if the reading is the same, places it on the body word rather than on its copy slot.

  An implementation has to produce exactly this placement. One way is to add these comparisons
  as the least significant components of each option's weight.

**T6 Tally.** The substeps run in this order.

**T6a Matching.**

- `C` is the running tokens of the body stream on the chosen readings.
- `matched = Σ_t min(C[t], B[t])`, and the excess is `E = C − matched` per token.

**T6b Merged copies (Q83 (a)).** The merged values are taken in R5 order. For each `v`:

- `occ_v` is the occurrences of `v` in the body stream, found as in A1 inside blocks. Positions of
  earlier values' surplus occurrences are masked, as in 1.2.0 `surplus_budget`.
- `surplus_v = min(extra_v, max(0, occ_v − own_v))`.
- `copies_v = min(surplus_v, min over tokens t of v of ⌊E[t] / v[t]⌋)`, and `E ← E − copies_v · v`.

**T6c Partial credit.** This step implements D1: "a text found nowhere in full gets partial
credit only from words the body did not need".

- Requirements without a credited occurrence are taken in order `O_F` of their line text, and in
  requirement order within one line text.
- For each one, every token `t` of its line takes `min(E[t], what the line still needs of t)`
  from `E`.
- These tokens account for furniture, so they are neutral in `text_f1` (policy §2.1).

**T6d Reserved header copies the body did not need.** This applies to each region line text `λ`
with `r_λ ≥ 1` reserved occurrences, in order `O_F`:

- `c_λ = min(r_λ, min over tokens t of λ of ⌊E[t] / λ[t]⌋)` whole copies are taken out of `E`,
  and they are neutral.
- Why this step is needed: a marker word stands only for whole stretches (A1). So the body's own
  occurrence can be unfindable when it lies inside a marker word that also holds other text
  ("Draft.¹" against a header "Draft"). A header copy is then reserved in its place, while the
  body's copy stays as well.
- Requirements left uncredited by such a shortfall get the copy in T6c. T6d removes only what is
  left after that, which can happen only when several regions carry the text.
- It forgives at most `b_λ` copies, and only of a header or footer text that the body itself holds.

**T6e Markers.**

- Every marker element counts, wherever it was set apart: in the body stream, inside a step-A
  occurrence, or as a label (N7).
- An element counts once, and an element inside one set apart is not counted again (1.2.0).
- They are taken in output order. The first `A` are free. Each one after that adds the tokens it
  set apart to `counted`.

**Result.**

- `neutral` is the number of tokens taken out of `E` in T6b to T6d.
- `n_output = |C| − neutral + counted`
- `P = matched / n_output`, or 0 when `n_output = 0`
- `R = matched / |B|`
- `F1 = 2·matched / (n_output + |B|)`

### 1.4 What the terms in the brief mean here

- **Occurrence:** a contiguous match inside one output block, the same on the reference side
  inside one unit (Q87 (a)). A header, footer or footnote with several paragraphs is matched
  paragraph by paragraph (N3).
- **Whole:** every token of the line, in order, with nothing between. A fragment never counts as
  an occurrence. It can give partial credit only to a requirement that has no credited
  occurrence. For merged values, "whole" governs absorption (Q83).
- **Which reading, when:**
  - In step A, the reading A1 chooses.
  - A label sets everything apart.
  - In the body stream, 1.2.0's rule applies: in step (b) the reading that spells the placed word
    with the fewest elements set apart and earlier elements kept; then steps (c), (d) and (e).
  - Q58 (c) holds everywhere.
- **Labels and reference markers:**
  - The label goes with its note (A3, Q85 (b)).
  - A reference marker in the body is read in step T. It is set apart and free within `A`, or
    read as content when it spells a body word that still has room. This is 1.2.0's benefit of
    the doubt, unchanged.
  - Every element set apart counts toward `A` (Q65).

## 2. The three metrics

| Metric | Value | Applies when |
|---|---|---|
| `text_f1` | §1.3 (precision, recall and F1 over body tokens). Furniture text is neutral: credited, surplus-header, partially credited and T6d tokens are neither matched nor counted. | the body has at least one token |
| `region_recall` | each header/footer requirement contributes all its tokens if credited, else its partial credit from T6c; the sum is divided by the total tokens of those requirements. This is token recall over the distinct header and footer texts. | at least one distinct header/footer text |
| `footnote_recall` | the same over the footnote requirements | at least one footnote with a token |

- **Partial credit** is per token and per requirement (T6c). A requirement whose line is found
  whole gets all of its tokens.
- **A6 (one occurrence serves one requirement)** holds by construction:
  - every occurrence has exactly one role (A4);
  - the body's own occurrences are reserved before anything is credited (`b_λ`);
  - masking (A2) keeps a token from serving two line texts;
  - `d_λ` gives each requirement of an equal line its own occurrence.
- **Each distinct header/footer text counts once:** texts are deduplicated in R2, and surplus
  copies of region lines are neutral.
- A failed attempt scores 0 on every metric that applies. An empty output gives 0, 0, 0.
- Versions: `text_f1` is bumped in WP2; `region_recall` and `footnote_recall` start at 1.0.0.

## 3. What stays and what goes from 1.2.0

**Stays:**

- The projection: marker-shaped elements, Q58 nesting, the reading lattices and `spelled` on
  tries. A word additionally carries the block it lies in.
- The repeated-text matching (left to right, earliest end, fewest marker words, fewest elements
  set apart, a marker word standing for a whole stretch). It is used in step A and for merged
  values.
  - Step A simplifies it in one respect. 1.2.0 found occurrences among plain tokens first and
    the others after them. Step A, which has no allowance to fill, finds both in one scan.
  - The two differ only where an occurrence that needs a marker word overlaps a plain one that
    starts later.
- For merged values in `text_f1`: the B5 pre-pass on all readings, copy slots, step (b)'s
  placement criteria (all five), and steps (c), (d) and (e).
- The marker allowance of three per footnote in output order (Q65 is open), and the integer F1.

**Goes:**

- Headers, footers and footnotes in `text_f1`'s reference (`TextReference.tokens`/`words`),
  `spare_words`, and regions as repeatable texts with an unlimited allowance.
- `in_reference` counted over the concatenated reference tokens. It is now counted inside units
  (Q87 (a)).
- Occurrences across block boundaries.
- Per-token absorption `min(C − matched, budget)`. It is now whole copies out of the excess
  (Q83 (a)).
- Labels as competitors in the placement (Q85 (b)).
- The output-order tie-break as a by-product of the augmenting-path order. It is now T-iii.

## 4. Properties

**P1. A tree's own reference rendering scores 1.0 on all three applicable metrics. This holds
except in the limit of N6.**

What the rendering looks like (`reference_markdown.py`):

- (i) Every unit is a block of its own, with two exceptions. The first paragraph of a footnote
  referenced from a table shares its block with its label `<sup>N</sup>`. The last paragraph of
  a Markdown footnote shares its block with its back-link.
- (ii) Every region is written once, so a text carried by `r` regions is written `r` times. Every
  footnote is written once.
- (iii) References stand only in body units (the tree forbids them elsewhere), and each footnote
  is referenced once.
- (iv) Tables use spans, so no merged value is repeated.

Why the rendering scores 1.0:

- Read every element the way the tree means it: references set apart, content kept. Each block's
  running text is then its unit's tokens.
- Step A scans blocks with the same procedure and order as R4 scans units, and A1's earliest-end
  rule gives the same occurrences on the same token sequence.
- So in body blocks it finds `b'_λ ≤ b_λ` occurrences of every `λ`. There are fewer only where a
  body occurrence lies inside a marker word that also holds other text: a marker word is never
  cut, while R4 cuts plain tokens.
- In furniture blocks it finds `f_λ ≥ d_λ` occurrences, by (ii): one per furniture unit.
- Let `k = b'_λ + f_λ`.
- The body stream holds the `b_λ − b'_λ` body occurrences that step A could not find, and the
  `r_λ = min(k, b_λ)` reserved ones. So its excess holds `b_λ − b'_λ + r_λ − b_λ` whole copies
  of `λ`.
- The cases `k ≥ b + d`, `b ≤ k < b + d` and `k < b` give the same result. Each requirement of
  `λ` that is not credited takes one of these copies in T6c. The copies left are at most `r_λ`.
- **For a footnote-only line text** no copy is left, because `f_λ = d_λ` (each footnote is
  written once).
- **For a region line text,** any copies left are absorbed in T6d.
- So every requirement is credited, or partially credited with all its tokens, and both recalls
  are 1. The body stream's non-neutral tokens are exactly `B` when markers are set apart as the
  tree means.
- Step T then reads the body stream as 1.2.0 reads a rendering (ADR 0006 §5):
  - each marker word spells its body word with the references set apart, and there are no merged
    copies, by (iv);
  - the placement fills every room, and steps (d) and (e) take only tokens that are still needed;
  - so the non-neutral part of `C` is `B`.
- The marker elements are at most one reference plus one label or back-link per footnote, which
  is `2n ≤ A`. So `matched = n_output = |B|`.

**The limit:** a line text can arise inside one unit when a marker-shaped element of that unit
is read the other way, and the earliest-end rule then takes it.

- The smallest counterexample: a table cell "Page " followed by a reference (rendered
  `Page <sup>1</sup>`), a footnote "Note.", and a footer "Page 1".
- Step A finds "Page 1" in the cell, because the reference is read as "1". The cell comes first
  in output order, so it is credited, and the body loses "Page": `text_f1` is 0.
- The 1.2.0 code scores this rendering 1.0 (checked with the read-only checkout). Its single
  multiset does not care which "Page" a copy took. So this exposure is new with D1. See N6.

**P2. Deleting content never raises any recall. This does not hold in general; it is a
consequence of D1.**

- Smallest counterexample for `text_f1` recall:
  - Body "a b", footer "b c". Output blocks "a" | "b c". The footer is credited and `R = 1/2`.
  - Delete "c". There is no occurrence, the "b" returns to the body stream, and `R = 1`.
- Smallest counterexample for `region_recall`:
  - Body "a b c", header "a c". Output "a b c": no occurrence, the body needs every token, so
    `region_recall` is 0.
  - Delete "b". Now "a c" is an occurrence (`b_λ = 0`), so `region_recall` is 1.
- Deleting one token of a longer line text's occurrence can also free a shorter line text that
  was masked.

**The restricted property that holds:** with every reading held fixed, deleting a whole output
block never raises `text_f1` recall, `region_recall` or `footnote_recall`. The argument:

- Occurrences are found per block, so the other blocks keep theirs, and `k_λ` can only fall.
- Credited is `min(d, max(0, k − b))`, which does not grow as `k` falls, and it is always a prefix
  of the requirement order.
- The occurrences of `λ` left in the body stream (reserved, and surplus footnote copies) also do
  not grow as `k` falls. A role shift swaps identical tokens. So `C` can only shrink, and so can
  `matched`.
- `E = max(0, C − B)` can only shrink. A copy of `v` stops being absorbed only when its tokens
  leave `C`, so the excess left for partial credit can only shrink. An earlier requirement that
  newly needs partial credit only takes from later ones.
- 1.2.0 proved monotonicity for fixed readings only too. With readings chosen again, the
  placement is not proved monotone; ADR 0006's fuzzing found no violation.

See N2.

**P3. Adding content never raises `text_f1` precision. This holds for content made of tokens
that are in no reference text.**

- Add a block none of whose readings holds a token of any body, header, footer or footnote text.
- It holds no occurrence of any line text or value, and spells no body word, so no other word
  changes.
- Its running tokens are unmatched and cannot be partial credit. Each element it sets apart
  either costs its own tokens or pushes a later element past `A`. So `n_output` grows and
  `matched` does not.
- It does not hold for added furniture tokens, by design:
  - Body "x", footer "p q". Output "x" | "p q" | "q": `P = 1/2`.
  - Add "p" before the second "q". That makes a second whole copy, which is neutral, so `P = 1`.
  - 1.2.0's property excluded tokens the reference holds in the same way.

**P4. Writing a header or footer any number of times changes no score.**

The claim: let `λ` be a region line text, and take an output that already holds at least
`b_λ + d_λ` occurrences of `λ`. Adding a block that holds one more occurrence changes no score,
provided the copy is written as plain text or as an existing copy is written, and sets apart no
element. Why:

- The new block holds exactly one occurrence. A longer line text cannot fit in it. An equal-length
  one is the same line text. Shorter ones come later and are masked.
- `k` rises by 1 while `k ≥ b + d`. So the credited count stays at `d`, the reserved count stays
  at `b`, and the new occurrence's role is surplus, which is neutral. Roles may shift between
  identical copies.
- So the body stream's tokens, its words, the marker count and every credit are unchanged.
- "Once against N times": for `N ≥ 1` furniture copies, `k = b + N ≥ b + d` when `d = 1`.

**P5. A footnote's marker or label never changes a score.** The claim: if every body word is
present in the output and the marker elements stay within `A`, then adding, removing or moving a
reference marker, a label or a back-link changes no score. Why:

- A label is taken in A3 and is never content.
- A back-link spells no body word, so it is set apart.
- For a reference: in a complete output every body word with room has its own output word that
  spells it. Step (b) places as many words as there is room (criteria 1 and 2), so every room is
  filled, whichever word fills it, and `C = B`.

When a body word is missing, a reference marker that stands as a word of its own can still be read
as that word. This is the benefit of the doubt of 1.2.0, unchanged. Labels can stand in only under
Q85 (a).

## 5. Worked examples

Notation: `|` separates output blocks, `¹` is a marker-shaped element, and `[1](#p1)` is a link
into the document. The scores are given as `text_f1`, `region_recall`, `footnote_recall`, with
"n/a" where a metric does not apply.

### E1. A footnote label before, between and after copies of a footer "Page [1](#p1)"

**Tree** (`reviewer3-footer-vs-label`):

- Body: "Results¹ are final." and "Second page text.", so `|B| = 8`.
- Footer line "Page 1", with `b = 0` and `d = 1`.
- Footnote line "Checked twice .", with `b = 0` and `d = 1`.
- `n = 1`, `A = 3`. Under `O_F` the footnote line comes first (3 tokens).

**Output (label between):**
`Results¹ are final. | Page [1](#p1) | Second page text. | ¹ Checked twice. | Page [1](#p1)`

**Allocation:**

- Step A, footnote line: one occurrence, in block 4. It is credited, and its label `¹` is taken.
- Step A, footer line: blocks 2 and 5, each read with the link kept. One is credited and one is
  surplus.
- Body stream: blocks 1 and 3. Step (b) places "Results¹" on "Results", with `¹` set apart.
- Markers: the reference and the label, 2 of 3.

**Scores:** 8/8, 2/2, 3/3, so 1.0, 1.0, 1.0.

With the label first (`footer-twice-label-first`) or last (`footer-twice-label-last`) the
allocation is the same, so the scores are 1.0, 1.0, 1.0.

**Reviewers:** the expectation of 1.0 carries over and extends to both new metrics. The WP1
regression (26/27) cannot arise: the copies leave the output before any body word is read. Under
Q85 (a), the label stays in the body stream, spells no body word ("1" is not one), and is set
apart, so the scores are still 1.0.

### E2. A header and a footer that share the text "Draft [1](#v1)"

**Tree** (`reviewer4-shared-region-text`):

- One distinct text with line "Draft 1": `d = 1`, `b = 0`.
- Body "Results¹ hold." and "Second page text.", so `|B| = 7`.
- Footnote "Checked twice.".

**Outputs** with the text written once, twice or three times (`written-once-label-last`,
`perfect-header-and-footer`, `written-thrice-label-between`):

- `k = 1`, 2 or 3. One occurrence is credited and `k − 1` are surplus and neutral.
- The body stream is the body. The label is taken.

**Scores:** 1.0, 1.0, 1.0 in every case.

The WP1 defect, where the room of the document's second copy went to the label, has nothing to act
on: no copy and no label enters the body stream.

**Known-bad** `drops-second-paragraph`: `text_f1` 2·3/(3+7) = 0.6, `region_recall` 1,
`footnote_recall` 1. The reviewer's combined value was 0.8. The value changes because the body
alone is the denominator.

### E3. Two adjacent references `<sup>1</sup><sup>2</sup>` against a footer "Page [12](#p12)"

**Tree** (`reviewer5-pair-against-copy`):

- Body "Results hold." with references a and b after it, and "Next page text.", so `|B| = 7`.
- Notes "First note." and "Second note.".
- Footer line "Page 12".
- `n = 2`, `A = 6`.

**Output** (`pair-word-footer-twice`):
`Results hold. ¹² | Page [12](#p12) | Next page text. | Page [12](#p12) | ¹ First note. | ² Second note.`

**Allocation:**

- Step A, notes: both are credited, and both labels are taken.
- Step A, footer: blocks 2 and 4, one credited and one surplus. The pair word is no occurrence,
  because no "Page" stands before it.
- Step T: the pair word reads "12", "1", "2" or nothing, and none of these is a body word.
  Step (e) sets "1" and "2" apart.
- Markers: 4 of 6.

**Scores:** 1.0, 1.0, 1.0. The same holds for `perfect`, `pair-word-footer-thrice`,
`pair-word-after-footers` and `pair-word-footer-once`.

The `a5eeb24` regression (0.968) is gone: `text_f1`'s reference has no word "12" for the pair to
win.

**Known-bad** `…-drops-sentence`: 0.6, 1, 1.

### E4. A header text that also arises by accident across two body texts (Q87)

**Tree** (`reviewer5-accidental-body`):

- Heading "First Draft" and paragraph "Report due in May.", so `|B| = 7`.
- Header line "Draft Report": `b = 0`, because neither unit holds it. `d = 1`.

**Outputs:**

| Output | Step A finds | Scores |
|---|---|---|
| `Draft Report \| # First Draft \| Report due in May.` | block 1 only; blocks 2 and 3 are not joined | 1, 1, n/a |
| `Draft Report \| # First Draft \| Draft Report \| Report due in May.` (header at the page break) | blocks 1 and 3: one credited, one surplus | 1, 1, n/a |
| `# First Draft \| Report due in May.` (header missing) | nothing. The excess is empty, so there is no partial credit. | 1, 0, n/a |

**The reference rendering of the footnote variant** (`reviewer5-accidental-rendering`):

- The tree is heading "First Draft" with a reference, note "Report due.", and header and footer
  both "Draft Report".
- Rendering: `Draft Report | # First Draft[^f] | Draft Report | Report due\. ↩`
- Step A, note line (3 tokens): found in block 4 and credited. It has no label.
- Step A, "Draft Report": blocks 1 and 3, one credited and one surplus.
- Body stream: "First Draft[1]" and the back-link. "Draft[1]" spells "Draft"; the arrow is set
  apart.
- Markers: 2 of 3.

**Scores:** 1.0, 1.0, 1.0. In 1.2.0's stream, the heading and the footnote run together and form
a third occurrence, which gave 0.875.

**Reviewers:** the expectation of 1.0 carries over. `header-missing` (combined 0.875) moves: it is
now `text_f1` 1.0 and `region_recall` 0.

### E5. A running title equal to the title heading (A6)

**Tree** (`reviewer3-footer-repeat`):

- Heading "Annual Report", paragraph "Revenue grew in 2024.", paragraph "See page 2 for
  details.", so `|B| = 13`.
- Header line "Annual Report": `b = 1` (the heading).
- Footer line "Page 2 of 5": `b = 0`.
- `n = 0`.

**Output written once** (`running-title-missing`, title only):

- Footer: 1 occurrence, credited.
- "Annual Report": 1 occurrence, which is reserved. Nothing is credited, and the excess is empty.
- **Scores:** `text_f1` 1.0; `region_recall` (0 + 4)/(2 + 4) = 2/3; `footnote_recall` n/a.

**Output written twice** (`perfect`, header line plus title):

- "Annual Report": 2 occurrences. The header line (first in output order) is reserved and the
  title is credited. The body stream has the same tokens.
- **Scores:** 1.0, 1.0, n/a. Written three times (`footer-thrice-link`) gives one reserved, one
  credited and one surplus, so 1.0, 1.0, n/a.

**Reviewers:** `running-title-missing` (combined 34/36) moves entirely to `region_recall`. Under
the literal reading of D1 (N1 (b)), the single occurrence would go to the header, and `text_f1`
would lose the title instead (11/13 recall).

### E6. The body lost a number that a footer written three times also holds (Q83)

**Tree:** the tree of E5.

**Output** (`footer-thrice-drops-body-number`):
`Annual Report | # Annual Report | Revenue grew in 2024. | Page [2](#p2) of 5 | See page for details. | Page [2](#p2) of 5 | Page [2](#p2) of 5`

**Allocation:**

- Footer: blocks 4, 6 and 7, one credited and two surplus. All three leave the output.
- "Annual Report": one reserved and one credited.
- Body stream: 12 tokens, all in `B`. "2" is missing.

**Scores:** `P = 1`, `R = 12/13`, `text_f1` 24/25 = 0.96; `region_recall` 1. The plain-text
variant gives the same.

**Reviewers:** their value (38/41, a precision loss under their corrected rule) does not carry
over. D1 puts the loss into recall, which is the intent of "whole texts first".

The same output shows P2's counterexample in practice. Delete "Page" from one copy:

- That copy is no longer whole, so its "2" returns to the body stream.
- `R = 13/13`, but "of" and "5" are extra, so `P = 13/15` and F1 = 26/28 = 0.93.
- Recall rose and F1 fell.

### E7. A footnote inline, at the end, and missing; a label next to a body that lost the same number

**Tree:** paragraph "Results" + reference + " are final." (`|B| = 4`), note "Checked twice.",
`n = 1`.

| Output | Allocation | Scores |
|---|---|---|
| `Results¹ are final. \| ¹ Checked twice.` | note credited, label taken | 1, n/a, 1 |
| `Results Checked twice. are final.` (inline at the reference) | the occurrence lies inside block 1 and leaves it | 1, n/a, 1 |
| `Results (Checked twice.) are final.` | note credited. Under Q79 (a), "(" and ")" stay: 8/10 | 0.8, n/a, 1 |
| `Results are final.` (missing) | no occurrence, excess empty | 1, n/a, 0 |

**A label next to a lost number.**

- Tree (`reviewer4-q4-neighbours`): "Chapter 1 ends" + reference + "." (`|B| = 4`), note "Note.".
- Output: `Chapter ends¹. | ¹ Note.`
- **Q85 (b):** the label is taken. The body stream is "Chapter ends¹.", and "1" is missing. So
  `text_f1` is 6/7 = 0.857 and `footnote_recall` 1.
- **Q85 (a):** the label stays and step (b) places it on the body word "1", which has room 1.
  `text_f1` becomes 1.0. This is the stand-in that Q85 reports.

**Reviewers:** their 1.0 values carry over. `notes-dropped`-style known-bad cases move entirely to
`footnote_recall`.

### E8. A merged value duplicated with its footnote marker, in Markdown footnote syntax (Q65)

**Tree:**

- A table cell "Wert" + reference (rowspan 2), and cells "a" and "b", so `|B| = 3`.
- `v = Wert`, with `extra_v = 1` and `own_v = 1`.
- Note "Geschätzt.", `n = 1`.

**Output:** `| Wert[^1] | a |` over `| Wert[^1] | b |`, then `[^1]: Geschätzt.`

The projection reads the two references as elements `[1]` and `[1:1]`, and the note block as
"Geschätzt. ↩ ↩".

**Allocation:**

- Step A: the note is credited. It has no label. The back-links stay in the body stream.
- Step T, pre-pass: two occurrences of "Wert" (the cell words with the reference set apart). The
  later one is surplus and gets a copy slot.
- Step (b): the first is placed on "Wert" and the second on its slot. The arrows are set apart in
  step (e).
- `C = {Wert, a, Wert, b}`, `matched = 3`, `E = {Wert}`, `copies = 1`, `absorbed = 1`.
- Markers: `[1]`, `[1:1]`, `↩`, `↩`, which is 4.

**Scores by Q65 option:**

| Q65 option | What counts | `text_f1` |
|---|---|---|
| (a) `A = 3` | the second ↩ counts 1 token, so `n = 4` | 6/7 = 0.857 |
| (b) | `[1:1]` lies in the absorbed copy and is free, which leaves 3 elements | 1.0 |
| (c) `A = 3 + 2·1·1 = 5` | nothing beyond the allowance | 1.0 |

`footnote_recall` is 1.

**How merged copies are treated now:**

- They are the only repeatable texts in `text_f1`.
- They are counted inside units (Q87).
- They are found inside one output block.
- They are absorbed only as whole copies out of the excess (Q83 (a)), wherever they stand (Q84).
- B5's pre-pass and copy slots stay, because a copy's marker word must not take a body word it
  only spells by accident. The merged analogue of 1.2.0's footer "2²" finding needs them.

**Reviewers:** under (c), all five Q65 cases (`dup-md-footnote-both`,
`dup-sup-both-label-backlink`, `pipe-dup-sup-all-four`, `html-dup-unicode-all-four`,
`pipe-dup-md-all-four`) carry over at 1.0. Under (b), `pipe-dup-md-all-four` still fails: its
four back-links are outside the copies. Under (a), all five fail.

### E9. A header missing entirely, and a header half written

**Tree:** paragraph "Results hold." (`|B| = 3`), header line "Annual Report 2024", `n = 0`.

| Output | Allocation | Scores |
|---|---|---|
| `Results hold.` | no occurrence, excess empty | 1, 0, n/a |
| `Annual Report \| Results hold.` | no whole occurrence. "Annual" and "Report" are excess, so partial credit is 2/3 and they are neutral. | 1, 2/3, n/a |
| `Annual Report 2024 \| Results hold. \| Annual Report` | the whole line is credited, so there is no partial credit, and the stray fragment counts: 6/8 | 0.75, 1, n/a |

The last row shows the asymmetry D1's wording implies: a fragment is neutral only when its text is
found nowhere whole.

**Reviewers:** every `header-missing` and `header-dropped` case moves to `region_recall`, and its
`text_f1` becomes 1.0. `footer-partial-copy` (`reviewer3-footer-repeat`) is the last row's shape:
the stray "Page [2](#p2)" costs `text_f1` precision, and its "2" is set apart and counted, because
the document has no footnotes.

### The reviewer cases, by family

Of the 185 cases, 111 are faithful (`perfect` or `equivalence`). With the recommended options
(Q65 (c), Q83 (a), Q85 (b), Q87 (a)), every one of them should derive 1.0 on each metric that
applies, by the arguments of E1 to E8. This draft derives them family by family, not case by case.
A reviewer's re-derivation of each case is the check.

- **Q65 option (a) breaks five of them**, the five listed in E8.
- **The 74 known-bad cases do not carry over as numbers.** `text_f1` is re-derived over the body
  alone, and the furniture part of each defect moves to `region_recall` or `footnote_recall`.
  Their structure carries over, with three exceptions:
  - the two Q83 footer cases (E6), where the loss moves from precision to recall;
  - `running-title-missing` and every `header-missing` case, which move entirely to
    `region_recall`;
  - `section-dropped` (nested markers) under Q85 (b): the label no longer stands in for "[3]".
- **Merged-cell known-bad cases** (`dup-drops-body-word`, `dup-drops-body-cost` and the like) keep
  the reviewers' corrected rule. That rule is Q83 (a). Over the body alone, `dup-drops-body-word`
  gives `P = 22/23` and F1 44/45, against the reviewers' 48/49.

## 6. Open parameters

Each parameter is shown under the option the questions log recommends, with the sentence that
changes under each other option.

| Q | Read as (recommended) | Other options: the sentence that changes |
|---|---|---|
| Q65 | **(c):** R6 is "`A = 3n + 2·Σ_v copies_v·r_v`", where `r_v` is the number of references in the merged cell holding `v` (the smallest, if several cells hold `v`). | **(a):** "`A = 3n`". **(b):** "`A = 3n`, and an element set apart inside one of the first `copies_v` surplus occurrences of `v` is not counted". This leaves back-links (E8). |
| Q76 | **(a):** O2 adds "A maximal run of superscript digits, with optional superscript parentheses, is one element, marker-shaped only with one to three digits; a longer run is plain text." | **(b):** "…marker-shaped at any length". **(c):** "…is cut into pieces of at most three digits, each its own element". |
| Q79 | **(a):** brackets around an inline note stay in the body stream (E7, 0.8). | **(b):** A3 adds "an opening bracket or parenthesis directly before an occurrence of a footnote line and the matching one directly after it, in the same block, go with it". **(c):** the same as (a) for these three metrics, since position inside a block never matters here. |
| Q83 | **(a):** T6b as written. | **(b):** T6b becomes "before matching, the tokens of the surplus occurrences of `v` (the later ones in output order) are removed from `C`; `absorbed = 0`". This breaks P2 for merged copies as for furniture. **(c):** "`absorbed = Σ_t min(E[t], Σ_v surplus_v·v[t])`". This brings back fragment absorption. D1 has already settled Q83 for headers and footers (whole texts first). |
| Q84 | **(a):** `occ_v` counts occurrences anywhere in the body stream. | **(b):** "…only those that lie in a block that is an output table cell". Tying a copy to *its* table would need table pairing inside `text_f1`. |
| Q85 | **(b):** A3 as written. | **(a):** A3 is deleted. The label stays in the body stream and is read like any marker-only word (E7: it can stand in). |
| Q86 | **(a), applied:** step (d) is unchanged (most tokens matched, then fewest tokens, then fewest set apart, then earlier kept). | **(b):** "the reading that gives the highest `text_f1` counted on the readings decided so far; ties as in (a)". |
| Q87 | **(a):** R4, R5 and A1 count inside one unit or one block. | **(b):** "`b_λ` and `own_v` count over the body tokens concatenated in document order, and an output occurrence may span blocks; the generator rejects trees in which a line text or merged value occurs across two units". Line-by-line matching (N3) stays. **(c):** as (b), without the generator check. P1 then fails for the Q87 trees (0.875). |

**A residual under Q87 (a).** An output that runs two units together into one block can still
form an accidental occurrence there, which costs `text_f1` recall of `|λ|` tokens. The rendering
never does this. The raw-text baseline writes one block per paragraph.

## 7. New questions

These are not settled by the policy or by D1. Each has options, what the field does, and a
recommendation.

**N1. Which occurrences belong to the body when a header, footer or footnote text also occurs in
the body.**

- D1 says to remove whole occurrences; A6 says that one occurrence serves one requirement. Neither
  says who has the first claim.
- **Options:**
  - (a) The body's own count first (`b_λ`, A4). This is the definition.
  - (b) Literal D1: every whole occurrence is furniture. A dropped running header would then cost
    the title in `text_f1`, which inverts §2.1. Docling's documented export omits headers
    (ADR 0022 A5).
- **Field:** OmniDocBench matches all ground-truth blocks, ignored ones included, against the
  prediction in one matching by normalized edit distance, then drops the ignored pairs. It states
  no rule for a text that is both.
- **Recommendation:** (a).

**N2. D1 breaks "deleting content never increases recall" (SPEC §3.6, P2).**

- P3 only needs restating. 1.2.0 already tested it for tokens its reference lacked, and that
  reference held the furniture. With a body-only `text_f1`, the same restriction reads "tokens in
  no reference text".
- **Options:**
  - (a) Accept, and restate the property tests as "deleting a whole output block never raises any
    recall (readings fixed)" and "adding a block of tokens in no reference text never raises
    precision".
  - (b) Body first everywhere (alternative 1, §9). This keeps P2, but D1's "whole texts first" is
    reversed and E6's loss turns into a precision cost.
- **Field:** no benchmark states such properties.
- **Recommendation:** (a). A SPEC property is ask-first.

**N3. A header, footer or footnote with several paragraphs.**

- **Options:**
  - (a) Matched paragraph by paragraph, each inside one block. This is the definition, and it is
    needed for Q87 (a) on the output side.
  - (b) Matched as one sequence across blocks. The rendering's accidental occurrences then return.
- **Field:** OmniDocBench matches per paragraph and merges adjacent ones ("Adjacency Search
  Match").
- **Recommendation:** (a). The corpus has multi-line letterheads.

**N4. A footnote text written more than once.**

- **Options:**
  - (a) Further copies stay in the body stream and cost precision. This is the definition: policy
    §2 sanctions repetition for headers and footers only.
  - (b) Neutral, like header copies.
- **Field:** none found.
- **Recommendation:** (a).

**N5. One line text required by several furniture texts.** Examples are two distinct regions that
share a paragraph, or a note equal to a header line.

- **Options:**
  - (a) Each requirement needs its own occurrence, credited footnotes first, then regions in tree
    order. This is the definition, A6 carried over.
  - (b) One occurrence serves all of them.
- **Field:** none.
- **Recommendation:** (a). The generator draws every region line once, so S1 is not affected.

**N6. An occurrence formed by reading a unit's own marker-shaped element the other way** (the P1
limit, new with D1).

- **Options:**
  - (a) Accept it as a known limit. Count such trees with a generator check as a measurement, and
    have the P1 property test leave them out, as it does for Q87 today.
  - (b) Reserve such occurrences for the body:
    - R4 would let each reference position of a body unit stand for one token of `λ` or for
      nothing;
    - the words of reserved occurrences would be read in step T rather than decided in A2.

    An over-reservation is then handed back through T6c, as in P1's argument. The cost is that, in
    defective outputs, a loss can move between `text_f1` and `region_recall`.
- **Field:** none.
- **Recommendation:** (a) for S1, with (b) as the fix if the measurement finds any tree. The
  exposure needs a header, footer or footnote line that ends in a marker-shaped token equal to a
  reference that stands, as a separate word, right after the line's other words inside one body
  unit. The generator writes no page numbers, but its version and address lines hold numbers.

**N7. Marker elements inside a found header, footer or footnote, and labels.**

- **Options:**
  - (a) They count toward `A` with all the others (M). This is the definition. It keeps 1.2.0's
    single allowance, so Q65 reads as written, and in a document without footnotes such an
    element is content that is not there.
  - (b) They are free.
- **Field:** OmniParseBench treats markers as free (ADR 0022).
- **Recommendation:** (a).

## 8. Cost

The sizes:

- `N` is the output's entries (plain tokens plus marker words) and `W` the number of marker words.
- `U = |B|`.
- `Λ = Σ |λ|` over line texts, and `K` is their number.
- `S` is the stretches of line texts and values that a word can spell. It is at most `Σ |λ|²`,
  which is 1.2.0's limit.

The work by step:

| Step | Work | Linear form |
|---|---|---|
| R4 | `O(U·Λ)` with a naive scan | `O(K·U + Λ)` with one KMP automaton per line text |
| A1 | per line text `λ`, each start keeps at most one prefix state per token of `λ`, so `O(N)` times the length of `λ`; in total `O(N·Λ)`, plus `spelled` for each marker word against a trie of size `S` | `O(K·N + Λ)` for plain text with KMP |
| A2 to A4 | linear in the number of occurrences | — |
| Step T | as in 1.2.0: linear passes, plus the placement by successive shortest augmenting paths over `W` words | — |
| T6a to T6e | linear in `Λ` plus the size of `C` | — |

The tie-break T-iii adds `W`-bit weight components. That multiplies the arithmetic of the
placement, not the number of steps.

**Bound:** `O(N·Λ + S + U·Λ)` beyond 1.2.0's own cost.

**Worst input shape:** many long footnotes (large `Λ`) and an output of near-copies of them, cut
just before their last token, so that every start runs a long partial match. Add a footer that
alternates words and punctuation for hundreds of tokens, which makes `S` quadratic. The output
limits of the contract (WP3) bound `N`.

## 9. Alternatives

1. **Body first.** Match the body multiset first, then take whole furniture copies out of the
   excess (Q83 (a) applied to furniture). This keeps P2. But E6's lost number would cost the
   copy's other tokens in precision instead of showing in recall, and D1 decided whole texts
   first.
2. **1.2.0's stream** (occurrences across blocks, whole regions as one sequence) with Q87 (c)
   counting. This needs no line split. It fails P1 on Q87's trees, and the page-break equivalence
   fails with it.
3. **One joint matching.** A maximum-weight assignment of output occurrences to body and furniture
   requirements, instead of the greedy order `O_F`. It removes the order dependence between line
   texts that overlap, but it costs more and is much harder to derive by hand. The greedy order
   decides only between line texts that contain one another, which the corpus does not produce.
