# Paper reviews of ADR 0028, version 2: findings

Two independent reviewers applied version 2 by hand on 2026-12-01. Notation: "|" separates output
blocks; values are `text_f1` / `region_recall` / `footnote_recall`. Step names (A1, B2, C4 …) are
those of version 2.

## Review 1 (the author of the 185 `text_f1` cases)

**Verdict.** Every faithful case of the nine families reaches 1.0 on each applicable metric. In
general not ready: one faithful shape fails, and with it P1.

**What agrees with the document.** E10 to E12 line by line. Every row of §8 for this reviewer's
earlier findings (F1, F2 (i) and (ii), F3, D1, D4 right by the policy; D2 and D3 unchanged at 1.0,
recorded as known limits N13 and N15). All six earlier open choices are now stated. The Q83 shape
("See page." plus the footer three times) is 8/11 (P 4/7, R 1), and the reviewer's own fixtures'
rule (match the multiset, then whole copies from the excess) gives the same once the footer is out
of `text_f1`'s reference. The only value that changed from version 1 in the families is that
shape: the loss moves from recall to precision.

**The failure: phase 1 of B2 releases `b_λ` occurrences whatever the body needs.**
- Tree: paragraph ["Draft.", footnote_ref f]; header "Draft"; footer "Draft"; note "Note.".
  `b("Draft") = 1`.
- Rendering: `Draft` | `Draft\.[^f]` | `Draft` | `[^f]: Note\.` | back-link.
- "Draft" is found in blocks 1 and 3. In block 2 the word "Draft.[1]" is atomic and is no
  occurrence. B1: the outside words give `C_out = B`, need 0. Phase 1 still releases block 1.
  B3 credits block 3. Nothing is held, C4 neutralizes nothing: 4/5, 1, 1. P1 requires 1.0.
- Natural form: "We read the Annual Report." + reference, header "Annual Report" on every page:
  12/14.
- P1's step 3 ("B2 releases a copy only in place of a body occurrence of the same line text")
  assumes the body's occurrence is always identified.
- Smallest change: in phase 1 release `max(0, b_λ − o_λ)`, where `o_λ` counts whole occurrences
  of λ, contiguous inside one block, in the running tokens of the outside words on B1's reading.
  Checked on this repro (1, 1, 1), on the scattered-token case (26/28 as now), on E5 and E6.
  The same shape arises when a body occurrence is split across two output blocks.

**Choices left open.**
1. Phase 1 says "need falls by their tokens" without the clamp phase 2 has.
2. "A released occurrence … every occurrence that overlaps it is broken" stands after phase 2's
   text; say that it applies to phase-1 releases too.
3. B1 reads the outside words "alone": are tokens on either side of an identified occurrence
   adjacent? It matters for merged values ("North <note> region") and for `o_λ` above.
4. "Fills its block" treats any marker-only word in the block as filler.

**The two reads of the body stream.** No faithful input found where the second read loses a
token the first counted: B5 only adds words.

## Review 2 (fresh reviewer, own cases)

**Verdict: not ready.** Everything §8 says about this reviewer's round-1 findings re-derives to
the document's values and the policy's.

1. **Body defects are charged to the furniture metrics, or multiplied in precision (B2 phase 2).**
   Body "Results hold.", note "Checked twice.". Output "Results hold | ¹ Checked twice." (the body
   lost its "."): B2 releases the whole note to supply the ".", C2 gives the note back 2 of 3
   tokens: 1, –, 2/3. The policy wants 0.8, –, 1. With a repeated region line, each lost token
   releases a copy and leaves its other tokens as extra: body of 100 tokens, five dropped full
   stops, a 12-token footer written 10 times gives `text_f1` 0.78 where the policy gives 0.97.
   This applies to any token furniture holds (".", "the", numbers). The totals are right; only
   the split between the metrics is wrong. Option: never release a whole occurrence in phase 2
   (the body takes the loss); that is version 1's behaviour and gives up P2 again. The
   maintainer's trade-off.
2. **P1 fails.** Paragraph "a b c"+ref, note "a b", header "b c", footer "b c". `b_note = 1`,
   `b_header = 0` (masked). The rendering scores 0.75, 1, 1. Phase 1 releases the note's own block
   (the body's occurrence overlaps another: criterion 2); phase 2 releases the header block to
   supply "c"; B3 credits the note with the body's occurrence and the footer with the footer
   block; the body's "b c" is broken, its "c" comes back; nothing is held. Three defects: phase
   1's criterion order; need is not lowered by tokens of broken occurrences; C4 counts only held
   copies. Smallest fix: `s_λ` also counts released whole copies of region lines.
3. **The B2/B3 order works only when the header fills its block.** Header lines "ACME", "Berlin"
   written on one line; cell "ACME Group" (rowspan 2) duplicated. Output "ACME Berlin | ACME Group
   | ACME Group": phase 1 releases the letterhead's "ACME", B3 credits cell 1's "ACME", C3 skips
   it, `occ_v = 1`, "Group" is extra: 0.8, 1. Fix: B3 and phase 1 treat "lies inside an occurrence
   of a merged value" like "does not fill".
4. **Step T and C3 see held occurrences differently.** E11 with a superscript marker in every
   copy: cell "Draft Report<sup>1</sup>" (rowspan 2, duplicated), header "Draft", note. Step T
   skips cell 2's held "Draft"; without a copy slot, step (d) reads "Report<sup>1</sup>" as
   "Report1"; C3 counts the held "Draft" but finds "Draft Report1": 0.8, 1, 1. With Markdown
   references it is 1.0. Fix: step T's searches skip only what C3 skips.
5. **C2 before C3 takes tokens from a sanctioned copy.** Cell "x y" (rowspan 2, duplicated),
   paragraph "w"+ref, note "y z" missing: C2 gives the note the copy's "y", the copy can no longer
   be absorbed: 6/7, –, 1/2; the policy wants 1, –, 0. Deleting a correct body paragraph then
   raises F1.
6. **N11 (a) is lenient.** "Results Annual hold Report." against header "Annual Report" scores
   1, 1. E12 with the header dropped gives the inline note's "c" to the header: 1, 1/2, 0 where
   the policy wants 1, 0, 1.
7. **N12 (a) brings back the label stand-in.** "Chapter 1 ends"+ref, paragraph "Checked twice.",
   note "Checked twice.". Output "Chapter ends¹. | ¹ Checked twice.": the only occurrence is
   released with its label, and step T places the label on the lost "1": 1.0.

**P2.** The proof holds with readings fixed. A stronger true statement: per token `t`,
`matched[t] = min(R[t], B[t])` and `furniture[t] = min(max(0, R[t] − B[t]), D[t])`, so with
readings fixed both totals depend on the output's token multiset alone; the allocation decides
only region against footnote and neutral against extra. That implies every monotonicity, can be
property-tested by moving or merging blocks, and shows that finding 1 is purely about the split.

**On the questions.** N8: under (a) a plain-labelled note does not fill its block, which flips
the preference of B2 and B3. N13: inherent while C2 precedes C3; catching it needs Q84 (b) and
C3 before C2, which brings back a P2 counterexample. N15: inherent for plain paragraphs (same
multiset, same block shapes; only reading order would tell).
