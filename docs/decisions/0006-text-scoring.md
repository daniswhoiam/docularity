# 0006 — Text scoring: normalization, tokenizer, projection and `text_f1`

- **Status:** accepted for M0, revised after the independent M0 review (scorer 1.1.0, projection 2)
  and after the M1 review of the heading and table scorers (projection 3).
  Items marked **for the maintainer** read the representation policy where it leaves room
  (CLAUDE.md: ask-first); they are applied provisionally by the maintainer's decision of 2026-11-30
- **Date:** 2026-11-30
- **Code:** `src/docularity/scoring/` (`normalize.py`, `tokens.py`, `html_dom.py`, `reference.py`,
  `candidate.py`, `metrics/text_f1.py`, `reference_markdown.py`, `fixtures.py`)
- **Sources:** SPEC §3.5 and §3.6; `docs/representation-policy.md` 0.1; the CommonMark
  specification (commonmark.org) and GitHub Flavored Markdown specification for what counts as
  Markdown syntax; the WHATWG HTML standard for HTML parsing, via the libraries in ADR 0001.
  No other benchmark's code or scorer was read.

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
interaction: text in `head`, `script`, `style`, `template`, `title`, `noscript`, `iframe`,
`canvas`, `datalist`, `noembed`, `noframes`, in a `dialog` that is not open, in a `details`
element that is not open (except its summary), in any element with the `hidden` attribute, and in
comments is left out. The HTML is parsed the way a browser with scripting parses it, so the
content of `noscript` is inert text wherever it stands. A frameset document shows no text. One
leading U+FEFF is a byte order signature, not content.
*For the maintainer:* the policy says "visible" without naming a renderer; CSS (`display:none`)
is not interpreted.
*Known limit:* the HTML parser in use does not implement the `template` element. A `template`
standing directly in a table or a paragraph does not keep its content inert there, as a browser
would; elsewhere its content is left out. No converter writes `template` elements.

**Limits, refused loudly.** The Markdown parser silently discards text nested deeper than 200
block levels, and HTML5 tree construction walks the stack of open elements for most tags. Output
that nests Markdown blocks to the parser's limit, opens more than 512 elements inside one
another, or puts so many elements at great depth that the sum of their depths exceeds 20
million, is refused with an error; scoring then stops and names the attempt. So does any
unexpected failure inside the scorers. Nothing is scored on a guess and nothing is dropped. The
depth is measured on the parser's own stack while it parses. (Projection 2 counted tags in the
source before parsing, which the M1 review showed to be wrong both ways: elements the parser
leaves open were not counted, and elements it closes by itself were.)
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

### `text_f1` (scorer version 1.1.0)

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
     Each element is read both ways and the reading with the higher F1 is used (benefit of the
     doubt). The search is deterministic and local; a word's readings are tried exhaustively.
   - Text set apart as a marker never matches a reference token (version 1.0.0 let it; the
     reviewer showed a marker could then hide a dropped number).
   - A document with n footnotes may carry 3·n marker elements for free (reference, label in
     front of the note, link back). Further ones, and all of them in a document without
     footnotes, count as added content.
   *Consequence:* an engine that types markers as plain text (`word1`, `[1]`) is penalized a
   little; see the `bare-text-markers` fixture. *Alternative:* also forgive bare bracketed numbers
   next to footnote positions, which needs positional alignment with the ground truth.
4. **F1 is computed as `2·matched / (n_output + n_reference)`,** one division on integers, so a
   perfect output scores exactly 1.0 and rounding cannot push F1 outside [min(P, R), max(P, R)].

### Validation (SPEC §3.6)

- Fixtures in `tests/fixtures/scorers/` state bounds per case; format in its README. The
  implementer's fixtures cover perfect output, each sanctioned alternative, and known-bad outputs
  with bounds derived by hand from the definition.
- Property tests: a tree's reference rendering scores exactly 1.0 (over trees with hostile text:
  syntax characters, odd whitespace, combining marks, emoji, marker-shaped links); deleting output
  never raises recall; adding output the reference lacks never raises precision.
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

## Known limits

- The choice of reading for marker-shaped elements is a deterministic local search (two starts,
  one pass each, exhaustive within a word of up to six such elements), not a global optimum.
- `text_f1` is a bag of tokens. A token of one header repetition can stand in for a missing token
  elsewhere, and a number read as content can stand in for a dropped number. Position-aware
  scoring is out of scope for slice 1.
- A marker typed as ordinary text ("Aufbau1", "[1]", Pandoc's `^1^`) is content.
- The Markdown dialect is what the parser implements: CommonMark, GFM tables, `~~` strikethrough
  (GFM also allows a single `~`, the parser does not), footnotes in the Pandoc style.
- Unicode categories and NFC come from the interpreter's Unicode database, and parsing from
  markdown-it-py, mdit-py-plugins and html5lib. Their versions are recorded in the scoring part
  of the receipt, and V4 names them when a re-scoring does not reproduce the stored scores.
