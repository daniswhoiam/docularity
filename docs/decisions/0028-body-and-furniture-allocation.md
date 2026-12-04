# 0028 — Body and furniture: how output text is allocated (decision D1)

- **Status:** accepted, version 4.8, and implemented: WP2 part two was merged on 2026-12-03
  (`fda08aa`), coded test-first against this definition. The version notes below are kept as
  they were written.
  - Version 4.8 records limits only (Q118 (b), 2026-12-03): no rule, step or decided example
    changes, so no reviewer expectation moves (§1.1). P1's guarantee is stated with the scope
    the maintainer decided (§3, P1), and each known failure outside it is a named limit
    (§8.1).
  - Version 4.7 closes two more P1 holes from the implementer's property test (§1.2), with the
    rules the implementer tried in the code: both reviewer sets stay met in full and no
    fixture moves. Neither needs a new decision.
  - Version 4.6 closes two P1 holes the implementer found, states O3 as both reviewer sets
    were met, and replaces the P3 and P3b examples that A4 had made stale (§1.3). None needs a
    new decision; the SPEC §3.6 wording (Q106) is unchanged, only the examples it cites are.
  - Version 4.5 settles three more points of A4, found by the first reviewer's check of its
    240 cases against 4.3 (§1.4), after one deliberate pass over every place an occurrence of
    a merged value can stand (§2.2, the A4 table). None needs a new decision.
  - Version 4.4 settles two points of A4 that the second reviewer found (§1.5): a copy must
    fill its cell, and an inline note anywhere in a copy's cell belongs to the copy. Both make
    the definition meet P1 and Q109 (a); neither needs a new decision.
  - Version 4.3 closes five holes found by WP2's property test, by the first reviewer's 238
    cases, and by checking which other output can hide the body's need. It also settles four
    steps that read two ways (§1.6). All of them make the definition meet P1, Q98, Q101 or
    policy §5; none needs a new decision.
  - Both paper reviewers confirmed version 4 (`fc485c7`) on their round-3 findings (Q108 (b);
    `docs/reviews/0028-paper-review-round-3.md`, confirmation section).
  - Version 4.1 applied the decisions taken since then, the inline-note fix of §1.8 and the
    reviewers' slips.
  - Version 4.2 fixes two P1 holes that writing WP2's fixtures turned up (§1.7). Both make the
    definition meet decided rules (P1, Q98), so neither needs a new decision.
  - It was coded in WP2, test-first, with the property test T-P1 (§3.6) as the check of P1.
  - The basis is Q89 (c): *body first, with an intact header, footer or footnote shielded*.
    Every rule names the decision it implements (§2.7). Every question this definition depends
    on is decided. Q106, the SPEC §3.6 wording of §3.7, was decided (b) on 2026-12-03.
  - The limits (§8) are deferred to the slice's checkpoint (Q110).
- **Date:** 2026-12-03
- **Spec:** `docs/slices/s1-remainder.md` WP2 and D1 as amended by Q89 (c); policy 0.2 §1, §2,
  §2.1, §4, §4.1, §5; SPEC §3.5 to §3.7; ADR 0022 A4 to A6, B3, B5, B6.
- **Reviews answered:** `docs/reviews/0028-paper-review-round-1.md`, `-round-2.md` and
  `-round-3.md`. Every round-3 finding is answered by number in §1 and §5.
- **Builds on:** `text_f1` 1.2.0 and projection 4 (`a5eeb24`, merged into `s1`), ADR 0006.
  "1.2.0 step (x)" means step (x) of "Choosing the reading" in the `text_f1.py` docstring.
- **Field practice:** §9; what I verified myself is marked. No other harness's code was read.

## 1. What changed

### 1.1 Limits recorded under Q118 (version 4.8)

**No rule changed, so no reviewer expectation moves.** No rule, step or decided example of
version 4.7 is touched, and every value in §4 and §6 stands.

Q118 was decided (b) on 2026-12-03: the guarantee of P1, and Q64's line that no faithful output
scores lower than with scorers 1.1.0, hold for every corpus tree in every accepted form, both
reviewers' sets, the agreed fixtures and the suite's fixed property test. Everything else the
wider search found is a named limit. Version 4.8:

- writes that scope into P1 (§3) and says that the property tests exclude exactly the limits
  of §8, by name;
- brings L10 to the scope widened under Q110, and widens L6 to paragraphs and to a second note
  of the same first line (one of the two residue families of the wider sweep);
- adds L11 (recorded so far only in the questions log) and L12 to L18: findings 11 to 14, the
  wider family around L11, the other residue family, and a shape found while checking the
  scopes (§8.1).

Each limit in §8.1 has a scope that a predicate over (tree, form) can implement, its smallest
tree, its values, and whether it can be fixed. Findings 12 and 13 have a candidate rule, noted
in their entries and not applied.

### 1.2 After the implementation of 4.6 (version 4.7)

