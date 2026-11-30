# 0006 — Text scoring: normalization, tokenizer, projection and `text_f1`

- **Status:** accepted for M0, revised after the independent M0 review (scorer 1.1.0, projection 2),
  after the M1 review of the heading and table scorers (projection 3), and after the second
  adversarial review (scorer 1.2.0, projection 4; see "Rework after the second review").
  Items marked **for the maintainer** read the representation policy where it leaves room
  (CLAUDE.md: ask-first); they are applied provisionally by the maintainer's decision of 2026-11-30
- **Date:** 2026-11-30
- **Code:** `src/docularity/scoring/` (`normalize.py`, `tokens.py`, `html_dom.py`, `reference.py`,
  `candidate.py`, `pieces.py`, `lattice.py`, `noted.py`, `matching.py`, `metrics/text_f1.py`,
  `reference_markdown.py`, `fixtures.py`)
- **Sources:** SPEC §3.5 and §3.6; `docs/representation-policy.md` 0.1; the CommonMark
  specification (commonmark.org) and GitHub Flavored Markdown specification for what counts as
  Markdown syntax; the WHATWG HTML standard for HTML parsing, via the libraries in ADR 0001, and
  for what a browser renders (section 15.3.1 "Hidden elements", 15.4 "Replaced elements",
  4.8.7 "The object element", 4.8.9 "The video element"); Unicode Standard Annex #15 (Unicode
  Normalization Forms) for where NFC can change text; J. Edmonds and R. M. Karp (1972) for
  successive shortest augmenting paths. No other benchmark's code or scorer was read.

## Context

`text_f1` is "token-level precision, recall and F1 over the multiset of tokens", after the
normalization of policy §5. The policy delegates the exact tokenizer to code and sanctions several
representations that a naive token count would punish.

## Decision

### Projection: parse, do not strip (policy §5 steps 1 and 2)

Engine output is rendered with a CommonMark parser plus GFM tables, strikethrough and footnotes
(raw HTML passed through), and the result is parsed with an HTML5 parser. Every view is read off
that one tree. Syntax is therefore parsed away rather than removed with patterns, escapes and
entities are resolved by the parsers, and a pipe table and an HTML table are the same thing to
every scorer. Text in `head`, `script`, `style`, `template`, `title` and comments is not visible
and is left out; image alt text is left out (policy §2: images are not in slice 1). Block
elements separate words; inline elements do not (`un**believ**able` is one token).

**Rendering must not lose text the output contains.** A stock renderer hides text in two places
that the policy does not call syntax, and both are corrected in the projection:

- *Footnote definitions nobody refers to.* The footnote extension deletes them (and all but the
  last of several definitions sharing a label). The policy makes the reference marker optional,
  so every definition is rendered where it stands, referenced or not.
- *Pipe-table cells beyond the header row's width.* GFM drops them. Policy §5 says to strip the
  pipes, not what stands between them, so the cells are kept and the row is simply longer.

**What counts as visible** is what a browser shows by default, without style sheets and without
interaction (WHATWG HTML, section 15 "Rendering"). Left out are:

- the elements the user agent style sheet of section 15.3.1 sets to `display: none`: `area`,
  `base`, `basefont`, `datalist`, `head`, `link`, `meta`, `noembed`, `noframes`, `param`, `rp`,
  `script`, `style`, `template`, `title`, and any element with the `hidden` attribute (with
  `hidden="until-found"` the content is not shown either until a search finds it);
- `noscript`, because the HTML is parsed the way a browser with scripting parses it (its content
  is inert text wherever it stands), and `dialog` that is not open;
- the content of the replaced elements of section 15.4 that a browser does not render: `video`
  and `audio` ("User agents should not show this content to the user", 4.8.9), `iframe`, `embed`,
  `canvas` (which represents embedded content where scripting is enabled), and `object` with a
  `data` attribute (an `object` shows its content only as fallback when it cannot show its
  resource, 4.8.7; one without `data` shows its content);
- the content of the widgets of section 15.5 that draw something else in its place: `meter`
  ("with its contents depicting a gauge", 15.5.14) and `progress` (a progress bar, 15.5.15);
