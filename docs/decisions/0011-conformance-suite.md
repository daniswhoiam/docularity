# 0011 — The adapter conformance suite

- **Status:** accepted for M1. The checks and their order were set by the orchestrator, who owns
  the adapter contract; this records how they are implemented and what each one can and cannot
  prove. Items marked **open** are for the maintainer.
- **Date:** 2026-11-30
- **Code:** `src/docularity/adapters/conformance.py`, `src/docularity/adapters/samples.py`,
  `tests/conformance/`, `tests/support/conformance_fakes.py`

## Context

SPEC §3.3: "`docularity adapter test <name>` checks the contract, schema validity,
unsupported-format handling, timeout behavior, offline operation and determinism (when the adapter
declares itself deterministic)". CLAUDE.md requires every new engine to pass it before it is
merged, and asks that a new engine needs nothing but `adapters/<name>/`. So the suite is the gate
that decides whether an adapter honours the contract the runner relies on (0004).

## Decision

### Run exactly as the runner runs

The suite builds every container request from the runner's own pieces: the command line from
`adapter_args`, the staged name from `input_filename` (`input.<format>`, the document alone in its
own input directory, mode 0444 in a 0755 directory), a fresh output directory per container (mode
0777), the same `ContainerRuntime.run`, the SPEC's default timeout of 60 s per conversion unless
the caller passes another, and the same outcome rules (timeout first, then `classify_result` on
`result.json`). It never re-implements them, so an adapter cannot pass the
suite and then be judged differently by a run. Everything the suite writes goes into one empty
`work_dir`; container names carry a token derived from that directory, so two suites running at
once cannot remove each other's containers.

### Run everything, then judge

The suite first runs every container it needs, in a fixed order: one conversion with `default` per
sample, two more per sample for C10 when the first succeeded and the adapter declares itself
deterministic, one with an undeclared config, one with an undeclared format and one with a 1 ms
timeout (nine containers for the two DOCX samples). Only then does it evaluate the
checks, each from the recorded outcomes. A check therefore never depends on another check having
passed, except where the dependency is logical and stated (C8 needs C3; C4 and C10 need
conversions). A check that cannot run fails with a detail that starts with "not run:" and names the
reason; the only `skip` is C10 for an adapter that declares `nondeterministic: true`. The report
says `passed` when nothing failed, and the terminal output says explicitly that a skip is not a
pass.

The suite never raises for something an adapter did. A `ContainerRuntimeError` (daemon gone,
create refused) propagates, as in the runner (0004 rule 7): it is not the adapter's doing and
nothing about the adapter has been learned.

### The checks

