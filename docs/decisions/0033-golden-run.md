# 0033 — The golden run (WP9)

- **Status:** accepted for S1 (WP9), amended after the integrity audit of the golden run
  (findings G1 to G7, ADR 0035) and the orchestrator's decisions of 2026-12-04 (listed under
  "Decided"). Both golden runs are frozen. Confirmed at the review of the S1 checkpoint
  (2026-12-04): Q128 (c), and the points under "Decided" as built.
- **Date:** 2026-12-04
- **Spec:** `docs/slices/s1-remainder.md`, WP9, decision D7 and exit criterion 6; ADR 0022,
  row C4; ADR 0031, section 1 (`oracle.jsonl`, question Q119); ADR 0032 (scoring time); ADR
  0035 (the audit); ADR 0036 (several processes)
- **Code:** `tests/support/golden_archive.py` (the archive), `tests/support/golden.py`
  (freezing, loading, checking, re-scoring), `tests/support/golden_outcomes.py` (the run of
  every outcome), `tests/golden/freeze_golden_run.py` and `tests/golden/build_golden_outcomes.py`
  (scripts run by hand), `src/docularity/verify/checks/v04_denominators.py`
  (`check_without_outputs`), `.gitignore`, `.gitattributes`
- **Tests:** `tests/golden/test_archive.py`, `tests/golden/test_golden_machinery.py`,
  `tests/golden/test_golden_outcomes.py`, `tests/golden/test_golden_run.py` (the golden test),
  `tests/verify/test_v04_without_outputs.py`
- **Golden runs:** `golden/s1.5/`, the S1.5 run `20261205T184722Z-e5220f18` (since
  2026-12-05; it replaces `golden/s1/`, the final S1 run `20261204T115022Z-bdd49e9e`, see
  "Replaced in slice 1.5" at the end); `golden/outcomes/`, the run of every outcome
  `20261204T120000Z-638614f8`, rebuilt the same day

## Context

SPEC principle 6 says that re-scoring the attempts reproduces the report byte for byte. V9
checks this for one run directory at a time, from the scores stored in it. Nothing so far checks
that a later version of the harness still gives the same scores for the same outputs. WP9 adds
that check: a run frozen in the repository, and a test that scores its outputs again and
compares.

ADR 0022 (C4) decided the shape: the small files in git under `golden/`, the engine outputs in
one archive pinned by its SHA-256. Decision D7 placed the archive locally, at a git-ignored path,
until a remote exists, with the test skipped and its reason stated when the archive is absent.
WP9 adds that the test may change only with a scorer, policy or contract version bump.

The first version of this work froze the first S1 run (`20261204T021608Z-bdd49e9e`, 2,400
attempts, all `ok`). The integrity audit then showed that its golden test passed golden
directories that were wrong, and that the S1 run cannot show a regression in how failures are
counted. Sections 3 to 8 describe the golden test as it stands after those fixes. The branch was
then rebuilt on `s1` with ADR 0036's processes; nothing frozen from the first S1 run is in its
history, because that run's `evidence.jsonl` holds the account's paths (question Q127).

`golden/s1` is frozen from the final S1 run, `20261204T115022Z-bdd49e9e`. Following Q127's
decision (b), it was made from a clone at the neutral path `/Users/Shared/docularity`, checked
out at `44378fb` with a clean tree, on the corpus regenerated there with the pinned hash
(`c9799d2f…`), with the six adapters 10 of 10 each at that commit: 2,400 attempts, all `ok`, every
`output_sha256` equal to both earlier S1 runs. It was scored with the default number of
processes, reported and verified (12 of 12 checks), then scored and reported again in one
process with the same bytes in every file.

The audit's findings, as ADR 0035 and the questions log number them, and the names of the
auditor's scripts:

| Finding | Script | What | Here |
|---|---|---|---|
| G1 | `g01` | A success relabelled as a failure, scores and report derived again, passed | fixed: verify's checks on the rebuilt directory (section 4) |
| G2 | `g03` | The freeze trusted `verify.json`; without the archive nothing noticed an edit | fixed: the freeze runs the checks; the archive-free test runs them too (sections 4, 6) |
| G3 | `g05` | The S1 run has no failure, no `unscorable` output, one repetition | fixed: `golden/outcomes` (section 8) |
| G4 | `g08` | Bounds and the report's wording have no version; a re-freeze under equal versions passes | Q128 (section 9) |
| G5 | `g02` | An archive swapped together with everything derived passes | limit (section 9) |
| G6 | `g06` | The reader held five copies of an archive of up to 4 GiB | fixed (section 3) |
| G7 | `g04` | A dangling link at the archive's path counted as absent | fixed (sections 3, 4) |

