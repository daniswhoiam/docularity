# Paper reviews of ADR 0028 (draft): findings to address

Two independent reviewers applied the draft by hand. Notation: "|" separates output blocks; values
are `text_f1` / `region_recall` / `footnote_recall`.

## Review 1 (the author of the 185 cases, re-deriving them under the draft)

**What holds.** All nine families derived (minimal repro plus hardest cases): every faithful case
reaches 1.0 on each applicable metric. None of the 74 defective cases scores 1.0 everywhere. E3
and E4 re-derived line by line: same values. One wrong description without effect: the back-link
renders as a block of its own at the end (a separate section holding only back-links), not inside
the footnote definition's block (P1 (i), E4).

**Faithful outputs that fail (new variants).**
- F1. Merged value equal to a header text, duplicated with Markdown references. Tree: "Totals
  below." + table [{"Total", ref f, rowspan 2}, "10"], ["12"]; header "Total"; note "Rounded.".
  Output: "Total" | "Totals below." | `| Total[^f] | 10 |` over `| Total[^f] | 12 |` |
  "[^f]: Rounded.". Step A: header line reserved, anchor credited, copy cell surplus and leaves.
  Elements [1], [1:1], two back-links = 4; copies_v in T6b is 0 because the copy left in step A,
  so A = 3: 12/13. Smallest change: R6 counts as copies_v also the occurrences of v that step A
  removed beyond own_v.
- F2. N6 is wider than the rendering: any output that writes the reference as its own word after
  "Page" loses the cell's "Page" whichever block comes first: `text_f1` 0. Option (b) of N6 does
  not hold as written: (i) footer plain and first, "Page 1" | cell "Page <sup>1</sup>" | note:
  A4 reserves the plain footer and credits the cell's; body stream holds "Page 1" against
  B = {Page}: 2/3. (ii) marker omitted (policy allows): cell "Page" | footer "Page [1](#p1)": the
  footer is reserved and re-read in step T with its linked "1" set apart; T6c finds only "Page"
  in E: `region_recall` 1/2.
- F3. Pair against copy survives for merged values. Tree: "Totals hold." + refs a, b; merged
  linked "12" (rowspan 2), cells "x", "y". Output with the copies first and the pair word
  `<sup>1</sup><sup>2</sup>` after them: the pair keeps 2 elements and takes the body word "12":
  12/13; with the pair before the table 1.0. Smallest change: between marker-only words, rank
  "stands in an occurrence" above "elements kept".

**Defective outputs at 1.0 on every applicable metric.**
- D1. T6d takes ⌊E/λ⌋ "copies" out of a multiset, so scattered tokens pass. Tree of
  reviewer3-footer-repeat (title = header "Annual Report", b = 1). Output: perfect, plus a foreign
  "Annual" inside one body sentence and a foreign "Report" inside another: 1.0 / 1.0. Smallest
  change: c_λ = min(r_λ, max(0, occ_λ − b_λ), ⌊E/λ⌋), occ_λ = whole occurrences of λ inside
  blocks of the body stream on the chosen readings.
- D2. A merged copy stands in for a missing header. Merged "Total"¹ (rowspan 2), header "Total".
  Output without the header line, value duplicated in both cells: k = 2, b = 1, the copy cell is
  credited to the header: 1/1/1.
- D3. A title dropped while the equal header is written twice: one copy reserved, one credited:
  1/1. Nothing catches it when the equal body text is a paragraph, not a heading.
- D4. A single-token footer "1" is credited from a body reference marker written as its own word.

**Choices left open.**
1. Holes in the body stream: when a credited occurrence or a label is removed from inside a
   block, are the tokens on either side adjacent for step T's merged-value matching? ("North
   [inline note] region" against a merged "North region".)
2. An element that reaches into several words: decided once in step A or word by word?
3. A3 runs "for each occurrence of λ", also the body's own occurrence of a footnote's first line:
   a marker-only content word before it (a linked "2") would be taken as a label and lost.
4. A label with punctuation outside the element (`<sup>1</sup>.` or "¹)") is not marker-only, so
   it is not taken, and the punctuation costs precision.
5. T-iii is stated for step (b) only; step (c) and T6b's surplus positions rely on "as in 1.2.0".
6. The order of step (b)'s criteria is a5eeb24's; say so (F3 depends on it).

## Review 2 (fresh reviewer, own cases, from the policy)

**Verdict: not ready.** Most failures have one cause: A4 removes credited and surplus occurrences
in output order wherever they stand, body blocks included, before the body is read.

1. A header line inside a merged value breaks the duplicated form. One-column table, cell "Draft
   Report" (rowspan 2), header "Draft" (b = 1, d = 1). Output "Draft | Draft Report | Draft
   Report": k = 3; header block reserved, cell 1's "Draft" credited, cell 2's "Draft" surplus and
   leaves; stream {Draft, Report, Report}, occ_v = 0, nothing absorbed: P = 2/3, 0.8. Spans and
   anchor-only give 1.0. A4's "which of the k occurrences they are does not change any token
   count" is false once an occurrence sits inside a merged copy; b_λ also ignores the duplicates.