| ID | What it proves | What it cannot prove |
|---|---|---|
| C1 descriptor | `adapter.yaml` validates against the contract, its `name` is the directory name, `default` exists (all through `load_adapter`, the runner's loader). | That the descriptions are true: `supports`, `engine_version` and `nondeterministic` are claims C3, C6 and C10 test only on the samples. |
| C2 image-pinned | The image is a `repo@sha256:` reference and the runtime resolves it to exactly that image: the runner's preflight rule, applied before anything runs. | That the image was built from this directory's Dockerfile. A pin says which image runs, not how it was made. |
| C3 converts | Every sample in a declared format converts with `default` in a fresh, offline, read-only container: schema-valid result, status ok, exit code 0, and the engine name and version `adapter.yaml` declares (read from the stored `result.json`). All conversions count, the C10 repeats included. | Anything about quality: no output is compared with anything but other outputs of the same adapter. It also says nothing about documents unlike the samples. |
| C4 clean-output | A finished conversion leaves exactly `result.json` in `/out`: no stray files, no leftover temporary files from a non-atomic write. Conversions that timed out are left out; a missing `result.json` counts as a violation. | That the adapter leaves `/out` clean when it fails or is killed. |
| C5 unknown-config | An undeclared config name is answered with a valid result, status error, exit code 0, instead of silently running some default. | That declared configs other than `default` behave as described. |
| C6 unsupported-format | A file in a format nobody declares (`input.unsupportedformat`, a few arbitrary bytes) is answered with status unsupported rather than a crash, garbage or an attempt to convert. | How the adapter treats a corrupt file in a format it does declare. |
| C7 timeout | A container of this image is stopped by the harness timeout, ends as `timeout` (assigned by the harness) and is reported removed. | That the engine finishes real documents within the run's timeout, or how it reacts to a signal: the harness sends SIGKILL, and at 1 ms the entrypoint has usually not even started. |
| C8 offline | Every container ran with network mode none and no other network, and conversion (C3) passed under it, so the adapter does not need the network for these inputs: no model download at run time. | That no other input triggers a download, or that an engine which tries the network, fails and silently falls back to a weaker path is noticed: its output would still be ok. |
| C9 read-only-root | Every container reported a read-only root, a tmpfs at `/tmp` and exactly the two mounts `/in` (read-only) and `/out` (read-write). The flags are the runtime's, so what this really catches is an image that adds mounts: a `VOLUME` instruction gives the adapter a writable directory outside `/tmp` and `/out` despite `--read-only` (verified with a probe image on Docker 29.8). | That the adapter never needs to write elsewhere on inputs other than the samples: on the samples that need shows up in C3, as a failed conversion. |
| C10 deterministic | Three conversions of each sample, each in a fresh container, give the same output SHA-256. | Determinism across hosts, CPU counts, kernel versions or time. V11 re-runs a sample of a real run; C10 is the cheap gate before an adapter is admitted. |

### Choices that were not obvious

1. **The timeout check uses 1 ms.** The alternatives were a long-running input or a long wait.
   No input makes a conforming adapter hang, and waiting for a 60-second timeout on purpose would
   cost a minute per adapter while proving no more. With 1 ms the harness's timeout path (kill,
   inspect, remove) runs against this image whatever state the container is in, which is the
   property an adapter could break: an image whose containers cannot be stopped and removed at
   any moment would leave state behind between attempts. Stopping a container that is already
   running is proven once for the harness by `tests/adapters/test_docker_real.py`, with a probe
   that sleeps.
2. **Untested formats fail C3.** An adapter that declares a format for which no sample exists
   cannot be shown to convert it, and "pass" would claim it does. Slice 1 has DOCX samples only,
   because the producer renders only DOCX.
3. **C6 checks the status only.** C3 and C5 also require exit code 0, as the orchestrator's brief
   specifies; for C6 the brief asks for the status alone, and the contract (0004 rule 3) says the
   exit code never changes a status. **Open**, see below.
4. **The repeats for C10 are skipped for a sample whose first conversion failed.** Repeating a
   failure costs up to a timeout per container and cannot make C10 pass.
5. **Failure details quote the adapter.** A failed container's detail gives the harness's note,
   the adapter's error type and message, the exit code and the last line of standard error, each
   cut at 200 characters. Without that an adapter author would have to rerun the container by
   hand. Identical findings in several containers are listed once with every container named.
6. **The report does not depend on where it ran.** Details carry no host paths, container ids,
   timings or timestamps; a harness note that quotes a path inside `work_dir` is rewritten to
   `<work_dir>`, and a C1 error names the adapter directory by its name. Running the suite twice
   on a deterministic adapter gives the same text (checked against the pinned image in the table
   below).
7. **The samples come from the generator.** `conformance_samples()` takes seed 33 of the `prose`
   category and picks the first short document without headings and the first short one with
   headings, rendered by the `python-docx` producer. The search, rather than two fixed numbers,
   keeps the samples small if the generator changes. They need no ground truth, and no engine
   output is stored anywhere.
8. **The throwaway Docker adapters share one entrypoint.** `tests/conformance/adapters/` holds
   seven adapters (one conforming, six broken), each a Dockerfile and an `adapter.yaml`. They share
   `_fixture/entrypoint.sh`, POSIX sh on `alpine:3.20` pinned by digest (the base the probe image
   already uses); each Dockerfile selects the one rule it breaks with `FIXTURE_FLAW`, so the flaws
   are visible side by side in one script. The test session copies each directory, adds the
   entrypoint, builds it and pins the copy to the digest of that build. The images run as root on
   purpose: when the `writes-root` fixture fails, the cause is the read-only root, not file
   permissions.