The auditor's scripts `g07` (a fuzz of the reader, which held) and `g09` (healthy variants that
must pass) are no findings; `g09` is the source of a test (section 5).

## Decisions

### 1. What a golden directory holds

| File | What it is | Why |
|---|---|---|
| `run.yaml`, `run.json`, `receipt.json`, `attempts.jsonl`, `evidence.jsonl`, `scores.jsonl`, `report.json`, `report.md`, `verify.json` | Byte copies of the run's files | The list of WP9 |
| `oracle.jsonl` | Byte copy | **Beyond the list.** Q119 made the oracle's records a run file after the list was written. The report is built from them, so re-reporting needs them, and re-scoring must reproduce them like `scores.jsonl`. |
| `corpus.json` | The corpus manifest the run pins, byte for byte | **Beyond the list.** Without it nothing can be loaded, scored or reported: it names the documents, their categories, producers and ground-truth hashes, and `load_run` checks it against the pins of the run spec and the receipt. The ground truth is regenerated and checked against its `gt_sha256` values, so no corpus has to be on disk. |
| `outputs.tar.sha256` | One line, `<sha256>  outputs.tar`, as `shasum -a 256` writes it | The pin of D7; `shasum -a 256 -c outputs.tar.sha256` checks the archive by hand |
| `outputs.tar` | The engine outputs (section 2) | D7: git-ignored for `golden/s1` (`/golden/*/outputs.tar`), committed for `golden/outcomes` (section 8) |

`golden/s1` takes 10.5 MB in git, most of it `evidence.jsonl` (5.0 MB), `attempts.jsonl`
(2.6 MB) and `scores.jsonl` (2.0 MB); its archive, outside git, has 28 MB. `golden/outcomes`
takes 595 KB in git, its archive included.
A golden directory is laid out as a run directory without `inputs/` and `outputs/`, so the
harness's own `load_run` reads it, pointed at `corpus.json`.