- in a `details` element that is not open, everything but its first `summary`: the text before
  and after the summary as well (1.1.0 read the text after it as visible);
- comments. A frameset document shows no text. One leading U+FEFF is a byte order signature,
  not content.

*For the maintainer:* the policy says "visible" without naming a renderer; CSS (`display:none`)
is not interpreted, and the `object` reading assumes the resource it names can be shown.
Markup that a browser's parser rearranges is read as rearranged: `<p><video><h2>…` closes the
paragraph, and with it the video, before the heading, so that heading is visible.
*Known limit:* the HTML parser in use does not implement the `template` element. A `template`
standing directly in a table or a paragraph does not keep its content inert there, as a browser
would; elsewhere its content is left out. No converter writes `template` elements.
*Known limit:* a `select` shown as a drop-down box shows only the label of its selected option
(15.5.16); the projection reads the text of every option. No converter writes form controls.

**Limits, refused loudly.** The Markdown parser silently discards text nested deeper than 200
block levels, and HTML5 tree construction walks the stack of open elements for most tokens. Output
that nests Markdown blocks to the parser's limit, opens more than 512 elements inside one
another, or makes the parser process so many tokens at great depth that the sum, over every
token it processes (start tags, end tags, text, comments), of the number of elements open at
that moment exceeds 20 million, is refused with an error; scoring then stops and names the
attempt. So does any unexpected failure inside the scorers. Nothing is scored on a guess and
nothing is dropped. Depth and work are measured on the parser's own stack while it parses.
(Projection 2 counted tags in the source before parsing, which the M1 review showed to be wrong
both ways. Projection 3 charged only pushes, so end tags walked a deep stack for free: a megabyte
of `</h1>` at depth 509 parsed for a minute. Projection 4 charges every token; that megabyte is
refused after about 11 s, a megabyte of ordinary paragraphs parses in 0.6 s.)
*For the maintainer:* whether such an attempt should instead be recorded as a failure (score 0)
is a contract question; today the run stays unscored until someone looks.

### Normalization (policy §5 steps 3 to 6), normalizer version 1

NFC; typographic double quotes including `„` and guillemets to `"`; typographic single quotes and
apostrophes to `'`; en and em dash to `-`; every Unicode whitespace character to a space; collapse
and trim. Nothing else is mapped: the ellipsis, the minus sign, the Unicode hyphen and superscript
digits stay as they are, because the policy names exactly quotes, apostrophes, en/em dashes and
spaces.

### Tokenizer (policy §5 step 7), tokenizer version 1

Whitespace separates tokens. Every character of general category `P*` is a token of its own.
Everything else (letters, digits, marks, symbols, emoji) forms maximal runs.
**For the maintainer:** symbols (category `S*`, including `+`, `<`, `=`, `°`, currency signs and
emoji) are *not* boundaries, following the policy's wording "Unicode punctuation boundaries". So
`C++`, `a<b` and an emoji glued to a word are single tokens. The alternative, splitting on symbols
as well, would localize the damage when an engine drops an emoji that is glued to a word.

### `text_f1` (scorer version 1.2.0)

The full definition is the docstring of `metrics/text_f1.py`. The parts that implement policy
rather than arithmetic:

