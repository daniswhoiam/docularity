# 0004 — Runner: container invocation, outcome rules and evidence

- **Status:** accepted for M0; items marked **for the maintainer** touch the adapter contract
  (CLAUDE.md: ask-first)
- **Date:** 2026-11-30
- **Code:** `src/docularity/adapters/{contract,runtime,docker}.py`, `src/docularity/runner/`

## Context

SPEC §3.3 gives the invocation as one `docker run --rm --network none --read-only --tmpfs /tmp
-v <in>:/in:ro -v <out>:/out <image@digest> --config <name> /in/<file> /out/result.json` and two
outcome rules (timeout, malformed). V7 and V8 later have to establish, after the fact, that every
attempt ran without network and in isolation.

## Decision

1. **Same container, four commands.** The runner executes `docker create` (with exactly the flags
   above, minus `--rm`), `docker start --attach`, `docker inspect`, `docker rm -f`. The container
   an adapter sees is identical. Splitting the call lets the harness read back what Docker itself
   reports about the container that ran: network mode, read-only root, mounts, tmpfs, image ID,
   exit code, OOM kill. That goes into `evidence.jsonl`, one record per attempt. V7 and V8 check
   Docker's report, not the harness's intentions.
   *Alternative:* literal `docker run --rm` and a log of the argv. Simpler, but the evidence would
   be the harness quoting itself.
2. **No relaxing switch.** The runtime interface has no parameter for networking, the root
   filesystem or extra mounts. A run cannot be configured into a weaker isolation.
3. **Outcome rules, in order** (the harness's measurement is authoritative):
   timeout → `timeout`; `result.json` missing, larger than 64 MiB or not valid against
   `result.v1.json` → `malformed`; otherwise the status the adapter reported.
   **For the maintainer:** the exit code is recorded and does not change the status. The SPEC only
   ties `malformed` to the result file. The alternative ("non-zero exit ⇒ malformed") would punish
   an engine whose native library crashes during interpreter shutdown after a complete result was
   written.
4. **`result.json` is strict.** Unknown fields are rejected, `ok` requires `output`, `error`
   requires `error`. An `ok` result with empty content is valid (that is the `empty` baseline).
5. **Engines never see ground truth or file names.** Each document is staged alone in its own
   input directory as `input.<format>`, so neither other documents nor the category in a corpus id
   are visible inside the container. The runner never opens ground-truth files.
6. **`output_sha256`** is the SHA-256 of the UTF-8 bytes of `output.content`, set exactly when the
   status is `ok`. It cannot be the hash of `result.json`: that file carries self-reported timings.
7. **Infrastructure failures are not engine failures.** If Docker itself fails (daemon gone, create
   refused), the run stops, nothing is recorded for that attempt, and the run resumes later. An
   engine that cannot start, crashes, hangs or writes garbage is an outcome and is recorded.
8. **Resume.** Evidence is appended before the attempt record. On resume, a torn last line is
   dropped, evidence without an attempt record is pruned, and leftover output directories are
   recreated fresh. Duplicate, foreign or unexpected attempt records make the runner refuse; it
   never repairs the attempt log by deleting.
9. **Receipt in two parts.** `run` writes what executed (spec and corpus hashes, images, harness
   commit and dirty flag, host). `score` adds what scored (scorer and component versions, harness
   commit at scoring time). Re-scoring with the same code reproduces the receipt byte for byte.
10. **Run ids** are `<UTC start>-<first 8 hex of the run spec hash>`. They identify an execution;
    they are not derived from content, so two executions of one spec stay distinguishable.

## Refinements after the independent review of the runner

The reviewer of the runner package found defects and gaps; these rules are the result.

11. **Leftover evidence is pruned only if it is the last evidence record.** Records are appended
    one at a time, evidence first, so an interruption can leave at most one evidence record
    without its attempt, and only at the end. Evidence without an attempt anywhere else means the
    attempt log was edited, and the runner refuses. Before this rule, deleting a failure's line
    from the attempt log and resuming re-ran the attempt and replaced the failure silently.
12. **A run with a receipt is sealed.** It is read strictly and never repaired or continued.
13. **Container names cannot collide.** `docularity.<run id>.<token>.<adapter>.<config>.<doc>.r<n>`,
    joined with `.`, which none of the parts can contain. The token is derived from the run
    directory, so two executions of one spec started in the same second do not share names. The
    runtime removes any container already carrying an attempt's name, so a collision would let
    one attempt kill another.
14. **`docker create --pull never`.** Images are resolved (and pulled if needed) before the first
    attempt. A container is only ever created from exactly that image; if it has vanished, create
    fails and the run can be resumed, instead of Docker fetching something mid-run.
15. **Docker losing a container is not an engine failure.** If the attach call returns while the
    container is still alive, or the container never started and Docker recorded no error, the
    runtime raises and nothing is recorded. A container that could not start *and Docker says
    why* (missing or non-executable entrypoint) is an adapter defect and stays an outcome.
16. **Container output is bounded.** Standard output is discarded and only the last 4 KB of
    standard error are kept while the container runs, so an adapter cannot exhaust harness memory.
17. **One harness version per run.** `run.json` records the harness version at the start (read
    before the run directory exists, so the run's own files cannot make the checkout look
    modified). Resuming with another version is refused, and the receipt reports the recorded one.
18. **Permissions.** Output directories are created world-writable and staged inputs
    world-readable, so adapter images that run as a non-root user work on Linux hosts.

**Known gap, for M2's integrity audit.** If both the attempt record and its evidence are removed,
a resume re-runs the attempt and nothing shows that it ran before. Rule 11 catches the lazy
version (only the attempt line removed), not this one. A launch log written before each container
starts would make re-launches visible in `verify` and in the report.

## Open points for the maintainer

- **Dirty checkouts.** The receipt records `dirty: true` and the report says so under known
  limitations, but `verify` does not fail on it. Recommendation: make V9 fail on a dirty harness
  once slice 1 is complete, so published results always map to a commit.
- **Locally built images.** `adapter build` pins `adapter.yaml` to the digest of the local build.
  Images are not published, so digests differ between machines. Publishing them to a registry
  would make the pin portable; that is outward-facing and was not done.
