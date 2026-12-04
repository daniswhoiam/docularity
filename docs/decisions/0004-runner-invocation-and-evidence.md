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
   dropped, an attempt whose evidence is the last evidence record but which has no attempt record
   is adopted (rule 11), and the output directories of attempts that are executed are recreated
   fresh. Duplicate, foreign or unexpected records make the runner refuse; it never repairs the
   attempt log or the evidence by deleting records.
9. **Receipt in two parts.** `run` writes what executed (spec and corpus hashes, images, harness
   commit and dirty flag, host). `score` adds what scored (scorer and component versions, harness
   commit at scoring time). Re-scoring with the same code reproduces the receipt byte for byte.
10. **Run ids** are `<UTC start>-<first 8 hex of the run spec hash>`. They identify an execution;
    they are not derived from content, so two executions of one spec stay distinguishable.

## Refinements after the independent review of the runner

The reviewer of the runner package found defects and gaps; these rules are the result.

11. **A finished attempt is never run again (adoption).** The evidence record carries the
    harness's own measurements next to Docker's report: `timed_out`, `exit_code`, `wall_ms`,
    `started_at`, `finished_at` and `stderr_tail`. An attempt record is therefore a function of its
    evidence record and the stored `result.json`: its status is `timeout` if the evidence says the
    harness killed the container; otherwise rule 3 applied to the stored result decides; the other
    fields are copied from the evidence. One function (`attempt_from_evidence`) builds every
    attempt record, right after the container ran and again on resume. Records are appended one at
    a time, evidence first, so an interruption can leave at most one attempt with evidence but no
    attempt record, and only as the last evidence record. On resume that attempt is adopted once
    every other check has passed (including the image check on its own evidence): its attempt
    record is written from the evidence and the stored result, it is not executed again, and its
    output directory is left as it is. Evidence without an attempt record anywhere else means the
    attempt log was edited, and the runner refuses. `evidence.jsonl` is only ever appended to; the
    one exception is a torn last line, which is dropped.
    *Before this rule*, the last evidence record without an attempt record was pruned and the
    attempt re-run. Removing the receipt and then a failure's last attempt line, or only its
    trailing newline, therefore turned a recorded failure into a retry (M0 review, finding 7). Now
    the resume reproduces the failure from its evidence and executes nothing.
    *Alternatives:* keep the pruned evidence in a side file and re-run (rejected: re-running a
    finished container still replaces its outcome); complete a torn last line that is a whole
    valid record instead of dropping it (not done; see the open points).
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

19. **Run spec bounds.** `timeout_s` must be a finite number in (0, 86400] and `repetitions` an
    integer in [1, 100]. An infinite or astronomically large timeout never fires, so SPEC §3.3's
    timeout rule could not apply and one hanging engine would hang the run. An unbounded
    repetition count makes every step expand engines × documents × repetitions keys until memory
    runs out (M0 review, findings 24 and 28). SPEC §3.4 names neither bound; they are recorded
    here.
20. **`adapter.yaml` and `run.yaml` are read defensively.** A file that cannot be read (including
    one in a directory the harness may not search), is not UTF-8 or is nested too deeply to parse
    is an `AdapterError` or a `RunSpecError`, so `run`, `adapter build` and `adapter test` refuse
    with a message instead of a traceback (M0 review, finding 27).
21. **Harness provenance comes from the code that runs.** The commit and dirty flag in `run.json`
    and in the receipt are those of the checkout the running package was imported from
    (`paths.harness_checkout()`), never of whatever checkout the working directory or
    `DOCULARITY_ROOT` points at, and never of a repository a `GIT_DIR` variable names. If the
    package does not run from a git checkout that tracks it, the commit is recorded as unknown
    (M0 review, finding 1). Adapters are still looked up from the working directory's checkout.

**Known gap, for M2's integrity audit.** If both the attempt record and the evidence record of an
attempt are removed, a resume runs the attempt again and nothing shows that it ran before. The
same happens if the last lines of both files are torn, for instance by deleting their final
newlines, because torn tails are dropped. Adoption catches every edit that leaves the evidence in
place. A launch log appended before each container starts would make re-launches visible in
`verify` and in the report. Adoption also trusts the stored `result.json` as it is at resume time;
someone who can write the run directory can replace it for a non-timeout attempt, which is the
forging gap ADR 0008 lists for M2.

## Open points for the maintainer

- **A torn last line that is a whole record.** Today every torn tail is dropped. A strict prefix
  of a canonical JSON object line cannot itself be a valid object, so a torn tail that parses is
  the whole record lacking only its newline, and it could be completed instead. That would close
  the one-byte form of the known gap above. Recommendation: complete it.
- **Should `verify` recompute every attempt record from its evidence?** Since rule 11 an attempt
  record equals `attempt_from_evidence(evidence, result.json)`. V4 confirms status and hash for
  attempts that are not timeouts, and that harness-assigned failures carry a harness note; it
  does not compare the whole record, so a relabel between `timeout` and `malformed` passes.
  Recommendation: compare the whole record (a stronger check, so it is the maintainer's call).
- **Exit code and conformance.** Rule 3 says the exit code never changes a status, while the
  conformance suite requires exit code 0 whenever an adapter answered (ADR 0011). Recommendation:
  write "an adapter exits 0 whenever it wrote result.json" into the contract, so the gate enforces
  a written rule; the runner keeps recording what happened.
- **Anonymous volumes.** An image that declares a `VOLUME` gets a writable directory despite
  `--read-only`, and `docker rm -f` leaves the volume behind. The conformance suite keeps such
  images out; a run does not check. Recommendation: remove containers with `-v` and have V8 reject
  any mount other than `/in` and `/out` (M2).
- **Dirty checkouts.** The receipt records `dirty: true` and the report says so under known
  limitations, but `verify` does not fail on it. Recommendation: make V9 fail on a dirty harness
  once slice 1 is complete, so published results always map to a commit.
- **Locally built images.** `adapter build` pins `adapter.yaml` to the digest of the local build.
  Images are not published, so digests differ between machines. Publishing them to a registry
  would make the pin portable; that is outward-facing and was not done.
