# 0024 — Repairing the corpus findings of ADR 0021

- **Status:** accepted (WP4, first half, of the S1 remainder; `docs/slices/s1-remainder.md`)
- **Date:** 2026-12-01
- **Scope:** `src/docularity/corpus/categories/`, `src/docularity/corpus/content/`, the document
  tags and `GENERATOR_VERSION` (0.2.0 → 0.3.0). No change to the tree schema, the manifest
  schema, the policy, a scorer or a check. The second producer is WP4b and not part of this record.

## Context

ADR 0021 left eight findings open before the corpus may be pinned. All of them change trees, so
they are repaired together under one generator version. The corpus stays at 200 trees, 25 per
category, mixed German and English, deterministic for a given seed.

Numbers below are measured on the 200 documents of seed 2026 (the first 25 of each category)
unless stated otherwise. "Before" is the generator of `s1` (0.2.0), "after" is 0.3.0.

## Decisions, finding by finding

### 1. Repetition: larger pools, dealt per document, and a cap that a test enforces

**Dealing.** A new module, `content/deal.py`, deals the entries of a pool like a deck of cards:
shuffled, dealt to the end, shuffled again. A document that draws `n` times from a pool of `k`
says each entry at most `ceil(n / k)` times. A draw may refuse entries (an item its list already
has, a sentence that would open like one before it in the paragraph); a refused entry stays in the
round. Each document holds one `Decks` object, and every pool it draws from many times is dealt:

- the prose templates and the Markdown stress sentences (`sentence(..., decks=)`), in `prose`,
  `footnotes`, `header-footer`, the prose sections of the table categories and the asides in lists;
- the outline sentences of `deep-headings` and `mixed-long` (`OutlineSentences`);
- list items, labelled notes, explanations, remarks, lead-ins and purposes. Before, items were
  dealt per *list*, so every list of a document started the same deck again. Now they are dealt
  per document (`SentenceDeck`), and a list still never takes a template twice;
- footnote texts, citations and cited works (`add_footnotes(..., decks=)`, shared with the cell
  notes of `mixed-long`), and the clauses of terms and conditions (`TermsWriter`).

Each round is shuffled by its own child stream, so dealing is deterministic and depends only on
the document's stream.

**Pools.** Written for this repair, original and MIT-licensed like the rest of the generator
(content was written in parallel by one writer per vocabulary file and reviewed through the
vocabulary tests and by reading generated documents):

| Pool (per language) | Before | After |
|---|---|---|
| Outline sentences a genre deals from (genre + shared) | 18 + 20 | 56–60 + 62 (de), 56–58 + 74 (en) |
| Outline sentences bound to one chapter (new, see finding 2) | — | 6–8 per chapter, 96–132 per genre |
| List items, top level (`heads`), per kind | 20–29 | 94–102 |
| List items, second level (`details`), per kind | 19–23 | 88–100 |
| List items, third level and below (`deep`, new) | — | 49–55 |
| Explanations after items | 20 | 70 (de), 90 (en) |
| Remarks / lead-ins / purposes / labelled notes, per kind | 5 / 6 / 4 / 4–10 | 15–16 / 10–11 / 8 / 8–12 |
| Clauses of terms and conditions | 26 | 146 |
| Short notes / explanations / terms notes / addenda | 16 / 17 / 8 / 6 | 50 / 49 / 25 / 20 |
| Citation forms / cited works | 6 / 14 | 14 / 35 |
| Prose templates | 106 (de), 108 (en) | unchanged, now dealt |

The vocabulary tests pin the floors (`ITEM_POOL = 80`, `DEEP_POOL = 40`, `EXPLANATION_POOL = 60`,
`CHAPTER_SENTENCES = 5`, `GENRE_SENTENCES = SHARED_SENTENCES = 50`, `NOTE_POOL_SIZES`), so a pool
cannot shrink back unnoticed.

**The cap** (`tests/corpus/test_document_caps.py`). Measured on the finished tree, on a document's
running text: the sentences of its paragraphs and footnotes and the texts of its list items.
Labelled notes ("Priorität: hoch") are left out because they are fields; headings are distinct by
construction; table cells repeat values by nature. With `words` the words of that text:

- no text occurs more than `max(3, ceil(words / 1000))` times, about once every two pages;
- no three-word sentence opening occurs more than `max(4, ceil(words / 600))` times.

