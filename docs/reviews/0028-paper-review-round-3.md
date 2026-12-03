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

Not in yet when this file was first written.
