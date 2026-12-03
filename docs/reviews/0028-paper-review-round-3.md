# Paper reviews of ADR 0028, version 3: findings

Two independent reviewers applied version 3 (commit `863ebdb` on `s1-wp2-d1-design`) by hand on
2026-12-03. Notation: "|" separates output blocks; values are `text_f1` / `region_recall` /
`footnote_recall`. Step names (R6, A1, A3, B1 to B4, C2, C4, step T) and the names X1 to X7,
V1 to V7, E1 to E18 are those of version 3.

## Review 1 (the author of the 185 `text_f1` cases)

**Verdict: not ready to be coded.** Three problems, each with a small fix in the text. Every
faithful case from the reviewer's own 185 files reaches 1.0; all failures below are variants
built for this review.

### Finding 1. P1 fails: A1 cannot cut a marker word, R6 cuts any token

- Tree: paragraph ["a b c.", footnote_ref f]; footnote f "b c"; header "a b".
- Reference side (R6, plain tokens `a b c .`): the note comes first, so "b c" stands and the
  overlapping "a b" is dropped. `b(note) = 1`, `b(header) = 0`.
- Rendering: `a b` | `a b c\.[^f]` | `[^f]: b c` | back-link.
- Output side (A1 in block 2): "a b" is found. "b c" is not: its "c" lies in the marker word
  "c.[1]", whose readings are (c . [ 1 ]) or (c .), never (c), and A1 lets an occurrence end
  only inside a plain word. So in A3 the header's "a b" has no competitor and is intact.
- B1: need {a, b}. B2 claims nothing (the note's tentative "b c" includes an unneeded "c"; the
  header has `b = 0`). B3 credits note and header from their own blocks; block 2's "a b" is held
  and neutralized.
- Scores: 2/3 (P 1, R 1/2), 1, 1, under every named parameter. P1 requires 1.0.
- Natural form: "We publish the Annual Report 2024." plus reference; footer "Report 2024" (first
  region), header "Annual Report": `text_f1` 10/12.
- Step at fault: P1 step 1, "the occurrences A1 finds on the tree reading are those R6 finds in
  its unit (same tokens, same scan)". It is not the same scan.
- Smallest change: in A1, let an occurrence begin or end inside any word at a token boundary of
  the reading that sets the word's references apart, as it already may for plain words. A1 on
  the tree reading then equals R6, and `o_λ` is no longer needed for E13.

A lower-weight edge in the same step (A3, cover criterion 1, "fewest filler words"): a separate
reference word is a filler word on the output side, so the criterion prefers a cover that reads
it as text. Cell "x y " plus reference, three regions "x y", "y 1", "x": R6 covers with {x y};
the output block "x y ¹" covers with {x, "y 1"} and drops the body's "x y"; `region_recall` 3/5.
Contrived.

### Finding 2. B2 does not say whether a claim that meets both (a) and (b) counts under (b)