The cap is stated per words because the number of words is robust to count, and because a dealt
pool comes back in proportion to the length of the document: a short document says nothing
twice, a twenty-page one may say a template a few times, but never in a cluster.

| | Before | After |
|---|---|---|
| Documents of seed 2026 that break the cap | 74 of 200 (24 of 25 `mixed-long`, 15 `deep-headings`, 13 `nested-lists`) | 0 of 200; also 0 of 200 for seeds 7 and 4242 |
| Worst opening | "Wenn die Anzeige" 32 times in a 6,876-word `mixed-long` document (cap 12) | "The rules in" 5 times in 4,086 words (cap 7) |
| Worst repeated text | "Rückmeldung bis zur nächsten Sitzung" 18 times in a 1,941-word `nested-lists` document (cap 3) | 3 times at a cap of 3 (several categories); 5 at a cap of 6 (`mixed-long-002`) |
| Repeated list items, `nested-lists` | 30 % of all items | 8 % |

The worst documents sit at the cap, not far below it: the cap is tight, which is what makes it a
test. It is checked on three seeds (600 documents), and a crafted tree shows that it fires.

*Alternatives.* A recent-sentence window only (the 0.2.0 mechanism): it cannot stop a template
with slots from coming back every few paragraphs with other values, which was the main source of
repeated openings. Larger pools without dealing: draws with replacement still repeat early (a
birthday problem), so the cap would need pools several times larger. A cap per category instead
of per words: it would have to be as loose as the longest documents allow and would say nothing
about the short ones.

### 2. Topic fit

Four places, each repaired where it arises:

- **Sections and their headings.** `Chapter` has a third field, `sentences`: six to eight
  sentences per chapter that belong under it only. A paragraph in a chapter takes half its
  sentences from them while the document has not used them up (each once per document); the rest
  come from the genre's sentences, which fit any of its chapters, and the shared ones. The genre
  sentences of 0.2.0 that were about one topic (the rating plate, quiet hours, payroll) moved into
  their chapters. `mixed-long` passes each section's chapter on.
- **Composed parts of `mixed-long`.** A table or list kind is composed into a genre only if its
  settings fit it: a manual gets fact sheets, readings and service contacts and procedures; house
  rules no price lists, office to-do tables, comparisons or packing lists; a handbook no price
  lists, readings or comparisons; a specification no community events or price lists. No genre
  gets a school timetable: `TableSpec(school=False)` keeps a timetable to courses and room
  bookings, also when it is built around runs of equal values. Tests list the misfits per genre and
  check that no `mixed-long` table shows the subjects of a school.
