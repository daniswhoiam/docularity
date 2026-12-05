# Official reference values for TEDS, TEDS-S, GriTS-Con and GriTS-Top

S1.5 work package WP1 (`docs/slices/s1.5.md`). These fixtures hold what the official
implementations of the four table metrics return for a fixed set of table pairs. Docularity's
own `teds`, `teds_s`, `grits_con` and `grits_top` (WP3, WP4) are tested against them; under
S15-Q10 (a) they compute what the official code computes.

The official code was run once, in a Docker container without network, as the maintainer
approved on 2026-12-05 ("approved, and container is fine"; `docs/slices/s1.5-questions.md`,
"Approval of the plan"). It was never installed or run on the host. No line of it is in this
repository: the image fetches the two files by commit and hash when it is built, and the runner
is docularity's own code.

## Files

| File | What it is |
|---|---|
| `pairs.json` | 52 table pairs written for docularity, each with an id, one line saying what it shows, and the exact input of each implementation. Written by `write_pairs.py`. |
| `official_values.json` | For every pair: TEDS, TEDS-S, and GriTS (the eight numbers `grits_from_html` returns), or the exception the call raised. With the provenance of the run. |
| `pubtabnet_samples.json` | PubTabNet's 20 sample pairs and the pair of its demo notebook: ids, file hashes, the scores the notebook's saved output shows, and the TEDS and TEDS-S the container returns. No table of them. |
| `write_pairs.py` | Writes `pairs.json`. |
| `fetch_samples.py` | Downloads PubTabNet's `sample_gt.json`, `sample_pred.json` and `demo.ipynb` into `cache/` (ignored by git) and checks their SHA-256. |
| `regenerate.py` | Builds the image, runs it, and writes the two value files. |
| `image/Dockerfile`, `image/requirements.lock` | The reference image. |
| `image/runner.py` | Runs inside the image: reads the pairs, calls the official functions, writes what they return. |

The test `tests/reference/test_official_reference.py` checks the fixtures' shape and
consistency. It needs neither Docker, nor network, nor the official code.

### The pairs and the result records

Each pair has `teds` and `grits`, each with `true` (the reference) and `pred` (the prediction):

- **TEDS** reads a whole HTML document, `<html><body><table>...</table></body></html>`, and is
  called as `TEDS().evaluate(pred, true)` for `teds` and `TEDS(structure_only=True).evaluate(pred,
  true)` for `teds_s` (`src/metric.py`).
- **GriTS** reads the table alone as strict XML and is called as `grits_from_html(true, pred)`
  (`src/grits.py`). Its result is `grits_top`, `grits_precision_top`, `grits_recall_top`,
  `grits_top_upper_bound` and the same four for `con`.
- Both forms hold the same table string, except in `nbsp-vs-space`, where the TEDS form writes
  `&nbsp;` and the GriTS form `&#160;` (XML defines no `&nbsp;`). In
  `pred-not-well-formed-xml` the GriTS form is deliberately not XML, to record what the code
  does with it. The empty string stands for "no table at all".

A result is `{"value": ...}` when the call returned, or `{"raised", "message", "where"}` when
it raised; `where` lists the lines of the official files the exception passed through,
outermost first. `printed` and `warned` hold what the call printed or warned. A pair on which
the code raises stays in the fixtures with its exception; nothing is estimated, and no value
was computed by anything but the official functions.

## Provenance

Run on 2026-12-05.

| | |
|---|---|
| TEDS | github.com/ibm-aur-nlp/PubTabNet, commit `8ffde9024bd331f5a61c3c549fdf30dd3c3e43a5`, `src/metric.py`, SHA-256 `a9aedd313678b42e55b06c4b0a365d658ef495aaf3abb7fd6012a6e9f334f9f9`, Apache-2.0 |
| GriTS | github.com/microsoft/table-transformer, commit `16d124f616109746b7785f03085100f1f6247575`, `src/grits.py`, SHA-256 `75c13031657252c251f5d0b483aca2601e229a06d46e60d0aa3c739418f543d7`, MIT |
| Sample files | PubTabNet at the commit above, `src/sample_gt.json` `22d72df4…31476ce`, `src/sample_pred.json` `64b1658b…d91f3dce`, `src/demo.ipynb` `ac76eebb…c94e69568` (full hashes in `fetch_samples.py` and `pubtabnet_samples.json`) |
| Base image | `python:3.10.9-slim@sha256:76dd18d90a3d8710e091734bf2c9dd686d68747a51908db1e1f41e9a5ed4e2c5` (OCI index; Debian bullseye) |
| Python | CPython 3.10.9, linux/arm64 (aarch64) |
| Packages | apted 1.0.3, Distance 0.1.3 (pure Python, `distance._levenshtein`), lxml 4.9.2 (libxml2 2.9.14), numpy 1.24.2, PyMuPDF 1.21.1 (MuPDF 1.21.1), tqdm 4.65.0 |
| Image | `sha256:f9a24022be61ecc50b3bc4f8caeb3c7979c57893b4eecd3d34c44295aa9a1095`, Docker 29.8.0 |
| Run | `--network none --read-only --tmpfs /tmp`, inputs mounted read-only at `/in`, output at `/out`, as the harness runs adapters |

