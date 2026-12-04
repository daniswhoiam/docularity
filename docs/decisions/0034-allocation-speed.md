# 0034 — Three exact speed-ups of the allocation, with the same answers (WP10 audit)

- **Status:** accepted. A change of speed only; no score changes, so no scorer or component
  version changes.
- **Date:** 2026-12-04
- **Spec:** ADR 0028 (rules A1, O3, step T, C1, C2); ADR 0032 (the pattern followed here);
  `docs/slices/s1-remainder.md`, WP10 (integrity audit)
- **Code:** `src/docularity/scoring/allocation.py` (`_from`; `_reading_cuts` with `_LineEnds`,
  `_last_positions`, `_sides`, `_PrefixTokens`, `_appends_plainly`; `_Allocator._label_atoms`,
  `_labelled`, `_held_owners`), `src/docularity/scoring/normalize.py` (`compose_text`)
- **Tests:** `tests/scoring/test_allocation_speed.py` (new)

## Context

The integrity audit of WP10 found three shapes of output on which the allocation of ADR 0028
takes time that grows with the square of the output's size. All three are inside every published
limit, and `score` and `verify` (whose V4 re-scores every stored output) pay each of them. The
audit's measurements, before this change:

1. **One long paragraph, on a document with headers, footers or footnotes.** A1 (`_from`) is
   called for every start in a block and every line text, and it read every later word of the
   block even when no partial occurrence was left. 4,000 words of filler beside the footnotes
   of `footnotes-000` took 5.9 s, and the time quadrupled with each doubling: about an hour per
   0.5 MiB. The realistic case is a converter that separates lines by single newlines, which
   Markdown reads as one paragraph. Written so, the three longest `mixed-long` documents took
   11, 43 and 20 s to score, against 0.5, 1.3 and 0.7 s with blank lines between paragraphs.
2. **One long word with six marker-shaped elements, on any document.** O3 (`_reading_cuts`)
   tries each of the 63 readings of such a word. For each, at every character position, it put
   the word's text together again and tokenized it. A word of 4,000 characters took 50 s, and
   each doubling of its length quadrupled the time.
3. **Many copies of header lines.** Three places scanned every occurrence once per block, per
   visible piece or per label: the label atoms of the body stream (`_stream`), the held owner of
   each visible piece in C2 (`_partial`), and the test of each label in C1 (`run`). 16,000
   paragraphs, each a header line of `mixed-long-000` written again, took 15 s, and the growth
   was faster than linear.

A cap on block or word size would end each of these, but a cap is a change to a metric
definition, which is the maintainer's to make. Nothing here needs one.

## Decision

Keep every rule of ADR 0028 and compute the same allocation with less work. Each change is
exact. Its argument is stated below and in the code's docstring, and a test holds it to the
code it replaced, which the test file keeps word for word as the definition, as ADR 0032's
test does.

### 1. A1 stops where no partial occurrence can continue

`_from` extends partial occurrences word by word. Its states enter `frontier` only through
`offer`: before the loop over later words, at the word after the first, and inside the loop,
while the states at word `current` are extended, at `current + 1`. So once no state stands at
or past `current`, every later turn of the loop finds no states and adds nothing, and the list
of complete occurrences is final. `_from` now keeps the furthest word at which a state stands
and stops when the loop passes it. It returns the same list.

### 2. O3 builds only the reading cuts that A1 can use

Three steps, each exact.

1. **No line text, no cuts.** A reading cut is used nowhere but in A1 (`_find` and `_from`),
   which looks for line texts. A document without headers, footers and footnotes needs none.
2. **Only cuts that fit a line text.** A1 begins an occurrence on a cut only if the cut's tokens
   begin the line text it seeks, and ends one on a cut only if the cut's tokens end it. A cut
   that fits no line text never yields an occurrence. Leaving it out changes no other cut,
   because cuts are kept per side, tokens and size. A cut at size `s` of a reading has the
   reading's first `s` tokens on its left and the rest on its right (O3 requires it), so the
   sizes worth seeking are known from the reading alone: those whose left side ends some line
   text, or whose right side begins one. A reading with no such size is skipped.