- **Lead-ins that contradict their section.** Lead-ins and remarks must fit under every section
  title of their kind: no status ("already done", "noch offen") and no specific situation ("If
  the device does not start"). A test rejects status words; every lead-in and remark of
  0.2.0 that broke the rule was replaced or rewritten.
- **One vocabulary from the third level down.** A new pool per kind, `deep`, holds the items of
  the third level and below: the fine print under a detail (a figure, a condition, who or when),
  never equal to a head or a detail.

*Residual, recorded for the reader of results:* the settings inside a table kind (which shop a
price list belongs to, which courses an event list shows) are not tied to the document beyond
the kind; the `{org}` slot may name another organisation in each sentence; a list item that names a
status ("Erledigt am …") can stand under a section of the other status; a `nested-lists`
procedure may mix steps about a device and about a portal. None of these changes a score; each
would need a topic model for the vocabulary, which is larger than this repair.

### 3. Near-real names

ADR 0021 does not say which two names it meant, so every invented name was checked against well-known
brands, and five were replaced: the drill "Kraft 18" (Kraft), the radio clock "Tempo" (the
tissue brand), the bike lock "Fortis" (a watch brand), the German garden bench "Linde" (the
industrial-gas company) and "Weißhaupt Medizintechnik" (close to the burner maker Weishaupt).
Products now carry a type designation ("AK 18", "BS 3", "FU 7") as the outline devices already
do, or a descriptive name ("Sommerwiese"); the organisation became "Hollerbach Medizintechnik",
for which a web search finds no company. "AS" was avoided as a designation because the language
detector counts it as the English word "as". A test keeps the five names out of the name pools
(organisations, products, code names) and the prose templates.

### 4. Emoji means pictographs (Q57)

`feature:emoji` now means text that shows as an emoji picture, following Unicode's own
definition in UTS #51: a character with the property `Emoji_Presentation`, or any character
followed by the emoji presentation selector U+FE0F (a heart, a keycap). The ranges are taken from
`emoji-data.txt` of emoji version 15.1 and kept in `stress.EMOJI_PRESENTATION`. The yes/no marks
of tables (✓ U+2713, ✔ U+2714, ✘ U+2718) have text presentation and no longer count; ✅ U+2705 still
does. Every emoji the generator draws is a pictograph by this definition (tested). The broad test
`contains_emoji` stays where a reference must not follow any emoji-like character.

Documents tagged `feature:emoji`: 71 → 64 (tables-simple 6 → 4, tables-merged 6 → 4, mixed-long
16 → 13; the others unchanged). Tags enter no score; they feed breakdowns, the validation of the
manifest and the choice of conformance samples, none of which this changes.

*Alternative:* keep the tag and say so (Q57's first option). Rejected as the maintainer accepted the
recommendation to narrow it.

### 5. Footnote references after digits: kept, capped, tagged

A reference directly after a digit ("944" and its mark) is real on amounts in a table and is kept
as deliberate stress. At most `MAX_REFERENCES_AFTER_DIGITS = 1` place per document may follow a
digit: `choose_anchors` and `add_cell_footnotes` share one budget per document. The new tag
`feature:footnote-after-digit` marks exactly the documents that have one
(`base.references_after_digits`).

Before the cap, 44 references in 40 of 200 `mixed-long` documents followed a digit (27 % of the
cell references, as ADR 0021 measured), up to two per document; after it, at most one per
document. In the corpus of seed 2026, 5 documents carry the tag, all `mixed-long`.

*Alternatives:* restricting references to cells with amounts (the finding's other option) needs
to know what a cell means, which the finished tree does not say; forbidding them removes a real
case.

### 6. A reference in mid-sentence follows a term

A reference inside a sentence now only follows a term: a capitalised word that does not open its
sentence (every German noun, a name in either language), except the names of months and
weekdays, which date rather than name; or, in English text, the head noun of a noun phrase the
vocabulary uses (`footnotes.ENGLISH_TERMS`: "machine", "list", "portal"...). The rule applies to
word anchors and to references at the end of a formatted run. A population test checks every
mid-sentence reference of 200 `footnotes` documents.

*Alternatives:* a part-of-speech tagger (a new dependency for one rule); marking terms in the
templates (every template rewritten). Capitalisation and the slot nouns need neither.

### 7. `table_section` never runs out of headings

Once the draws keep returning headings the document already has (a genre has six to eight table
headings), the last one drawn is numbered on ("Preisliste, Teil 2"), as outline headings already
are. `table_section` can no longer raise for want of a heading; a test asks every genre for twenty
headings in both languages.

### 8. The `tables-merged` test that could not fail

`test_merged_anchors_hold_their_text_and_header_groups_are_headers` checked two things that hold
by construction: a merged cell in a leading header row is a header cell (that is how the header
rows were counted), and the spans cover the grid exactly (the tree model refuses anything else).
Its name promised that anchors hold their text, which it never checked. It is replaced by two
checks that can fail, each proven on a broken table: merged cells hold text unless left empty on
purpose (an empty group header or an empty full-width row is an error), and a group header stands
over a row of header cells with text under exactly its columns.

## Consequences

- `GENERATOR_VERSION` is 0.3.0: every tree changes for the same seed.
- The tags of prose documents 0 to 4 (`test_tags.PROSE_2026`) were re-pinned; document 4 lost
  `feature:typographic-quotes`. No corpus or manifest hash is pinned anywhere; the corpus is frozen
  after WP4b.
- Determinism: a new test builds four trees of every category in fresh processes under two hash
  seeds and compares their bytes.
- Public building blocks changed signature: `outline_paragraph` and `joined_paragraph` take the
  document's `sentences` and a `chapter` instead of a `recent` window; `ItemDeck` takes no stream
  and a `group` name instead of a list of things; `add_footnotes`, `add_cell_footnotes` and
  `build_footnote` take `decks` and a `digit_budget`.

## Sources

- Unicode Technical Standard #51, Unicode Emoji, https://www.unicode.org/reports/tr51/ (emoji
  presentation and the presentation selector).
- Unicode emoji data, version 15.1: https://www.unicode.org/Public/15.1.0/ucd/emoji/emoji-data.txt
  (the `Emoji_Presentation` ranges).