- C4 uses "claimed_λ under B2 (b) only", and (b)'s own counter depends on the same point.
- Tree: heading ["Report ", link #r1 "1"]; paragraph "Text."; header and footer both
  "Report [1](#r1)". `n = 0`, `b("Report 1") = 1`.
- Rendering: `Report [1](#r1)` | `# Report [1](#r1)` | `Text.` | `Report [1](#r1)`.
- Read as "(a)": the claim is not counted, C4 neutralizes nothing, the held copy is extra:
  8/10, 1. P1 fails. Read as "(b)": 1.0, 1.0.
- Also unstated: which tokens leave `need` after an (a) claim, the (a) reading's or the
  tentative ones.
- Smallest change: "test (b) first; an occurrence that meets (b) is claimed under (b); after an
  (a) claim, need falls by that reading's tokens".

### Finding 3. C4's correction multiplies a body loss (P2, P4)

- The correction `max(0, b_λ − claimed_λ − o_λ)` treats a held header copy as the body's own
  text whenever the body's occurrence was not claimed or found. It also fires when the body's
  own text is merely damaged.
- Tree: heading "a b"; header "a b". Output (the heading lost "b", the header is written twice):
  `a` | `a b` | `a b`. Scores 2/5 (P 1/3, R 1/2), 1. With the header written once: 2/3, 1, the
  policy's value.
- Writing the header again changes the score (against P4), and a one-token loss costs |λ| extra
  tokens (not among X1 to X7).
- Natural form: running header equal to the title "Annual Report 2024"; the engine drops "2024"
  from the title and repeats the header on every page.
- Smallest change: apply the correction only to a line text whose tokens the body no longer
  needs after B2 (`need[t] = 0` for every token of λ). D1 stays 26/28.

### Finding 4. A leniency not recorded: X3 with the footer written twice

- Tree: paragraph ["See Page", footnote_ref f]; note "N."; footer "Page [1](#p1)".
- Output (the body lost "Page"): `See¹` | `Page [1](#p1)` | `Page [1](#p1)` | `¹ N.`. The first
  footer copy meets (a) and is claimed; the second is credited. Scores 1, 1, 1.
- It is the X2 analogue of X3. List it as an exception, or answer it with Q103.

### Finding 5. The proposed SPEC §3.6 wording misses one case

- A deletion can change which stretch is best for an uncredited text without lifting anything
  past the threshold and without making a complete copy.
- θ = 0.5: body "z"; header "a b c d e"; output `z` | `a b c` | `a b q q q c d`. Best stretch
  "a b c", `region_recall` 3/5. Delete "q q q": 4/5.
- θ = 0.8 and 0.85: a 10-token header, one block with its first 8 tokens, one with its first 9
  and 2 inserted tokens; deleting the 2 raises `region_recall` from 0.8 to 0.9.
- Fix: add "or changes which stretch is best for a text found nowhere whole".

### Finding 6. A P1 edge from Q96 (typed labels)

- Tree: heading "1 Results"; paragraph ["Text", footnote_ref f]; note "Results".
- Rendering: `# 1 Results` | `Text[^f]` | `[^f]: Results` | back-link. In the heading, "1" has
  the shape of a label and stands directly before the note's first line, so it is read as a
  label, and the body loses "1": 4/5, –, 1.
- Rare. Options: accept as a limit, or take a plain-text label only where the body does not
  need its token.

### Determinacy points on which no derived score depends

- B1's first read: are intact occurrences holes or barriers for merged-value searches
  (`x <note> y`)? State it.
- C2: whether a plain word cut by an intact occurrence contributes its remaining tokens to a
  stretch.

### The reviewer's own cases

- The Q83 footer family, derived before reading §6: 24/25 (R 12/13), region 1. Agrees with §6.
  The change from a precision loss to a recall loss "is what Q89 (c) and P2 ask for".
- Ten further cases agree with the document, among them the four `a5eeb24` fails
  (pair-word-footer-twice, accidental-rendering, two merged-cell forms with Markdown
  references), and the F1 and D1 rows of §5.

### Not checked

§7 to §10 and the appendix; X1, X2, X4 to X7, V1 to V7, E15 to E18 and the 100-token example
were not re-derived; the threshold only for finding 5; Q100 and Q101 not exercised (findings 1
to 4 hold under both readings of each); no exhaustive search for P1 counterexamples. The
reviewer would test finding 1's mechanism generatively first.

## Review 2 (the reviewer of round 2)

**Verdict: not ready to code.** All seven round-2 findings are answered (finding 6 only at
θ = 0.85), and the shield does what P2 asks in the common cases. P1 still fails on three trees'
own renderings, each through a step the P1 sketch skips; P2 has two unlisted exceptions; C2 has
one undetermined step. "The fixes are local wording in R6, C4, A2, T-ii and C2. A v4 needs no
new design, but it needs these rules stated."

### The round-2 findings under version 3

| # | Case | Values | State |
|---|---|---|---|
| 1 | "Results hold." with the full stop lost, note intact | 0.8, –, 1; the 100-token case 190/195 | answered |
| 2 | "a b c" plus reference, note "a b", header and footer "b c" | 1, 1, 1 | answered |
| 3 | `ACME Berlin` \| `ACME Group` \| `ACME Group` | 1, 1 | answered |
| 4 | "Draft Report<sup>1</sup>" duplicated, header "Draft", a note | 1, 1, 1 | answered |
| 5 | duplicated "x y", paragraph "w¹", note "y z" missing | 1, –, 0 | answered |
| 6 | "Results Annual hold Report." against header "Annual Report" | 1, 1 at θ ≤ 0.8; 0.75, 0 at 0.85 | answered only at 0.85 |
| 7 | the label standing in for a lost "1" | 12/13, –, 0 ("claimable"); 0.6, –, 1 ("never") | answered |

### P1-A. A reference glued after a full stop (P1 step 1)

- Tree: paragraph "a b." plus reference to f; f = "a b"; header "b.". In real words: "the final
  Draft." plus reference, note "final Draft", header "Draft.".
- R6: note first, `b(note) = 1`, `b(header) = 0`. On the output, the note cannot end inside the
  marker word "b.[1]", so it has no occurrence in the body block, while the header "b ." is
  found there and is intact.
- Result: 0.5, 1, 1 (real words: 0.67). The same cause as review 1's finding 1.
- Fix proposed here: R6 treats a word carrying a glued reference as one entry, as A1 does (the
  opposite direction to review 1's fix, which makes A1 cut as R6 does).

### P1-B. Q96 takes label-shaped body text as a label

- Tree: paragraph "A note on methods.", paragraph "x" plus reference, note "note on methods.".
  "A" is a letter in the marker grammar and stands directly before the note's first line, so it
  is read as a label and never as content: 10/11, –, 1. It hits any unit that starts with a
  1 to 3 digit number, a letter or a roman numeral followed by a note's first line.
- R6 does not say whether labels are identified on the reference side: unit "1 a b" with first
  lines "1 a" and "a b" gives `footnote_recall` 1/2 or 1 on the rendering.
- Fix: identify labels in R6 too; when the body claims an occurrence whose reference-side match
  had a label word, that word is content.

### P1-C. A B2 (a) claim that splits the body's own occurrence defeats C4's correction

- Tree: cell "t p " plus reference to a table note "n" plus " q"; f2 = "p 1 q" referenced from
  paragraph "x"; header and footer "t p". The spurious "p 1 q" is claimed under (a); "t p" is
  then not claimed; the footer copy is held and not neutralized: 0.8, 1, 1.
- P5 fails the same way: moving a reference into "t p q" changes the score from 1.0 to 0.8.
- Fix: count `o_λ` on the final body stream (B5).

### A sanctioned form that needs a policy decision: a note inline in both duplicated copies

- Cell "a" plus reference plus " b", rowspan 2; note "c"; output cells `a c b` / `a c b`.
- Cell 1's "c" is credited, cell 2's is held and stays visible, so the copy is not recognized:
  4/7, –, 1. Q93 alone would cost only the second "c" (0.8).
- Fix for the mechanics: skip held occurrences of footnote-only texts in step T and C3.
- The open question: is a note written inline in a duplicated copy part of that copy, as Q65
  makes its marker? The reviewer recommends yes.

### P2-1. A lost word inside the body's own copy of a repeated header is charged twice

- Tree: paragraph "x Annual Report y", header "Annual Report". Output
  `Annual Report` | `x Annual y` | `Annual Report`: 0.67, 1; the policy wants 0.86. With k
  copies, exactly one is always extra. The same defect as review 1's finding 3, with the same
  fix (apply the correction only when need is 0 for every token of the text).

### P2-2. A body deletion turns body text plus an inline note into a header copy

- Tree: paragraph "See the Annual Report" plus reference, note "2024", header
  "Annual Report 2024". The faithful `Annual Report 2024` | `See the Annual Report 2024` scores
  1, 1, 1. Delete "See the": the block is now covered by the header text and becomes a
  furniture block: 0, 1, 0, where the policy wants 2/3, 1, 1. Not X6, because the header is
  written.

### X3 and the claim rule B2 (a)

It reaches only as far as "every plain token of the copy is needed": short page footers and
notes holding a linked number. It bites only when the furniture text is written once. Treating
references as wildcards in R6, together with the fix of P1-A, would let (a) go.

### Leniency beyond the records: C2 picks a stretch by position but draws credit by token type

- Tree: paragraph "Annual Report for 2024", header "Annual Report 2024". Output
  `Annual Report for 2024` | `2024 Report Annual`: the header is dropped and its words are
  written scrambled. The best stretch is the body's own paragraph (0.86, above every θ), and the
  credit is then drawn from the scrambled block's tokens: 1, 1 at every θ, where the policy
  wants about 0.73 and 0.
- A real fix needs to know which positions are excess, which a multiset metric avoids. Record
  it as a limit.

### Determinacy

- C2: the longest common subsequence is not unique ("a b c d e" against "a b d c e"); the credit
  is 3/5 or 4/5. State: the one with the most tokens still available.
- R6 with or without label identification (P1-B).
- B2 (a), "need falls by those tokens": the tentative reading's or the qualifying reading's.
- B1: whether intact occurrences are visible to step T's merged-value search.

### The proposed SPEC §3.6 wording

Two deletions that raise a recall and that no listed condition covers, readings fixed:

- A better stretch replaces the best one, both at or above θ (note "a b c" missing, blocks
  `a b` and `a b x y c`; delete "y": `footnote_recall` 2/3 to 1).
- An earlier text's fragment falls below θ and frees a token for a later text (note "a b c d"
  and header "a w" missing, block `a b`; delete "b": `region_recall` 0 to 1/2).

Proposed addition: "…or changes which fragment is a text's best match, or moves one across the
threshold in either direction".

Testable only as a self-consistency check, since "keeps the allocation" is read from the
scorer's own report. Tests that need no internals, proposed next to it:

- For every token type that no header, footer or footnote line contains, `matched[t] =
  min(R[t], B[t])` still holds exactly with readings fixed: shuffle, merge and split an output's
  blocks, and the matched count of such a type must not change.
- From the rendering: delete body tokens of types that appear in no line text and no merged
  value; `text_f1` recall must fall by exactly that count and both furniture recalls stay 1.
  Delete one of several header copies; nothing may change.
- Conservation: matched plus extra plus neutral plus credited equals all running tokens.

### The threshold of Q99

For a clean fragment of k tokens of an n-token line, θ means k ≥ n/3 at 0.5, k ≥ 2n/3 at 0.8
and k ≥ 0.74n at 0.85.

| Example | 0.5 | 0.8 | 0.85 |
|---|---|---|---|
| Note "Checked twice." with a typo (similarity 0.67) | 2/3 | 0, and 3 tokens extra | 0, and 3 extra |
| Note of 8 tokens cut in half (0.67) | 1/2 | 0, and 4 extra | 0, and 4 extra |
| Header "Annual Report 2024" with one word lost (0.8) | 2/3 | 2/3 | 0, and 2 extra |

The reviewer's view: θ = 0.5 with at least two tokens in common. Furniture lines have 2 to 6
tokens; at 0.8 or 0.85 any single-token damage zeroes the line and also charges `text_f1`. At a
bare 0.5 one stray token earns credit (a stray "Annual" gives a dropped "Annual Report" 1/2);
the two-token floor removes that. ANLS's 0.5 is the nearest precedent. If one of the three
values must be taken as it stands: 0.8.

### Not checked

§9 (cost); the §8 sources; §6's table beyond three rows; Q65 (a) values; Q101 "no" beyond X5;
P4's argument; the E1 to E9 rows marked "same".

## What the two reviews share

- Both say the design of Q89 (c) stands and that the fixes are local.
- Both found the glued reference after punctuation (finding 1, P1-A), the typed label on body
  text (finding 6, P1-B; the author's own G1 and G2), and C4's correction (finding 3, P2-1).
- They propose opposite directions for the first fix (make A1 scan as R6 does, or R6 as A1).
- Every faithful case of the 185 reviewer cases that was re-derived reaches 1.0.

## Confirmation of version 4 (commit `fc485c7`), 2026-12-03

By the maintainer's decision Q108 (b) there is no fourth full round: each reviewer re-derived
their own round-3 findings under version 4.

**Review 1: confirmed.** Findings 1, 2, 3, 5 and 6 and both determinacy points are answered;
finding 4 and the cover-filler edge are recorded as limits L2 and L1, with reasons the reviewer
accepts. The reviewer accepts the author's reason for not taking the need-based fix for typed
labels (it would make the typed "1" of E18 content again). Values re-derived: the smallest case
of finding 1, its natural form, E10 and E13 all 1, 1, 1; the title case of finding 2 at 1, 1;
the heading case of finding 3 at 2/3, 1 with D1 still 26/28; "1 Results" at 1, –, 1. One slip:
the document's "21/22" for `pipe-dup-md-all-four` with back-links counted uses the old combined
reference; with `text_f1` reading the body alone it is 36/38. The conclusion is unchanged. Not
checked: L3 to L5, V1 to V8, V10 to V12, E20 to E23, the four partial-credit rules, P1 for the
other accepted forms.

**Review 2: confirmed.** P1-A, P1-B, P1-C and P5, the inline note in both copies, P2-1 and the
determinacy points are answered; P2-2 and the C2 leniency are recorded as limits L3 and L4,
accepted. The reviewer accepts the author's choice of the other reviewer's direction for P1-A
(an R6 that treats a glued word as one entry "would have moved the mismatch onto engines that
write `b. ¹`") and the reason for not taking references as wildcards. A correction to the
reviewer's own round 3: X3 does bite with two copies (it is L2). T1 to T3 are the tests the
reviewer proposed; each property now has a test. Two things found while re-deriving:

- Single letters are label-shaped, and the examples E22 and E23 use them. Read literally, E23's
  "a c b" makes "a" the note's label in both cells (`text_f1` 0.4), and E22's "t" labels the
  spurious "p 1 q". With words both hold. Fixtures must use words, not letters.
- The closed form of the partial credit is determinate but ignores order: for "a b c d e"
  against the stretch "a b e d c" with c, d and e available it credits 3/5, where no common
  subsequence holds two of those tokens. A line of §5 ("3/5 when only one of c, d is") is wrong
  under its own formula: it is 4/5 when either is available.

**On the partial-credit rule (Q105):** the reviewer checked the table of version 4 and now
chooses the ANLS rule at 0.5: "a published rule and threshold, no invented floor, and it charges
padding". Its costs: a fragment of up to half a line earns nothing and its tokens count as extra
in `text_f1`, and words sprinkled into body text stay neutral there.

**The orchestrator's note on the first point above.** It is more than a matter of example
letters. A table cell that holds a number of one to three digits and a footnote reference
("12" plus reference) is common. Written with the note inline, which the policy accepts, the
cell reads "12 Estimated.": a label-shaped first word of a block directly before the note's
first line. If the count on the reference side does not cover this form, the cell's number is
read as a label and the body loses it. Put to the author as a required fix or a stated reason.