3. **Count the tokens of each prefix as characters are appended.** For each size sought, O3
   takes the last position at which the text left of it has that many tokens. That rule is kept.
   The counts now come from a running count over the composed text (`_PrefixTokens`), instead of
   tokenizing every prefix again. The tokens of a text depend on it only through
   `compose_text` (default-ignorable removal, NFC, the character map). After that they depend
   only on which characters are whitespace or punctuation. So when appending a character adds
   its own composed form at the end of the composed text and changes nothing before it, the
   count follows from the last composed character alone.

   A character appends so when it is not default-ignorable, NFC leaves it unchanged, and its
   canonical decomposition begins with a starter that is never the second character of a
   canonical decomposition. Canonical composition joins a character only to the last starter
   before it, as the second of a pair, so such a starter is never joined to the text before.
   The rest of its decomposition composes onto it as it does in the character alone. The
   character map works per character. The condition is read from the interpreter's Unicode
   database, the database the normalizer itself uses. ASCII meets it, and the tests check that
   against the database. After any other character the count is taken again from the whole
   text, which is exactly the old computation.

The order of the cuts is kept: readings in the same order, sizes in ascending order, the left
side before the right.

### 3. The occurrences are indexed once

- **Label atoms.** Each occurrence names its block, and `self.blocks[n]` is block `n`.
  So one pass over the occurrences gives the same set as the scan of every occurrence for every
  block.
- **Held owners in C2.** A dict from (block, start) to the held occurrence, filled in list
  order, keeps the last match for each key, as the scan per visible piece did.
- **Labels in C1.** The set of (block, word) of every occurrence's label answers, for each label
  A2 took, whether some occurrence still has it, as the scan per label did.

## Evidence

- **Held to the definition by tests** (`tests/scoring/test_allocation_speed.py`):
  - A1: the new `_from` equals the old from every start (atoms and reading cuts) of every block
    for every line text, on random outputs and on a 300-word block where occurrences begin and
    break off at every length.
  - O3: the new cuts equal the old cuts that A1 can use, in the same order. This holds on 500
    random marker words of one to seven elements, built from characters that compose,
    vanish or split tokens. The line texts are drawn from the words' own readings, so that
    usable and unusable cuts are both common.
  - The running count equals `len(tokens_of(prefix))` for every prefix of 600 random strings
    built from those characters and from any Unicode character.
  - The indexes: equal to the scans on random outputs after a whole allocation.
  - Whole allocations: the new code against the definitions patched back in, compared field by
    field (by `repr`, because the two readings of a two-way block refer to each other):
    - 300 random outputs: hostile overlap trees in every accepted form, joined into one
      paragraph, with markers glued between words, or with every line text written again;
    - trees that put linked numbers glued to punctuation at the ends of line texts. These give
      occurrences on reading cuts, which no other input reaches often (one fixture case of
      1,581 has one);
    - every case of every scorer fixture, agreed or under review (1,581 cases);
    - the first tree of every corpus category, faithful and in the three hostile shapes.
- **Same scores on the S1 run.** All 2,400 outputs and the 400 oracle renderings of run
  `20261204T021608Z-bdd49e9e` were scored again in memory with the new code. `scores.jsonl` and
  `oracle.jsonl` came out byte for byte as stored. The re-score took 171 seconds (151 for the
  attempts, 20 for the oracle), while other jobs ran.
- **Fixtures and P1.** All scorer fixtures pass unchanged. Both reviewers' sets are met in full
  (text_f1 reviewer 720 of 720, recall reviewer 504 of 504).
  `tests/scoring/p1_corpus_all_forms.py` gives 50,400 of 50,400 (tree, form) pairs at 1.0 on
  every metric that applies.