Every downloaded file was also checked against the git blob id GitHub lists for it at the
pinned commit. The image is built without the cache and with the flags of ADR 0026
(`SOURCE_DATE_EPOCH=0`, `rewrite-timestamp`, no attestations); two builds of the final inputs
gave the same digest. `official_values.json` records all of this under `provenance`, as the
container saw it.

### Choices made for the image

- **Python 3.10.9 with numpy 1.24.2, PyMuPDF 1.21.1 and tqdm 4.65.0**: the versions
  table-transformer's `environment.yml` pins at the commit above. PubTabNet's
  `src/requirements.txt` names apted, distance, lxml and tqdm without versions. apted 1.0.3 and
  Distance 0.1.3 are the only releases of each; lxml 4.9.2 is the release that was current when
  table-transformer's pins were made (February 2023). One image serves both implementations.
- **Every file pinned.** Packages by version and SHA-256 (`--require-hashes`, `--no-deps`,
  `pip check`); the two source files by `ADD --checksum`. Distance has only a source
  distribution and is built from it with the base image's own setuptools, without fetching
  anything for the build.
- **Nothing else of the repositories.** `metric.py` imports `parallel` (a sibling file in
  PubTabNet's `src/`) for `batch_evaluate` with several processes only. The runner provides a
  stand-in module whose one function refuses to run; nothing calls it. tqdm, which `metric.py`
  also imports, is installed.
- **No bytecode in the image.** With pip's `--compile`, two builds of the same inputs differed
  in 46 `.pyc` files (Python 3.10's own modules and pip's, imported while pip ran, and a few
  numpy and fitz files) and in nothing else, so the digest did not repeat. The image now holds no `.pyc`;
  Python compiles in memory at each start.
- **The directory of the official files is made before the `ADD`s**: `ADD --chmod=644` gave the
  directory it created the same mode, which the unprivileged user cannot enter.

## How to regenerate

From the repository root, with Docker running and about 1 GB free:

```
.venv/bin/python tests/reference/official/fetch_samples.py
.venv/bin/python tests/reference/official/write_pairs.py
.venv/bin/python tests/reference/official/regenerate.py
docker image rm docularity-reference-official:wp1
docker builder prune -f
.venv/bin/python -m pytest tests/reference
```

The build needs network (PyPI, Docker Hub, raw.githubusercontent.com); the run has none. To
add a pair, add it in `write_pairs.py` and regenerate. The values are the same on every run;
the image id changes only if `image/` changes.

## Results

- **Both implementations ran.** 52 pairs; TEDS and TEDS-S returned a value for 51 and raised
  for 1; GriTS returned values for 47 and raised for 5.
- **The notebook's 21 published scores are reproduced exactly**: the 20 sample pairs and the
  pair of the notebook's first cell, each equal to the last bit (`agreement` in
  `pubtabnet_samples.json`: 21 compared, 21 equal, largest difference 0.0). The notebook shows
  no TEDS-S; the container's TEDS-S for the 21 pairs is recorded beside them.

## Why the official code gives these values

Lines are those of the pinned files: `metric.py` is PubTabNet's `src/metric.py`, `grits.py`
table-transformer's `src/grits.py`. Each value below can be recomputed by hand from the reason
given.

### TEDS and TEDS-S

