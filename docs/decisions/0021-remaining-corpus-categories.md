# 0021 — The seven remaining corpus categories

- **Status:** accepted for M2. The corpus is **not frozen**: see "Open before the corpus is pinned".
- **Date:** 2026-11-30
- **Scope:** `src/docularity/corpus/categories/`, `src/docularity/corpus/content/`, the document
  tags, the generator version and the producer version. No scorer, no check and no schema changes.

## Context

SPEC 3.2 fixes eight categories of 25 documents each: `prose`, `deep-headings`, `nested-lists`,
`tables-simple`, `tables-merged`, `footnotes`, `header-footer` and `mixed-long`, in mixed German
and English with Unicode stress, from one page to roughly twenty. M0 built `prose` and a producer
that rendered headings and paragraphs. This record covers the other seven.

How they were built:

- The producer was first extended to every node type of the tree, with an independent reader for
  the tests (ADR 0002 and 0003, commits `970db26` and `70f0fbe`).
- Five packages were then built by one agent each, in parallel, on files no other agent owned:
  `deep-headings`; `nested-lists`; `tables-simple` with `tables-merged`; `footnotes` with
  `header-footer`; and, after the others, `mixed-long`, which composes their building blocks.
- Each package was reviewed by a second agent that had not written it. The reviewer measured the
  brief's requirements on generated documents, rendered them and read them back, and repaired
  what it found inside the package. All five reviews ended "sound after repairs". What the
  reviewers could not repair inside their package is listed at the end.

## Decisions

### 1. Every category of the spec has a builder; nothing is "not built yet"

`CATEGORY_BUILDERS` maps each of the eight names to its builder and `CATEGORY_ORDER` is the order
of that mapping, so the two cannot disagree. The error for a known category without a builder is
gone with its last use. An unknown name is a `ValueError` before anything is written.

### 2. Tags describe the finished tree, by one rule for all categories

`base.document_tags` is the only place tags come from. Two tags were added there, because their
builders could only have set them for their own category, and two documents with the same tree
must not get different tags:

- `feature:skipped-heading-level`: a heading more than one level below the heading before it.
- `feature:covered-rows`: a table row without a cell of its own, because row spans from above
  cover all of it.

Tags do not enter any score. Length tags stay word-based for every category (decision 5).

### 3. Two versions, each for one thing

- `GENERATOR_VERSION` is `0.2.0` and now means: the generator would build different *trees* for
  the same seed and request.
- The producer's version is the installed python-docx, a plus sign and a renderer revision
  (`1.2.0+r2`). python-docx alone does not say what a document looks like; the module that drives
  it decides which parts and elements are written. Without the revision, a corpus rendered by an
  older renderer would be reported as "does not come from its ground truth", which would be a
  false accusation; with it, validation says the document was not re-rendered and why. V10 treats
  both cases as provenance that cannot be shown (ADR 0020).

Alternative rejected: let the generator version stand for the renderer too. A second producer
would then have no version of its own.

### 4. What each category is

Shares are what the builders and reviewers measured over 200 documents of the category (seed
2026, indices 0 to 199). A corpus of 200 holds the first 25 of each category.

| Category | Documents | Guaranteed in every document |
|---|---|---|
| `deep-headings` | manuals, specifications, house rules, staff handbooks | 9 to 160 headings on at least four levels, short paragraphs between them, nothing else |
| `nested-lists` | checklists, procedures, agendas, requirement lists, packing lists | at least two lists; the deepest nests exactly as planned (2 to 5 levels) |
| `tables-simple` | price lists, events, timetables, measurements, comparisons, contacts, budgets, tasks, fact sheets | one to four tables, no merged cell |
| `tables-merged` | the same kinds | at least one table built around one kind of merge; the kind rotates with the document index |
| `footnotes` | reports, articles, terms and conditions | 2 to 40 footnotes; the text is unchanged with the references removed |
| `header-footer` | letters, memos, reports | a header, a footer or both; first-page and even-page variants only when the body is long enough to show every slot |
| `mixed-long` | manuals, specifications, house rules, handbooks of 3,500 to 9,000 words | title and at least three heading levels, two or more lists (one nested), two or more tables, three or more footnotes, a header or footer |

Further facts a reader of results should know:

- **deep-headings.** About a fifth of the documents skip a heading level on purpose, as real
  documents do. A little under half type their numbering into the heading text ("2.3.1
  Wartungsplan", "§ 4 Nachtruhe"; 11 of the 25 in a corpus of 200, and 14 of the 25 `mixed-long`
  documents, which use the same outlines); it is visible text and so part of the ground truth.
  Heading texts are distinct within a document.
- **nested-lists.** Numbered and bulleted lists nest under each other in both directions. Nested
  lists may have a single item (a note under a step); top-level lists have at least two.
- **tables-merged.** Group headers, category columns and rows, equal values merged down a column
  or across a row, notes, blocks of 2 x 2 or more and merged empty cells all occur. One document
  in 25 has a row covered entirely from above (a timetable break over two slots).
- **footnotes.** Most references follow a sentence or clause; a minority sits after a word, inside
  emphasis, at the end of a heading or list item, or as two adjacent references. 12 % of notes have
  two paragraphs.
- **header-footer.** About a quarter of the documents have a running title: the header repeats the
  title heading. Every other region line differs from every heading, body paragraph and other
  region line of its document.
- **mixed-long.** Lists and tables stand inside sections, right after a heading, between
  paragraphs or right before the next heading, so all twelve transitions between different block
  types occur within 25 documents. Footnote references also sit in list items, table cells and
  headings.