1. **Sanctioned repetition is whole texts.** The reference lists the texts an output may repeat:
   each distinct header or footer text, any number of times (policy §2, "counts once, even if
   the engine repeats it"), and the value of a merged cell covering k positions, k − 1 more times
   (policy §4.1, "duplicated"). Whole occurrences of such a token sequence beyond the reference's
   own are absorbed: neither correct nor wrong. A fragment is not a repetition, so a covered cell
   holding part of the value is "a different value", an error. (Version 1.0.0 allowed merged-cell
   tokens singly; the independent reviewer's fixture showed that this forgave fragments.)
2. **Flattened tables keep all their tokens,** so `text_f1` does not depend on table structure;
   the table metrics do.
3. **Footnote reference markers (policy §2), for the maintainer.** Output text is
   *marker-shaped* if its markup or its characters say so: a `<sup>`, or a link to a fragment of
   the same document, whose whole text is a number, a letter, a roman numeral or a symbol such as
   `*` or `†`, or several of these separated by commas, semicolons or hyphens ("1,2", "1-3"),
   optionally bracketed, or (for links) a back arrow; and, since projection 3, a run of Unicode
   superscript digits wherever it stands ("Aufbau¹"), the plain-text way of writing a marker.
   Markdown footnote syntax renders to the first two shapes. Class attributes play no part,
   because raw HTML can set any class. Ordinary digits and letters in running text are never
   guessed to be markers ("Aufbau1", "[1]").
   *Superscript digits and combined markers were added on the recommendation of all three
   independent reviewers of the M1 scorers; the reading stays open both ways, so "m²" as content
   is not harmed, and in a document without footnotes such text is always content.*
   - Marker-shaped text is not thrown away: a table of contents links page numbers the same way.
     An element's text is kept in place or set apart; which, is decided with the ground truth in
     hand, without a search (see "Choosing the reading" below).
   - Text set apart as a marker never matches a reference token (version 1.0.0 let it; the
     reviewer showed a marker could then hide a dropped number). The one exception is step (d)
     below, for words made of marker-shaped elements alone.
   - A document with n footnotes may carry 3·n marker elements for free (reference, label in
     front of the note, link back). An element counts as a marker element if any of its text was
     set apart, once, however many words its text touches. Further ones, and all of them in a
     document without footnotes, count as added content: the text of theirs that was set apart.
   *Consequence:* an engine that types markers as plain text (`word1`, `[1]`) is penalized a
   little; see the `bare-text-markers` fixture. *Alternative:* also forgive bare bracketed numbers
   next to footnote positions, which needs positional alignment with the ground truth.
4. **F1 is computed as `2·matched / (n_output + n_reference)`,** one division on integers, so a
   perfect output scores exactly 1.0 and rounding cannot push F1 outside [min(P, R), max(P, R)].
5. **Choosing the reading** (1.2.0; 1.1.0 searched, see "Rework after the second review"). The
   output's words are whitespace-delimited; a word with marker-shaped elements can be read with
   each element kept or set apart. The reference's text is also cut into words
   (`TextReference.words`: each run normalized and cut at whitespace, a footnote reference
   contributing nothing, so text on both sides of it is one word).
   - (a) A word without such elements is running text.
   - (b) A word *spells* a reference word if one of its readings, normalized as a whole, is that
     word. Each reference word can be spelled as often as it occurs, less the plain output words
     equal to it, plus once per further copy of a header or footer text the document carries more
     than once. Words are placed on the words they spell (`matching.best_placement`): most words
     with text of their own first, then most other words, then the most elements kept in the
     words placed (for the same words placed, the fewest set apart); words are added in output
     order along cheapest augmenting paths, and an earlier word keeps its place unless moving it
     gains something. A placed word takes the reading that spells its word
     and sets apart the fewest elements, keeping an earlier element rather than a later one.
   - (c) Other words with text of their own, in output order: of the readings that keep or set
     apart each element (every combination if the word has at most 6 elements, otherwise all
     kept and all set apart), the one matching the most reference tokens not yet matched, then
     the one with the fewest tokens, then the one setting apart the fewest elements, then the one
     keeping earlier elements.
   - (d) Other words made of elements only: each token is running text if the reference still
     holds an unmatched token like it, otherwise it is set apart.
   - Sanctioned repetition (1) is found once, on the chosen reading.

   *Why a tree's own reference rendering scores 1.0 (SPEC 3.6):* each word of the rendering is a
   word of the reference, or such a word with footnote markers glued to it or with marker-shaped
   content (a linked letter, a superscript digit), which spells it with the markers set apart and
   the content kept, or a word of markers alone (a back link, a note label). Placing every word
   on the word it stands for places every word with text of its own and as many others as can be
   placed, and uses every reference word exactly as often as (b) allows. Every placement (b) can
   choose is therefore as good: it fills the same numbers, so the running text is exactly the
   reference, and it sets apart no more elements than the rendering's markers, at most two per
   footnote, within the budget of three. Nothing is left for (c) and (d). (The argument needs
   each marker-shaped element to be either a marker or content: a footnote reference inside a
   linked number in a table cell is rendered as one element that is both, the known limit
   "a marker-shaped element inside another" below.) Hypothesis checks this
   on trees rich in superscript digits, marker-shaped links glued and standing alone, many
   references in one word and one unit, references in empty cells and empty headings (8,000
   fresh examples while the rule was written, 300 derandomized in the suite).

   *Where it is more lenient than deciding whole elements, and why that is acceptable:*
   - decisions are made per word, so an element whose text holds whitespace (`<sup>1, 2</sup>`)
     may be kept in one word and set apart in the next. It counts against the budget once. For
     the bag of tokens this metric is, the reading of each word is what matters; whole-element
     decisions are made where a unit is compared exactly (headings, cells, ADR 0014);
   - in (d), a token of a marker-only word can match a reference token while the rest of the
     element is set apart (`[1]` contributing its `1`). The element then counts against the
     budget, so its other tokens cost precision once the document's markers are used up, and the
     token matched is one the reference holds and nothing else in the output accounts for. This
     is the reviewer's concern of 1.0.0 (a marker hiding a dropped number) in a narrow form: only
     a marker standing alone can do it, only for a number the output lacks elsewhere.

   *Cost:* (a) to (d) take time proportional to the output: whether a word spells a reference
   word is decided on the word's reading lattice walked along a trie of the reference's words
   (`lattice.spelled`), so a word of 12,000 superscript digits costs what its length costs; the
   placement adds each word by one Dijkstra search over the words it competes with
   (interchangeable words are visited once); (c) tries at most 64 readings of a word. 1.1.0 took
   25 s for one word of 12,000 superscript digits and quadratic time in general.

### Validation (SPEC §3.6)

- Fixtures in `tests/fixtures/scorers/` state bounds per case; format in its README. The
  implementer's fixtures cover perfect output, each sanctioned alternative, and known-bad outputs
  with bounds derived by hand from the definition.
- Property tests: a tree's reference rendering scores exactly 1.0 (over trees with hostile text:
  syntax characters, odd whitespace, combining marks, emoji, Unicode superscript digits, texts
  shaped like markers on their own and as links into the document, glued and standing alone,
  several footnote references in one word, more than three in one unit, references in empty
  cells and in headings that hold nothing else); deleting output never raises recall; adding
  output the reference lacks never raises precision. The reading model is checked against
  listing every reading (`test_lattice.py`), the placement against exhaustive search
  (`test_matching.py`).
  "Adding content never increases precision" is tested for content the reference does not
  contain. Adding a token the output was missing raises precision by definition.
- `reference_markdown.py` renders a tree as one faithful Markdown output. It exists for these
  tests and for fixtures. It is never ground truth and never compared with engine output.

Property testing changed the scorer three times before M0 closed: an early header-repeat rule
deleted tokens and let a deletion raise recall; dropping marker-shaped text lost real content; and
a marker-shaped element glued to a word changes tokenization. Each is now a regression test.

**Independent review (SPEC §3.6, fixture authorship).** A scorer-reviewer who had not written the
scorer wrote 77 cases in eight `reviewer-*.yaml` files, deriving every expectation by hand before
running anything. 75 agreed with version 1.0.0 down to the internal counts; 2 did not and were
right (unreferenced footnote definitions vanished; fragments of merged values were forgiven).
A second reviewer attacked the scorer and had 8 findings confirmed by a third agent. Version
1.1.0 and projection 2 are the result; all 77 reviewer cases and the implementer's cases pass.

## Rework after the second review

**What was wrong (1.1.0).** The reading of marker-shaped elements was a local search that
re-tallied the whole document for every reading it tried: with plain superscript digits
(marker-shaped since projection 3) scoring took hours per megabyte (finding 1). It missed the
reading that scores 1.0 on a tree's own reference rendering when superscript digits stood next to
real markers (finding 3). A word with more than six marker-shaped elements was read only all kept
or all set apart (finding 2), and an element with a space inside was cut into parts that were
decided independently (finding 12). Text after the summary of a closed `details`, and the
content of `video` and `audio`, was read as visible (finding 4). The bound on parser work charged
pushes only (finding 7).

**What the definition is now.** Readings are decided by the rule of section 5 above, without a
search; a reference rendering scores 1.0 by the argument given there. Marker-shaped elements are
numbered in the projection, so every comparison knows which parts belong to one element. Exact
comparisons of units (headings and cells) use one reading model, `lattice.py`: a text with
optional parts (an output element kept or set apart, a ground-truth note placed inline or not) is
a small lattice whose nodes are what normalization still has pending; two lattices have a reading
with the same tokens exactly when a walk through both in step reaches both ends, comparing
normalized characters and word boundaries between characters that are not punctuation. This is
exact for any number of elements and notes: normalization is applied to the text as a whole, cut
only before characters across which NFC never changes anything (a starter that never combines
with what precedes it, Unicode Standard Annex #15), and tokens are recovered from characters and
boundaries. It is checked against listing every reading on 4,000 random units with up to six
elements and three notes, including combining marks, Hangul jamo and an Oriya vowel sign that
compose across part boundaries. The visible-text rules follow the WHATWG rendering section (see
"What counts as visible"). Projection 4; scorer 1.2.0. The richer trees of the property test
also found a defect in the reference rendering itself: a list item without text was written as
`1. ` and, since an empty list item cannot interrupt a paragraph (CommonMark), read as part of the
item above; it is now written with an HTML comment, which shows nothing.

**Measured** (CPython 3.12, Apple silicon; before = 1.1.0, after = 1.2.0, `text_f1` only):

| Output | Before | After |
|---|---|---|
| "Kapitel" + 12,000 superscript digits in one word | 25.5 s | 0.05 s |
| 1,000 words with six superscript runs each | 12.9 s | 0.57 s |
| "Fläche 10 m² " × 8,000 (100 KB), header in the ground truth | 12.4 s | 0.21 s |
| 1 MB of `</h1>` at depth 509 (parsing) | 60 s, accepted | 11 s, refused |

**Limits that remain.** Step (c) tries every reading only for words with at most six
marker-shaped elements (all kept and all set apart beyond); it is used only for words that spell
no reference word, so it does not touch the property of SPEC 3.6. Ties in step (b) are decided by
the order in which words are added (fixed, output order), not by a rule stated independently of
the algorithm. The leniencies named in section 5. And, found by the independent review of this
rework. The reviewer judged them against the prose corpus of M1, which reaches none of them. In
the 200 documents of all eight categories (seed 2026, generator 0.2.0) no link points into the
document and no text holds a superscript digit, so the first is not reached there either; the
second is, by one document: a `mixed-long` table has a merged cell with a footnote reference,
and for an engine that repeats the merged value and keeps the marker, the repeated copies of that
cell's text count as added text.

- *A marker-shaped element inside another.* An element is marker-shaped by its whole visible
  text, and its descendants are not looked at, so a linked number that holds a footnote marker
  (`<a href="#a1">2<sup>1</sup></a>`, text "21") is one element: "21" or nothing, never "2". A
  valid tree with a footnote reference inside a link to a fragment of the document, in a table
  cell, is rendered exactly so, and its own reference rendering does not score 1.0 (the cell
  "Tabelle [2 + reference](#a1)": `text_f1` 0.889, `table_cell_f1` 0.5, `teds` 0.875). The same
  holds for such a link in an HTML heading. Open question below.
- *A sanctioned repetition of a text that holds marker-shaped elements.* Step (b) gives a word
  room only as often as the reference holds its word (plus repeated header copies), so the extra
  copy of a repeated text is read by steps (c) and (d), which do not know that it is a
  repetition: the duplicated form of a merged cell with the marker kept in a copy
  (`| Wert<sup>1</sup> | … |` over `| Wert | … |`) scores 0.909 instead of 1.0 (1.1.0: 1.0), and a
  footer repeated by the engine whose text holds a marker-shaped link (`[1, 2](#x)`) has the
  extra copy's link set apart, so the copy is no longer a whole repetition (0.667 instead of 1.0
  in a three-token document). Open question below.
- *Cost of step (c).* A word with six marker-shaped elements and text of its own that spells no
  reference word is read 64 ways; a megabyte of such words (`a¹b¹c¹d¹e¹f¹`, all different) takes
  about 14 s in `text_f1` (23 s before the review stopped tokenizing the text set apart for each
  reading). Linear, and bounded by 64 readings per word.
- *Parser work.* The bound charges each token the depth of the stack once, but html5lib walks the
  stack once for each of h1 to h6 when it meets an end tag `</h1>` to `</h6>`; so a document the
  bound accepts can still spend about 11 s parsing (a megabyte of `</h1>` at depth 95 is
  accepted after 11 s; at depth 509 it is refused after 11 s). This is a bound per document, not
  per megabyte.

**Open questions** (for the maintainer; nothing here was changed): whether each part of a
combined marker (`<sup>1,2</sup>`) should count against the 3-per-footnote budget
(combined-marker-budget); whether superscript runs joined by an ordinary comma (`¹,²`) or a
superscript digit directly after content that ends in one (`m²¹`) are markers
(plain-superscript-markers).
From the independent review of the rework: how a marker-shaped element that holds another is
read (options: (a) as today, one element; (b) the innermost marker-shaped elements decide, the
rest of the outer text is content, which costs `<sup>[<a href="#fn1">1</a>]</sup>` its brackets;
(c) the outer element is set apart as a whole or kept, and if kept its inner elements are decided
on their own; recommended (c), which needs readings with nested choices); and how a sanctioned
repetition is found when the repeated text holds marker-shaped elements (recommended: look for
whole occurrences of each repeatable text on the readings of the output's words, as step (b)
spells words, before steps (c) and (d), and read the words of a surplus occurrence the way that
spells it; the brief's alternative, finding repetitions on the reading with every element set
apart, misses the footer case).

**Independent review of the rework.** A reviewer who had not written the rework re-ran every
reproduction script against it (all text and heading findings hold, also on variations: 7 and 70
elements in one word, up to 8 references, `video` inside a `div`; the script's own
`<p><video><h2>` is not hidden in a browser either, as the implementer said), checked the
property of SPEC 3.6 on 48,000 fresh trees from the strategies and 12,000 from a generator of
their own (references inside emphasis and links, repeated headers, larger tables with several
merged cells and soft lines), compared the matcher with listing every reading on 60,000 random
units, fuzzed the two monotonicity properties of SPEC 3.6 on 12,000 marker-rich outputs (no
violation), and wrote 22 `text_f1` cases by hand (`reviewer2-*.yaml`, all met). Repairs: step (c)
no longer tokenizes the text it sets apart for every reading (same results, 1.6 times faster);
`meter` and `progress` are hidden. The limits it found and did not repair are listed under
"Limits that remain".

## Known limits

- The reading of marker-shaped elements is decided by the rule of section 5, which is lenient in
  the two ways named there; step (c) tries all readings only for words with up to six
  marker-shaped elements.
- A marker-shaped element inside another is not decided on its own, and a sanctioned repetition
  of a text that holds marker-shaped elements is not recognized as one (see "Limits that remain"
  above); both can put a faithful output below 1.0.
- `meter`, `progress` and everything the WHATWG rendering section hides are left out; a drop-down
  `select` is read with all its options.
- `text_f1` is a bag of tokens. A token of one header repetition can stand in for a missing token
  elsewhere, and a number read as content can stand in for a dropped number. Position-aware
  scoring is out of scope for slice 1.
- A marker typed as ordinary text ("Aufbau1", "[1]", Pandoc's `^1^`) is content.
- The Markdown dialect is what the parser implements: CommonMark, GFM tables, `~~` strikethrough
  (GFM also allows a single `~`, the parser does not), footnotes in the Pandoc style.
- Unicode categories and NFC come from the interpreter's Unicode database, and parsing from
  markdown-it-py, mdit-py-plugins and html5lib. Their versions are recorded in the scoring part
  of the receipt, and V4 names them when a re-scoring does not reproduce the stored scores.