| Pair | Value | Why |
|---|---|---|
| `single-cell-text-differs` | TEDS 0.5 | The divisor is the larger count of elements *below* the table (`metric.py:125-127`): `tr` and `td`, 2. The cell costs 1, so 1 - 1/2. The paper's node count would include the table node (2/3). |
| `text-one-char` | 0.9791666666666666 | 12 elements (3 `tr`, 9 `td`); the cell costs the Levenshtein distance over the longer length (`metric.py:50`, `:57-58`), 1/4: 1 - 0.25/12. |
| `both-empty-same-position` | 1.0, GriTS-Con 1.0 | Two empty cells cost 0 (`metric.py:57-59`: the content is compared only if one is non-empty); GriTS gives two empty strings similarity 1 (`grits.py:218-219`). |
| `empty-prediction-string` | 0.0 | An empty prediction scores 0 before anything is parsed (`metric.py:114-115`). |
| `empty-prediction-table` | 0.0 | 0 elements against 12: every reference element is inserted, 1 - 12/12. |
| `empty-table-both` | raises `ZeroDivisionError` | Both tables have no element below them, so the divisor is 0 (`metric.py:127`, `:131`). |
| `th-vs-td` | 0.75, TEDS-S 0.75 | Only a `td` is a cell (`metric.py:89`); a `th` is another tag, so each of the three costs a rename of 1 (`metric.py:54-55`), in TEDS-S too. |
| `th-text-differs` | 1.0 | The text of a `th` is never read: content is collected for `td` only (`metric.py:89-99`), and a `th` becomes a node without content (`metric.py:101`). |
| `sections-true-only`, `sections-pred-only` | 0.8571428571428572 | `thead` and `tbody` are nodes where the HTML has them (`metric.py:100-106`): 14 elements against 12, two deletions. |
| `tbody-only-pred` | 0.9230769230769231 | One `tbody` node, one insertion over 13. |
| `thead-row-count-differs` | 0.7142857142857143 | Moving a row from the body section to the header section costs 4 of 14: the cheapest edit deletes both section nodes and inserts two new ones (their rows move up and back down), cheaper than moving a row with its three cells (8). |
| `bold-pred-only`, `italic-mid-word-pred-only` | 0.978021978021978, TEDS-S 1.0 | A formatting element inside a cell adds two tokens, `<b>` and `</b>` (`metric.py:75`, `:81`): 2/7 for the cell; it is also counted as an element (`metric.py:125`), so the divisor is 13. TEDS-S empties every cell (`metric.py:90-91`) and the distance is 0. |
| `sup-pred-only` | 0.9591836734693877 | The same with `sup`: 2/7 for the cell, divisor 7. |
| `line-break-in-cell`, `pred-not-well-formed-xml` | 0.9682539682539683 | A `br` is two tokens and the text after it is its tail (`metric.py:75`, `:81-83`): `New`, `<br>`, `</br>`, `York` against `New York`, 2/9; divisor 7. lxml's HTML parser reads `<br>` and `<br/>` alike. |
| `row-swapped` | 0.5833333333333333, TEDS-S 1.0 | Renaming the cells of the two rows into each other (5) is cheaper than deleting and inserting a row (8). |
| `combining-vs-precomposed` | 0.9333333333333333 | Tokens are code points (`metric.py:77`): `Café` is 4, `Cafe` with U+0301 is 5, distance 2. No Unicode normalization. |
| `non-ascii-umlaut` | 0.9722222222222222 | 1/6 per code point, divisor 6: lxml 4.9.2 decodes the Python string to characters, not bytes. |
| `whitespace-*`, `nbsp-vs-space` | 0.9666666666666667 to 0.9814814814814815 | Whitespace is not normalized: every space, line break and U+00A0 is a token. GriTS keeps them as characters too. |
| `long-200-one-char`, `long-200-digits-one-char` | 0.9991666666666666 each | TEDS uses the Levenshtein distance; difflib's autojunk does not touch it. |

### GriTS