### 5. What the generator never writes, and why

Each of these would make the ground truth ambiguous, or would need a decision the policy has not
made. They are properties of this corpus that limit what a result says. The tests of the
category that builds the construct assert each one; the first three were also measured over all
eight categories of the 200-document corpus of seed 2026, where none occurs:

- two bulleted lists directly after each other (the DOCX would show one list);
- a list item whose text starts like a list marker ("1.", "a)", a dash, a bullet);
- a header or footer line that looks like a page number (policy §2 leaves page numbers out);
- the address of a link as visible text (how a URL tokenizes and whether an autolink is text is
  not decided). No visible text of that corpus contains "http://" or "https://". The one
  exception is a letterhead footer, which may name a mail address and a web address as plain
  text ("info@example.net · www.example.com"; 3 documents of the 200);
- a footnote reference with text of its own, and a footnote that does not start with a letter;
- footnotes together with headers or footers outside `mixed-long`, and tables in either of those
  two categories.

Length: `nested-lists` plans its length in printed lines, because a one-word item fills a line. Its
documents are therefore longer on the page than their word-based length tag says (72 % are tagged
short; the longest is about 19 pages).

### 6. How the work was checked

- Every category has a test file that measures the brief's requirements on generated trees,
  renders documents with the producer and reads them back with the independent reader
  (`tests/support/docx_text.py`), and checks determinism in fresh processes under several hash
  seeds.
- Three of the five builders wrote a first version before their tests, against the brief's order.
  The ground rule "tests first" names scorers and verify checks; it is recorded here because the
  briefs asked for it. Every requirement has a test now, and the reviewers confirmed by breaking
  the builders that the key tests fire.
- With all eight categories registered, `docularity corpus generate --seed 2026 --size 200`
  writes 200 documents in 8 seconds and `docularity corpus validate` re-renders and regenerates
  all of them without a finding.

| Category | Words (min / median / max) |
|---|---|
| `prose` | 173 / 608 / 6,972 |
| `deep-headings` | 288 / 908 / 7,018 |
| `nested-lists` | 236 / 522 / 4,081 |
| `tables-simple` | 63 / 494 / 4,629 |
| `tables-merged` | 69 / 394 / 4,116 |
| `footnotes` | 330 / 1,003 / 3,476 |
| `header-footer` | 280 / 689 / 4,035 |
| `mixed-long` | 3,631 / 5,819 / 8,284 |

Languages over the 200 documents: 93 German, 71 English, 36 mixed. Stored uncompressed (ADR 0003),
the corpus takes about 175 MB.

## Open before the corpus is pinned

None of these affects a score's integrity: text is scored as a multiset and the structures are
correct. They affect how much the documents read like real ones, and three of them (marked ▲) can
change which engines look good on a per-tag view. Changing any of them changes the trees, so it
must happen before a corpus hash is pinned for a run that is shared, and it bumps
`GENERATOR_VERSION`. **None has been started.**

Found by the reviewers and not repaired:

1. **Repetition (rated major by two reviewers).** The vocabulary is too small for long documents.
   - `nested-lists`: 20 to 29 item texts per kind and language, dealt per list. A 15-page document
     repeats 225 of its 498 item texts.
   - `mixed-long` and long `deep-headings` documents: 38 sentence templates per genre and
     language for 250 to 400 sentences; the most frequent sentence opening occurs 23 times per
     document on average.
   - `footnotes`: terms documents are written from 26 clauses per language.
   Proposed: at least 80 item texts and about 120 sentence templates per kind, genre and language,
   dealt per document so that a text repeats only once its pool is used up, with a test that caps
   repetition per document.
2. **Topic fit.** Sections do not always match their headings; composed parts of `mixed-long` do
   not always fit the document (a school timetable in house rules); lead-ins of lists can
   contradict their section title; from the third list level down all levels share one vocabulary.
3. **Near-real names.** Two names in the shared pools are close to real brands. They should be
   replaced by clearly invented ones.
4. ▲ **Check marks count as emoji.** The yes/no marks of tables (✓, ✔, ✘) tag a document
   `feature:emoji`. Either narrow the tag's definition or accept it and say so.
5. ▲ **Footnote references after digits in table cells** (27 % of the cell references in
   `mixed-long`): an engine that writes the mark as a plain digit turns "944" into "9441".
   Realistic on amounts, odd on dates and extensions. Either restrict where they sit or keep them
   as deliberate stress and say so.
6. ▲ **Mid-sentence footnote references** often follow an adjective or numeral rather than a term.
7. `table_section` raises once a genre's six to eight table headings are used up. `mixed-long`
   stays below that (5,000 documents built without a refusal), but nothing enforces it.
8. One test of `tables-merged` cannot fail in its second half, and its name promises more than
   it checks.

Questions for the maintainer that came out of this work are in `docs/checkpoints/M2.md`
(Q53 to Q57): a header that repeats the title, odd and even headers without a first-page variant,
typed section numbers in headings, opening sample documents in a word processor, and the emoji
tag.

## Alternatives considered

- **A tag rule per category** (the skip tag set by the outline builder only). Rejected: the same
  tree would be tagged differently in `mixed-long`.
- **Keeping the refusal for categories without a builder.** Rejected: with all eight built it
  could never fire, and code that cannot run cannot be tested honestly.
- **Splitting `table_blocks.py`** (about 2,300 lines: nine kinds of table, layout and merges,
  document composition). Left as one module in clearly separated sections; a split is a refactoring
  that changes no document.