| # | Finding | Change | Rule | Values (4.6 → 4.7) |
|---|---|---|---|---|
| 7b | Paragraph "Zinc" + ref n0; note n0 "Annual"; header "1 Annual"; footer "Annual". In the forms whose note block itself spells the header (`<sup>1</sup> Annual` with `¹` kept, or typed `1 Annual`), the footnote requirement of the shared line text "Annual" went first, took the only unlabelled block (the footer's) under preference 1, and left the footer requirement only labelled occurrences, which 4.6 forbids | **within one line text, B3 serves header and footer requirements before footnote requirements**, since a footnote requirement may take a labelled occurrence and a header or footer requirement may not. Swapping B3's preferences 1 and 2 instead breaks E26's inline-note form | B3 | `region_recall` 2/3 → **1** in all 84 forms |
| 8 | Paragraph "Zinc" + ref n0; cell "1" + ref n1 beside "Lime"; n0 "Annual"; n1 "Annual Annual". Inline (`Zinc Annual` \| cell `1 Annual Annual`): R7 (ii) releases "1" from n1's occurrence, but "1" stayed the label of n0's "Annual", which A1 also found at the cell's second word. Those labelled occurrences then covered the cell, n1's occurrence left "1" uncovered, and the body lost "1" | **a released word is an ordinary word of its block and labels no occurrence there.** The clause "unless it is still the label of another occurrence" (version 4) is dropped | A2' | `text_f1` 4/7 → **1**, `footnote_recall` 1/3 → **1** in every inline form |

**What the dropped clause was for.** Version 4 wrote it for a word that labels occurrences of
two first lines at once, where the reference side counted only one of them. R7 (i) counts every
A1 occurrence that begins at a unit's second word. So in a rendering every first line that
starts there is counted and released together, and the clause never acted. E20 ("1 a b" with
first lines "1 a" and "a b") and E25 do not depend on it and keep their values (1, –, 1). Only
R7 (ii) counts a single line, n1's; there the clause kept a label that the tree says is content
(finding 8).

**Re-checked under the new B3 order:** E26 (footer "1 Noted." and note "Noted." are different
line texts, so the order does not apply: 1, 1, 1), finding 7's form of 4.6 (1, 1, 1), and Q94
(two requirements sharing a line still need an occurrence each).

### 1.3 After the implementation of 4.5 (version 4.6)

| # | Finding | Change | Rule | Values (4.5 → 4.6) |
|---|---|---|---|---|
| 6 | A note whose text is a superscript digit (paragraph "Zinc" + ref, note "²"): its occurrence is made only of kept elements, and Q102 dropped it because the label word shares its block, so A2 found no label | Q102's "fills its block" does not count a label-shaped first word directly before an occurrence of a footnote's first line, the word A2 would make its label | A1 | rendering `Zinc¹` \| `¹ ²` and the typed-label forms: `footnote_recall` 0 → **1**, `text_f1` 0.4 to 2/3 → **1**. Written inline, such a note stays a limit (L10) |
| 7 | Header "1 Annual", footer "Annual", note "Annual": the footer requirement took the header block's labelled alternative, so the header went uncredited | **a header or footer requirement never takes an occurrence that has a label** (Q100: it belongs to its footnote); B3's preference 1 extended to every requirement | B3 | `region_recall` 1/3 → **1** |
| O3 | the implementer's reading of cuts on a kept reading | stated: a cut may use a reading that keeps an element only where the occurrence's piece keeps at least one; the other piece is read with its elements set apart. Body "Rev.¹" beside a header "Rev." is therefore not cut `Rev .` \| `1` | O3 | both reviewer sets met in full; `footer-linked-trailing-period` 14/15, 1 |
| V, W | V4 and W4 are no counterexamples under A4 (a copy in a cell is settled before B and C); V6 was none either, because B5's benefit of the doubt read the body's own reference as the lost "1" | V4 and W4 now write the copy outside any table (C3's residual count, Q84 (a)); V6 now writes the note with a typed label and no body reference. All other V and W rows re-derived under 4.6: unchanged | P3, P3b | V4: `footnote_recall` 0 → 3/4; W4: P 3/4 → 1; V6: R 3/4 → 1 |
| A4 table | the claimed-occurrence row said C3 counts it, the own-cell row that C3 does not | the row now says: counted outside table cells, not in a cell (C3 looks only outside tables) | A4 | — |

### 1.4 After the first reviewer's check of 4.3 (version 4.5)

| # | Finding | Change | Rule | Values (4.4 → 4.5) |
|---|---|---|---|---|
| 1 | A4 read cells only on the set-apart reading, so a merged value that is itself marker-shaped content (a linked number) read as nothing, and its duplicated copies stayed in the body (P1, policy §4.1 form 3) | A4 finds the cells that `v` fills **on any reading that spells `v`**, as step T reads marker words (Q58 (c)), taking the one with the fewest kept elements. The fill rule of 4.4 uses the same readings | A4 | `merged-link-value` dup-links-all-three and dup-sup-and-plain 9/10 → **1**, dup-plus-stray-link 6/7 → the reviewer's value, where only the stray link costs precision; `nested-markers`, three duplicated cases 35/36 → **1**; `merged-nested-labels`, five duplicated cases 11/12 → **1**, third-copy-stray 22/25 → 22/23 (row 3) |
| 2 | B5 did not exclude surplus copies, so read literally a copy could match a lost body word (E28's 8/9) | the body stream excludes surplus copies, stated where it is formed | B5 | E28 **8/9** as stated |
| 3 | T-i still allowed `own_v + extra_v` after A4 had used the copies: `third-copy-stray` read 22/23 or 11/12 | the allowance is `own_v + extra_v − cop_v`. A4's copies use it up, so a stray copy beyond them gets no copy slot and its tokens are extra | T-i | **22/23** |
| 4 | §1.6 omitted that items 4 and 5 of the first reviewer's earlier list also move `text_f1` | added there | §1.6 | 8/9 and 9/10 |

The pass over A4 (the table after A4 in §2.2) found four cells that version 4.4 left open,
and decided them:
- **C4** does not count occurrences in a copy's cell as held, since their tokens never enter
  `P`.
- **Step T's merged-value search** skips occurrences of `v` lying wholly inside a credited or
  held occurrence, or a label, as C3 does.
- **A label is never part of a copy;** labels have no running tokens.
- **A stray copy beyond `extra_v`** is body text. In B1 it can supply a need, as limit L9's
  damaged copies can; it is no accepted form.

### 1.5 After the second reviewer's check of A4 (version 4.4)

| # | Finding | Change | Rule | Values (4.3 → 4.4) |
|---|---|---|---|---|
| A4-1 | A4 can mark body text as the copy. Merged cell "North" over two rows above a cell "North East" equal to the header: the first two cell occurrences of "North" in output order were taken as the value's own, so the "North" inside "North East" became the surplus copy (`1-equivalence/reviewer-eq-merged-value-in-header-cell`) | A4 counts the value's own occurrences, and marks copies, only among occurrences that **fill their cell**. Notes are read as holes and markers set apart. `own^fill_v` counts the tree's cells whose whole text is `v` | R4, A4, C3 | duplicated form 5/6, 2/2 → **1, 1**; anchor-only and spans 1, 1 |
| A4-2 | The inline note beside a copy reads two ways. 4.3 neutralized a held note only "within the copy's span"; in `North Estimated values.` twice, or E25's merged `12 Estimated.` twice, the note follows a one-token value, so read literally it entered `P` | an intact occurrence anywhere in a surplus copy's **cell** belongs to the copy (Q109 (a)). Since a copy fills its cell with notes as holes, that is exactly the inline note within or directly beside it | A4, B2, B3, B4, C1, C3, C4 | 6/7 and 0.75 (literal reading) → **1** and **1, –, 1**, as E28 states |

Checked:
- **A merged value that is a proper part of another cell's text**, in the same table or in
  another table ("North" in "North East"). That cell is not filled by `v`, so it is neither
  the value's own nor a copy; it is body text.
- **Q109:** a copy `North Estimated values.` fills its cell, with the note as a hole.
- **The defective cases:** a covered cell written `North West` or `Nort` does not fill its
  cell with `v`. It is not a copy and is not absorbed, so its words are body text, extra where
  the body has no room for them. Policy §4.1 calls a different value in a covered cell an
  error.
- **E11, E15, E16, E23, E25, E28 (F3 to F5) and the Q65 cases:** their copies fill their cells,
  so the values are unchanged.

### 1.6 After WP2's property test and the first reviewer's 238 cases (version 4.3)

| # | Finding | Change | Rule | Values (4.2 → 4.3) |
|---|---|---|---|---|
| F3 | A duplicated merged copy hides the body's need in B1: paragraph "Annual Report" = footer, cell "Annual" over two rows | **One step settles the surplus copies of merged values before B** (A4): in table cells, past the value's own count there. B1, B2, B3, C3, C4 and C5 read its result | A4, B1 | 0.8, 1 → **1, 1** (E28) |
| F4 | C3 takes a merged copy out of a held footer copy ("Annual" in "Annual Report"), so C4 cannot absorb the footer | A4 looks only in table cells. C3's residual count (copies outside tables, Q84 (a)) skips occurrences inside intact header, footer and footnote occurrences | A4, C3 | 6/7, 1 → **1, 1** (E28) |
| F5 | A duplicated copy takes a B2 (b) claim the body's own unit needed (paragraph "Annual"+ref, note "Annual") | B2 never claims an occurrence inside a surplus copy | A4, B2 | 8/9 → **1, –, 1** (E28) |
| — | Same family, found by checking what else enters `C_out` (F3, point 2): a reference kept as "1" fills the slot of a title "Chapter 1" equal to the running header | B1 counts need with every element set apart; the benefit of the doubt is given in B5 only. R6 mirrors Q102 for content written as a marker-shaped element | B1, R6 | 0.8, 1, 1 → **1, 1, 1** (E29) |
| R1 | `title-claim/perfect`: (b) claims the body's spurious "Rev.¹" before the title | B2 (b) takes occurrences with fewer kept elements first | B2 | 4/5, 1, 1 → **1, 1, 1** (E29) |
| R2 | `footer-linked-trailing-period`: "Page [2](#p2)." cannot hold "Page 2" | O3 cuts a marker word at the token boundaries of the reading in which it is read; Q102 covers any occurrence made only of kept elements | O3, A1 | 7/8, 0 → **14/15, 1** |
| R3 | `body-unit-lost-typed-label`: a release hits a kept note in R7 case (i) | not fixable locally: a lone block "(1) Tax included." is both the body unit and the typed note. L5's scope is widened to cases (i) and (iii) | §8 | 1, –, 0 (policy 4/7, –, 1), a limit |
| R4, R9 | Q101 not applied to C2, nor to the copy-line exceptions of 4.2 (`cell-partial-credit`, `shared-text-in-cell`) | nothing inside a table cell credits a header or footer: whole, partial, or through a copy line. The copy-line exceptions apply only to copy lines whose line text differs from every requirement line of the text | C2, C4, B3b | partial 2/3 → **0** (`text_f1` → 8/9, first reviewer); shared text 1, 1 → **1, 0** |
| R5 | `tie-shortest-stretch`: ties ignore availability | among stretches with equal `NL`, the higher capped credit first, then the shorter, then the earlier | C2 | 1/3 → **2/3** (`text_f1` → 9/10, first reviewer) |
| R6 | `glued-note-spurious-markers`: O3 or C5 for an element glued before an occurrence | O3 decides; C5's "glued" clause covers only elements that O3 puts in the occurrence's own pieces | C5 | **7/8** (P 7/9) |
| R7 | `dup-inline-both`: does a note on the line count as "more text" for T-v? | no: holes are not text. In 4.3 the second copy is settled by A4 anyway | T-v, A4 | **1** |
| R8 | "7¹" and label shapes | stated: a marker word is neither marker-only nor plain, so it has no label shape | A2 | 18/19 as written |
| — | §2.9's B2 row | covers the title-claim shape now | §2.9 | — |

**Two consequences to note.** Neither needs a decision:

- **Copies outside tables.** A4 settles copies in table cells only, where policy §4.1's
  duplicated form writes them. A copy written elsewhere stays with C3's residual count, as Q84 (a)
  keeps it. Such a copy can still hide a need in B1, but it is no accepted form, so P1 is not
  affected.
- **A defect moves to X1.** On F3's tree, a lost paragraph is now charged to the footer: the body
  claims the footer copy, which is X1 (Q90), as for any title equal to a running header. Version
  4.2 charged the body there, but only because the surplus copy hid the need. A lost word of the
  paragraph, with the paragraph still written, is now visible (4/5); in 4.2 the copy stood in
  for it (E28).

### 1.7 After the WP2 fixtures (version 4.2)

The fixtures are those of `tests/fixtures/scorer-review/wp2/recall-reviewer/`.

| Hole | Change | Rule | Values (version 4.1 → 4.2) |
|---|---|---|---|
| Footer "1 Noted." beside a table note "Noted." (`5-paper-rounds/reviewer-r1-footer-typed-label`). A2 makes the footer's typed "1" the note's label; R7 counts body units only; A3's covers tie on criteria 1 to 3, and criterion 4 gives the block to the note | A block that one region line covers alone, and that a footnote first line covers with its label, is *two-way*. Both readings stay intact as alternatives, and B3 decides: a footnote's first line prefers an occurrence outside a two-way block; an alternative that neither claims nor credits is held as the region line | A3, B3, B4 | the rendering **0.5, 0, 1 → 1, 1, 1**; every accepted form 1, 1, 1 (E26) |
| Q98 not met when a text is written once in another region's split (`1-equivalence/reviewer-eq-split-text`, case `footer-form-once`). A3's criterion 3 covers the block with the copy line, and nothing then credits the two requirement lines | B3b: copy-line occurrences of a text credit its uncredited requirement lines, by spans, in both directions. They serve only their own text, so Q94 is kept | R2 (spans), B3b | `region_recall` **0 → 1**; the reverse split also 0 → 1 (E27) |
| Slip: V5's "before" value | `region_recall` 0 → 1, not 1/2 → 1. The only stretch, "c" against a two-token line, has distance 1/2 and earns nothing | P3 | — |
| Rules written for body blocks acting on furniture blocks (round 3, review 2's doubt) | checked rule by rule (§2.9). A2 and A3's criterion 3 are the two holes above; no further hole was found that an example shows | §2.9 | — |
| Generator shapes for T-P1 | added (§3.6) | §3.6 | — |

A scan of the 185 `text_f1` reviewer cases and the WP2 recall-reviewer cases found these two
shapes only in the two fixtures named, so no other expected value moves.

### 1.8 Since version 4 (after the reviewers' confirmation)

| Point | Change | Rule | Values |
|---|---|---|---|
| Q105 decided: the ANLS rule at token level, 0.5 | C2 is written under it alone. The other three candidates move to the alternatives (§7) | C2 | E9 half-written header 1, 2/3; "Results Annual hold Report." 1, 2/3 |
| Review 2: the closed form ignored order | the credit is capped by an order-respecting count: the most available tokens one common subsequence holds | C2 | "a b c d e" against "a b e d c", with only c, d, e available: **1/5** (was 3/5) |
| The orchestrator's inline-note cell ("12" plus reference, note "Estimated.") | Version 4 fails it: written inline, `12 Estimated.` scores 2/3, –, 1. R7 now also counts a unit whose label-shaped first word is followed directly by a reference. A merged cell counts once per covered cell. For a table-cell unit, releases happen only inside output table cells | R7, A2' | **1, –, 1** in every accepted form (E25); new limit L6 for headings and list items |
| Review 2: single letters are label-shaped | E22 and E23 use words. Elsewhere, letters stand for words that are not label-shaped; fixtures must use such words | §4 | E22, E23 1.0 |
| Review 1: `pipe-dup-md-all-four` with back-links counted | 36/38 (18/19), since `text_f1` reads the body alone, not 21/22. Q65 (b) includes the back-links (decided), so it scores 1.0 | §6, C5 | 1.0 |
| Review 2: §5's "3/5 when only one of c, d is" | wrong under its own formula. Under the decided rule the example credits 3/5 whenever three common tokens are available | §5 | 3/5 |
| Decisions Q76 (c), Q77 (a), Q78, Q79 to Q87 and Q110 | cited at their rules | §2.7, O2, §8 | — |
| The SPEC §3.6 wording | final form, four clauses, each tied to its smallest counterexample and its test | §3.7 | — |
| SPEC §3.6's second sentence, "Adding content never increases precision" (the orchestrator, after `afd0ba7`) | new property P3b: it holds for additions the body does not lack, under clauses 1, 3 and 4. Counterexamples W0 to W4; tests T-P3b and T4. §3.7 states both sentences with one list of conditions, plus a part without exceptions for plain documents and for whole blocks of tokens that no header, footer, footnote or merged-cell text contains | P3b, §3.6, §3.7 | — |
| The ANLS divisor | marked as this ADR's choice; neither the paper nor the README the orchestrator checked states it | C2, §7, §9 | — |

### 1.9 From version 3 to version 4 (confirmed by both reviewers)

R1-*n* is round 3, review 1, finding *n*; R2-*x* is round 3, review 2, item *x*. Values are
`text_f1`, `region_recall`, `footnote_recall` on the finding's own case. "Was" gives the value
under version 3, or under `59af855` for G1 and G2. The partial-credit values in this table are
those of the rule decided later (Q105).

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
| R2: scrambled header words credited through C2 | no fix within a multiset metric; recorded as limit L4 (X10) | §8 | 1, 3/4 (1, 1) |
| R2 and R1, determinacy | B1 reads intact occurrences and labels as holes. A cut word's outside piece joins stretches on its side. C2's credit needs no arbitrary choice of LCS. R6 takes no labels | B1, C2, R6 | — |
| R2: tests that need no internals | the allocation report and tests T1 to T3; a test for each property | §2.8, §3.6 | — |
| R2, round-2 finding 6 | worked under the decided rule | §7 | 1, 2/3 |
| Decision Q65 (b) | allowance `3n`; elements in absorbed copies, and the back-links of freed references, are free | R5, C5 | `pipe-dup-md-all-four` **1.0** |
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
  - Every region carrying a text splits the text's token sequence into its paragraphs. A line's
    or copy line's *span* is the interval of the text's token positions it holds (B3b uses
    spans).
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
  - `own_v` = the non-overlapping occurrences of `v` inside single units;
  - `own^fill_v` = the table cells of the tree whose whole text, read as tokens, is `v`
    (version 4.4, A4). A cell such as "North East" holds "North" but is not filled by it;
  - `own^out_v` = the occurrences of `v` that `own_v` counts in units that are not table cells
    (C3).
- **R5 Allowance** `A = 3n`, where `n` is the number of footnotes (Q65 (b): the allowance is not
  raised; markers inside surplus copies (A4) and copies absorbed in C3 are free instead, C5).
- **R6 The body's own count `b_λ`.** Run A1 and A3 on every body unit's tokens: plain tokens,
  which may be cut anywhere, with nothing kept or set apart. Count the occurrences of `λ` left
  standing. **No labels on the reference side:** a unit's first word is content, as the tree
  says (round 3, R2 P1-B).

  **The reference side of Q102** (version 4.3). Sometimes every token of an occurrence comes from
  content that the tree writes as a marker-shaped element (a link or superscript whose text has
  marker shape, such as `[2](#s2)`). Such an occurrence counts only if it fills its unit, since
  the output side cannot form it otherwise (A1, Q102). Without this, B1's set-apart count (below)
  would let B2 (b) claim a page footer "2" for a body link "see section [2](#s2)" (E29).
- **R7 Label-shaped body text `ℓ_{λ,w}`** (round 3, R1-6, R2 P1-B, G1, G2; the inline form,
  §1.8). Here `λ` is a footnote first-line text and `w` a *label shape*. A *label-shaped first
  word* is a unit's first word whose text has a label shape in A2's grammar, punctuation included
  (Q96, Q97); `w` is then that text. `ℓ_{λ,w}` counts the body units in which one of these holds:
  - **(i)** the first word is label-shaped, and an A1 occurrence of `λ` (before A3) begins at
    the unit's second word;
  - **(ii)** the first word is label-shaped and is directly followed, glued or after whitespace,
    by a footnote reference whose note's first line is `λ`. Only the first such reference
    counts. Written inline at that reference (policy §2), the note's text follows `w` directly;
  - **(iii)** the unit's first inline is a footnote reference followed by whitespace, and an A1
    occurrence of `λ` begins at the unit's first token; `w` is then *marker-only*.

  A unit counts once; a merged cell counts once for each cell it covers, since every copy of the
  duplicated form may carry the same label-shaped word (policy §4.1, Q109). `ℓ^cell_{λ,w}` counts
  the units that are table cells, and `ℓ^other_{λ,w}` the rest.

  In S1, case (iii) never occurs: the generator places a reference only directly after a
  non-space character (`footnotes.py`, `unit_anchors`; `mixed_long.py`, `cell_anchors`). Case
  (ii) is common: a cell holding a short number and a reference, which `cell_anchors` produces.

**Output** (projection 4, normalized per policy 0.2):

- **O1 Blocks.** A block is a maximal stretch of text not interrupted by the start or end of an
  element in `html_dom._BLOCK`, except `br` (whitespace, policy §4). Back-links of Markdown
  footnotes stand in a block of their own. Output order: blocks, then position.
- **O2 Words.**
  - A *marker word* holds marker-shaped elements; its readings are those Q58 (c) allows.
  - A run of more than three Unicode superscript digits is cut into pieces of at most three
    digits, as projection 4 cuts it today. Each piece is an element that may be set apart, and
    each counts toward the marker allowance. A run whose reading matches content is still read
    as content (Q76 (c)).
  - Its *set-apart reading* sets every element apart.
  - A *marker-only word* has nothing outside its elements.
  - A reading gives running tokens and elements set apart; an element *kept* is read as content.
- **O3 Pieces** (round 3, R1-1, R2 P1-A; version 4.3). A word may be cut at a token boundary:
  - a plain word at any boundary of its tokens, as in 1.2.0;
  - a marker word at any boundary of its set-apart reading; or at a boundary of a reading that
    keeps elements, but only where the occurrence's piece keeps at least one element. The
    other piece is then read with its elements set apart (version 4.6, the implementer's
    reading, met by both reviewer sets). So body "Rev.¹" beside a header "Rev." is never cut
    `Rev .` | `1`: that cut keeps no element on the occurrence's side. The header occurrence
    is the whole word on the set-apart reading.

  The second point changes in 4.3. Version 4.2 cut only on the set-apart reading, so
  "Page [2](#p2)." could never hold "Page 2"; policy §5 makes it the same text as "Page 2."
  (first reviewer, R2).

  Each element belongs to the token directly before it in its word, or to the word's first token
  if none precedes it. The parts of a cut word are its *pieces*; an uncut word is one piece. A
  piece keeps the reading of the occurrence that cut it. Words are cut only where an occurrence
  begins or ends.

### 2.2 Step A: identify

- **A1 Occurrences** (1.2.0's repeated-text matching, per block). For each line text `λ`, an
  occurrence is a run of consecutive pieces whose running tokens, on one reading, are exactly
  `λ`.
  - A plain token matches one token.
  - An uncut marker word stands for a whole stretch that one of its readings spells.
  - Cut pieces use the reading of the occurrence that cuts them (O3).
  - An occurrence contains every piece that any of its elements reaches into.

  Occurrences are found left to right from the first token where one begins. Among candidates,
  take the one that ends first, then the one that uses the fewest pieces holding an element, then
  the one that sets apart the fewest elements, then the one that keeps earlier elements. The
  reading so chosen is the occurrence's *tentative reading*.

  **Q102:** an occurrence all of whose tokens come from kept elements (a marker-shaped occurrence
  of a one-token header or footer such as "1") counts only if it fills its block. "Fills"
  does not count a label-shaped first word directly before an occurrence of a footnote's first
  line, the word A2 would make its label (version 4.6, finding 6): a note whose text is "²",
  written `¹ ²` or `1 ²`, is found. Since 4.3 this
  holds for kept elements of any word, not only of marker-only words. A cut can now take "1" out
  of "c.¹" on the kept reading, and without the wider rule a body reference could stand in for a
  page footer "1".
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

  A marker word that holds plain text beside its elements, such as "7¹", is neither marker-only
  nor plain, so it has no label shape. It is not read as "71" (first reviewer, R8).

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
  and label shape `w`, labelled occurrences of `λ` whose label matches `w` lose that label. A
  typed label matches when its text is `w`; a marker-only label matches "marker-only". Two passes
  decide which:
  1. the first `ℓ^cell_{λ,w}` such occurrences, in output order, that lie inside an output table
     cell;
  2. then the first `ℓ^other_{λ,w}` of those left, anywhere.

  A released word is an ordinary word of its block and labels no occurrence there (version 4.7,
  finding 8; version 4 kept it as the label of any other occurrence). The reasoning: where the
  tree says that very word stands before that very line, or before that note's reference, in the
  body, the word is content. Restricting cell releases to
  table cells keeps a note written separately with a typed label from being released, even when
  its label happens to equal a cell's number (E25).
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
  - **Two-way blocks** (after the WP2 fixtures; P1). A furniture block may be covered in two
    ways at once:
    - by one occurrence of a header/footer line text `λ_r` alone; and
    - by one occurrence of a footnote first-line text `λ_f ≠ λ_r`, together with its label (the
      block's first word).

    Such a block is *two-way*, and the criteria above do not choose between the two readings.
    Both occurrences stay intact as *alternatives*. The first to be claimed (B2) or credited
    (B3) takes the block, and the other is dropped; B4 settles a block that neither takes.
    Example: footer "1 Noted." beside a note "Noted.", where A2 makes the typed "1" a label
    (E26). The same holds when the region line begins with a marker-shaped content link, such as
    "[1](#p1) Noted.". Other occurrences that overlap either alternative are dropped as usual.
  - Otherwise, occurrences are taken in order `O_F`, left to right within a line text. One that
    overlaps an occurrence already taken is dropped.

  The occurrences left are **intact**. Dropped ones are no longer occurrences.
- **A4 Surplus merged copies** (version 4.3; policy §4.1, Q65 (b), Q83 (a), Q109 (a); WP2's
  property test, F3 to F5). The surplus copies of a duplicated merged value are settled here,
  once, and every later step reads this one result.
  1. For each merged value `v`, in R4 order, find the output table cells that **`v` fills**:
     on some reading of the cell's marker words, its running tokens are exactly `v` (version
     4.4, second reviewer; any reading since 4.5, first reviewer). The readings are those step
     T allows (Q58 (c)). If several spell `v`, the copy takes the one with the fewest kept
     elements, then 1.2.0's reading order. A value that is itself a linked number, such as
     `[12](#t12)`, fills its copy cells on the reading that keeps the link. An intact
     occurrence of a footnote-only line text in the cell is read both ways: as a hole (an
     inline note written in the copy, Q109) and as text (a copy that is itself a note's text,
     F5). A label in the cell has no running tokens, so it is never part of `v` (version 4.5).
     A cell that also holds other words, such as "North East" for `v` = "North", is not filled
     by `v`: its words are body text. Earlier values' cells are masked.
  2. In output order, the first `own^fill_v` such cells are the value's own. The next, up to
     `extra_v`, hold its **surplus copies**.
  3. **A surplus copy is sanctioned non-body output.**
     - Its pieces are not outside words (B1).
     - An intact occurrence anywhere in its cell is part of the copy (version 4.4; Q109 (a)).
       Because the copy fills its cell with notes read as holes, this is the inline note
       within the copy or directly beside it, or a header word inside the copy (E11). Such an
       occurrence is never claimed (B2). It credits only a footnote requirement, and only
       when that requirement has no other occurrence (B3).
     - Held, such an occurrence is neutral with the copy (B4).
     - The copy's running tokens never enter `P`; they are neutral.
     - Its elements, and the back-link of each freed reference, are free (C5, Q65 (b)).

  **Where an occurrence of a merged value `v` can stand, and what each step does with it**
  (version 4.5; one pass over all of them):

  | Where | A4 | B1 | B2 | B3 | B5, T | C3 | C4 | C5 |
  |---|---|---|---|---|---|---|---|---|
  | a cell `v` fills, among the first `own^fill_v` | the value's own | outside word (an intact occurrence in it is a hole) | an occurrence in it may be claimed | may credit a note; never a header (Q101) | body stream; counts toward `own_v` | not counted (a cell) | a held line in it is counted as held | elements counted |
  | a cell `v` fills, among the next `extra_v` | **surplus copy** | hole | never claimed | credits a note written nowhere else; never a header | not in the body stream; uses one unit of the allowance (T-i) | not counted | an occurrence in it is not counted as held; its tokens never enter `P` | elements free, with their back-links (Q65 (b)) |
  | a cell `v` fills, beyond `own^fill_v + extra_v` (a stray copy) | body text | outside word (can supply a need, like L9) | may be claimed | as any cell | body stream; no copy slot left, so its excess is extra | not counted | as any cell | counted |
  | a cell that holds `v` among other words ("North East") | body text | outside word | may be claimed | as any cell | body stream; counts toward `own_v` | not counted | as any cell | counted |
  | outside any table, in body text | — | outside word | may be claimed | — | body stream; counts toward `own_v` or the allowance | residual count (Q84 (a)) | — | counted |
  | inside a credited header, footer or footnote occurrence | — | hole | — | the occurrence is credited | hole; skipped by the merged-value search | skipped (F4) | — | free (Q95) |
  | inside a held one, outside a copy's cell | — | hole | — | — | not in the body stream; skipped by the merged-value search | skipped | the held line is absorbed whole | free |
  | inside a claimed one | — | hole in B1, body after the claim | the occurrence is claimed | — | body stream | counted when outside table cells; in a cell not counted, since C3 looks only outside tables (the own-cell row) | — | counted |
  | inside a label | — | not an outside word | — | — | not text; skipped | not counted | — | free |
  | inside an inline note written in a copy's cell | the note is a hole for the fill | hole | never claimed | credits the note only if written nowhere else | not in the body stream | skipped | — | free |

  A4 looks only at whole table cells, where the duplicated form writes its copies. A value's word
  inside a header or footer line, or inside a body paragraph, is never a copy (F4). Copies
  written outside any table are left to C3's residual count (Q84 (a)). Because A4 counts by
  table cells and the reference's own count there, it needs nothing from B or C, and no step
  counts a copy twice.

### 2.3 Step B: the body first, under the shield

- **B1 What the body needs.** *Outside words* are the pieces in no intact occurrence, no label and
  no surplus copy (A4).
  - Step T reads them alone. In this read, every intact occurrence, every label and every
    surplus copy is a *hole*: it is skipped and its neighbours are adjacent, in the merged-value
    searches too (round 3, determinacy).
  - **`C_out` is the running tokens of that read with every element set apart** (version 4.3).
    The benefit of the doubt (1.2.0 keeps an element as content where a body slot is free) is
    given in B5 only, after the claims. In B1 a slot looks free when the body's own text that
    fills it is an intact occurrence, and so a hole: a reference read as "1" would fill the slot
    of a title "Chapter 1" equal to the running header, and B2 would then not claim the title
    (E29).
  - `need[t] = max(0, B[t] − C_out[t])`.

  **What may enter `C_out`.** Only the body's text and output that matches nothing:
  - Surplus merged copies are taken out (A4).
  - Labels are not outside words.
  - Elements give no tokens here.
  - Held inline notes are holes.

  What remains are non-intact pieces of header, footer and footnote copies, for example a copy
  with an inserted word. Their words count as supply, and can hide a need in a defective output
  (limit L9).
- **B2 Claims** (Q89 (c), Q90). For each line text `λ` in order `O_F`, go through its intact
  occurrences **without a label**, in this order:
  1. fewer kept elements first (version 4.3, first reviewer R1), so the body's own text is
     claimed under (b) before a spurious occurrence that a kept reference makes, which (a) then
     claims;
  2. outside a furniture block first;
  3. inside an output table cell first;
  4. earlier.

  **An occurrence with a label belongs to its footnote and is never claimed** (Q100). **Nor is
  an occurrence in a surplus copy's cell** (A4, F5): the copy is not the body's. The body *claims*
  an occurrence `o` when **it needs all of it**, tested in this order (round 3, R1-2):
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
- **B3 Credit.** Go through requirements in order `O_F`, then in requirement order; within one
  line text, header and footer requirements come before footnote requirements (version 4.7,
  finding 7b), since a footnote requirement may take a labelled occurrence and a header or
  footer requirement may not. Each takes one intact, unclaimed, uncredited occurrence of its
  line text, preferring:
  1. for a footnote's first line, one that is not an alternative in a two-way block (A3), so
     that a header or footer copy is not read as the note while the note stands elsewhere, and
     not in a surplus copy's cell (A4: such an occurrence credits only a note written nowhere
     else);
  2. for a footnote's first line, one that is labelled;
  3. one in a furniture block;
  4. one not inside a table cell;
  5. one with the fewest kept elements;
  6. the earlier one.

  **A header or footer requirement never takes an occurrence that has a label** (Q100: a
  labelled occurrence belongs to its footnote; version 4.6, finding 7). Preference 1's care
  for two-way blocks thus holds for every requirement: a footer "Annual" cannot take the
  labelled alternative of a header block "1 Annual" and leave the header uncredited.

  **Nothing inside an output table cell credits a header/footer requirement** (Q101): not a
  whole occurrence here, not a copy line in B3b, and not a stretch in C2 (version 4.3, first
  reviewer R4 and R9). Such an occurrence can still be claimed (B2), held, and absorbed (C3,
  C4). Footnote requirements are not affected, since a note may be written inline in a cell.

  Q101 is accepted on a condition: every header and footer of the corpus is plain paragraphs, as
  the S1 generator writes no tables in regions. A corpus whose headers or footers contain tables
  reopens the rule.

  A requirement left without an occurrence here goes to B3b.
- **B3b Credit across splits** (Q98: one required text, however its paragraphs are split; after
  the WP2 fixtures). Go through header/footer texts `T` in requirement order. While `T` has a
  requirement line still uncredited:
  - A token position of `T` is *covered* when it lies in the span of a requirement line of `T`
    already credited.
  - Take the occurrences of `T`'s *distinct copy lines* that are intact, unclaimed and
    uncredited, in output order. A distinct copy line is one whose line text differs from every
    requirement line of `T`. Prefer occurrences in a furniture block, and never use one inside
    a table cell (Q101). Take each occurrence whose span holds an uncovered position, and mark
    its span covered. A copy line equal to a requirement line is that line's own text, already
    tried in B3 (first reviewer R9).
  - A requirement line whose whole span is now covered is credited, and so are the occurrences
    that cover it. Occurrences that complete no requirement line are left as they were.
  - Copy-line occurrences serve only their own text `T`. Two different texts that share a line
    still need an occurrence each (Q94).

  This handles both directions:
  - **Requirement lines written as one copy line:** one occurrence credits all of them.
  - **One requirement line written as several copy lines:** their occurrences together credit
    it (E27).

  A requirement left without credit here is *uncredited*.
- **B4 Held.** Intact occurrences that are neither claimed nor credited are *held*. They keep
  their tentative reading and stay out of the body. A held occurrence in a surplus copy's cell is
  neutral with the copy (A4); its tokens never enter `P`. In a two-way block where neither
  alternative was taken, the region-line alternative is held and the footnote alternative is
  dropped. Its
  first word is then content of the region line, not a label. The reason: a held header or
  footer copy is neutral (C4, P4), while a held note copy costs precision (Q93).
- **B5 The body stream** is every piece that lies in no credited or held occurrence, in no
  surplus copy's cell (A4; version 4.5) and is not a label. Step T reads it once more, from
  scratch. The *final readings* are this reading plus the
  tentative readings of credited and held occurrences. `C` is the body stream's running tokens.

### 2.4 Step T: how the body stream is read

These are 1.2.0 steps (a) to (e), with only these changes:

- **T-i** The repeatable texts are the merged values (R4), with own count `own_v` and allowance
  `own_v + extra_v − cop_v`, where `cop_v` is A4's number of surplus copies: they have used
  their share of the allowance (version 4.5). A stray copy beyond them gets no copy slot. The
  reference of step (b) is the body words.
- **T-ii** Every occurrence search of step T (in B5) and of C3 skips these, and the tokens on
  either side become adjacent ("a [note] b" holds "a b"):
  - credited occurrences;
  - labels;
  - held occurrences of footnote-only line texts (Q109 (a), round 3, review 2).

  Held occurrences of other line texts stay visible to these searches as decided tokens (round
  2, review 2, finding 4; E16). An occurrence of a merged value lying wholly inside a credited
  or held occurrence, or a label, is not counted by the merged-value search, as in C3 (version
  4.5). A piece cut by an occurrence still counts as itself for step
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
  Holes (credited and held occurrences, labels, surplus copies) are not text, so a released "3"
  followed on its line only by a held inline note is no typed label (first reviewer R7).

### 2.5 Step C: the tally

- **C1** `matched = Σ_t min(C[t], B[t])`. The pool `P` is `C − matched` (per token) plus the
  running tokens of held occurrences, except those in a surplus copy's cell (A4).
- **C3 Merged copies outside tables** (Q83 (a), Q84 (a); version 4.3). The copies in table
  cells were settled in A4 and never entered `P`. C3 counts what is left: copies written outside
  any table, which Q84 (a) keeps absorbable. Go through the values in R4 order.
  1. `occ^res_v` is the number of occurrences of `v` outside table cells, on the final readings
     (T-ii), in output order, with earlier values' absorbed positions masked. An occurrence
     lying wholly inside a credited or held header, footer or footnote occurrence is not
     counted: it is that line's text, and C4 or Q93 decides it (F4). Inside a claimed
     occurrence it counts, since that text is the body's.
  2. `surplus_v = min(extra_v − cop_v, max(0, occ^res_v − own^out_v))`, where `cop_v`
     is A4's number of surplus copies.
  3. `copies_v = min(surplus_v, min over t of ⌊P[t]/v[t]⌋)`.
  4. `P −= copies_v·v`. These tokens are neutral.

  Q109 (a) is applied in A4: a held inline note in a surplus copy's cell is neutral with it.
  Anywhere else, a note text written again stays in `P` (Q93).
- **C4 Repeated header and footer lines.** Go through each region line text `λ` in order `O_F`.
  - Correction term: `K_λ = max(0, b_λ − claimed_λ − o_λ)` if `need[t] = 0` for every token `t`
    of `λ` after B2 (round 3, R1-3, R2 P2-1). Otherwise `K_λ = 0`.
  - `o_λ` counts the whole occurrences of `λ` in the final body stream (B5). They are taken
    inside blocks, on the final readings, with holes as in T-ii. Occurrences that lie inside an
    occurrence of `λ` claimed under (b) are left out (round 3, R2 P1-C).
  - `s_λ = max(0, held_λ − K_λ)`, where `held_λ` does not count occurrences in a surplus copy's
    cell (A4), whose tokens never enter `P` (version 4.5).
  - `c_λ = min(s_λ, min over t of ⌊P[t]/λ[t]⌋)`.
  - `P −= c_λ·λ`. These tokens are neutral.

  The correction keeps a held copy that is really the body's own text from passing as a header
  copy when stray tokens stood in for that text (round 1, review 1, D1). It applies only when the
  body lacks none of the text's tokens, so a damaged body text is not charged twice. Held copies
  of footnote-only line texts stay in `P` (Q93), except in a surplus copy's cell (A4, Q109 (a)).

  **A held occurrence of a distinct copy line (B3b) of a text `T` that still has an
  uncredited requirement line is not a repetition**, so C4 leaves it in `P` for C2 (Q98,
  version 4.2). It is the text's own writing in another split. This exception never applies
  inside a table cell (Q101), nor to a copy line equal to a requirement line, which is that
  line's own text (version 4.3, first reviewer R9).
- **C2 Partial credit** (Q99: the best single stretch; Q105: the ANLS rule at token level,
  threshold 0.5). Go through each uncredited requirement, in order `O_F`, then in requirement
  order.
  - **Stretch.** A *stretch* is a run of consecutive tokens on the final readings, inside one
    block. It is made of pieces that lie in no intact occurrence (credited, held or claimed) and
    are no label, and it does not cross such a piece. The outside piece of a cut word belongs to
    the stretches on its side (round 3, determinacy).

    One exception (Q98, version 4.2): for a requirement line of a text `T`, held occurrences of
    `T`'s distinct copy lines (B3b) are stretch material, not barriers. They are the same text in
    another split (E27).

    **Q101 for partial credit** (version 4.3, first reviewer R4): a stretch inside a table cell
    never credits a header/footer requirement. A damaged header in a cell must not earn more
    than a whole one, which earns nothing (B3).
  - **Distance.** `lev(s, λ)` is the token-level Levenshtein distance: the least number of token
    insertions, deletions and substitutions, each costing 1, that turn the stretch `s` into the
    line `λ`. Tokens are compared after normalization, as everywhere in `text_f1`. The
    normalized distance is `NL(s, λ) = lev(s, λ)/max(|s|, |λ|)`, divided by the longer of the
    two lengths. The divisor is this ADR's choice: neither the paper nor the implementation
    README the orchestrator checked states one (§9).
  - **Best stretch.** The *best stretch* has the lowest `NL`. Among stretches with the same
    `NL`, the one with the higher capped weight wins (below), then the shorter, then the one
    whose first token comes first in output order (version 4.3, first reviewer R5). Only
    stretches with `|s| < 2|λ|` can reach `NL < 0.5`.
  - **Threshold.** If the best stretch has `NL < 0.5`, the requirement is credited. Otherwise it
    gets nothing.
  - **Available tokens.** A position of `s` holding token type `t` is *available* if it is among
    the first `P[t]` positions of type `t` in `s`, counted left to right. `c` is the largest
    number of available positions that one common subsequence of `s` and `λ` holds, which
    respects order (round 3, review 2). The tokens that leave `P` are those of the common
    subsequence that reaches `c` with its available positions earliest in `s`, compared
    position by position.
  - **Credit.** The credit is the similarity itself, capped by what is still available. The
    requirement's weight, in tokens of its recall, is `min(c, (1 − NL)·|λ|)`; its share is
    `min(c/|λ|, 1 − NL)`.
  - **The stretch's tokens in `text_f1`.**
    - *When credited:* the `c` tokens leave `P` and are neutral, even when the weight is lower
      (a padded stretch). The stretch's other tokens (substitutions, insertions, positions not
      available) stay where C1, C3 and C4 left them: matched if the body used them, otherwise
      extra.
    - *When not credited:* nothing leaves `P`, and the stretch's tokens that are in `P` count as
      extra (X7).
- **C5 Markers** (Q95, Q65 (b)). Elements are counted as follows.
  - An element set apart in a piece of the body stream counts.
  - These are free:
    - an element in a piece of a surplus copy (A4) or of a copy absorbed in C3 (Q65 (b));
    - the back-link of each reference so freed. Back-links are counted by number: as many as
      there are elements freed in such copies are free (Q65 (b), which includes them);
    - an element in a piece of a credited or held occurrence (Q95);
    - every label.
  - "In a piece of" an occurrence or copy means: in one of its pieces, as O3 assigns elements.
    O3 gives an element to the token before it in its word, or to the word's first token. So an
    element glued at the start of the occurrence's first word, or after its last token, is
    inside it. An element glued after a body token and before the occurrence's first token, as
    in `text.¹Tax`, belongs to the body's piece and is counted (version 4.3, first reviewer R6:
    7/8). A marker-only word standing apart beside an occurrence is not inside it, unless it is
    its label.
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

### 2.7 Decisions at the rules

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
| R2, copy lines; B3b, credit across splits | Q98 (c), the reading of "distinct": one required text, however split |
| A3 two-way blocks, B3 preference 1, B4 | P1 (policy §2.1, SPEC §3.6), with Q96 (b) and Q100 unchanged |
| C2 | Q99: the best single stretch, zero below a threshold |
| B2, labelled | Q100 "never" |
| B3, cells | Q101 "no", with the corpus condition |
| A1, marker-only occurrences | Q102 |
| (none: no structure hint) | Q103: X2 is a known limit |
| C2, the rule | Q105: ANLS at token level, `NL < 0.5`, credit `1 − NL` |
| R5, C5 | Q65 (b): markers in absorbed copies free, with the back-links of freed references |
| T-ii, A4 | Q109 (a) |
| A4 (surplus copies settled once, in table cells), C3 (residual), B1 (set-apart count), R6 (reference side of Q102), B2 order, O3 cuts | P1 (policy §2.1, §4.1), Q83 (a), Q84 (a), Q102, policy §5 (version 4.3) |
| B3, B3b, C2, C4: nothing in a table cell credits a header or footer | Q101, applied to every step that credits (version 4.3) |
| Readings of marker words (O2, A1, T) | Q58 (c) |
| O2, Unicode superscript runs | Q76 (c): cut into pieces of at most three digits |
| C3, whole copies only | Q83 (a), settled through Q89 (c) |
| A2, a label is never content | Q85 (b), settled through Q96 and Q100 |
| R1, R6, R7, units | Q87 (a), settled by this ADR |
| A2, brackets around an inline note are body text (E7, E25) | Q79 (a), kept for slice 1 and reviewed against the slice-1 run |
| C3, `occ_v` counts any block | Q84 (a), kept for slice 1, as above |
| T, 1.2.0 step (d) unchanged | Q86 (a), kept for slice 1, as above |
| (none) | Q80 (a) and Q81 (a) (heading and cell metrics), kept for slice 1; Q77 (a) (table metrics); Q78 and Q82 deferred. None changes a rule here |
| §8, the limits | Q110: deferred to the slice's checkpoint |

No parameter is left open in the definition. The SPEC §3.6 wording (§3.7) is Q106, the
maintainer's next.

### 2.8 What the scorer reports, for the tests

Besides the metrics, the scorer returns an *allocation report*. It is deterministic and
identical for identical outputs. It holds:

- each output piece's role: outside or body stream, claimed under (a) or (b), credited (with the
  requirement), held, label, released label, absorbed (C3, C4 or Q109), C2-credited, or extra;
- each requirement's credit: whole, partial with its stretch and weight, or none;
- the counted and free elements;
- per token type: `matched`, `extra`, `neutral` and `credited`.

The tests of §3.6 read it. It reports the scorer's own decisions, not hidden state.

### 2.9 Which rules act on furniture blocks (version 4.2)

The output does not say which blocks are headers, footers or notes. Every rule that names "a
block" therefore acts on all of them. Below, each rule that names a block or a unit is checked
for whether it was meant for furniture blocks too, and what a furniture block does differently.

| Rule | Names | Meant for | What a furniture block does differently | Found |
|---|---|---|---|---|
| R1, R6 | unit | body units only, by design: `B` and `b_λ` are body counts | region paragraphs are lines (R2), not units | — |
| R7 | unit | body units only | a region line can start with a label-shaped word too. A count cannot help there, because regions repeat freely in an output (P4) and a tree count cannot say how many to release | **hole 1**, fixed by A3's two-way blocks instead |
| O1, O3 | block, word | all blocks | nothing | — |
| A1 | block | all blocks, all line texts | nothing | — |
| Q102 | block | footer and header blocks ("1" filling its block) | it is the case it was written for | — |
| A2 | first word of a block | note blocks, and body blocks through R7 | a region line "w + note line" gives its first word to the note | **hole 1** |
| A2' | anywhere | labels from R7's counts | none: R7 counts no region lines | — |
| A3 covers | block | furniture blocks: a cover exists only where line texts fill the block | criterion 3 assumed one split per text. A copy line beats the requirement lines it contains | **hole 2**, fixed in B3b (A3 is left as it is) |
| A3, `O_F` | block | blocks that no set of line texts fills (body blocks) | — | — |
| B1 | outside words | the body's text outside intact occurrences | the body's own text equal to a line is an intact occurrence, so a hole in B1. A surplus merged copy or a kept reference could then fill its slots and hide the need that B2 tests | F3 and the kept-reference shape fixed (4.3): surplus copies are settled in A4, and B1 sets every element apart |
| B2 | furniture block, table cell | body first: claims prefer the body's own text | a body block wholly equal to a header line is a furniture block (E5, title = header); B2 (b) still claims it. **Two more shapes (4.3):** a body word plus a kept reference can spell the same line in a body block (title-claim, `Rev.¹`), so (b) now takes occurrences with fewer kept elements first; and a duplicated merged copy can look like the body's own occurrence, so (b) never claims inside a surplus copy (A4) | R1, F5 fixed (4.3) |
| B3 | furniture block, table cell | crediting prefers furniture blocks; cells never credit regions (Q101) | — | — |
| B5, step T, C2 | block | every piece outside credited and held occurrences, in any block | a furniture block's extra words join the body stream and its stretches | — |
| A4, C3 | table cells; all other blocks | surplus copies of merged values | a header, footer or footnote line can hold a merged value's word; such a word is the line's, not a copy. A4 looks only in table cells, and C3's residual count skips occurrences inside intact furniture occurrences | F4 fixed (4.3) |
| C4, `o_λ` | inside blocks | the body stream | — | — |
| C5 | piece | all | elements in credited and held occurrences are free (Q95) | — |

In version 4.2 these were the only places found where a rule written for body or note blocks
changes a furniture block's reading (E26, E27). Version 4.3 adds the other direction: non-body
output read as the body's in a step written for body text. That covers surplus merged copies in
B1, B2 and C3 (F3 to F5), kept references in B1, and the claim order of B2 (R1). All are fixed
and shown in E28 and E29. One further
shape follows from A2 and is covered by the same two-way rule without a separate example in the
fixtures: a region line that begins with a marker-shaped content link, as in
"[1](#p1) Noted.".

## 3. Properties, and how WP2 tests them

The maintainer asked for P1 and P2 and accepted that P3 fails in constructed cases (Q89).

### P1. A tree's own rendering, in every accepted form, scores 1.0 on every applicable metric

**Scope of the guarantee (Q118 (b), 2026-12-03).** P1 is guaranteed for every corpus tree in
every accepted form, for both reviewers' sets, for the agreed fixtures and for the suite's fixed
property test. Beyond that scope it is not guaranteed. The trees and forms known to fail it are
the limits L1, L6, L7 and L10 to L18 (§8; scopes in §8.1).

- The property tests exclude exactly these limits, by name: T-P1, and the two older tests that
  score a tree's reference rendering. Each limit is excluded through a predicate that implements
  the scope stated for it, and nothing wider. A failure outside them is a new finding.
- Q64's line, that no faithful output scores lower than with scorers 1.1.0, is guaranteed with
  the same scope.

**Holds, except limits L1, L6, L7 and L10 to L18 (§8).**

- The S1 generator cannot produce L1.
- L6 needs a paragraph, heading or list item that begins with one label-shaped word and a
  reference, and a note typed with a label of the same text (§8.1).
- L7 needs a note whose text is body words with the note's own output number among them.
- L10 to L18 are listed in §8.1. The corpus run of Q118 (200 trees, 50,400 tree-and-form pairs)
  scores 1.0 throughout with no limit needed.

The rendering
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
   - **Labels.** A body unit's first word is written verbatim. A2 can take it as a label in three
     cases, and R7 counts each of them for the same `(λ, w)`:
     - it stands before the line's text in the unit (i);
     - it stands before a reference whose note is written inline (ii, E25), once per merged copy;
     - it is a reference standing alone (iii).

     A2' then releases a label of that shape. For a typed `w` the release hits exactly those
     occurrences: a cell unit's releases are confined to table cells, and the forms write typed
     labels nowhere else except in L6's shape. For a marker-only `w` it may hit a table note's
     label instead, which swaps one marker-only word for another.
   - **A3.** It therefore sees label-free body blocks, as R6 sees label-free units, and treats
     them alike. A cover on the tree reading has no filler (glued references belong to a piece)
     and keeps nothing, and elsewhere both sides use `O_F`.
   - **Spurious occurrences.** Other readings can only add *spurious* occurrences (a kept
     reference spelling "Rev . 1"). On the tree reading these hold body tokens only. If one wins
     an overlap against a body occurrence, that occurrence's pieces become outside words.
   - **Furniture blocks.** In a furniture block, the tree cover (the line and its label) has no
     filler and the fewest kept elements, so it stands.
2. **The body gets `B`** (restated in version 4.3; version 4.2's "outside words give body
   tokens only" was false). In every accepted form, the outside words of B1 are of four kinds:
   - the body's text outside its own occurrences of line texts;
   - set-apart references and back-links, which give no tokens, since B1 sets every element
     apart;
   - released labels, which are body text by R7;
   - surplus copies of merged values, which A4 has already taken out.

   So `C_out` is exactly `B` less the tokens of the body's own line-text occurrences, and
   `need` is exactly those tokens.
   - Each of the body's own occurrences is intact and needed in full, so B2 (b) claims it. R6
     counted it (step 1). With fewer kept elements first, no spurious occurrence takes its claim
     (R1). It is not inside a surplus copy, so no copy takes its claim either (F5).
   - A spurious occurrence holds body tokens that nothing outside supplies, so B2 (a) claims it
     on the tree reading.
   - Where B2 claims a furniture copy of the same line instead, the body's own occurrence stays
     and is credited or held in its place, with the same tokens.
   - So `matched = |B|`, and `need` is 0 after B2. B5 then rereads the body stream: every body
     slot is filled, so no reference is kept as content, while content written as a
     marker-shaped element fills its own slot.
3. **Every requirement is credited.** By (ii), each line text has at least `d_λ` copies in
   furniture blocks. Each claim of a copy leaves a body occurrence of the same line in its place.
   Two things that version 4.1 missed (version 4.2):
   - A region block can be two-way when its line is a label-shaped word plus a note's first
     line. B3 lets the note take an occurrence outside a two-way block first, and B4 holds any
     untaken alternative as the region line (E26).
   - A text that one region splits differently from another is credited across splits by B3b
     (E27). In the rendering every region is written in its own split, so B3 already credits the
     first region's lines, and B3b only matters for the forms that write one split.
4. **Nothing is extra.** `P` holds only held occurrences: the copies `S`, or body occurrences
   swapped in step 2.
   - Since `need` is 0, C4's correction applies, and `b_λ ≤ claimed_λ + o_λ`. Each body
     occurrence of `λ` is claimed under (b), or replaced by a claimed copy, or knocked out by a
     spurious occurrence. In the last case the spurious occurrence's claim puts its pieces into
     the body stream, read on the tree reading, where `λ` is contiguous and `o_λ` counts it (round
     3, R2 P1-C).
   - So `s_λ = held`, and C3 and C4 empty `P`.
   - Surplus merged copies never enter `P` (A4). C3's residual count finds no copy in the
     accepted forms. It skips a merged value's word inside a held header copy, so C4 still
     absorbs that copy whole (F4).
   - In the duplicated form, a note written inline in a copy is neutral with it (Q109 (a), E23).
5. **Markers.**
   - Counted elements are in the body stream: one reference per footnote, and one back-link per
     Markdown note, so `2n ≤ A`.
   - These are free: labels, elements in credited or held occurrences (Q95), and elements in
     absorbed copies with their back-links (Q65 (b)).
   - A release or a swap replaces one set-apart element with another.

§4 works the shapes that broke P1 in some version: E10, E13, E14, E19, E20, E22, E23 and E25.
**Test:** see §3.6, T-P1.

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
| X7 | A copy damaged to `NL ≥ 0.5` (header "Annual Report 2024" written "Annual") | its tokens in `P` are also extra in `text_f1` | C2 | Q99, Q105 |
| X8 | X3 with the footer written twice (round 3, R1-4) | 1, 1, 1 (2/3, 1, 1) | B2 (a) | Q110 (L2) |
| X9 | Body "See the Annual Report"+ref, note "2024" inline, header "Annual Report 2024"; "See the" lost | 0, 1, 0 (2/3, 1, 1) | A3: the block is a cover | Q110 (L3) |
| X10 | Header "Annual Report 2024" dropped, its words written scrambled; body "Annual Report for 2024" | 1, 3/4 (8/11, 0) | C2 picks the body's own similar stretch; availability is by token type | Q110 (L4) |
| X11 | A unit that begins with a separate reference, followed by a table note's first line, is lost while that note is kept | 1, –, 2/5 (2/5, –, 1) | A2' releases the note's label | Q110 (L5) |
| X12 | List item "1" + reference to note 1 "Estimated."; the item's "1" lost; the note written separately with the typed label "1" | 1, –, 1 (0, –, 1) | A2' (ii) releases the note's label, which stands in | Q110 (L6) |

Merged copies are no exception, but worth knowing: a body token lost while a sanctioned copy holds
it is matched from the copy, whose other tokens then count as extra. The loss stays in `text_f1`,
as precision. **Test:** T-P2.

### P3. Deleting content never raises a recall (SPEC §3.6)

**Fails, as accepted with Q89 (c).** The smallest counterexamples, one per cause. Letters stand
for words that are not label-shaped (§4).

| # | Tree | Output → after deleting | Before → after | Clause (§3.7) |
|---|---|---|---|---|
| V1 | body "a b", footer "b c" | `a` \| `b c` → delete "c" | `text_f1` R 1/2 → 1 (a word cut out of a copy reaches the body) | 1 |
| V2 | body "a b", footer "a b" | `b` \| `a b` → delete block `b` | `text_f1` R 1/2 → 1 (the body now needs all of the copy and takes it) | 2 |
| V3 | body "a b c", header "a c" | `a b c` → delete "b" | `region_recall` 0 → 1 (the deletion makes a copy) | 1 |
| V4 | merged "a b c d" (rowspan 2), paragraph "a"+ref, note "b c d e" | the table with spans, the paragraph, and a copy "a b c d" written as a paragraph outside the table (C3's residual count, Q84 (a)); note dropped → delete the paragraph | `footnote_recall` 0 → 3/4 (the outside copy is no longer absorbable, so "b c d" is free for C2). In a table cell the copy is settled by A4 and this is no counterexample (version 4.6) | 3 |
| V5 | body "z", note "a b", header "b c" | `z` \| `a b c` → delete "a" | `region_recall` 0 → 1 (A3 lets the other overlap stand). Before, the only stretch "c" has `NL` 1/2 against "b c" and earns nothing; version 4.1 said 1/2 | 1 |
| V6 | body "Chapter 1 ends."+ref, note "Note." | `Chapter ends.` \| `1 Note.` (typed label, no body reference) → delete "Note" | `text_f1` R 3/4 → 1 (no note, so no label: the "1" becomes content). With the body's reference written, B5's benefit of the doubt already reads it as "1" (version 4.6) | 1 |
| V7 | body "z", note "a b c d" | `z` \| `a b x x c` → delete "x x" | `footnote_recall` 0 → 3/4 (best `NL` 1/2, which fails, → 1/4: across the threshold) | 4 |
| V8 | body "Results"+ref+" hold." and "Checked twice.", note "Checked twice." | `Results¹ hold.` \| `¹ Checked twice.` → delete the label | `text_f1` R 1/2 → 1 (Q100) | 2 |
| V9 | body "z", header "a b c d e" (round 3, R1-5) | `z` \| `a b c` \| `a b q q q c d` → delete "q q q" | `region_recall` 3/5 → 4/5 (another fragment becomes the best) | 4 |
| V10 | body "z", note "a b c" (round 3, R2) | `z` \| `a b` \| `a b x y c` → delete "y" | `footnote_recall` 2/3 → 3/4 (a better fragment, both below `NL` 0.5) | 4 |
| V11 | body "z", note "a b c d", header "b c e" (round 3, R2, redone for the decided rule) | `z` \| `a b c` → delete "a" | `region_recall` 0 → 2/3; `footnote_recall` 3/4 → 0 (the note's fragment crosses the threshold and frees "b c") | 4 |
| V12 | body "z", note "a b c d e f" | `z` \| `a b x c d e` → delete "x" | `footnote_recall` 2/3 → 5/6 (the similarity rises: same fragment, no crossing) | 4 |

Under the rules not taken (§7), V11's original form (note "a b c d", header "a w", block `a b`)
needed the bare 0.5 share rule. Under the decided rule its header fragment "a" has `NL` 1/2 and
earns nothing, so the redone form above is the smallest found.

**What can be proven.** Say a deletion *keeps the allocation* when all of these hold:

- every intact occurrence stays intact or vanishes whole;
- no label is taken or released;
- B2 claims the same occurrences;
- `copies_v` and `c_λ` do not change;
- for each uncredited requirement, the best stretch stays the same stretch, less the deleted
  tokens, and its `NL` does not fall.

With readings held fixed, such a deletion never raises any recall:

- The body stream loses tokens and none comes in, so `matched` cannot rise.
- Credits draw on the same or fewer occurrences.
- `P` loses tokens and the same copies are absorbed, so `c` cannot rise; with `NL` not falling,
  no C2 weight rises.

V1 to V12 each break one of these conditions. The wording for SPEC §3.6 is in §3.7.
**Tests:** T-P3 and T1 to T3, §3.6.

### P3b. Adding content never raises precision (SPEC §3.6, second sentence)

**As written, it fails in every document, with or without D1.** Adding a word the body lacks
raises the precision of any multiset match (W0 below). The property test that exists today reads
the sentence as "adding content the document does not have": it appends a word absent from the
reference (`tests/scoring/test_metric_properties.py`, "zzqx"). The statement below keeps that
reading and states what D1 adds to it. Letters stand for words that are not label-shaped.

**Statement.** Hold readings fixed. Take an addition whose tokens the body does not lack: each
added token is of a type that the output already holds at least as often as the body does, or
that the body does not hold. It never raises `text_f1` precision, unless it does what clause 1, 3
or 4 of §3.7 names.

| # | Tree | Output → after adding | Before → after | Clause (§3.7) |
|---|---|---|---|---|
| W0 | body "a b" | `a x` → add `b` | `text_f1` P 1/2 → 2/3 (any multiset metric) | the qualifier "does not lack" |
| W1 | body "z", header "a b" | `z` \| `a` → add "b" to the second block | P 1/2 → 1 (the addition completes a copy; "a" alone has `NL` 1/2 and was extra) | 1 (creates) |
| W2 | body "z", header "a b c d" | `z` \| `a b` → add "c" | P 1/3 → 1 (best `NL` 1/2, which fails, → 1/4) | 4 |
| W3 | body "a b c d", footer "b c d e" | `a y` \| `b c d e` → insert "x" into the footer | P 1/2 → 2/3, `region_recall` 1 → 1/4 (a word no reference text contains breaks the copy and hands "b c d" to the body) | 1 (breaks) |
| W4 | merged "a b" (rowspan 2) and paragraph "a" | the table with spans and a copy "a b" written outside the table, paragraph missing → add the paragraph `a` | P 3/4 → 1 (the outside copy becomes absorbable in C3). In a table cell A4 settles the copy and this is no counterexample (version 4.6) | 3 |

W3 shows that even content the document does not have can raise precision, when it lands inside
a copy.

**Why the rest holds.** Say the addition keeps the allocation, in P3's sense. The added tokens
then enter the body stream, and since the body does not lack them, `matched` is unchanged. Each
added token is extra, or counted if it is a set-apart element. Two side effects cannot raise
precision:

- An added token can make one more position of a stretch available, raising its `c`. Each newly
  available position neutralizes at most one token of `P`, so `extra` cannot fall by more than
  was added.
- An addition can only lower `need`, so it can stop a claim but never start one. A stopped claim
  moves the copy's tokens from matched to credited while the added words take their place. When
  `need` reaches 0 for a header text, C4's correction can start to fire, which adds extra tokens.

So precision falls or stays.

**Clause 2 is for deletion only.** Adding a footnote's label makes the body give up an occurrence
it had claimed: the reverse of V8, where `text_f1` recall falls and `footnote_recall` rises.
Moving tokens from matched to neutral never raises precision, and I found no addition that
raises precision through clause 2.

**Without exception.**

- **For a document without headers, footers, footnotes or merged cells**, both directions hold
  as P3 and the statement above say. Deleting never raises recall. Adding tokens the body does
  not lack never raises precision: `matched` is a multiset count, and a set-apart element is
  counted, since `A = 0`. W0 shows that the qualifier is needed even there.
- **For a whole block whose tokens no header, footer, footnote or merged-cell text contains**,
  adding or deleting it in any document leaves `region_recall` and `footnote_recall` unchanged.
  It changes `text_f1`'s `matched` by exactly `Σ_t [min(R'[t], B[t]) − min(R[t], B[t])]`, where
  `R` and `R'` are the output's counts before and after. The reasons:
  - Such a block holds no occurrence and no label.
  - Its stretches have `NL` = 1, so they are never credited.
  - Blocks are matched one by one, so no other block's occurrences, covers, first words or
    stretches change.
  - Its tokens are in no line text, so `need` changes only for types that no claim or C4
    correction looks at.

  When the block's tokens are also absent from the body, `matched` does not change and precision
  falls. This is the per-type identity (T1) in its block form, and it is what today's "zzqx" test
  checks.

**Tests:** T-P3b and T4, §3.6.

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
| T-P1 | Generated trees whose body, header, footer, footnote and merged-cell texts overlap (shared words, one text inside another, label-shaped first words, references after punctuation, overlapping note and header texts), and cells, headings and list items made of a short number, a letter or a roman numeral plus a reference (E25). Since version 4.2 it must also generate these shapes: header and footer lines that begin with a label-shaped word (typed, or a marker-shaped content link) followed by a footnote's first line, and by more text (E26); the same text carried by a header and a footer split into paragraphs differently (one line against several, and misaligned splits), written once in either split, in both, and partly (E27); and region lines that share a line with another text (Q94). Since version 4.3 also: a merged value that contains, equals or is contained in a header, footer or footnote line text, together with a body unit equal to that line text, in the three merged forms (spans, anchor-only, duplicated with and without markers and inline notes) and every note form, with the region written once and repeated (F3 to F5); a header and footer with one text that contains a merged value, in the same forms (F4); a title or other body unit equal to a header or footer line that holds a marker-spellable token (a number of one to three digits, a letter, a roman numeral), together with footnote references anywhere and body text whose word plus a reference spells that line (E29, R1); body content links of marker shape beside a one-token header or footer equal to their text (R6's Q102 mirror); content links followed by punctuation in header and footer lines (R2); headers written in table cells, whole and damaged (Q101, R4, R9). Since version 4.4 also: a merged value that is a proper part of another cell's text, in the same table and in another, with that other cell's text equal to a header, footer or footnote line (A4-1); a copy with an inline note where the value has one token, the note before or after it (A4-2); and copies with a wrong or added word, which must not be absorbed. Since version 4.6 also: notes whose text is a superscript digit or other marker-shaped content, in every note form; a header or footer line made of a label-shaped word and a text that is also a footer line and a note's first line (finding 7); and merged-value copies written outside any table, for P3's clause 3. Since version 4.7 also: a line text shared by a note and a footer, beside a header that is a label-shaped word plus that text, in every note form (labels kept as markers, typed labels; finding 7b); and an inline note whose text begins with another note's first line, after a label-shaped first word of a cell or unit (finding 8). Each tree is rendered in every accepted form (§3, P1), and every applicable metric must be 1.0. Since version 4.8 (Q118 (b)), a (tree, form) under a limit of §8 (L1, L6, L7, L10 to L18) is excluded by name, through a predicate of the scope §8.1 states, and nothing wider; each limit's smallest tree is pinned at its values as a limit test. | no |
| T-P2 | From each T-P1 output, single defects of the four kinds of P2. The metric pattern must hold; trees in an X-shape (detected from the tree) expect the listed values. | no |
| T-P3 | V1 to V12 as fixed cases. Self-consistency: random deletions whose before/after allocation reports show the allocation kept never raise a recall. | the report (§2.8) |
| T1 | Per-type identity (round 3, R2). A token type `t` that no line text and no marker-shaped element can supply (a word of two or more letters that is no roman numeral and no label shape). With readings fixed, shuffling, merging or splitting blocks leaves `matched[t] = min(R[t], B[t])`, where `R[t]` is the output's count. | the report's per-type `matched` |
| T2 | Deletions built from the rendering (round 3, R2). Delete `k` body tokens of such a type, never the first word of a block, from blocks that keep another token of such a type, where no new run of a line text or merged value arises. Then recall falls by exactly `k/|B|`, precision stays 1, and both furniture recalls stay 1. (Without these conditions a deletion can turn a body block into a furniture block whose cover differs from R6's choice.) Delete one of several copies of a header line: nothing changes. | no |
| T3 | Conservation: matched + extra + neutral + credited equals all running tokens of the output on the final readings. | the report |
| T-P3b | W0 to W4 as fixed cases. Self-consistency: random additions of tokens the body does not lack, whose before/after reports show the allocation kept, never raise precision. | the report |
| T4 | Any output, faithful or not, of any generated tree (regions included). Add or delete a whole block of tokens that no header, footer, footnote or merged-cell text contains. Both furniture recalls are unchanged, and `matched` (recall × \|B\|) changes by exactly the multiset formula of P3b. Today's "zzqx" test is its special case without regions. | no |
| T-P4 | Add one copy of a header or footer line to T-P1 outputs: no metric changes. | no |
| T-P5 | In T-P1 outputs, move, glue, separate or respell references and labels, with counted elements kept within `A`: no metric changes, outside L1 and L6. | no |
| Fixtures | The 185 reviewer cases (expected values as re-derived in §6), every counterexample of the three paper rounds and of P3 and P3b (V1 to V12, W0 to W4), and E1 to E25, in words that are not label-shaped where a letter could be read as a label. | no |

### 3.7 The wording proposed for SPEC §3.6 (Q106), both sentences

> Hold the reading of every output word fixed. Deleting output never raises `text_f1` recall,
> `region_recall` or `footnote_recall`, and adding output whose tokens the body does not lack
> never raises `text_f1` precision, unless the change
>
> 1. creates, breaks or exposes a complete copy of a header, footer, footnote or merged-cell
>    text;
> 2. (deleting only) changes which complete copies the body takes, as removing a footnote's
>    label can;
> 3. changes how many copies count as sanctioned repetitions; or
> 4. changes which fragment of the output best matches a text found nowhere whole, or how
>    similar that fragment is.
>
> Without exception: in a document without headers, footers, footnotes or merged cells, both
> hold. In any document, adding or deleting a whole block whose tokens no header, footer,
> footnote or merged-cell text contains leaves `region_recall` and `footnote_recall` unchanged,
> and changes `text_f1` only as counting those tokens against the body does.

"Tokens the body does not lack" means that every added token is of a type the output already
holds at least as often as the body does, or that the body does not hold. Without that qualifier
the precision sentence fails even for a plain multiset match (W0).

| Clause | Deleting: smallest counterexample | Adding: smallest counterexample | What the test checks |
|---|---|---|---|
| The qualifier | — | W0 (any document) | T-P3b fixed case |
| 1 | V1 (breaks), V3 (creates), V5 (exposes), V6 (breaks a note and so its label) | W1 (creates), W3 (breaks, with a word no reference text has) | T-P3 and T-P3b fixed cases. In the self-consistency checks, the report's intact set changes |
| 2 | V2; V8 (a label removed) | none found (P3b): deleting only | the report's claims change |
| 3 | V4 | W4 | the report's `copies_v` or `c_λ` change |
| 4 | V7, V9, V10, V11, V12 | W2 | the report's best stretch or its `NL` changes |
| Without exception: plain documents | none (a multiset match cannot gain from a deletion; an addition the body does not lack adds only extra or counted tokens) | none | random deletions and additions on documents without furniture, footnotes or merged cells; no internals |
| Without exception: whole blocks | none | none | T4 and T1; no internals |

Clauses 1, 3 and 4 are needed in both directions; clause 2 only for deleting. Each clause has a
counterexample that none of the others covers. Clause 4 is one clause, because under the decided
rule a credit is the fragment's similarity, so a crossing of the threshold is one kind of
similarity change.

**A shorter alternative.** The paragraph after "Without exception" is true on its own and needs
no clause. The SPEC could state only that paragraph, two sentences testable without internals,
and leave the conditional form to this ADR (P3, P3b) and its tests T-P3 and T-P3b. What it gives
up is any statement about edits inside a block in a document that has headers, footers, footnotes
or merged cells. I recommend the full wording above, since the conditional part is what the
self-consistency tests check. The shorter form is the maintainer's to choose if the SPEC should
state only what is checked without the allocation report.

## 4. Worked examples

Notation:

- `|` separates blocks; `¹` is a marker-shaped element; `[1](#p1)` is a link into the document.
- Scores are `text_f1`, `region_recall`, `footnote_recall`, with "–" where a metric does not
  apply.
- Trees are the reviewers' files named in brackets.
- "Same" means the version 3 derivation still holds step for step.
- **Letters** (a, b, c, x, z) stand for words that are not label-shaped. Read literally, a single
  letter is label-shaped in Q96's grammar, and a block that begins with one directly before a
  note's first line would give it a label (round 3, review 2). Fixtures use real words. Where a
  letter would change a value, the example says so.

| # | Case | Value | Changed? |
|---|---|---|---|
| E1 | Label before, between and after copies of the footer "Page [1](#p1)" (`reviewer3-footer-vs-label`) | **1, 1, 1** | same |
| E2 | Header and footer sharing "Draft [1](#v1)", written 1 to 3 times (`reviewer4-shared-region-text`) | **1, 1, 1**; `drops-second-paragraph` 0.6, 1, 1 | same |
| E3 | `<sup>1</sup><sup>2</sup>` against the footer "Page [12](#p12)" (`reviewer5-pair-against-copy`) | **1, 1, 1**; `…-drops-sentence` 0.6, 1, 1 | same |
| E4 | Header "Draft Report" across a heading and a paragraph (`reviewer5-accidental-body`, `-rendering`) | at the top 1, 1; at the page break 1, 1; missing **1, 0**; the footnote variant 1, 1, 1 | same |
| E5 | Running title = title heading (`reviewer3-footer-repeat`) | title only: B2 (b) claims it, **1, 2/3, –**; header line and title: 1, 1, –; three times 1, 1, – | same |
| E6 | The body lost "2"; footer "Page [2](#p2) of 5" written three times | the copies are shielded; `need[2] = 1`, so no correction: **24/25, 1, –** | same |
| E7 | Note inline, at the end, missing; a label beside a lost number | 1, –, 1; 1, –, 1; in parentheses 0.8 (Q79); missing 1, –, 0; label **6/7, –, 1** | same |
| E8 | Merged "Wert" duplicated with Markdown references | the copy's reference is free (Q65 (b)): **1.0**; footnote 1 | value as under (c) |
| E9 | Header "Annual Report 2024" missing; half written; whole plus a stray half | 1, 0; half: `NL` 1/3, **1, 2/3**; whole + stray: 0.75, 1 | same value |
| E10 | `Rev.<sup>1</sup>` in a cell, footer "Rev. 1", note "Note." | B2 (b) fails (`b = 0`); (a): set apart, "Rev ." is needed: **1, 1, 1** | same |
| E11 | Cell "Draft Report" rowspan 2 duplicated; header "Draft" | **1, 1**; header after the table 1, 1 | same |
| E12 | Inline note "a b c"; header "b c" | **1, 1, 1**; header dropped: the best stretch, the body's "b", has `NL` 1/2 and earns nothing, so 1, 0, 1 | same |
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
- **Read literally**, the letter "a" of block 2 is label-shaped and stands before the note's
  occurrence "b c". R7 (i) counts the same in the unit, so A2' releases it, and the result is the
  same.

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

**E22. A claim splitting the body's own header copy** (round 3, R2 P1-C; in words).

- **Tree:** cell "Total pay " + ref n + " net"; table note n "Estimated."; f2 "pay 1 net",
  referenced from paragraph "Wages"; header and footer "Total pay".
- In the cell `Total pay ¹ net`, the spurious "pay 1 net" stands (footnote first) and
  "Total pay" is dropped. B2 (a) claims "pay 1 net" with `¹` set apart.
- The final body stream reads "Total pay net", so `o = 1`, `K = 0`, and the held footer copy is
  neutral.
- **1, 1, 1** (0.8). Moving the reference elsewhere in "Total pay net" gives the same (P5).
- **Read literally**, version 4's letters ("t p ¹ q") fail. "t" is label-shaped and labels the
  spurious occurrence, which then can never be claimed (Q100). R7 does not count this case: the
  unit's tokens do not spell "p 1 q". It is limit L7 (§8).

**E23. A note written inline in both merged copies** (Q109 (a); in words).

- **Tree:** cell "Net"+ref+" cost", rowspan 2; note "Estimated.". Output cells
  `Net Estimated. cost` / `Net Estimated. cost`.
- B3 credits cell 1's note occurrence; cell 2's is held. It is footnote-only, so it is a hole
  (T-ii), and C3 finds "Net cost" in both cells.
- `occ = 2`, `own = 1`, one copy absorbed. The held note lies inside it and is neutral:
  **1, –, 1** (version 3: 4/7, –, 1).
- With the reference at the cell's end, as the S1 generator places it (`Net cost Estimated.`
  twice), the held note stands directly beside the absorbed copy: **1, –, 1**.
- The same note written again in a paragraph still costs precision (Q93).
- **Read literally**, version 4's letters (`a c b` twice) give `text_f1` 0.4, because "a" labels
  the note in both cells. Under R7 (ii) the unit's "a" is a label-shaped first word directly
  followed by the reference, counted once per covered cell (`ℓ^cell = 2`). A2' releases both, so
  the literal form also scores **1, –, 1**.

**E24. A claim meeting (a) and (b)** (round 3, R1-2).

- **Tree:** heading "Report " + link "1"; paragraph "Text."; header and footer
  "Report [1](#r1)". `n = 0`, `b(Report 1) = 1`.
- B2 tests (b) first on block 1: claimed under (b), and `need` = {}. B3 credits block 2; block 4
  is held. C4: `K = 0`, so it is neutral.
- **1, 1** (version 3, read as "(a)": 8/10, 1).

**E25. A short number and a reference, with the note written inline** (§1.8; R7 (ii)).

- **Tree:** a table with cells "Cost" and "12" + a reference to f; note f "Estimated.".
  `B` = {Cost, 12}, `n = 1`, `A = 3`, `λ` = "Estimated .".
- **Version 4 as written fails.**
  - In the inline form `12 Estimated.`, "12" is a label-shaped first word directly before the
    note's first line, so A2 takes it as a label.
  - Version 4's R7 counted only cases (i) and (iii), so `ℓ = 0` and nothing released it.
  - The body loses "12": **2/3, –, 1**.
- **Version 4.1.** The unit is "12" directly followed by the reference, so R7 (ii) gives
  `ℓ^cell_{λ,"12"} = 1`.

| Form | Output (cell; note) | Derivation | Value |
|---|---|---|---|
| Reference as a marker | `12¹`; `¹ Estimated.` or a Markdown note | "12¹" is one word, so the cell has no second word and no label | **1, –, 1** |
| Reference separated | `12 ¹`; the note | no occurrence begins at the second word "¹" | **1, –, 1** |
| Note inline | `12 Estimated.` | A2 labels; A2' releases (pass 1, inside a cell); "12" is content; the now unlabelled occurrence credits the note (B3) | **1, –, 1** |
| Inline, in parentheses | `12 (Estimated.)` | the occurrence begins at the second token of "(Estimated.", not at the block's second word, so there is no label. "(" and ")" are body text (Q79 (a), kept for slice 1) | **2/3, –, 1** (precision 1/2; Q79's cost) |
| Merged over two rows, duplicated, note inline in both (Q109 (a)) | `12 Estimated.` / `12 Estimated.` | `ℓ^cell = 2`, so both are released. B3 credits cell 1's occurrence; cell 2's is held and a hole (T-ii). C3: "12" occurs twice, `own = 1`, so cell 2's copy is absorbed and the held note beside it is neutral | **1, –, 1** |
| Merged, duplicated, markers in both | `12¹` / `12¹` | no labels. C3 absorbs cell 2's copy; its reference and that reference's back-link are free (Q65 (b)) | **1, –, 1** |
| Merged, inline in the first copy, marker in the second | `12 Estimated.` / `12¹` | one release, then as above | **1, –, 1** |
| Note after the table with a typed label equal to the number (note 12) | `12¹`; `12 Estimated.` | the note lies in no table cell, so pass 1 does not release it, and `ℓ^other = 0` | **1, –, 1** |