9. **What an adapter writes is shown escaped.** Details quote standard error, error messages,
   field names from an invalid `result.json` and file names left in `/out`, all chosen by the
   adapter under test. Every character that is not printable (line breaks, terminal escape
   sequences, bidirectional overrides, undecodable file-name bytes) is written as its escape, so
   the adapter cannot add lines to the verdict or redraw it. Each finding stays one line.
10. **An output directory the harness cannot list fails C4.** A container running as root can
    take the harness's permissions away from `/out` (`chmod 000 /out` does reach the host
    directory; observed on Docker Desktop 29.8). The suite then reports C4 as failed for that
    conversion instead of raising, because a broken adapter must never crash the suite.

### The suite's own mutation testing

`tests/conformance/test_conformance.py` runs the suite against a scripted pretend adapter
(`tests/support/conformance_fakes.py`) and asserts, for 17 adapter flaws and 9 runtime-reported
violations, that exactly the check for that rule fails, plus only the checks that cannot hold
without it. A sweep that weakened each rule of `conformance.py` in turn (30 mutants, from "C9
ignores a writable `/in`" to "blocked checks pass") was killed completely by these tests; it found
two gaps, a conversion that exits without a result and an undeclared config answered as
`unsupported`, which are now flaws in the fake. The independent review ran its own sweep of 25
mutants. Three survived at first: judging a result before the timeout, C3 ignoring the C10
repeats, and C9 looking at only some containers. They are now covered by a result written after
the timeout, a repeat conversion that crashes, and one container with a writable root. The review
also added tests for an adapter that locks `/out` and for an adapter that writes control sequences
(choices 9 and 10). `tests/conformance/test_conformance_docker.py` repeats the main cases against
real images.

### Result on the first engine

`adapters/markitdown`, image
`docularity/adapter-markitdown@sha256:23b75b13d38baec0466958b412ddd71a5b7f153f5e58b29c7e8d22d3d7f8f8b5`,
2026-11-30, Docker 29.8 (Docker Desktop, containerd image store): all 10 checks pass in 6 to 9
seconds (nine containers), and two further runs gave byte-identical text.

## Alternatives considered

- **Driving the runner itself** (`execute_run` on a generated corpus and run spec). Rejected: the
  runner refuses undeclared configs before anything runs, which is exactly what C5 needs to send,
  and it would write a run directory, receipt and evidence nobody uses.
- **Comparing outputs with ground truth or with a reference output.** Rejected: that is scoring,
  not conformance, and a stored engine output would be an engine-derived reference.
- **One self-contained entrypoint per throwaway adapter.** Rejected: seven near-identical copies
  hide which line differs.
- **Skipping (instead of failing) checks that cannot run.** Rejected: a skip reads as harmless,
  and an adapter without a usable image has not shown anything.

## Sources

- Docker's `alpine:3.20` image index digest
  `sha256:d9e853e87e55526f6b2917df91a2115c36dd7c696a35be12163d44e6e2a4b6bc`, read with
  `docker pull alpine:3.20` on 2026-11-30.
- The behaviour of an image `VOLUME` under `--read-only` and `docker rm -f` was observed directly
  with a throwaway probe image on Docker 29.8, not taken from documentation.
- No other benchmark harness was read.

## Open points for the maintainer

- **C6 and the exit code.** Should an `unsupported` answer also require exit code 0, as C3 and C5
  do? Options: (a) keep the status alone, as now; (b) require exit 0 in C6 as well, so every
  answered case has the same rule. Recommendation: (b), with the contract text in
  `contract.py` saying that an adapter exits 0 whenever it wrote `result.json`.
- **Anonymous volumes.** The runtime removes containers with `docker rm -f`, which leaves an
  image's anonymous volumes behind (observed). C9 keeps such images out at conformance time, but
  a run does not check it. Recommendation: remove with `docker rm -f -v` and have V8 reject any
  mount other than `/in` and `/out` in the evidence.