| Pair | Value | Why |
|---|---|---|
| `colspan-vs-rowspan` | GriTS-Top 0.5625 | The box similarity divides the intersection by the smallest box enclosing both (`grits.py:229-234`, `include_rect`), not by the union: 1/4 at the spanning cell's own position, 1/2 at each of the two other positions it covers, 1 at the plain cell; 2.25/4. |
| `ragged-row`, `rowspan-past-last-row`, `empty-row-middle` | raise `ValueError` | A grid position that no cell covers keeps the `0.0` of `np.zeros(...).tolist()` (`grits.py:270`), and with numpy 1.24.2 `np.array` refuses a list of rows that mixes boxes and numbers (`grits.py:479`, "inhomogeneous shape"). A short row, a rowspan past the last row and a row without cells all leave such a position. |
| `empty-prediction-string`, `pred-not-well-formed-xml` | raise `TypeError` | `html_to_cells` parses with `xml.etree` (`grits.py:414`); on a parse error it prints the error (recorded as `printed`) and returns `None` (`grits.py:416-417`), which `cells_to_relspan_grid` passes to `len` (`grits.py:266`, called from `:479`). The code does not score such a prediction 0; it fails. |
| `empty-prediction-table` | F 0, precision 1, recall 0 | A table without cells becomes a grid of one row and no columns (`grits.py:267`); with no predicted positions, precision is 1 by the code's convention (`grits.py:22-25`), recall 0, F 0 (`grits.py:31-34`). |
| `empty-table-both` | F 1, precision 1, recall 1 | No predicted and no true positions: precision and recall are 1 by the same convention (`grits.py:22-29`). |
| `sections-*`, `tbody-only-pred`, `thead-row-count-differs`, `th-vs-td`, `pretty-printed-vs-compact` | 1.0 | `html_to_cells` reads only `tr`, `td` and `th` (`grits.py:430-457`); sections and whitespace between elements change nothing. Whether a cell is a header is recorded (`grits.py:455`) and never used. |
| `th-text-differs` | GriTS-Con 0.8888888888888888 | Unlike TEDS, GriTS reads the text of a `th`. |
| `italic-mid-word-pred-only` | GriTS-Con 0.9814814814814815 | A cell's text is its text nodes joined with a space (`grits.py:456`): `Ap pl e` against `Apple`, similarity 10/12. |
| `sup-pred-only` | GriTS-Con 0.9772727272727273 | `12 m 2` against `12 m2`, 10/11. |
| `bold-pred-only` | GriTS-Con 1.0 | A wholly bold cell has one text node, so nothing is joined. |
| `line-break-in-cell` | GriTS-Con 1.0 | `New<br/>York` becomes `New York` by the same join, equal to the reference. |
| `long-200-digits-one-char` | GriTS-Con 0.875 | The text similarity is 2m over the summed lengths, m the size of the matching blocks of `difflib.SequenceMatcher(None, true, pred)` with its defaults (`grits.py:217-222`; the prediction is the second sequence, `grits.py:186`). With 200 characters or more in the prediction, autojunk treats every character occurring more than 200 // 100 + 1 = 3 times as popular (CPython 3.10 `Lib/difflib.py`, `SequenceMatcher.__chain_b`). Here every digit occurs 20 times, so no character anchors a match; `find_longest_match` only extends from the start of its range, which covers the 100 characters before the change and nothing after it. m = 100, similarity 0.5, F (3 + 0.5)/4. |
| `long-199-digits-one-char` | GriTS-Con 0.9987437185929648 | Autojunk is off below 200 characters: m = 198, similarity 396/398. |
| `long-200-one-char` | GriTS-Con 0.99875 | Autojunk is on, but prose has characters that occur at most 3 times on both sides of the change; they anchor matches, which then extend over popular characters. m = 199, as the longest common subsequence: the effect depends on the text, not only on its length. |
| `colspan-*`, `rowspan-*` | 0.8888888888888888 | A spanning cell's value repeats at every position it covers (`grits.py:253-256`, `:276-283`). Without the span, GriTS-Con differs at one of 9 positions (the text against an empty cell), and GriTS-Top scores 1/2 at each of the two positions the span covers: 8/9 both. |
| every pair | upper bound equal to F | `grits_*_upper_bound` is the F of the smaller of the row and column alignment scores (`grits.py:202-203`); for every pair here it equals F. |

## Licences

- **PubTabNet's code**: Apache-2.0 (the header of `metric.py`; `src/LICENSE` at the commit). Its
  `LICENSE.md` puts the annotations under the Community Data License Agreement, Permissive 1.0,
  and the images under the PMC Open Access Subset terms. The sample tables are taken from
  PubMed Central articles under mixed terms, so they are not committed: `fetch_samples.py`
  downloads them into `cache/`, which git ignores, and only ids, hashes and scores are
  committed. The same holds for the pair written into `demo.ipynb`.
- **table-transformer**: MIT (GitHub reports SPDX `MIT` for the repository; the file's header
  says "Copyright (C) 2021 Microsoft Corporation"). The repository is archived.
- **Packages in the image only**: Distance 0.1.3 is GPL (PyPI classifier "GNU General Public
  License (GPL)"; the LICENSE file in its source distribution holds the text of the GNU GPL
  version 2); PyMuPDF 1.21.1 is AGPL-3.0 (PyPI: "GNU AFFERO GPL 3.0"). Neither is a dependency
  of docularity, and the test checks that neither appears in `pyproject.toml` or `uv.lock`.
  apted is MIT, lxml and numpy BSD-3-Clause, tqdm MPL-2.0 and MIT.
- **Docularity's files here** (the pairs, the scripts, the runner, the Dockerfile) are under the
  repository's MIT licence. The values are facts about the official code's output.

## What this does not show

- **Other versions.** Only the versions above were run. The `ValueError` of the ragged grids
  comes from numpy 1.24.2 (`grits.py:479`); another numpy may fail differently. PubTabNet pins
  no lxml; the notebook's environment is unknown, and agreement on its 21 scores is the
  evidence that this one computes the same.
- **linux/amd64.** The lock holds the amd64 hashes PyPI publishes, but no amd64 image was
  built.
- **Other GriTS entry points.** Only `grits_from_html` was run; `grits_loc` needs bounding
  boxes, which Markdown does not carry (the slice's §5).