`.gitattributes` marks `/golden/**` as `-text`. The files are compared byte for byte, and a
checkout that converts line endings (Git's `core.autocrlf`) would otherwise change them.

### 2. The archive: uncompressed ustar in one fixed form

`tests/support/golden_archive.py` writes the archive and nothing else does:

- one member per stored output, named as the run directory holds it:
  `outputs/<engine>/<config>/<doc_id>/rep-<n>/result.json`;
- members sorted by name, byte by byte;
- only regular files (typeflag `0`): no directory, link or device member, no extended header;
- every header the same but for name and size: mode `0644`, uid and gid `0`, empty user and
  group names, mtime `0`, empty device numbers, magic `ustar\0` and version `00`;
- a name longer than 100 bytes split into the prefix and name fields at the first `/` that
  lets both fit (no name of the layout is longer than 228 bytes, and every such name splits;
  the longest name of the S1 run has 74);
- after the last member two 512-byte blocks of zeros, then zeros up to a multiple of 10,240
  bytes (a blocking factor of 20, the default of tar implementations).

So the bytes depend on the names and contents of the stored files alone. The order in which a
file system lists them, their times, modes and owners make no difference; a test packs the
same files created in the other order, with other times and modes, and gets the same bytes.

**The headers are written here, field by field** (about fifty lines), and not by Python's
`tarfile`. With `tarfile` as the writer, the bytes would depend on the `tarfile` of whichever
Python runs the freeze. The format is still checked by implementations other than the writer:
`tarfile` reads every archive back, a test shows that `tarfile`'s writer, given the same
metadata, writes exactly the same bytes (long names included), and `bsdtar` 3.5.3 lists the
members. That cross-check corrected one field: the first draft wrote `0000000` into the device
numbers, and `tarfile` leaves them empty for a member that is no device. They are now empty. A
second test states one header field by field from the POSIX table, independently of the code,
and another pins the SHA-256 of a small archive, so that any change to the bytes shows first
there.

**ustar, not pax.** No extended header is needed (section above), and reproducible-builds.org
names ustar as the choice "if possible and portability is a concern". GNU tar's pax output also
adds access and change times unless they are deleted.

**Uncompressed.** The bytes of compressed output depend on the compressor's implementation
and settings, which this module does not control; reproducible-builds.org notes that the tar
output of `git archive` "is typically stable, but the internal gzip implementation is not".
The S1 archive has 28 MB uncompressed, which is fine on disk and as a release asset. If a
release asset is ever compressed for transport, the pin stays the SHA-256 of the uncompressed
tar.

**mtime 0.** reproducible-builds.org sets one modification time for all members, from
`SOURCE_DATE_EPOCH`. These files are data, not the output of a build, and have no source date;
a constant keeps the bytes a function of the outputs alone. ADR 0026 chose the same constant
for the image builds.

### 3. Reading it back

`read_archive` reads only a regular file at the archive's path: a symbolic link there is
refused even when it leads to the right archive (G7). It reads at most `ARCHIVE_LIMIT`, 256
MiB, the bound every file of a run is read within (`MAX_DOCUMENT_BYTES`); it was 4 GiB (G6).
A golden run is small by design: the S1 archive has 28 MB, so the limit leaves room for a run
nine times as large. It reads the file once, compares the SHA-256 of those bytes with the pin,
and only then parses them, so the bytes that were checked are the bytes that are read.
`unpack` parses them with `tarfile` in mode `r:`, which opens only uncompressed archives, and
refuses, naming the member:

- anything but a regular file: a symbolic or hard link, a directory, a FIFO or device, any
  other type;
- an absolute name, a name with a `..` part, and any name that is not a stored output of the
  layout (each part is held to the pattern of its model: `AdapterName`, `ConfigName`, `DocId`);
- a name twice, and a member larger than the bound every document of a run is read within;
- any archive that is not exactly what the packer writes for its members: other metadata,
  another order, an extended header, trailing bytes. Every header, every padding and the
  trailer are compared with the fixed form in place. The first version packed the members a
  second time to compare, which with the members and the bytes read held about five copies of
  the archive (G6). Now a read holds about two: measured with `tracemalloc`, a 57 MiB archive
  peaks at 114 MiB of allocations, and a test bounds the peak at 2.5 times the archive.
  Measured as resident memory on macOS, a 180 MiB archive peaks at 579 MiB: the house's file
  reader (`read_regular_file`) reads in chunks and joins them, and the allocator keeps the
  chunks' pages. At the limit that is about 0.8 GiB.

Only when every member has passed is anything written, into an `outputs/` directory that must
not exist yet, each file at the path the run layout gives its attempt (never a path taken from
the archive), each opened for exclusive creation. `tarfile`'s own extraction filter was not
used: it extracts as it goes, allows directories and links inside the destination, and its
documentation says that even with it, `tarfile` "is not suited for extracting untrusted files
without prior inspection".

### 4. The golden test

`tests/golden/test_golden_run.py` runs on every golden run it lists (`golden/outcomes`, and
`golden/s1` once frozen) and checks four things, in this order.

1. **The committed files agree among themselves**, with no archive (`load_golden`, under a
   second). `load_run` checks the pins: the manifest hashes to the value the run spec and the
   receipt pin, the receipt pins `run.yaml`, and the receipt and `run.json` name the same run.
   Then: the attempts are exactly engines × documents × repetitions, all of this run;
   `scores.jsonl` holds one record per attempt, in the order `docularity score` writes them,
   each with its attempt's status and run; `oracle.jsonl` holds one record per document, in
   manifest order; `evidence.jsonl` one record per attempt; `report.json` reports on this run
   and prints this receipt; `report.md` exists; `verify.json` names this run and reports V1 to
   V12, all passed; `outputs.tar.sha256` is one well-formed line. Every disagreement is named.
2. **The golden run is current** (section 5). If not, the test fails with a message that says
   the golden run has to be frozen again and how, and every later test fails with the same
   message: none reports a check's finding or a byte difference for a version bump.
3. **The checks of `verify` pass without the archive** (G2). The golden directory is
   reconstituted in pytest's scratch space: byte copies of its run files, and a corpus of its
   manifest with the ground truth regenerated (for each document, the generator builds the tree
   from the seed, category and index its provenance and id name, writes it as the generator
   writes ground truth, and the bytes must hash to the manifest's `gt_sha256`). The checks of
   `docularity verify` then run on it as they are, with no container runtime: V2, V3, V6, V7,
   V8, V9 and V12, and V4 through its public entry point `check_without_outputs`, which runs
   V4's own code without its two links that read stored outputs. So a clone without the
   archive still shows that the committed report follows from the committed scores and
   attempts (V9 rebuilds it; V4 recomputes every aggregate, interval and bound independently),
   and that the oracle's records are what scoring the regenerated ground truth gives (V6).
   This runs always.
4. **The records follow from the archived outputs, and re-scoring reproduces them.** If the
   archive is absent, these tests are skipped with the reason (D7), unless the archive is
   required: always for `golden/outcomes`, and for `golden/s1` where
   `DOCULARITY_REQUIRE_GOLDEN_ARCHIVE=1` is set (for the maintainer's machine, where the
   archive belongs, and for a release CI that fetches it; the skip message names the
   variable; a value other than `1`, `0` or nothing is refused, so that a typo does not keep
   the skip). Only nothing at the archive's path is absent: a symbolic link (dangling or
   not), a directory or a FIFO there is a failure (G7), and so is an archive whose SHA-256 is
   not the committed one. Otherwise the archive is unpacked into the reconstituted directory
   (an output of an attempt the run does not have is refused) and:
   - the checks of step 3 run again, with V4 in full: its link 1 holds every attempt record to
     the stored `result.json` and to its evidence record, which is what refuses a success
     relabelled as a failure with everything derived from it again (G1), and its link 2
     scores every stored output again;
   - every attempt and the oracle are scored (`compute_scores`, `compute_oracle_scores`) and
     the report is built with the **committed** receipt (`build_report`, `report_files`), as V9
     rebuilds it: the report prints the scoring commit and the host, and a fresh receipt would
     name this checkout and this machine; `scores.jsonl`, `oracle.jsonl`, `report.json` and
     `report.md` must equal the committed files byte for byte.

   A failing check fails every comparison, with the check's findings and any byte difference
   named; a byte difference names the file, the first line that differs and, for a score log,
   whose record it is. The work runs once per golden run: one test per golden run compares
   all four files and names every one that differs. (Four tests reading one session fixture
   re-scored S1 once on each worker of `pytest -n` that ran one of them, three times over.)
   Nothing is written into `golden/`: the hashes of every file there are taken before and
   after, and a change is a failure.

**Which checks, and why not V1, V5, V10 and V11** (decided by the orchestrator, 2026-12-04).
Every check runs as it is (`run_check` on a `VerifyContext`), never a copy of its logic. V11
re-runs engines in containers. V10 re-renders every document with its producer, LibreOffice's
in its container, and V1 checks the corpus documents and the staged inputs; a golden directory
holds neither the documents nor the inputs (the S1 inputs have 182 MB, and half of its
documents need the LibreOffice container to be rendered again), so V1 and V10 cannot run there
for a reason besides Docker. `verify.json` records all three, the freeze requires it to say
they passed, and the freeze runs V1 on the run itself (section 6). V5 does not run on a golden
directory: it judges the scorer fixtures and versions and the scoring environment of the
machine at hand (the interpreter's patch release, its Unicode database and the parsers the
scorers use), which the suite tests directly. On a golden run it would fail every machine with
another patch release while the bytes reproduce; the auditor's healthy variant `g09` is now a
test that shows another patch release reproducing. The freeze runs V5 (section 6). V2 and V12
judge a run against the harness: the adapters (the repository's for `golden/s1`, the pretend
adapters written by the support code for `golden/outcomes`) and the core source.

**V4 without the stored outputs.** `check_without_outputs` is V4's public entry point for this
case (`src/docularity/verify/checks/v04_denominators.py`): the same code as `check`, the same
wording of findings, without links 1 and 2; its `checked` line says so. `check`, and so what
`verify` finds, is unchanged: the mutation tests of V4 pass unchanged, and
`tests/verify/test_v04_without_outputs.py` shows the entry point passing a run whose outputs are
gone, finding a report that does not follow from its scores with the full check's wording, and
leaving out exactly the links that read outputs.

**Processes.** Scoring and the checks run with `docularity.scoring.pool.default_jobs()`
processes (one per processor, ADR 0036); where processes cannot be started, as in the sandbox,
the pool falls back to one by itself. The bytes do not depend on it.

**A golden run that is missing.** A golden run in the test's list whose files are missing fails
`load_golden`; it is never a quiet skip. Until the final S1 run was frozen, `golden/s1` was
listed apart, with a test that failed as soon as its files appeared, so that the commit that
froze it had to put it under the golden test; that commit did, and removed the list.

**Time.** `golden/outcomes`: about ten seconds. `golden/s1`, in one process (the sandbox lets
the pool start none): 70 seconds without the archive, about 400 more with it (V4 scores the
outputs again, and so does the byte comparison). Where processes can start, the scoring is
spread over `default_jobs()` of them.

### 5. When the golden run is stale

The golden run is stale when any of these differ from this harness's:

- the spec version and the policy version of the receipt, and the policy version of its
  scoring part;
- the scorer version of every metric of the run;
- every scoring component version: normalizer, tokenizer, list labels, the Markdown, reference
  and table projections, the bootstrap, and the published output limits of the adapter
  contract;
- the report schema version of `report.json`;
- the generator version of the corpus, whose trees the ground truth is regenerated from.

The interpreter, its Unicode database and the parsers the scorers use (the scoring environment
of the receipt) do not make the golden run stale, and V5, which judges them, does not run on
it (section 4). A byte difference names each difference of the environment as a possible
cause.

The version of the result schema (`RESULT_SCHEMA_VERSION`) is not recorded in the receipt. If
it were bumped and the old outputs no longer read, the checks and scoring would refuse them,
and the test would fail with that refusal rather than with "freeze again".

**Freezing again.** When only scorers, components, the policy or the report changed, the
engine outputs stay valid. Score, report and verify the run with the new harness from a clean
checkout (a copy of the run directory, so that the original stays as it was), remove
`golden/<name>`, run

```
.venv/bin/python tests/golden/freeze_golden_run.py <run_dir> golden/<name> [--corpus <manifest>]
```

and commit the new files. `golden/outcomes` is built again instead, from a clean checkout:
`.venv/bin/python tests/golden/build_golden_outcomes.py` (section 8). When the generator, the
corpus, the adapter contract or an engine changed, the golden run comes from a new run.

### 6. Freezing

`freeze` (and the script around it) reads the run directory and writes only into the golden
directory. It refuses, before writing anything:

- a run that does not load with its pins, or lacks one of the copied files (not scored,
  reported or verified);
- a run whose files disagree (the checks of section 4, step 1), including a `verify.json` of
  another run or with a check that did not pass;
- a run scored or reported under other versions than this harness has (it would be stale as
  soon as it was frozen);
- a golden directory that exists and is not empty;
- outputs that cannot be archived (a link, a special file, a file off the layout), an output
  of an attempt the run does not have, and an `ok` attempt without a stored output;
- a run on which any check of `verify` that needs no container fails now: V1 to V9 and V12,
  V5 included, run on the run itself with `default_jobs()` processes (G2). `verify.json` says
  only what `verify` found when it wrote it, and records no hash of the files it judged, so a
  score lowered and the report rebuilt after `verify` passed would otherwise be frozen as
  verified. `verify.json` with twelve passes is still required: only it records V10 and V11.
  V2 and V12 judge the run against the adapters `run.json` says the runner used, unless others
  are given.

It then writes the files, loads the written directory as the golden test does and checks the
archive against its hash. If anything fails, it removes what it wrote. Freezing the same run
twice gives the same bytes in every file. Freezing the S1 run takes minutes rather than one
second, most of it V4 scoring the outputs again.

### 7. Where the code lives

The golden machinery is under `tests/`, not in `src/docularity/`. The golden run checks this
repository's harness; it is no feature of the harness for its users, and no command of the CLI,
schema, run layout, scorer or report changed. The one change in `src/` is V4's public entry
point (section 4), which adds a function and changes nothing V4 checks. The scripts follow the
repository's opt-in scripts (`tests/scoring/compare_scorer_versions.py`): run by hand from the
repository root, not collected by pytest. No engine name appears in the code, and V12 does not
read `tests/`.

### 8. The golden run of every outcome (G3)

The S1 golden run has 2,400 attempts, every one `ok`, one repetition and no `unscorable`
record. Re-scoring it never reaches the scoring of a failure, the `unscorable` path, the failure
and unscorable rates or the averaging over repetitions: the audit left failed attempts out of
the report step's aggregation, as a code change would, and the S1 golden test still passed.

`golden/outcomes` covers those paths. It is the run of `tests/support/golden_outcomes.py`, made
without Docker:

- a generated corpus (seed 2026) of one tree from each of `prose`, `tables-simple`,
  `header-footer` and `footnotes`, rendered by python-docx, so that every metric applies
  somewhere;
- eight engines on pretend containers: `steady` (faithful), `erring` (an error on two
  documents), `stalling` (a timeout), `garbling` (bytes that are no result, and no result at
  all: both `malformed`), `declining` (`unsupported`), `sprawling` (an output past a published
  output limit: `ok` for the runner, `unscorable` for `score`), and the two baselines, `empty`
  and `raw-text`, the latter running the dump of `adapters/raw-text/entrypoint.py` on the
  document the container would have been given;
- two repetitions and all six metrics: 64 attempts (52 `ok`, of which 2 are scored
  `unscorable`; 4 `error`, 4 `malformed`, 2 `timeout`, 2 `unsupported`);
- scored, reported and verified with all twelve checks (V10 re-renders its python-docx
  documents, V11 re-runs the sample on the same pretend runtime), then frozen.

Its archive (60 stored outputs, 256,000 bytes, SHA-256 `38a87461…`) is **committed**, against
the letter of D7: D7 keeps the size of real engine outputs out of git, and this archive is a
quarter of a megabyte. It has to be in every clone to be worth anything, so the golden test
requires it and never skips. `.gitignore` names it as the one exception.

It is built by `tests/golden/build_golden_outcomes.py`, from a checkout without uncommitted
changes, since the receipt pins the harness to the checkout's commit (V9 refuses a dirty one);
the committed one was built at `cef86c2`. Nothing in it depends on chance or the time of day:
the runner's clock is fixed, the run token (which the runner otherwise draws at random) is
fixed, the pretend runtime ticks a millisecond per call from a fixed epoch, and container ids
depend on the container's name alone. A test builds it twice from one checkout into one work
directory and gets the same bytes, and the script, run twice at `cef86c2`, gave the same 13
files. What still enters the bytes, as for any run, is recorded with it: the absolute path of
the work directory (in the mount sources of `evidence.jsonl`; question Q127 concerns these
paths), the host facts, the interpreter and parser versions, and the commit. Built elsewhere,
it gives other bytes in those places.

A test written from the audit's script leaves failed attempts out of the report step's
aggregation and shows the golden test failing on `golden/outcomes` (V9, and `report.json` and
`report.md` differ); without the change the same test reproduces it.

### 9. Limits, stated

- **"Changes only with a version bump" is a review rule, not something the test enforces**
  (G4). The bounds of the baselines and the oracle and the wording of `report.md` have no
  version, and `freeze` accepts freezing again under versions equal to the old golden run's.
  When such a change makes the golden test fail, its message tells to bump the version that
  describes the change, but there is none; the golden files can then change while every
  version stays the same, and the test is green again. Question Q128 asks the maintainer to
  choose: version the bounds and the wording; a check in CI that fails when golden files change
  while every version is equal; or keep it a review rule.
- **A consistent rewrite of a golden directory passes** (G5). An archive swapped together with
  its `.sha256`, `attempts.jsonl` and everything derived from them passes, and so do
  `corpus.json`, `run.yaml` and `receipt.json` re-pinned together. This is the class of
  `verify`'s own known limit: a consistent rewrite of records together with their outputs is
  caught only by V11's re-run, which needs the engines. What anchors a golden directory is the
  git history and the review of every change to it.
- **Rebuilding `golden/outcomes` elsewhere gives other bytes** (section 8): the runner records
  absolute paths, the host and the environment.

## Evidence

- **`golden/s1`, frozen from the final S1 run** `20261204T115022Z-bdd49e9e` with the script,
  in 3 minutes 44 seconds in one process (V1 to V9 and V12 ran on the run and passed). The run
  directory was only read: the modification times of its files are unchanged. The ten copied
  files and `corpus.json` equal the originals (`cmp`), and the six whose SHA-256 the run's maker
  recorded match it (`scores.jsonl` `3768a22c…`, `oracle.jsonl` `0e982ed2…`, `report.json`
  `b0db9738…`, `report.md` `e3a5dd64…`, `receipt.json` `36a7ca30…`, `verify.json` `f2bf71f3…`).
  The archive holds 2,400 members in 28,088,320 bytes, SHA-256
  `70f16f0200d065c20ac3218abe2796801aaeedca33397ef673e134908fbbc9ae`. Its bytes differ from the
  first S1 run's archive although every `output_sha256` is equal: a stored `result.json` also
  holds the adapter's own timing. The only absolute paths in `golden/` are the 4,800 mount
  sources under `/Users/Shared/docularity` (Q127 (b)); the account's name appears nowhere.
- **The golden test on `golden/s1` and `golden/outcomes`:** every check of section 4 passes on
  both, and `scores.jsonl`, `oracle.jsonl`, `report.json` and `report.md` come out byte for
  byte as committed.
- **The first freeze of the S1 run** (`20261204T021608Z-bdd49e9e`, not in the history), for the
  archive's format: packed again from the run's outputs and from the members read back, the
  archive gave the same bytes; `bsdtar` listed every member as `-rw-r--r--`, owner `0 0`, dated
  1 January 1970.
- **`golden/outcomes`**, built twice at `cef86c2` with the same 13 files; archive SHA-256
  `38a874618a22a8a2ae8b1d64d84f820e5f37b4f5d8fee5a63f6ed65910e9353d`. Its golden test passes in
  about ten seconds.
- **The audit's scripts after the fixes** (run before the rebuild on `s1`): G1's relabelled
  golden run is refused by V4 (`attempt log: error, result.json: ok`); G2's run edited after
  `verify` is refused by the freeze (V4: a score record differs from a fresh scoring); G7's
  dangling link, link to the archive, directory and FIFO are refused, only "absent" is skipped;
  G6's 600 MiB archive is refused as larger than the limit; G3's regression fails
  `golden/outcomes`; `g07` held. The scripts' own helpers do not name the adapters their
  pretend engines were made with; G1, G2 and G3 were run with a wrapper that passes them,
  since otherwise V2 refuses every golden directory of the audit, the healthy one too.
- **The tests:** 65 on the machinery (the run of every outcome, built afresh), among them the
  freeze and its refusals, every disagreement of section 4 step 1, the archive-free checks
  passing and failing, every version of section 5, the relabelled success, nudged files,
  another Python patch release reproducing, the environment switch and the archive's path;
  72 on the archive; 4 on V4's entry point; the golden test on `golden/outcomes`, the
  regression of G3 and building the outcomes run twice.

## Alternatives

- **Python's `tarfile` as the writer.** Less code, but the bytes would depend on its
  implementation in the Python at hand. It is used as the independent reader and as a
  cross-check of the writer instead.
- **A compressed archive** (gzip, xz, zstd). Smaller, but its bytes depend on the compressor.
  Compression can be applied for transport, with the pin on the uncompressed tar.
- **zip.** It records per-entry times and optional extra fields with further times and owners
  (reproducible-builds.org, section "Zip files"), and is normally compressed.
- **The outputs as plain files in git**, or Git LFS. D7 and ADR 0022 C4 decided against both.
- **A list of per-file hashes instead of one archive.** It would pin the outputs as well, but
  D7 and C4 ask for one archive, which also travels as one release asset.
- **Re-reporting with a fresh receipt.** The report prints the receipt, so the scoring commit
  and the host would differ on every machine.
- **Trusting `verify.json` alone at the freeze** (the first version). It records no hash of the
  files it judged (G2).
- **`verify.json` recording the hash of every file it judged**, with the freeze and the golden
  test requiring those hashes (the audit's other proposal for G2). It would tie a golden
  directory to what a passing `verify` saw, also for V10 and V11, but it is a change to
  `verify` and its schema, which is ask-first.
- **V5 on the golden directory** (the first version after the audit). It failed every machine
  with another Python patch release while the bytes reproduced.
- **Calling V4's private functions** for the archive-free part (the first version after the
  audit). Replaced by V4's public entry point.
- **Leaving out the explicit byte comparison** now that V4, V6 and V9 run. V4 compares the
  re-scored records with the committed ones and their written form, V6 the oracle's bytes, V9
  the report's bytes, so with the order of the score records checked in step 1 they imply the
  byte comparison. Kept for its direct message per file.
- **Re-scoring only a sample of the outputs.** Faster, but WP9 asks that the archived outputs
  be re-scored.
- **A `docularity` command to freeze or check a golden run.** A change of the CLI, which is
  ask-first, and nothing here needs it.

## Field practice

Read on 2026-12-04:

- reproducible-builds.org, "Archive metadata", https://reproducible-builds.org/docs/archives/:
  file order sorted by name (GNU tar's `--sort=name`, or `sort` in the C locale); one
  modification time for all members (`--mtime`, from `SOURCE_DATE_EPOCH`); owner and group as
  numbers, "Using `0`/`0` and `--numeric-owner` is a safe bet, as it will effectively record 0
  as values"; permissions fixed at archive time (`--mode`); "If GNU tar outputs the pax format
  (which is the default on some distributions), it adds files' ctime and atime", avoided with
  `--pax-option` deletions, `--format=gnu` or `--format=ustar`, the last "if possible and
  portability is a concern"; and, on `git archive`, "In practice, the `tar` output is typically
  stable, but the internal `gzip` implementation is not." The archive here follows each point:
  sorted names, mtime 0, uid and gid 0 with empty names, mode 0644, ustar, uncompressed.
- POSIX.1-2017 (IEEE Std 1003.1-2017), the `pax` utility, section "ustar Interchange Format",
  https://pubs.opengroup.org/onlinepubs/9699919799/utilities/pax.html: the header block's
  fields, offsets and lengths; numeric fields as zero-filled octal "terminated by one or more
  <space> or NUL characters"; the checksum as the sum of the header's bytes with the checksum
  field counted as spaces; the pathname as prefix, `/` and name when the prefix is not empty;
  typeflag `0` for a regular file; magic `ustar` with a NUL and version `00`; two 512-byte
  blocks of zeros at the end of the archive.
- Python 3.12, `tarfile`, https://docs.python.org/3.12/library/tarfile.html: `USTAR_FORMAT`
  supports names "up to a length of at best 256 characters" and files up to 8 GiB; mode `r:`
  opens "exclusively without compression"; the `data` extraction filter, and "Even with
  `filter='data'`, tarfile is not suited for extracting untrusted files without prior
  inspection."
- For the shape of the golden run (small files in git, outputs in an external store pinned by
  hash), ADR 0022's sources for C4 (inspect_evals, HELM, Every Eval Ever, GitHub on large files),
  as recorded there; not read again.

No other benchmark harness's code was read.

## Decided

By the orchestrator, 2026-12-04, within the orchestrator's remit:

- **V5 is not among the golden test's checks** and runs at the freeze (section 4): it depends on
  the interpreter's patch release, its Unicode database and the parsers, which the suite tests
  directly.
- **V1, V10 and V11 do not run on a golden directory** (section 4): `verify.json` records them,
  the freeze requires it to say they passed, and the freeze runs V1 on the run itself.
- **V4 gets a public entry point** for the part that needs no stored outputs,
  `check_without_outputs` (section 4); the golden code calls no private function.
- **`golden/outcomes`' archive is committed** (section 8), the one exception to D7.
- **The golden test's re-scoring passes `default_jobs()`** (section 4).

Question Q127 was decided (b) on 2026-12-04 (questions log): the final S1 run is made from a
clone at a neutral path, `/Users/Shared/docularity`.

Question Q128 (section 9), how "changes only with a version bump" is to be enforced, was
confirmed as (c) at the review of the S1 checkpoint on 2026-12-04: a review rule for slice 1,
and a CI check once CI exists. The points decided by the orchestrator above were confirmed as
built in the same review.

After the merge, copy the S1 archive to `golden/s1/outputs.tar` in the main checkout and check
it there with `shasum -a 256 -c outputs.tar.sha256`; it is not committed (D7). When a remote
exists, it becomes a release asset, and the golden test will need to say where it is fetched
from.

## Replaced in slice 1.5 (2026-12-05)

Slice 1.5 adds five metrics, a direction per metric and report schema 5 (SPEC 0.3), so a run
frozen under SPEC 0.2 is stale by this record's own rule (section 4, "current"). As the plan of
slice 1.5 says (`docs/slices/s1.5.md`, WP8), the run was made again and frozen, and the old
golden run was removed from the tree. It stays in the history of the branch `s1`.

- **The run:** `20261205T184722Z-e5220f18`, `run.yaml` with eleven metrics under SPEC 0.3, from
  the clone at `/Users/Shared/docularity` with a clean tree: 2,400 attempts, all `ok`.
  `docularity verify` passed 12 of 12 checks.
- **The outputs are the slice-1 run's:** all 2,400 attempts have the status and the
  `output_sha256` of `golden/s1/attempts.jsonl`; no adapter and no document changed. The
  archive's hash differs (`d65b519f…` here, `70f16f02…` for slice 1) because every
  `result.json` holds the wall time its adapter measured, which differs from run to run; the
  Markdown in them is the same.
- **`golden/outcomes`** was built again with `tests/golden/build_golden_outcomes.py`, now with
  eleven metrics.
- **The golden test** names `s1.5` where it named `s1` (`tests/golden/test_golden_run.py`).
- **The archive** `golden/s1.5/outputs.tar` (28,088,320 bytes) stays outside git as before
  (decision D7) and must be copied into a checkout for the re-scoring step.

