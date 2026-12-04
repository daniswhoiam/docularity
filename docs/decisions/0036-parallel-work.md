# 0036 — Work on several processors: the test suite, scoring and verify

- **Status:** accepted (2026-12-04). Performance work that changes no result, which the
  working agreement leaves to the implementer; asked for by the maintainer on 2026-12-04 ("let's
  try and introduce parallelization wherever possible and wherever we would expect a
  significant gain in speed, to speed up development").
- **Date:** 2026-12-04
- **Code:** `src/docularity/scoring/pool.py`, `scoring/run.py`, `scoring/oracle.py`,
  `verify/context.py`, `verify/run.py`, `verify/checks/v04_denominators.py`,
  `verify/checks/v06_baselines.py`, `verify/checks/v11_determinism.py`, `cli.py`;
  `tests/conftest.py`, `pyproject.toml`
- **Tests:** `tests/scoring/test_score_pool.py`, `tests/support/pool_faults.py`,
  `tests/mutation/test_v11_determinism.py` (the three tests on re-runs at once)

## Context

Everything docularity computes ran on one processor of ten. Measured on the S1 run (400
documents, six engines, 2,400 attempts) and on the suite, on the development machine:

| Step | Time on one processor | Where it goes |
|---|---|---|
| The test suite without Docker | about 43 minutes | scorer and property tests |
| `docularity score` | about 4 minutes | projecting and scoring 2,400 outputs |
| `docularity verify` | 7 to 9 minutes | V4 re-scores the run (218 s of processor time), V6 re-scores the oracle (25 s), V10 renders every document again and V11 converts a sample again (together about 140 s, nearly all of it waiting for containers), V9 (26 s), V1 (20 s) |
| `docularity run` | about 40 minutes | containers; it has had `--jobs` since M0 |

Every merge needs the suite, and every change to scoring or verify needs a real run scored and
verified again, so these times are paid many times a day.

## Decision

### 1. The test suite runs on several workers

- `pytest-xdist` (3.8.0, MIT) is a development dependency. `pytest -n 8` runs the suite on
  eight worker processes. Without `-n` nothing changes.
- The tests were already independent of each other: each keeps to its own `tmp_path`, none
  changes the working directory or the environment except through `monkeypatch`, and the
  property tests are derandomized, so a test gives the same examples on any worker.
- **Docker tests run in one process.** They build images under fixed names and hold
  containers to time limits. On a worker every test marked `docker` is skipped, with the
  command that runs them as the reason, so the whole suite is two commands:
  `pytest -n 8 -m "not docker"` and `pytest -m docker`.
  pytest-xdist has a mode that keeps marked tests together on one worker
  (`--dist loadgroup`). It was tried first and does nothing here: pytest-xdist 3.8.0, the
  newest release, marks a group by writing to an attribute of the test that pytest 9.2 no
  longer reads. In the trial two Docker tests of one file ran on two workers, built one image
  name at the same time, and failed.
- **Time bounds are measured in processor time.** About thirty tests assert that a piece of
  work stays under a bound ("a huge file is refused within a second", "a table of a megabyte is
  scored within fifteen"). They measured wall-clock time, which grows when other processes
  share the machine; one of them failed in the trial runs with eight workers, and three agents
  had met the same failure on one process beside other work. They now measure
  `time.process_time()`, with the same bounds. What they guard against, work that grows with
  the input, is processor time. One test keeps the wall clock on purpose: the one that checks a
  subprocess is killed at its timeout.
- **One bound is relative.** `test_end_tags_at_great_depth_are_charged` spends the whole
  published nesting budget before the refusal, about eleven seconds of processor time on the
  development machine against a bound of fifteen, and failed on a slower processor core. It
  now holds the refusal to thirty times the cost of a twentieth of the budget, measured in
  the same test (the expected factor is twenty). The published limit is unchanged.

### 2. Scoring runs on several processes, with the same bytes

- `docularity score` and `docularity verify` take `--jobs N`; the default is one process per
  processor. `score_run`, `compute_scores`, `compute_oracle_scores` and `verify_run` take
  `jobs`, default 1, so nothing that calls them changes unless it asks.
- **The unit of work is a document** with all its outputs (every engine and repetition). The
  reference views of a tree are the most expensive thing those outputs share, and are built
  once per document.
- **Why the bytes cannot differ.** A document's scores are a function of its tree, its outputs
  and the metrics. A task carries exactly those; a worker process is started fresh, reads
  nothing its parent set, and keeps nothing between tasks. The parent builds the records from
  the results in the order it always did.
- **Why the error cannot differ.** Every document is scored before any record is made. Then
  the attempts are gone through in run order, and the first that could not be read, or on which
  the scorers failed, stops scoring and is named. Which attempt that is depends on the run
  alone. (The one-process code used to stop at the first such attempt it met; it meets them in
  the same order.) Nothing is written when scoring stops.
- **A worker that dies** (killed, out of memory) is an error, `WorkerLostError`, turned into
  the `ScoreError` that `score` reports and the finding that V4 and V6 report. No result of
  that pass is used.
- **Where processes cannot be started** (a sandbox that forbids semaphores, as the one the
  agents of this project work in), scoring runs in the calling process and says so in a
  warning. The scores are the same.
- **Small runs start no process.** A worker is started per four documents at most, because
  starting one costs about as much as scoring a few documents.
- **Start method `spawn`** on every platform.

### 3. V11 converts up to four sampled attempts at once

V11 converts a sample of attempts again and compares the outputs. It did so one container
after the other. It now runs up to four at once (`RERUN_PARALLELISM`), never more than
`--jobs`, on threads, since the work is waiting for containers. The findings are built from the
results in the order of the sample, so they are the same for any number.

Four, and not one per processor: each re-run is held to the run's timeout, and a re-run that
hits the timeout only because too many engines ran beside it would be reported as a difference.
Four is what the LibreOffice producer runs at once.

### What was left alone

- **Checks run one after the other.** After the changes above no check waits on another for
  long, and the checks share a context that caches what they read.
- **V10.** Validating the S1 corpus takes 89 s: 56 s waiting for LibreOffice, which already
  converts in four containers at once, and 33 s of processor time for hashing, regenerating
  and rendering. Running the two beside each other would save about 30 s, and would mean
  restructuring the code that shows where the corpus comes from, just after the audit changed
  it (ADR 0035). Not done.
- **V1 and V9** (20 s and 26 s of processor time): hashing and the bootstrap. Not worth a
  process pool yet.
- **`docularity report`:** seconds. **Corpus generation:** its LibreOffice half already
  converts in four containers at once.
- **No compiled code.** The slow shapes found so far were algorithms (ADR 0032, ADR 0034).

## Evidence

Measured on the development machine (ten processors) on 2026-12-04, while agents ran tests
beside the measurement, so every figure is on the slow side.

| What | One process | Several |
|---|---|---|
| The suite without Docker tests | about 43 minutes | 11 to 12 minutes on eight workers (7,741 tests passed in the last trial) |
| The Docker tests | 3 minutes 11 seconds, 28 tests | not run on workers |
| Scoring the first S1 run: 2,400 attempts, then the oracle | 174 s and 27 s | 44 s and 7 s on four processes; 33 s and 6 s on eight |
| `docularity verify` on the second S1 run | 7 to 9 minutes | 3 minutes 48 seconds with `--jobs 8`; 12 of 12 checks passed |

- **Same bytes.** The first S1 run was scored again in memory on one, four and eight processes
  and compared with its stored `scores.jsonl` and `oracle.jsonl`: identical each time.
  `tests/scoring/test_score_pool.py` compares the files of a generated run for one and
  several processes, and the first error of a broken run.
- **A worker that dies** is shown by a test that ends a worker process from inside
  (`tests/support/pool_faults.py`): scoring stops with the error and writes nothing.
- **V11** has three tests on a runtime that records how many conversions run at once: one
  with one job, more than one and at most four with sixteen, and equal findings for two, four
  and sixteen jobs.

## Alternatives

- **Threads for scoring.** The scorers are pure Python and hold the interpreter lock; threads
  would not use a second processor.
- **One task per attempt.** Simpler, but the reference views of a tree (about 17 s for the
  corpus) would be built once per worker that meets the document, up to six times.
- **Stop at the first error and cancel the rest.** Faster on a broken run, but which error is
  reported would depend on which process finished first.
- **`-n auto` in `addopts`.** Every `pytest` call, also of one test, would then start ten
  workers and collect the suite ten times.
- **Raising the wall-clock bounds** of the timed tests. It weakens them and still depends on
  what else the machine does.

## Field practice

- pytest-xdist documentation, "Running tests across multiple CPUs": `-n` "can lead to
  considerable speed ups"; `--dist loadgroup`: "Tests are grouped by the `xdist_group` mark.
  Groups are distributed to available workers as whole units"
  (https://pytest-xdist.readthedocs.io/en/stable/distribution.html, read 2026-12-04). The
  how-to page: worker processes have the environment variable `PYTEST_XDIST_WORKER`, "The
  name of the worker, e.g., "gw2"" (https://pytest-xdist.readthedocs.io/en/stable/how-to.html,
  read 2026-12-04); `tests/conftest.py` reads it.
- Python documentation, `concurrent.futures`: `ProcessPoolExecutor` "uses the
  `multiprocessing` module, which allows it to side-step the Global Interpreter Lock but also
  means that only picklable objects can be executed and returned"; `Executor.map`: "If a *fn*
  call raises an exception, then that exception will be raised when its value is retrieved from
  the iterator"; `BrokenProcessPool` "is raised when one of the workers of a
  `ProcessPoolExecutor` has terminated in a non-clean fashion"
  (https://docs.python.org/3.12/library/concurrent.futures.html, read 2026-12-04).
- Python documentation, `multiprocessing`, "Contexts and start methods": `spawn` is "The
  default on Windows and macOS"; of `fork`: "Note that safely forking a multithreaded process
  is problematic", and "The default start method will change away from *fork* in Python 3.14"
  (https://docs.python.org/3.12/library/multiprocessing.html, read 2026-12-04).
- No benchmark harness was read for this.

## Limits

- In the agents' sandbox the process pool cannot start, so `score`, V4, V6 and the golden test
  run on one process there, and the tests marked `processes` are skipped with that reason.
  They run wherever Docker tests run.
- `pytest -n 8` alone does not run the Docker tests; the summary says so for each of them.
- A script that calls `score_run` or `verify_run` with `jobs` above 1 must guard its body with
  `if __name__ == "__main__"`, as every program that starts processes afresh must.
- With several processes a broken run is scored completely before its first error is
  reported.
