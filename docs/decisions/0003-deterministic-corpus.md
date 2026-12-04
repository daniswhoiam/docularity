# 0003 — Deterministic corpus generation

- **Status:** accepted (M0)
- **Date:** 2026-11-30
- **Code:** `src/docularity/rng.py`, `src/docularity/corpus/` (generator, categories, producers,
  `zipdet.py`, `validate.py`)

## Context

SPEC §3.2: "The generator *is* the benchmark, and it must be deterministic for a given seed." A run
spec pins the corpus by the hash of its manifest, and the manifest pins every document by hash, so
"deterministic" has to mean byte-identical files, on any machine, for the lifetime of a generator
version.

## Decision

1. **Own PRNG.** `Rng` is SplitMix64 with rejection sampling, written here, with pinned known-answer
   vectors. The generator never imports `random`: its algorithms other than `random()` may change
   between Python versions.
2. **One stream per document.** A document's content depends only on `(seed, category, index)`
   (`Rng.from_labels("docularity-corpus", seed, category, index)`). Growing or shrinking a corpus
   never changes the documents it shares with another size.
3. **Ids and layout.** `<category>-<index:03d>`; `docs/<id>.docx`, `gt/<id>.json`, `corpus.json`.
   `--size` is spread round-robin over the selected categories in SPEC order.
4. **Deterministic DOCX packages.** python-docx writes zip entries with the current time. After
   rendering, the package is repacked: same entry order, every entry dated 1980-01-01, fixed
   attributes, and **stored, not deflated**. Compressed bytes depend on the zlib build (zlib vs
   zlib-ng), stored bytes do not. Core properties are set to fixed values so no invisible metadata
   differs or can be mistaken for content.
5. **Ground truth first.** A tree is built, validated, written, and only then rendered. `corpus
   validate` re-renders every tree and compares hashes (`rerender-mismatch`), which proves each
   document comes from its tree and not the other way round.
6. **Original text.** The German and English pools are written for this project (MIT). Unicode
   stress (umlauts, ß, typographic quotes, dashes, no-break spaces, emoji including multi-codepoint
   ones) is drawn deliberately; a small dose of Markdown-significant characters appears as literal
   text (about one sentence in forty).

7. **One space after a footnote's automatic mark** (added in M2; *for the maintainer*, applied
   provisionally, because it bends "the document holds exactly what the tree holds"). A footnote
   in a rendered document starts with its automatic mark, followed by one plain space, followed
   by the note's text. The tree holds neither the mark nor the space. Word processors write this
   space whenever a footnote is inserted, so a document without it would show every note's
   number glued to its first word, which no document people write does. The space is not a
   token, so the text ground truth is the same with and without it. `corpus validate` and the
   producer's tests accept exactly this one run and nothing else. *Alternatives:* no space (the
   document then holds exactly the tree's characters, and is unlike any real one); a leading
   space in the tree's footnote text (the ground truth would then describe the producer).

## Consequences

- Stored packages are large: about 830 KB each, almost all of it the two style parts of the
  python-docx default template. 200 documents come to roughly 170 MB, which is not committed.
- Bytes still depend on the python-docx and lxml versions. Both are locked in `uv.lock`, and the
  manifest records `producer_version`; `corpus validate` reports `rerender-skipped` when the
  installed producer differs.

## Alternatives considered

- *Deflate with a fixed level.* Smaller files, identical on most machines, silently different on
  builds that link another zlib. A corpus hash that depends on the interpreter build defeats the pin.
- *Dropping the template's style parts.* Would shrink files, but departs from what python-docx
  writes, and "written by python-docx" is the producer the manifest claims.
- *The stdlib `random` module restricted to `random()`.* Documented as stable, but a private
  generator removes the question.