**A heading or a list item** that starts with a short number and a reference (heading "12" plus
reference, or "2" plus reference plus " Methods"; list item "1" plus reference) counts under
`ℓ^other`, so its release may happen anywhere (pass 2).

- **Marker and inline forms:** `# 12¹` and `# 12 Estimated.` both score **1, –, 1**, as above.
- **Parentheses:** Q79's cost, as above.
- **The typed-label form, when the note's label equals the word.** For example, list item "1"
  plus a reference to note 1, written `- 1¹` with the note `1 Estimated.` typed. A2' cannot
  tell the note block from an inline heading or item with the same text, and releases the note's
  "1": an extra "1", **2/3, –, 1** where the policy gives 1.0. This is limit L6.

**What the extension costs.**

- **Cells:** none beyond identity of text. A cell that lost its number but carries an inline note
  typed with that number reads exactly like the faithful inline form. A note written outside the
  table is never released for a cell unit.
- **Headings and list items:** a lost word goes unnoticed when the note is written separately
  with a typed label of the same text (X12: `- ¹`; `1 Estimated.` scores 1, –, 1 where the policy
  gives 0, –, 1). This is the other side of L6.
- **Scope of both:** they need a heading or item whose first word is a number of one to three
  digits, a single letter or a roman numeral, directly followed by a reference, and an output
  that types the note's label with that same text.