- **Time.** Each shape, before and after, in one process on the same machine. "Before" is the
  new code with the definitions patched back in, the scores compared:

  | Shape | Before | After |
  | --- | ---: | ---: |
  | 1. One paragraph of 4,000 words beside the footnotes of `footnotes-000` | 6.1 s | 0.17 s |
  | 1. The same with 10,000 words | 38.1 s | 0.25 s |
  | 1. `mixed-long-009` as plain text, its lines joined by single newlines | 46.1 s | 0.59 s |
  | 2. A word of 4,000 characters with six markers, after `prose-000` (no line text) | 53.1 s | 0.06 s |
  | 2. The same word after `footnotes-000` | 50.8 s | 0.10 s |
  | 2. The same word, beginning with the last token of a footnote line | 51.1 s | 0.20 s |
  | 3. 16,000 paragraphs, each a header line of `mixed-long-000` | 21.1 s | 7.9 s |
  | 3. 40,000 paragraphs, each the one header line of a two-block document | 72.5 s | 1.2 s |

  The machine was running other jobs. The auditor's own scripts, run before and after on the
  same machine, give the same picture:
  - `alloc_01`: 4,000 words, 5.9 s to 0.13 s.
  - `alloc_07`: a 4,000-character word, 50 s to 0.07 s.
  - `alloc_03 headers`: 16,000 copies, 15.3 s to 4.6 s, now 9.6 s per MiB at every size.
  - `alloc_08`: the three longest `mixed-long` documents as one paragraph, 11, 43 and 20 s to
    0.3, 0.6 and 0.5 s.

  Every score was the same before and after.

  Each shape now grows linearly. The test file holds each to a time budget at a size that took
  about a minute or most of one before: 10,000 words in one paragraph, a 4,000-character word
  with six markers (plain and beginning with a line's last token), and 40,000 copies of a
  document's one header line. The last shape has one line text, so the remaining linear cost
  of A1 (below) is small and the scans dominated before.

## What was left out

- **The auditor's proposal to cut only at token boundaries, found by one tokenization per
  reading.** O3 takes, for each token count, the last character position at which the left
  text has that many tokens, and only then checks that the cut is a boundary of both readings.
  To find boundaries from one tokenization, a token boundary of the normalized text must be
  mapped back to a position in the raw text. That mapping goes through ignorable removal and
  NFC. I could not state a proof that it always picks the position O3 picks, so I left the
  proposal out. O3's positions are kept, and counting them is made cheap instead (step 3).
- **Characters that do not append plainly.** Decomposed accents, default-ignorable code
  points, Hangul vowel and final jamo, and a few other characters that can compose with the one
  before. For these the count is taken again from the whole text. A long word made mostly of
  them, whose readings fit a line text, is still quadratic in the number of such characters.
  It is exact either way, and no such word has been seen.
- **The linear cost of A1 on many short blocks.** `_find` still runs for every block and every
  line text. With 16,000 header copies that is about 9 s per MiB. A test of each block for a
  line's first token before searching would be exact too. It is not needed to remove the
  quadratic growth, and it is left for later.
- **Caps and bounds.** None. A limit on block or word size would change what a metric means.

## Alternatives

- **Cap the size of a block or a word.** Rejected: a change to a metric definition (ask-first),
  and not needed.
- **Score in several processes.** It divides the time by the number of cores and leaves each
  quadratic document quadratic.
- **A compiled tokenizer or normalizer.** A new core dependency, and the work would still be
  quadratic.

## Field practice

That normalization can be extended at the end of a string without normalizing it again is
established in UAX #15, "Unicode Normalization Forms" (<https://www.unicode.org/reports/tr15/>,
checked 2026-12-04):

- Table 9 says that a code point with `NFC_Quick_Check=Yes` "is a starter … [and] never
  composes with a previous character".
- Section 9.1, "Stable Code Points", shows how to concatenate normalized strings by
  re-normalizing only the range between the last stable code point of the first and the first
  of the second.

`_appends_plainly` is a sufficient condition of the same kind, derived here from the
decomposition mappings rather than from the Quick_Check property, which the interpreter does not
expose, and tested against the full normalizer. No code was read or adapted.
