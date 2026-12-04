# 0030 — Policy 0.2 in the scorers, first part (WP2a)

- Status: accepted. The three questions at the end of this record were settled on 2026-12-03
  (Q115 to Q117); Q115 and Q116 come back for confirmation at the S1 checkpoint
- Date: 2026-12-03
- Scope: WP2 of `docs/slices/s1-remainder.md`, everything that does not depend on the
  allocation of body and furniture (decision D1, ADR 0028)

## Context

Policy 0.2 (ADR 0022) changes the scorers in five places that do not wait for D1: the
normalization of §5 (A7, A8), typed list labels (A4), the pairing of tables (B3), a defect in
`teds_policy` that policy §2 and §4.1 decide, and the wording of several definitions (Q76, Q80
and the notes in `docs/slices/s1-remainder-questions.md`, "Needing no decision"). This record
holds the choices the decided rows leave open. Each was checked against published
documentation, not against any harness's code.

## Decisions

### 1. Default-ignorable code points are removed before NFC (A8)

The set is the Unicode property `Default_Ignorable_Code_Point` of Unicode 15.0.0, written out
in `scoring/normalize.py` from `DerivedCoreProperties.txt`
(https://www.unicode.org/Public/15.0.0/ucd/DerivedCoreProperties.txt, 4,174 code points). It
is fixed in the code rather than read from the interpreter, which has no such property, so it
does not move with the Python version. None of these characters is whitespace to Python.

Policy §5 lists NFC (step 3) before removal (step 4). Taken literally, an invisible character
between a letter and its accent (`e`, U+200B, U+0301) keeps the two from composing, so the
result is not NFC, normalizing it again changes it, and `é` written that way does not equal `é`.
Step 4 says why the characters go: "their presence or absence cannot be an error". So the
normalizer removes them first and composes after. Since no canonical decomposition produces or
contains a default-ignorable character, this equals NFC, then removal, then NFC again. The
reading lattice (`scoring/lattice.py`) needs a matching rule: a default-ignorable character is
never a stable cut point, because the characters on either side of it may still compose.
*Alternatives:* the literal order (rejected for the reason above). **This reads an edge case
the policy does not spell out; it was question QB, decided as Q116 below.**

### 2. The dash mapping (A7) and the tokenizer version

U+2010 to U+2015 and U+2212 map to `-`. The tokenizer's rules do not change, but the spec bumps
its version with the normalizer (ADR 0022, Consequences), and the tokens of a text do change
through it. The minus sign was a math symbol (`Sm`) glued to its number, so `−5` was one
token; it is now `-` `5`.

### 3. B3: what "share no content" means, and where it is applied

A ground-truth table and an output table share content if the pair has a matched cell, a
repeated cell, or a token in common in some reading (the Dice coefficient of
`scoring/tables.py` above 0). These are the three terms the pairing already weighs, so the rule
is the smallest threshold, as B3 asks ("no tuning knob"). It is applied after the assignment: a
pair of weight 0 is dropped. Dropping it changes no other pair. Its weight is 0, so the
assignment is also a best one among those that leave it out. OmniDocBench and ICDAR-style
matching pair only above a threshold (ADR 0022, B3). Both table metrics use the one pairing.

### 4. Typed list labels: where, what, and how free (A4)

The label shape and the places a label can stand are defined in `scoring/labels.py`, versioned
as `LIST_LABEL_VERSION` and recorded in the receipt's component versions as `list_labels`.

- **Where:** the first word of an output list item (`li`), and the first word of a line in a
  table cell (at the start of the cell, after a `<br>`, at the start of a block in it). A pipe
  table cannot hold a Markdown list, so `<br>- item` is how a list is written there; Q17 named
  this form, and the coordinator's brief says the rule applies inside cells. A heading never
  begins an item's text. A paragraph outside a cell is not a list item: `· item` written as a
  paragraph keeps its bullet as text (question QA).
- **What:** a whole word, made of running text only, followed by more text on its line, whose
  normalized form is a bullet, an enumerator followed by `.` or `)` or enclosed in parentheses,
  or a multi-level number. Enumerators are numbers of up to three digits (optionally with one
  lower-case letter, `2b)`), one letter, or a roman numeral up to 39. Pandoc's `fancy_lists`
  extension documents exactly these enumerator forms: "uppercase and lowercase letters and roman
  numerals, in addition to Arabic numerals. List markers may be enclosed in parentheses or
  followed by a single right-parenthesis or period" (https://pandoc.org/MANUAL.html). Bullets
  are CommonMark's three (`-`, `+`, `*`, spec §5.2), every character whose Unicode name calls it
  a bullet, the middle dot (Q17's example), the geometric shapes and check marks office
  documents use, and Word's private-use Symbol and Wingdings bullets (U+F0B7, U+F0A7). The dashes
  are covered because they normalize to `-`. Not included: Word's level-two bullet `o`, because a
  letter alone without a delimiter is a word in several languages, and Pandoc's `#.`. A lone
  label-shaped word is the item's text, not a label: a label labels something.
- **How free:** a label may be set apart in every document, at no cost and outside the marker
  allowance, or read as content where the ground truth holds that text. The latter keeps the
  reference rendering at 1.0 (SPEC 3.6) when an item really begins with "(1)". In `text_f1`, a
  label is content only if it spells a reference word that the plain words leave over, one per
  such word in output order. This is a step before (a), not a change to the placement of step
  (b). In the table metrics, a cell's readings include every label set apart or kept.
- *Alternatives:* deleting labels in the projection (loses content an item really begins with);
  treating them as marker-shaped elements (they would then be free only where the document has
  footnotes, and would use up the marker allowance); applying the rule at the start of every
  paragraph (question QA).

### 5. A merged cell that holds only a reference

`teds_policy` rewrote a merged area into one cell with the ground truth's spans only if its
anchor was empty when the ground-truth cell had no text of its own. Such a cell holds a
reference, so its value is the marker, nothing, or the note inline (policy §2 with §4.1), and
its area is now rewritten like any other. This is a repair that the policy decides, not a
choice. The anchor-only and duplicated forms with the note inline now score 1.0, as the span
form and `table_cell_f1` already did.

### 6. Q77 (a) is not built

A table of references only would need a new kind of ground-truth table in the reference (today
such a table is dropped), a pairing that does not count it in `p`, and a TEDS value for a pair
that is accepted only in part. B3 shares none of this, so it is not cheap. No slice-1 score
depends on it, and the decision allows it to come after the slice. The reviewer's two cases
(`reference-only-table-note-inline`, `eq-reference-table-notes-inline`) stay unmet.

### 7. Versions

The project's rule is in the code: a metric is bumped "on any change to the definition above"
(and the table metrics on any change to `scoring/tables.py`). Shared components carry their
own versions in the receipt. So:

- normalizer 1 → 2 and tokenizer 1 → 2, as the spec asks;
- markdown projection 4 → 5, because block boundaries now mark where a label may stand;
- new component `list_labels` 1;
- `table_cell_f1` and `teds_policy` 1.2.0 → 1.3.0 (B3, the repair, labels in cells);
- `text_f1` 1.2.0 → 1.3.0, because typed labels change its definition. It is bumped again in the
  second part, when it becomes body-only;
- `heading_f1` stays 1.2.0. Its behaviour changes only through the normalizer, which has its
  own version; its definition gained wording, not rules.

`POLICY_VERSION` and `SPEC_VERSION` stay at 0.1 until the second part lands (Q66).

## Reviewer cases re-derived

The coordinator approved re-deriving reviewer-written cases that a decided row changes. Each
is marked `re-derived-by: implementer, pending reviewer check` for the independent reviewer of
WP2. The list is in the WP2a report.

## Questions, decided (2026-12-03, logged as Q115 to Q117)

The maintainer's rule since 2026-12-03 applies: a question slice 1 does not depend on keeps the
present behaviour.

- **QA (Q115). A list written as paragraphs with typed labels** (`· item`, `1\. item`):
  (a), no free labels for slice 1; a paragraph is not a list item. The S1 run is to count how
  often engines write lists this way. That count is not built into the scorers; it is noted for
  WP8 (the run's analysis), where a script over the stored outputs can count paragraphs whose first
  word has a label shape (`docularity.scoring.labels.is_label`) in documents whose ground truth has
  lists.
- **QB (Q116). The order of normalization steps 3 and 4** (decision 1): kept as built. Removing
  the default-ignorable code points and then composing gives the same result as NFC, then
  removal, then NFC again, which follows the order policy §5 lists and its stated reason (an
  invisible character cannot be an error). The coordinator proposes the clarifying sentence for
  policy §5 to the maintainer at the slice's checkpoint.
- **QC (Q117). Bullets in the private use area** (U+F0B7, U+F0A7): kept as built, within A4's
  "the label shape is versioned in code".