**E26. A footer that begins with a typed label-shaped word and a note's text** (version 4.2;
round 1, review 2, item 3 (iii); fixture `5-paper-rounds/reviewer-r1-footer-typed-label`).

- **Tree:** table cell "Wages" + a reference to the table note t "Noted."; footer "1 Noted.".
  `B` = {Wages}, `n = 1`, `A = 3`. `λ_f` = "Noted ." (a footnote first line), `λ_r` = "1 Noted ."
  (the footer line).
- **Version 4.1 as written.** In the footer block, A2 makes the typed "1" the label of `λ_f`'s
  occurrence. The covers {`λ_r`} and {"1" + `λ_f`} tie on criteria 1 to 3, and criterion 4
  (`O_F`) gives the block to the note. The note is credited from the table-note block; the footer
  block's note occurrence is held (extra 2, Q93); the footer is uncredited. **0.5, 0, 1**
  (§5's earlier "1, 1, 1" derived only the note block).
- **Version 4.2.** Both blocks that read as "note with label" or as the footer line are two-way:
  the footer block, and the table-note block `<sup>1</sup> Noted.`, whose `¹` kept spells
  `λ_r`. B3 takes the note first (`O_F`); no occurrence outside a two-way block exists, so it
  takes the earlier of the two. The footer then takes the other. If the note took the
  table-note block, the footer takes its own block. If the footer block comes first, the note
  takes it with "1" as its label, and the footer is credited from `¹ Noted.` with `¹` kept as
  "1". The tokens are the same either way, and the cell's `¹` is the one counted element.
  **1, 1, 1.**

| Accepted form | Output | Derivation | Value |
|---|---|---|---|
| The rendering | `Wages¹`; `¹ Noted.`; `1 Noted.` | as above | **1, 1, 1** |
| Note label typed | `1 Noted.` for the note and `1 Noted.` for the footer | both blocks two-way; the note takes the earlier, the footer the other; same tokens either way | **1, 1, 1** |
| Note inline in the cell | `Wages Noted.`; footer `1 Noted.` | the cell is no furniture block, so its note occurrence is not two-way, and B3 preference 1 gives it to the note; the footer takes its block | **1, 1, 1** |
| Footer on every page (twice) | `¹ Noted.`; `1 Noted.`; `1 Noted.` | the note and the footer as above. The third block is taken by neither, so B4 holds it as the footer line, and C4 makes it neutral (`need` 0, `K` = 0) | **1, 1, 1** (P4) |
| A regular footnote, written as Markdown | note block "Noted." without a label | not two-way; the note takes it | **1, 1, 1** |
| The footer begins with a content link: footer "[1](#p1) Noted." | `[1](#p1) Noted.` | in version 4.1, the note's cover keeps no element and wins on criterion 2; now the block is two-way | **1, 1, 1** |

**What the fix costs.**

- **New: a missing note goes unnoticed when such a footer is written at least twice.** Output
  `Wages¹`; `1 Noted.`; `1 Noted.`: the note takes one footer copy and the footer the other,
  giving **1, 1, 1** where the policy gives a footnote score of 0. This is limit L8.
- **Unchanged from version 4.1:** a single `1 Noted.` with the note missing elsewhere is read as
  the note. The loss then shows in `region_recall` (1, 0, 1 where the policy gives 1, 1, 0). The
  block is textually both, and the note comes first in `O_F`.
- **Correct either way:** the footer missing and the note written with a typed label (`1 Noted.`)
  gives 1, 0, 1.

**E27. One text, two splits** (Q98; version 4.2; fixture `1-equivalence/reviewer-eq-split-text`).

- **Lines written as one copy line.** Header ["Northwind Trading", "Hamburg Office"] (lines L1,
  L2); footer ["Northwind Trading Hamburg Office"] (copy line C, span [0, 4)); body "Orders
  shipped on time.". Output in the footer's split, once: `Orders shipped on time.` |
  `Northwind Trading Hamburg Office`.
  - A3 covers the second block with {C} (criterion 3), so L1's and L2's occurrences are dropped,
    and B3 leaves both uncredited.
  - B3b: C's span holds uncovered positions; it covers [0, 4), so L1 [0, 2) and L2 [2, 4) are
    credited, and C with them.
  - **1, 1** (version 4.1: 1, 0). The header's split once, both splits, and the rendering are
    unchanged at 1, 1.
- **One line written as several copy lines.** Header ["Northwind Trading Hamburg Office"] (L);
  footer ["Northwind Trading", "Hamburg Office"] (C1 [0, 2), C2 [2, 4)). Output in the footer's
  split, once.
  - L is nowhere whole. B3b: C1 and C2 together cover [0, 4), so L is credited.
  - **1, 1** (version 4.1: 1, 0).
- **Partly written in the other split.** Header ["a b c d e f"] (L); footer ["a b c d", "e f"];
  output `z` | `a b c d`.
  - B3b covers only [0, 4), so L stays uncredited and C1 is held.
  - C4 leaves C1 in `P`, since `T` has an uncredited line. C2 may run its stretch through C1:
    "a b c d" against L gives `NL` 2/6 and credit 2/3.
  - **1, 2/3**: the same as "a b c d" written in the header's own split (version 4.1: 1, 0).
  - With only "e f" written, `NL` is 4/6, so there is no credit, and "e f" is extra, as X7 has
    it for the header's own split.
- **Q94 kept.** Header ["Acme", "Berlin"] and footer ["Acme", "Hamburg"] are two texts. Each
  needs its own "Acme", and copy lines serve only their own text. With "Acme" written once,
  `region_recall` is 3/4, unchanged.
- **Copy-line cases elsewhere** (round 1, review 2's "distinct" case: header ["a b", "c"],
  footer ["a", "b c"]). Every requirement line is credited in B3 from its own block, so B3b and
  the C4 exception do not act: **1, 1**, unchanged.

**E28. Merged copies against furniture** (version 4.3; WP2's property test, F3 to F5).

**F3.** Paragraph "Annual Report"; a table with cell "Annual" over two rows beside "Kiwi" / "Lime";
footer "Annual Report". `B` = Annual ×2, Report, Kiwi, Lime. `own_v` = 2, `own^fill_v` = 1,
`extra_v` = 1.

| Form | 4.2 | 4.3 | Derivation in 4.3 |
|---|---|---|---|
| Spans | 1, 1 | **1, 1** | A4 finds one cell, the value's own. B1: `need` = {Annual 1, Report 1}, so B2 (b) claims the paragraph and the footer is credited from its block. C3: the claimed paragraph's "Annual" is the body's (`own^out_v` = 1), so there is no surplus |
| Anchor-only | 1, 1 | **1, 1** | as spans |
| Duplicated | 0.8, 1 | **1, 1** | A4: the second cell is a surplus copy, so it is not an outside word. B1: `need` = {Annual 1, Report 1}, so the paragraph is claimed. The copy is neutral |
| Duplicated, the paragraph's "Annual" lost (`Report`) | 1, 1 (the copy stood in) | **8/9, 1** (R 4/5) | `need` = {Annual 1}; the footer copy is not all needed, so it is not claimed; the loss stays in the body |
| Duplicated, the paragraph lost | 8/9, 1 | **1, 0** | `need` = {Annual 1, Report 1}, so (b) claims the footer: X1 (Q90), as for any title equal to a running header |

**F4.** Table cell "Annual" over two rows beside "Kiwi" / "Lime"; header "Annual Report" and footer
"Annual Report" (one text). Rendering with spans: 4.2 gave 6/7, 1, because C3 counted the
"Annual" inside the held footer copy. In 4.3, A4 finds one cell. C3 skips occurrences inside the
credited header and the held footer, so C4 absorbs the footer copy: **1, 1**. The duplicated and
anchor-only forms, and the region written repeatedly, also give 1, 1.

**F5.** Paragraph "Annual" + a reference to n0; cell "Annual" over two rows; note n0 "Annual".
`b_λ` = 2.
- **Duplicated Markdown form** (4.2: 8/9). A4 makes the second cell a surplus copy, so B2 does
  not claim it. B2 (b) claims the first cell and the paragraph; B3 credits n0 from the note's own
  block (the copy credits only a note written nowhere else). The paragraph's reference and one
  back-link count, within `A` = 3: **1, –, 1**.
- **Span form:** 1, –, 1, unchanged.

**The other merged cases:**
- **E11, E15, E16:** the second cell is a surplus copy. The header word inside it is never
  claimed and is neutral with the copy. Values unchanged (1, 1; 1, 1; 1, 1, 1); only the
  mechanism moves from C3 to A4.
- **E17:** 1, –, 0, unchanged. The copy is not stretch material, and the body's "y" has `NL` 1/2.
- **E21, E22, E24:** no merged values. B1's set-apart count changes nothing: their references
  stand outside any line, and E24's content link lies inside an intact occurrence.
- **E23 and E25's merged rows, Q109:** A4 settles the second cell, together with the held
  inline note within it: 1, –, 1.
- **Q65 cases** (`pipe-dup-md-all-four`, `dup-md-footnote-both`): A4 settles the copies; their
  references and back-links are free: 1.0.

**E29. A kept reference, the claim order, and the reference side of Q102** (version 4.3).

- **A reference kept in B1** (found while checking point 2 of the F3 brief). Heading "Chapter 1"
  is equal to the header "Chapter 1"; paragraph "Text" + a reference; note "Noted.".
  - Rendering: `Chapter 1` | `# Chapter 1` | `Text¹` | note.
  - Version 4.2: B1 keeps `¹` as "1", because the heading's "1" is a hole, so `need` =
    {Chapter}. (b) fails, the heading is held, and the body loses "Chapter": **0.8, 1, 1**.
  - Version 4.3: B1 sets `¹` apart, so `need` = {Chapter, 1}. (b) claims the header block (the
    earlier furniture block), and the heading is credited in its place. B5 sets `¹` apart and
    counts it: **1, 1, 1**.
- **The claim order** (first reviewer R1, `title-claim/perfect`). Title "Rev. 1" is equal to the
  header "Rev. 1"; the body has "See Rev.¹ for details.".
  - Version 4.2: (b) claimed the body's spurious "Rev.¹" first (outside a furniture block), and
    the title's tokens were lost: 4/5, 1, 1.
  - Version 4.3: the title and the header block keep no element and come first. (b) claims the
    earlier, and the title is credited. (a) then claims "Rev.¹" read with `¹` set apart:
    **1, 1, 1**.
- **The reference side of Q102** (R6). Body "see section [2](#s2)", footer "2".
  - B1's set-apart count makes `need[2]` = 1. R6 without the mirror would give `b` = 1, and
    (b) would claim the footer: region 0.
  - With the mirror, `b` = 0. B5 keeps the link as "2": **1, 1**, as in 4.2. With the footer
    repeated, C4 has `K` = 0, since `need[2]` > 0: still 1, 1.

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
| Round-2 finding 6 at `θ` ≤ 0.8 | under the decided rule (Q105): **1, 2/3** (`NL` 1/3) | C2 |
| P1-A, the glued reference | **1, 1, 1**; real words **1, 1, 1** (E19). Review 1's direction was chosen; reasons below | O3, A1 |
| P1-B, "A note on methods." | **1, –, 1** (E20) | R7, A2' |
| P1-B, unit "1 a b" | R6 takes no labels; `ℓ` releases the output's: **1, –, 1** | R6, R7 |
| P1-C | `o_λ` on the final body stream: **1, 1, 1**; P5 holds (E22) | C4 |
| A note inline in both duplicated copies | Q109 (a) with the mechanics fix: **1, –, 1** (E23); E16 holds | T-ii, C3 |
| P2-1 | **6/7, 1** (E21) | C4 |
| P2-2 | no local rule found (below): X9, limit L3 | §8 |
| X3 and B2 (a); wildcards in R6 | not taken (below) | B2 |
| Leniency through C2 | recorded: X10, limit L4 | §8 |
| Determinacy: which LCS | `c` is the most available tokens one common subsequence holds, and the tokens that leave `P` are fixed by a stated tie (C2). "a b c d e" against "a b d c e": `NL` 2/5, so the credit is **3/5** whenever at least three common tokens are available. (Version 4's line "3/5 when only one of c, d is" was wrong under its own formula; review 2, confirmation) | C2 |
| Determinacy: R6 and labels | R6 takes none | R6 |
| Determinacy: `need` after (a) | the qualifying reading's tokens | B2 |
| Determinacy: B1 and merged values | holes | B1 |
| SPEC wording: two deletions | V10, V11; wording extended | P3 |
| Tests without internals | T1 to T3, and the report | §2.8, §3.6 |
| The threshold | Q105 decided: ANLS at token level, 0.5 (C2, §7) | C2 |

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

### The confirmation of version 4 (round 3, both reviewers)

| Remark | Version 4.1 |
|---|---|
| Review 1: `pipe-dup-md-all-four` with back-links counted is 36/38, not 21/22 | corrected (§6). Q65 (b) includes the back-links, so it scores 1.0 |
| Review 2: single letters are label-shaped; E22 and E23 break when read literally | E22 and E23 rewritten in words. E23's literal form now holds too (R7 (ii)); E22's literal form is limit L7. Elsewhere letters stand for words that are not label-shaped (§4) |
| Review 2: the closed form ignores order ("a b c d e" against "a b e d c") | no longer applies: `c` counts available tokens of one common subsequence. With only c, d, e available the credit is **1/5**, not 3/5 |
| Review 2: §5's "3/5 when only one of c, d is" | corrected (row above) |
| Review 2 and the maintainer: Q105 | C2 is written under the ANLS rule alone (§7 keeps the comparison) |
| The orchestrator: the inline note after a short number in a cell | version 4 fails it (2/3, –, 1). R7 (ii) fixes it in every accepted form (E25). The heading and list-item side leaves limit L6 |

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
| 3 (iii): footer "1 Note." against `<sup>1</sup> Note.` | version 4.1 derived only the note block. Its footer block gave the typed "1" to the note: 0.5, 0, 1. Version 4.2 makes both blocks two-way and lets B3 decide: **1, 1, 1** (E26) | A3, B3, B4 |
| 4: P2 and T6b | superseded; V4 is this tree | P3 |
| 5: P5 through N6 | **1, 1, 1** | B2 |
| 6: partial credit ignores position | one best stretch per block. The body written twice with the note dropped: "." against "Checked twice.": `NL` 2/3, so **0** (Q105) | C2 |
| 7: label evidence | **2/3, –, 1** (Q100) | B2 |
| Open items | as version 3 (Q98: 1, 1; joined runs; T-v; plain labels, now with A2'). Q98 when the text is written once in the other split: version 4.2's B3b (E27) | R2, B3b, T-ii, T-v, A2' |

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
| 6: N11 (a) lenient | "Results Annual hold Report.": **1, 2/3** (Q105) | C2 |
| 7: the label stand-in | **0.6, –, 1** (E18) | B2, A2 |
| Others | as version 3 | — |

## 6. Hand check against the 185 `text_f1` reviewer cases

The cases (`tests/fixtures/scorer-review/wp1/text_f1/`) were written for one combined `text_f1`.
For each family, one faithful and one defective case were derived by hand under version 4.1,
with Q65 (b) freeing the back-links of freed references too. No case below needs partial credit.
No unit begins with a label-shaped word before a note's first line or directly before a
reference: a scan of the 185 cases' trees found no unit whose top-level first word is
label-shaped and followed directly by a reference. So `ℓ = 0` throughout. "Reviewer" is the
combined value the cases expect.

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
- **Q65 (b).** `pipe-dup-md-all-four` has four Markdown copies and four back-links. The three
  copy references and their three back-links are free, and `[1]` and one back-link count (≤ 3):
  **1.0**. Were the back-links counted, two would exceed `A`. With `text_f1` reading the body
  alone (18 tokens), that gives **36/38 = 18/19** (round 3, review 1, confirmation; version 4 said
  21/22). The other Q65 cases have at most two Markdown copies.
- **Q105.** No case here needs partial credit.

## 7. Decided rules: the comparison kept, and the worked decisions

### Q105 (decided): the ANLS rule at token level, threshold 0.5

C2 states the rule. What it settles:

- **The distance** is token-level Levenshtein (insertions, deletions and substitutions, each
  costing 1), normalized by the longer of the two lengths: `NL = lev/max(|s|, |λ|)`. The
  divisor is our choice; the source does not state one (§9).
- **Ties.** Among stretches with the same `NL`, the shortest wins, then the one that starts
  first in output order.
- **The credit is the similarity itself**, `1 − NL`, capped by the available tokens: the weight
  is `min(c, (1 − NL)·|λ|)`. `c` counts available tokens in one common subsequence, so order is
  respected. Version 4's closed form ignored order; for "a b c d e" against "a b e d c" with only
  c, d and e available it gave 3/5, and it now gives 1/5.
- **The stretch's tokens in `text_f1`.**
  - When credited, the `c` tokens leave `P` and are neutral. The rest stay matched or extra.
  - When not credited, the stretch's tokens in `P` are extra.
- **No floor is needed.** A single token gives `NL < 0.5` only against a one-token line, which
  is then whole. More than half of a line must be right.

**Source.** Biten et al. 2019 (arXiv 1905.13648, §5): "(1 − NL) if NL < τ, 0 if NL ⩾ τ", with
τ = 0.5. The paper applies it to the characters of an answer string; applying it to tokens is
this ADR's adaptation.

**Accepted costs** (Q105):

- A text written exactly half earns nothing, and its tokens are extra in `text_f1`.
- Deleting padding raises the similarity (V12).
- Words sprinkled into body text stay neutral when credited (round 3, review 2).

**The comparison that led to the decision.** These were the candidates; only `anls-0.5` is in the
definition.

| Rule | Similarity | Passes when | Credit |
|---|---|---|---|
| `lcs-0.5` | `2m/(|s| + |λ|)` (LCS F-measure) | ≥ 0.5 | the share of `λ`'s tokens matched |
| `lcs-0.5-two` | the same | ≥ 0.5 and `m ≥ 2` | the share |
| `lcs-0.8` | the same | ≥ 0.8 | the share |
| **`anls-0.5` (decided)** | `1 − NL` | `NL < 0.5` | the similarity |

| Example | `lcs-0.5` | `lcs-0.5-two` | `lcs-0.8` | **`anls-0.5`** |
|---|---|---|---|---|
| Note "Checked twice." written "Checkd twice." | 2/3 | 2/3 | 0 | **2/3** (`NL` 1/3) |
| 8-token note, first 4 written | 1/2 | 1/2 | 0 | **0** (`NL` 1/2) |
| Header "Annual Report 2024" written "Annual Report" | 2/3 | 2/3 | 2/3 | **2/3** (`NL` 1/3) |
| The same header written "Annual Reprot 2024" | 2/3 | 2/3 | 0 | **2/3** (`NL` 1/3) |
| A stray "." against "Checked twice." | 1/3 | 0 | 0 | **0** (`NL` 2/3) |
| A stray "Annual" against "Annual Report" | 1/2 | 0 | 0 | **0** (`NL` 1/2) |
| "Results Annual hold Report." against "Annual Report" | 1 | 1 | 1 | **2/3** (`NL` 1/3) |

### Q109 (decided (a)): a note written inline in a sanctioned copy

A4 (C3 before version 4.3) makes a held occurrence of a footnote-only text part of a surplus
copy when it lies inside the copy or directly beside it in the same block, and so neutral. Two
parts were needed:

- **The mechanics fix** (T-ii): held footnote-only occurrences are holes in step T and C3, so a
  copy holds its value around the note. It was needed under either reading.
- **The reading:** E23 and E25 score **1, –, 1**.

E16 still holds, because its held "Draft" is a region line and stays visible. A note text
written again anywhere else costs precision (Q93).

### Q65 (b) (decided, with the back-links)

Markers set apart inside an absorbed copy are free, and so is the back-link of each freed
reference (C5). Back-links are counted by number, since projection 4 does not pair them with
references. If the copies used `<sup>`, up to that many unrelated back-links go free, which is
harmless within `A`.

## 8. Limits, in one place (Q110: deferred to the slice's checkpoint)

Each limit is listed with its smallest example, its values (with the policy's value in
brackets), its scope, and why no local fix was found. Letters stand for words that are not
label-shaped.

| # | Limit | Smallest example | Values (policy) | Scope | Why no local fix |
|---|---|---|---|---|---|
| L1 | P1: a reference standing apart reads as a cover filler | cell "x y " + ref, note f; regions "x y", "y 1", "x" (`O_F` in that order); rendering cell `x y ¹` | 1, 3/5, 1 (1, 1, 1) | a body unit with whitespace before a reference, and a line text that spells the preceding words plus the reference's output number. The S1 generator never puts whitespace before a reference | criterion 1 (fillers) before 2 (kept) fails this; 2 before 1 fails a footer "Page [1](#p1)" beside a header "Page". The output cannot tell a reference from a content link |
| L2 = X8 | a lost body word hidden by a repeated footer that spells it with a linked number (round 3, R1-4) | paragraph "See Page"+ref, note "Noted.", footer "Page [1](#p1)"; output `See¹` \| footer ×2 \| `¹ Noted.` | 1, 1, 1 (2/3, 1, 1) | the body's words plus a reference spell a furniture line with a marker, and the line is written at least twice | (a) must claim `Page¹`-shaped occurrences for P1 (E10, F2); the footer block and a body block are alike |
| L3 = X9 | a body sentence that loses its first words and is left equal to a header text with an inline note (round 3, R2 P2-2) | paragraph "See the Annual Report"+ref, note "2024" inline, header "Annual Report 2024"; output `Annual Report 2024` \| `Annual Report 2024` | 0, 1, 0 (2/3, 1, 1) | an inline note plus the surviving body words spell exactly a header or footer line | §5: any fix is a lookahead whose failure is another exception |
| L4 = X10 | scrambled furniture words credited through the body's own similar stretch (round 3, R2) | paragraph "Annual Report for 2024", header "Annual Report 2024"; output `Annual Report for 2024` \| `2024 Report Annual` | 1, 3/4 (8/11, 0). The best stretch is the body's own (`NL` 1/4); its common tokens are available by type, since the scrambled copies are extra | an uncredited text whose words are extra elsewhere, while body text holds a stretch within `NL < 0.5` of it | the body is matched as a multiset, so which positions are excess is not known |
| L5 = X11 | a release (A2') hits a kept note (cases (i) and (iii); scope widened in 4.3 after the first reviewer's R3) | (iii): E20's G2 tree with its paragraph lost, the table note `¹ Checked twice.` kept. (i): body unit "(1) Tax included." lost, the note typed "(1) Tax included." kept | (iii): 1, –, 2/5 (2/5, –, 1). (i): 1, –, 0 (4/7, –, 1) | a body unit that begins with a label-shaped word (i) or a separate reference (iii) before a note's first line, lost while the note is written with a matching label. The S1 generator never begins a unit with a reference; case (i) needs a unit whose first word is a short number, a letter or a roman numeral followed by a note's whole first line | a lone block "(1) Tax included." is textually both the body unit and the labelled note. If the claim were held back when the note has no other occurrence, a lost note with the body unit kept would be misplaced instead |
| L6 = X12 | a heading or list item made of a label-shaped word and a reference, beside a note whose typed label is that same text (E25); widened in 4.8 to a note of equal first line (§8.1) | list item "1" + ref to note 1 "Estimated."; output `- 1¹` \| `1 Estimated.` | 2/3, –, 1 (1, –, 1); with the item's "1" lost (`- ¹`), 1, –, 1 (0, –, 1) | §8.1 | the inline heading `12 Estimated.` and a separately written note `12 Estimated.` are the same text in blocks the output cannot tell apart |
| L7 | a label-shaped first word before a spurious occurrence (round 3, review 2, E22 read literally) | cell "t p " + ref n + " q"; note f2 "p 1 q"; header and footer "t p"; rendering `t p ¹ q` | below 1.0 | a unit whose first word is label-shaped, followed by words that, with a reference read as its number, spell a footnote's first line | R7 cannot count it: the unit's tokens do not spell that line |
| L8 = X13 | a missing note hidden by a repeated header or footer that is a label-shaped word plus the note's first line (version 4.2, E26) | cell "Wages"+ref, table note "Noted.", footer "1 Noted."; output `Wages¹` \| `1 Noted.` \| `1 Noted.` | 1, 1, 1 (1, 1, 0) | a region line equal to a label-shaped word plus a footnote's first line, written at least twice, with the note missing | each such block is textually both the footer and the labelled note, so with the note written nowhere else one copy serves as the note. With the block written once, the loss shows in `region_recall` instead, as in version 4.1 |
| L9 | a non-intact copy of a header, footer or footnote supplies the body in B1 and hides a need (found checking F3's point 2) | paragraph "Annual Report" = footer; output `Annual Report` \| `Annual x` \| `Annual Report` | 1/2, 1 (2/3, 1) | a body unit equal to a line text, with a damaged copy of that line holding some of its words | the damaged copy's words are plain text like the body's; nothing tells them apart before the claims |
| L10 | a note whose whole first line is marker-shaped content (version 4.6, finding 6; widened by finding 9, recorded under Q110; §8.1) | paragraph "Zinc" + ref, note "²"; output `Zinc²` | 1, –, 0 (1, –, 1) | §8.1 | the inline occurrence is made only of kept elements and does not fill its block (Q102); relaxing Q102 there would let any body reference stand in for such a note |
| X3 | the body word "Page" lost, footer "Page [1](#p1)" written once | as L2, the footer once | 1, 0 (2/3, 1) | as L2 | as L2 |
| X1, X2 | title equal to the running header, title lost | §3, P2 | 1, 0 / 1, 1 | the title text is a header line | decided: Q90, Q103 |
| X6 | units joined so a header line arises across them | §3, P2 | — | the output joins units | Q87 |
| X7 | a damaged copy with `NL ≥ 0.5`: its words are also extra | header "Annual Report 2024" written "Annual" | precision falls; the header 0 | any damage to half a line or more | inherent in a threshold (Q99, Q105) |

| L11 to L18 | the limits of P1 recorded under Q118 (version 4.8) | §8.1 | §8.1 | §8.1 | §8.1 |

All of L1 to L18 and X3 are deferred to the slice's checkpoint (Q110), as are X1, X2, X6 and X7,
which are decided limits. L6 and L7 are new in version 4.1, L8 in version 4.2, L9 and L5's wider
scope in version 4.3, L10 in version 4.6, and L11 to L18, with the wider scopes of L6 and L10,
in version 4.8. Under Q118 they come back at the checkpoint with Q82 and Q110; which of them
occur in real documents is measured then.

### 8.1 The limits of P1 recorded under Q118 (version 4.8)

Q118 (b) bounds P1's guarantee (§3) and makes every known failure outside it a named limit. No
rule changes here. Each limit below fails P1, so each affects faithful outputs: a tree's own
rendering in an accepted form. Values are `text_f1`, `region_recall`, `footnote_recall`, as far
as they apply, with the policy's values in brackets. Each scope is written so that a predicate
over (tree, form) can implement it, and the property tests exclude a limit through exactly that
predicate (§3, P1).

I checked each scope in a scratch copy of the implementer's tests. The scopes stood in for the
implementer's predicates, and the opt-in sweep (both sets of shapes, 3,600 pairs each) and the
older property tests ran on top. One more failing shape turned up that none of L6 to L17 names;
it is L18.

**Terms used in the scopes.**

- *Marker-shaped content* in a tree is either of two things. Both are what the output
  projection may read as a reference:
  - a link into the document (`href` beginning with "#") whose whole text is a marker in the
    projection's marker grammar (`html_dom.py`): one to three digits, a letter, a roman
    numeral, one to three of `* † ‡ § ¶` or of superscript digits, or up to eight of these
    joined by commas, semicolons or hyphens, optionally in brackets or parentheses;
  - a run of Unicode superscript digits in text.
- A *line* is a paragraph of a header, footer or footnote. A unit's *own words* are its text
  without its references.
- *Tokens with the content left out*: the text with that content removed, then tokenized.
- A label *as the form types it* is "k", "k." or "(k)", where k is the number the form gives the
  note. Markdown references number notes in order of first reference; every other form numbers
  them in note order.

**L6, widened** (E25; version 4.1, widened in 4.8).

- **Scope:**
  - notes are written at the end with typed labels ("k", "k." or "(k)");
  - a paragraph, heading or list item, not a table cell, has as its first inline a text of one
    word, directly followed by a reference to a note `n`;
  - some note `m` has a label, as the form types it, equal to that word, and a first line that
    begins with `n`'s first line. `m = n` is E25's case.
- **Smallest trees:**
  - Paragraph "1" + reference to note 1 "Estimated.", typed (`1¹` \| `1 Estimated.`):
    **2/3, –, 1** (1, –, 1).
  - Heading "1" + reference to `n1`; paragraph "Zinc" + reference to `n0`; `n0` and `n1` both
    "Estimated.", typed (`## 1²` \| `Zinc¹` \| `1 Estimated.` \| `2 Estimated.`): **4/5, –, 1**
    (1, –, 1).
- **What widened:**
  - Paragraphs: E25 names headings and list items, but a paragraph counts under `ℓ^other` in the
    same way and fails the same way.
  - `m ≠ n`: this is the residue family "a heading that starts with a short number and a
    reference, with two notes of equal text". It is L6 itself: note `m`'s typed block begins,
    textually, with the unit as it reads with `n` written inline at its reference, so A2'
    releases its label.
- **Faithful outputs. Inherent**, as L6.

**L10, widened** (version 4.6, finding 6; widened after finding 9, recorded under Q110).

- **Scope:** a note whose first line is made only of marker-shaped content and spaces. Any form.
- **Smallest trees:**
  - Paragraph "Zinc" + reference, note "²", written inline (`Zinc²`): **1, –, 0** (1, –, 1).
  - Paragraph "Annual" + references to `n0` and `n1`, notes "²" and "² ²", Markdown notes at the
    end: **2/3, –, 1/3** (1, –, 1). A3's criterion 2 reads the definition "² ²" as `n0` with
    the label "²".
  - A note made only of a link `[2](#a)`, written inline: **1, –, 0**.
- **Faithful outputs. Inherent as far as known.** One alternative is to relax Q102, which would
  let any body reference stand in for such a note. The other is to change the cover rule that
  L1 depends on. The generator never writes such a note.

**L11** (finding 10, recorded under Q110).

- **Scope:** a header or footer line holding a marker-shaped link into the document, whose
  tokens with that link left out are not empty, differ from its tokens, and equal another
  header, footer or note line. Any form.
- **Smallest tree:** paragraph "Zinc"; header "Annual [1](#p1)."; footer "Annual.". Every form
  scores **1, 2/5** (1, 1): A3's criterion 2 (fewest kept elements) reads the header block as
  the footer's text.
- **Faithful outputs. Inherent as far as known.** It is the other side of L1: the output cannot
  tell a reference glued before punctuation from a content link. The alternative, another order
  of the cover criteria, was not tested.

**L12** (finding 11: notes written inline that run together with body text of the same words).

- **Scope:**
  - notes are written inline, and some unit holds a reference;
  - write the unit with each referenced note's first line in place of its reference;
  - some line text (a note's first line, or a header or footer line) occurs in that text a
    different number of times than in the unit's own words. An occurrence that is exactly one
    inline note's whole first line is not counted.
- **Smallest tree:** paragraph "Annual" + references to `n0` and `n1`; `n0` "Annual", `n1`
  "Annual Annual". Written inline as `Annual Annual Annual Annual`, A3's fewest occurrences
  reads it as `n1` twice: **0, –, 2/3** (1, –, 1).
- **Why the count:** R6 counts the line text in the unit's own words. A3 cuts the written text
  against that count, so the unit goes wrong only where the two counts differ. A unit whose own
  words hold a line text beside an unrelated inline note has equal counts and scores 1.0.
- **Faithful outputs. Fixable as far as I can see.** A cut that credits everything exists: the
  body's words in R6's count, and each note whole. A3's fewest-occurrences criterion picks
  another cut. No rule is worked out.

**L13** (finding 12: a typed number on a body paragraph and on a header line before the same
note text).

- **Scope:**
  - a header or footer line begins with a label-shaped head followed directly by a note's first
    line `λ` (the head is one word, or tokens that join into one label-shaped word);
  - a body unit's own words begin with the same head followed by the same `λ`.
  - Any form.
- **Smallest tree:**
  - paragraph "Zinc" + references to `n0` and `n1`; paragraph "1 Annual Annual"; paragraph
    "1 Annual" + reference to `n8`;
  - notes `n0` "Annual", `n1` "Annual Annual", `n8` "Checked."; header "1 Annual Annual".
  - With notes at the end, `text_f1` is **8/11 to 10/11** (1), and the reference rendering
    scores 10/11. The other metrics are 1.
- **How it fails:** A2' spends the releases that R7 counts for body units on labelled
  occurrences in output order. The header block, written first, takes the release that the unit
  "1 Annual" needed.
- **Faithful outputs. Fixable.** Candidate rule, not applied and not worked out: A2' spends a
  body unit's releases first on blocks that equal no header or footer line, and only then, in
  output order, on the rest.

**L14** (finding 13: a linked number in a table cell beside a header or footer equal to its
text).

- **Scope:** a table cell whose whole content is one marker-shaped link into the document, and a
  header or footer line whose tokens equal the link's text. Any form.
- **Smallest tree:** a table row of the cells "[1](#t1)" and "Zinc"; header "1". Forms that
  write the header once score **1, 0** (1, 1). Written three times, it scores 1.0.
- **How it fails:** B2 takes occurrences with fewer kept elements first (version 4.3), so it
  claims the header block for the cell's need before the cell's own occurrence, whose link is
  kept. Q101 then keeps the held cell from crediting the header.
- **Faithful outputs. Fixable in principle.** The obvious rule, the other claim order, breaks a
  reviewer case (Q118). Candidate rule, not applied: in B2, an occurrence whose kept elements
  are the unit's own content link (a link whose text R6 counts in the unit) is not demoted by
  "fewer kept first".

**L15** (finding 14: the mirror of L11 on a body unit).

- **Scope:** a body unit holding a marker-shaped link into the document, whose tokens with that
  link left out are not empty, differ from its tokens, and equal a header or footer line. Any
  form.
- **Smallest tree:** paragraph "0" + a link "[1]" to "#anchor"; header "0". Every form scores
  `text_f1` **2/5** (1).
- **How it fails:** the body block reads as a furniture block, with the link as a glued
  reference. B2 (b) claims the header block, which comes first. The body block then credits the
  header with its link free, and the body loses the link's text.
- **Seen, but not used to narrow the scope:** in the trees I checked, it failed only when the
  link's text has brackets or parentheses and the line is a header. With the link text "1", or
  with a footer, the same tree scores 1.0.
- **Faithful outputs. Inherent as far as known**, as L11: the output cannot tell a reference
  glued to a word from a content link.

**L16** (the wider family around L11: marker-shaped content beside a text equal to a header,
footer or note line).

- **Scope:** the tree's text holds marker-shaped content anywhere, references aside (a
  superscript digit counts inside any link too), and the tree has at least one header, footer
  or footnote. Any form. What L10, L11 and L15 name is listed there.
- **Why so wide:** I could not state a narrower scope with confidence. I tried the two shapes
  (a) and (b) below in turn, in a scratch copy of the tests. Each time, the older tests'
  hostile strategy found failing trees outside them, the last a footer holding an external
  link whose text is "1²". The two shapes are the ones found so far, with their smallest trees:
  - (a) A body unit, or a header, footer or note line, holds marker-shaped content. Its tokens
    with all of that content left out are not empty, differ from its tokens, and equal a
    header, footer or note line (another one, for a line).
  - (b) A header or footer line is made only of marker-shaped content, and some body unit holds
    marker-shaped content.
- **Smallest trees for (a):**
  - Paragraph "Zinc"; header "0"; footer "0²". Every form scores **1, 1/2** (1, 1).
  - Paragraph "Zinc" + reference; note "Annual²"; header "Annual". With Markdown notes at the
    end it scores **1, 1, 0** (1, 1, 1).
  - A table row of an empty cell and a cell holding the list items "0", "0²" and "0", beside a
    footer "0": the reference rendering scores `text_f1` **4/5** (1).
- **Smallest trees for (b):**
  - Paragraph "¹ Zinc" + reference to a note "Checked."; footer `[¹](#anchor)`. Forms that write
    the footer once score `region_recall` **0** (1).
  - Paragraph "²" + an external link "1,2"; footer `[1](#anchor)`. Every form scores `text_f1`
    **4/5** (1).
- **What it replaces:** the older property tests skipped every tree with any marker-shaped
  link into the document or any superscript digit. The scope above adds only the condition that
  the tree has a header, footer or footnote, without which nothing is allocated to furniture.
  Many trees inside it score 1.0, for example a body paragraph "0²" beside a header "0", or a
  footer `[¹](#anchor)` beside a body without marker-shaped content.
- **Faithful outputs. Inherent as far as known**, as L11: a line or unit is read without its
  marker-shaped content as another line, and in (b) the line's marker-shaped content is read as
  a reference.
- **Also outside P3 here** (added by the orchestrator from the implementer's report on
  `c6456c2`, 2026-12-04): inside L16, deleting a whole block of the reference rendering can
  raise a recall. L15's smallest tree goes from `text_f1` recall 1/4 to 1 when the header is
  dropped, which is clause 1 of §3.7 (a complete copy of a header is removed). Over 4,500 trees
  of the older tests' hostile strategy, 112 fail that property, all of them inside L16. The
  test `test_dropping_a_block…` therefore excludes L16 by name, and nothing else.
- **How the predicates read "with that link left out"** (L11 and L15): where a line or unit
  holds several marker-shaped links, all of them are left out together.

**L17** (the second residue family: one text split differently, written in the last split).

- **Scope:**
  - two regions have texts that are equal token for token but split into lines differently
    (Q98);
  - the form writes only the last of them;
  - a line of the first of them equals a footnote's line, or equals a line of the last that
    starts at another token position of the common text.
- **Smallest trees:**
  - Paragraph "Zinc"; header "Annual Report" \| "Annual"; footer "Annual" \| "Report Annual".
    Written in the footer's split only, once: **1/2, 1/3**; three times: **1/4, 1/3** (1, 1).
  - Paragraph "Zinc" + reference to a note "Lime"; header "Zinc" \| "Lime"; footer
    "Zinc Lime". With Markdown notes at the end, in the footer's split only: `footnote_recall`
    **0** (1).
- **How it fails:**
  - B3 credits the header's line "Annual" from the footer's block "Annual", which stands at
    another position of the text. B3b then cannot cover the header's "Annual Report", because
    it leaves a copy line equal to a requirement line to B3 (first reviewer, R9).
  - With the note, B3 serves the header's "Lime" before the footnote's (version 4.7) and takes
    the note's block. B3b covers "Zinc" through the footer's block.
- **Faithful outputs. Fixable.** The written split covers the whole text, so a reading that
  credits every line exists.
- **Not inherent, and the link is not needed.** The residue described this family as "a content
  link glued to a body word beside header and footer texts split differently" and called it
  inherent. The smallest tree above has neither a link nor a body word that a line shares:
  header "Annual Report" \| "Annual" against footer "Annual" \| "Report Annual", beside a
  paragraph "Zinc", fails as stated. The minimiser kept the link only because it cannot remove
  a link or a block's only word.

**L18** (found while checking these scopes: a merged value whose equal cell comes after one of
its copies).

- **Scope:**
  - notes are written inline, and merged cells are written duplicated (the copies carry the
    inline note, Q109 (a));
  - a merged cell, spanning more than one row or column, holds a reference; `v` is its own
    words;
  - another table cell whose own words are exactly `v` stands, in output order (tables in
    order, rows top to bottom, cells left to right), after the merged cell's first copy.
- **Smallest tree:** a table of two rows. The first holds a cell "hold" + reference to a note
  "Estimated.", merged over both rows, and a cell "Sales"; the second holds a cell "hold".
  Written `hold Estimated.` \| `Sales` / `hold Estimated.` \| `hold`, it scores `text_f1`
  **3/4** (1) in all 18 forms with notes inline and merged cells duplicated. The other forms
  score 1.0.
- **How it fails:** A4 step 2 takes the value's own cells in output order. The first two cells
  that `v` fills are the merged cell and its copy, so the genuine cell "hold" is marked as the
  surplus copy. The copy's inline note is then part of no copy: it is held, and its two tokens
  are extra.
- **Where it stands:** an equal cell before the first copy scores 1.0 (in the same row before
  the merged cell, or in an earlier table). An equal cell anywhere after it fails, also in a
  later table, as does a spanning column. It is not inside L12: the note shares no word with the
  body, and the mechanism is A4's, not A3's cut.
- **Faithful outputs. Fixable.** The copies stand at the positions the merge covers and carry
  its note, which the genuine cell does not. A rule that picks the surplus copies by that, not
  by output order, would find them. Not worked out.

## 9. Field practice

| Point | Source | Verified by me |
|---|---|---|
| Furniture "participates in matching but is excluded from metric calculations"; matching "merges and splits paragraphs in both GTs and Preds to achieve the best possible match"; "pairs whose similarity exceeds a specific threshold are considered as successful match" | OmniDocBench, arXiv 2412.07626 v2 | yes (2026-12-01). That block matchers never take an intact block apart is an inference |
| "We check that each page's annotations receive a perfect score when used as both the expected content and the parser output" (P1, T-P1) | ParseBench-2, arXiv 2611.17400 v1 | yes (2026-12-03) |
| Running headers and footers: "ParseBench v2.1 counts them as content. olmOCR-bench requires their omission, while OmniDocBench ignores them" | same | yes |
| Repeated content is an error ("Row repeated") (Q93) | same, appendix | yes |
| ANLS: "(1 − NL) if NL < τ, 0 if NL ⩾ τ", τ = 0.5; NL "the normalized Levenshtein distance … (notice that the normalized Levenshtein distance is a value between 0 and 1)" (Q105, C2) | Biten et al. 2019, arXiv 1905.13648 | yes (2026-12-03), from the PDF. **The paper does not state the divisor**; it cites a reference for the normalized Levenshtein similarity. Nor does the implementation README the orchestrator checked (github.com/shunk031/ANLS; not read by me). Dividing by the longer of the two lengths is **this ADR's choice**: it keeps `NL` between 0 and 1 for every pair, since the distance never exceeds the longer length |
| Revising metrics against fixed targets, "with the targets fixed and the implementation free to change" (Q108 (b), §3.6) | ParseBench-2 | per the questions log; not by me |
| FinTOC titles "match at normalized Levenshtein similarity ≥ 0.85" (a rejected alternative) | as reported in ParseBench-2 | yes, there; not in the original |
| ParseBench: token F1 ≥ 0.80 (a rejected alternative) | arXiv 2604.08538, per the questions log | no |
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
- **C:** linear, except C2.
  - Only stretches with `|s| < 2|λ|` can pass, so there are `O(N·|λ|)` of them per uncredited
    requirement.
  - Each needs a Levenshtein distance and an available-weighted common subsequence, both
    `O(|s|·|λ|)` by dynamic programming. That is `O(N·|λ|³)` per uncredited requirement.
  - The distances of all stretches starting at one position come from one DP table, which
    brings it to `O(N·|λ|²)`.

Worst shape: as in version 2, bounded by the contract's output limits.

## 11. Where I am least sure

1. **P1 after the fixes.** O3, R6, R7, A2' and A3 are argued, and checked on every shape of the
   three rounds and on E25, but not exhaustively. T-P1 is the real check (Q108 (b)). L1, L6, L7
   and L10 to L18 are known, and Q118 (b) bounds what P1 guarantees (§3).
2. **The release rule A2'.** It matches typed labels by text, marker labels by class, and cells
   by position. L5 and L6 are its known costs. A rule that tells a heading's inline note from a
   separately written note may exist; I did not find one that the output can see.
3. **B2 (a)'s breadth** (X3, L2). It is gated by `need`, but any furniture copy with
   marker-shaped content whose plain words the body lost is taken.
4. **The preference orders of B2 and B3** were found by working cases, not derived.
5. **The ANLS adaptation.** Moving from characters to tokens, and fixing the divisor that the
   paper leaves to its reference, are this ADR's choices. Short lines make the rule coarse: a
   two-token line is credited only whole.
6. **The SPEC wording (Q106)** can be tested as stated only with the allocation report (T-P3). T1
   to T3 test what can be tested without it.
7. **A4 (version 4.3)** tells a value's own cell from its surplus copies by output order inside
   table cells, not by table geometry. When a copy is written before the value's own cell, the
   two swap; the tokens are the same, but the markers counted move with them. Since 4.4 only
   cells that `v` fills count. A body cell whose whole text happens to equal the merged value,
   elsewhere in a table, can still be taken for a copy if it comes after the merged cell's
   copies; the tokens are again the same. The generator shapes of §3.6 include it.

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

  Version 4 (`fc485c7`) fixed these locally and recorded five limits. Both reviewers
  confirmed it on their findings.
- **Version 4.1** (this revision) writes C2 under the decided ANLS rule and fixes the inline
  note after a short number (R7 (ii), E25). It corrects the slips found at confirmation and adds
  L6 and L7.
