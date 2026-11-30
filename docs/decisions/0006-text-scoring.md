# 0006 — Text scoring: normalization, tokenizer, projection and `text_f1`

- **Status:** accepted for M0; items marked **for the maintainer** read the representation policy
  where it leaves room (CLAUDE.md: ask-first)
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

The Markdown parser silently discards text nested deeper than its limit (200 levels). Output that
reaches the limit is refused with an error instead of being scored on partial text; scoring then
stops and names the attempt. Nothing is scored on a guess and nothing is dropped.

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

### `text_f1` (scorer version 1.0.0)

The full definition is the docstring of `metrics/text_f1.py`. The parts that implement policy
rather than arithmetic:

1. **Repeated headers and footers (policy §2).** Each distinct header or footer text is in the
   reference once. Whole repetitions of its token sequence in the output, beyond the number of its
   occurrences in the reference, are absorbed: neither correct nor wrong.
2. **Duplicated merged-cell values (policy §4.1).** A cell covering k positions makes each of its
   tokens optional k − 1 more times. Flattened tables keep all their tokens, so `text_f1` does not
   depend on table structure; the table metrics do.
3. **Footnote reference markers (policy §2), for the maintainer.** "Optional and neither rewarded
   nor penalized" needs a definition of what a marker is. An output element is *marker-shaped* if
   its markup says so: Markdown footnote syntax; a `<sup>` whose whole text is a number or a
   symbol such as `*` or `†`, optionally bracketed; or a link to a fragment of the same document
   whose whole text is such a marker or a back arrow. Bare text is never guessed to be a marker.
   Marker-shaped text is not thrown away, because a table of contents links page numbers the same
   way. It is read both ways and the reading that scores better is used, element by element
   (benefit of the doubt). Marker text that matches nothing is ignored if the document has
   footnotes, and counts as added content if it has none.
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

## Known limits

- The choice of reading for marker-shaped elements is a deterministic local search (two starts,
  one pass each), not an exhaustive one.
- Unicode categories and NFC come from the interpreter's Unicode database; its version is in the
  receipt.