2. Sanctioned forms that join two units.
   (a) Inline note. Body "a b"+ref, note "c", header "b c". Output "b c | a b c": O_F takes "b c"
   first, finds it in both blocks, one credited, one surplus and leaves, "c" masked: 2/3, 1, 0.
   Real words: header "Annual Report 2024", body "See the Annual Report"+ref, note "2024.":
   2/3, 1, 1/2. O_F here decides between texts that only overlap, against §9 alternative 3's
   claim.
   (b) Two-paragraph cell in a pipe table (policy §4: line breaks are whitespace). Cell "a"/"b",
   header "a b", output "a b | a<br>b": `text_f1` 0.
3. P1 limits beyond N6.
   (i) A3 on the body's reserved occurrence: paragraph "Go to [1](#s1) Checked twice." with note
   "Checked twice.": the content link is taken as the note's label: 12/13.
   (ii) The marker need not end the line: cell "Page <sup>1</sup> of 5" against footer "Page 1 of
   5". It need not be its own word: glued after punctuation, "Rev.<sup>1</sup>" reads "Rev . 1" =
   footer "Rev. 1": `text_f1` 0. Right after a period is the most common place for a reference.
   (iii) Not confined to body units: footer "1 Note." matches the table-note block
   "<sup>1</sup> Note." first (it is longer) with the label kept; the note is masked:
   `footnote_recall` 0.
4. P2. The two counterexamples are right. The restricted claim is false ("a copy of v stops being
   absorbed only when its tokens leave C" is wrong, T6b needs E[t] ≥ v[t] for every t). Tree: cell
   "x y" (rowspan 2), paragraph "x"+ref, note "y z". Output: both cell copies and the paragraph,
   note missing: E = {x, y}, the copy is absorbed, footnote 0. Delete the paragraph block:
   C = {x:2, y:2}, matched 3, E = {y}, no copy absorbed, T6c gives y: `footnote_recall` 1/2.
   Running T6c before T6b fixes this case. "The total of matched reference tokens over the three
   metrics never rises under deletion" is also false (same pair: 3 → 4; and 2(a) with "b" deleted
   from the header block: 3 → 4). No counterexample found that avoids unit joins, N6-type
   readings and T6b.
5. P5 fails through N6 within its conditions: "Results"+ref, "Page", note "Note.", footer "Page
   1"; moving the marker to stand after "Page" gives 2/3.
6. T6c ignores position: any excess token becomes neutral furniture credit. Body "Results¹
   hold.", output the body twice with the note dropped: `footnote_recall` 1/3 (from the "."), and
   the duplicate costs less. Asymmetry: adding the full header block to "Annual Report | Results
   hold." lowers `text_f1` from 1.0 to 0.75. Policy §2.1's "accounts for" does not decide this.
7. N1 (a) ignores label evidence: the body sentence equals the note text; the output drops the
   sentence and keeps "¹ Checked twice.": the occurrence is reserved for the body: 1, –, 0.
   Recommendation: reserve unlabeled occurrences first.

**Open choices.**
- R2: which region's units are the lines when regions with equal tokens are split into paragraphs
  differently? Header ["a b", "c"], footer ["a", "b c"], body "w": the rendering scores 0.5 under
  either set of lines, 1.0 if "distinct" means equal line sequences.
- A1 and T6b's occ_v: does a run continue across a masked or removed entry? Merged cell
  "a"+ref+" b" (rowspan 2), note "c", output cells "a c b" / "a<sup>1</sup> b": joining 1.0, a
  gap 2/3.
- The order of the typed-list-label rule (policy §2, A4 of ADR 0022) and step A is not stated:
  note "A. Smith." written as "- A. Smith." scores 1/2 or 1.
- Plain labels ("1 Checked twice.", "(1)") are not marker-shaped, so A3 skips them and they cost
  precision. Policy silent.

**Properties.** P3 holds within its conditions. P4 holds within its conditions, but its step
"roles shift between identical copies" is false in general (finding 1).

**On the questions.** N2: the restated property is false as worded unless T6c runs before T6b.
N3: a letterhead written on one line pays for every separator. N4: a note equal to a header line
becomes neutral when repeated. N6: the policy decides the value (the rendering is faithful, so
1.0), so option (a) is a deviation from SPEC §3.6 and V6 and needs approval, and the exposure is
wider than stated (3 (ii), (iii)). N7: a stray marker on a header copy costs body precision when
A = 0.

**Body first.** It removes findings 1, 2, 3 and 5 and the one-token counterexample, because the
body never loses tokens to an occurrence. It keeps the T6b problem of finding 4 and finding 6
unless partial credit comes before merged absorption. New problems: E6's loss moves to precision;
whole furniture copies could be assembled from scattered excess tokens unless copies are located
among excess words, which is a placement problem again; a label can stand in for a lost "1"
unless A3 runs first. **A middle path:** step A only identifies occurrences and labels, the body
is matched first, and credit comes from identified occurrences whose tokens are in the excess.
