# 0026 — Reproducible image builds

- **Status:** accepted for S1 (WP6). The points marked **for the maintainer** were decided on
  2026-12-03, each as recommended: Q67 (`source`), Q63 (what a build sees), Q68 (no cache)
- **Date:** 2026-12-01
- **Code:** `src/docularity/adapters/reproducible.py` (new; `build_reproducibly`), `build.py`,
  `docker.py` (`build_argv`, `build_image`), `runtime.py` (`ImageInfo.labels`), `cli.py`
  (`adapter build`, `corpus build-producer`), `corpus/producers/libreoffice.py` (since
  2026-12-03, section "The producer image")
- **Adapters:** every `adapters/<name>/Dockerfile`; new `requirements.lock` for `markitdown`
  and `docling`; `producers/libreoffice/producer.yaml` gains `license`
- **Tests:** `tests/adapters/test_reproducible.py`, `test_build_reproducibly.py`,
  `test_build.py`, `test_docker.py`, `test_reproducible_docker.py` (Docker), each adapter's
  `tests/`, `tests/corpus/test_libreoffice.py` and `test_libreoffice_docker.py` (Docker)
- **Builds on:** ADR 0004 ("Locally built images"), 0005, 0009, 0010, 0016 and 0017 (the
  adapters), 0020 (V2), 0022 row C3

## Context

ADR 0022 C3 decided that adapter images are built reproducibly now and published at launch:
`SOURCE_DATE_EPOCH`, no timestamped attestation, pinned base images, OCI licence annotations.
The S1 remainder spec (WP6) adds that every package install is locked and that a rebuild of an
unchanged adapter gives the same image digest on the same machine.

Until now `docularity adapter build` ran `docker build -t <tag> <adapter dir>`. Two such builds
of the same directory give two digests. On this machine (Docker 29.8.0, BuildKit v0.33.0,
docker driver, containerd image store), a three-line Dockerfile (`FROM` pinned, one `COPY`, one
`RUN` writing a fixed string) built twice with `--no-cache` gave `sha256:4765e1e3…` and
`sha256:77b66c59…`. The differences:

1. **The provenance attestation.** Docker adds one by default, and its `min` mode records
   `startedOn`, `finishedOn` and an `invocationId` (Docker docs, SLSA provenance).
2. **Timestamps in the image config.** `created` and every `history[].created` are the build
   time.
3. **File times in the new layers.** A `RUN` writes files at the time it runs; `COPY` keeps the
   time the file has in the build context, which is the checkout's.
4. **The build cache** (found while doing this work, not in any documentation read). `COPY`
   keeps a file's time, the cache key ignores it, and BuildKit's `rewrite-timestamp` only lowers
   times that are later than `SOURCE_DATE_EPOCH`. A cached layer therefore carries the file
   times of whichever build made it, unless they are later than `SOURCE_DATE_EPOCH`. Shown with a
   probe: the same file content with two different times (both earlier than the epoch used),
   built with the cache, gave one layer with the first build's time; built with `--no-cache`, it
   gave the second's. In this work's first design (`SOURCE_DATE_EPOCH` from a commit time,
   section 3), the first build of `empty` reused a layer cached by the M1 build and got another
   digest than the builds after it. A cached step also hides a step that is not deterministic.
5. **Python bytecode.** `pip install --compile` writes timestamp-based `.pyc` files, which hold
   the source file's time; once the build rewrites file times, they no longer match their
   sources and Python compiles every module again in memory at each start.
6. **Inputs that float.** Two adapters pinned every package by version but not by file, so a
   file uploaded later for a pinned version could change the image.

## Decision

### 1. One reproducible build path, in the harness

`DockerRuntime.build_image(context, tag, settings)` with `BuildSettings` runs (`build_argv`):

```
docker build --provenance=false --sbom=false
  --build-arg SOURCE_DATE_EPOCH=0
  --label <key>=<value> ...                       (sorted by key)
  --output type=image,name=<tag>,rewrite-timestamp=true,unpack=false,compatibility-version=30
  --no-cache
  <staged context>
```

- `--provenance=false --sbom=false`: no attestations (Docker docs, attestations: "opt out of
  attestations with `--provenance=false --sbom=false`"). With them off the image is one OCI
  manifest, and its digest is the image ID.
- `SOURCE_DATE_EPOCH` as a build argument: BuildKit uses it for `created` in the image config and
  its history (BuildKit `docs/build-repro.md`). An explicit `--build-arg` wins over a
  `SOURCE_DATE_EPOCH` in the caller's environment, which Buildx otherwise passes on (checked:
  `SOURCE_DATE_EPOCH=0` in the environment and `--build-arg …=1764547200` gave the 1764547200
  image).
- `rewrite-timestamp=true`: the image exporter rewrites the file times of the new layers to
  `SOURCE_DATE_EPOCH` (image exporter options; build-repro.md, BuildKit ≥ 0.13).
- `unpack=false`: with the docker driver the exporter refuses `rewrite-timestamp` together with
  unpacking ("exporter option "rewrite-timestamp" conflicts with "unpack""). The image is
  unpacked when the first container is created; runs and the conformance suite work unchanged.
- `compatibility-version=30`: pins "digest-affecting image assembly behavior" (build-repro.md),
  so a BuildKit upgrade that changes a default does not change a digest by itself. BuildKit
  v0.33 records `compatibilityVersion: 30` for its default path.
- `--no-cache`: every step runs again (point 4 of the context). With `SOURCE_DATE_EPOCH=0` every
  later file time is lowered to 0 anyway, so the cache could no longer leak a time; it would
  still hide a step that is not deterministic, and it would not show that the image can still be
  built from its pinned inputs. Without the cache every build shows both.
  `tests/adapters/test_reproducible_docker.py` fills the cache with a step that writes random
  bytes and checks that the harness's build does not reuse it (and fails if `--no-cache` is
  dropped).
- Labels, not annotations: section 5.

The build path is the harness's, not the adapters': `docularity adapter build` is the only way
an adapter is pinned, and no adapter carries code for it. `build_image` without settings is the
plain build it was (the conformance suite's own test images use it).

### 2. The build inputs and the staged context

An adapter's build inputs are the regular files of its directory except `adapter.yaml`,
`README.md` and `tests/`, and except names that start with `.` or are `__pycache__` (editor,
operating system and interpreter state). `adapter.yaml` records the result of the build (the
digest), so it cannot also be an input of it; the README and the host-side tests never go into
an image. The harness copies the inputs into a fresh temporary directory, with mode 0644 (0755
for a file executable by its owner), directories 0755 and every time set to
`SOURCE_DATE_EPOCH`, and builds that. A symbolic link or any other kind of file is refused, not
followed. So nothing about the checkout (umask, checkout time, editor state, a pin or a README
edit) reaches the image or its digest.

*Field practice:* `.dockerignore` is Docker's way to narrow a context; staging was preferred
because the harness then hashes exactly the files the build is given (section 4), instead of
reimplementing `.dockerignore` matching to know what they are.

### 3. `SOURCE_DATE_EPOCH` is the constant 0

Every image the harness builds has `SOURCE_DATE_EPOCH=0` (1970-01-01T00:00:00Z): the image's
`created`, the history times and, through `rewrite-timestamp`, every file time in its new
layers.

*Why a constant:* it is the only value that depends on nothing that can change. The
reproducible-builds convention is "the last modification of the source"; Jib, built for
reproducible images, sets "the creation time of the container images to the Unix epoch" "for
reproducibility purposes" (Jib FAQ), and Docker's reproducible-builds guide sets
`SOURCE_DATE_EPOCH=0` for Bake.

*Alternatives:*
- the time of the repository's HEAD commit (Docker docs, BuildKit: `git log -1 --pretty=%ct`):
  every commit, also one that touches no adapter, changes every digest and breaks every pin;
- the time of the last commit that changed the adapter's build inputs. This was the first
  implementation. It is the convention's "last modification of the source", but it needs the
  inputs committed before every build (the `adapter-builder` role may not commit, so it could
  not pin an image), and rebasing, cherry-picking or squashing changes commit times, so
  integrating a branch would change digests of adapters whose content did not change;
- `SOURCE_DATE_EPOCH=context`: BuildKit leaves it unset for a local context;
- the clock or the files' times: not reproducible.

*Effect on the engines:* none on what they do. The time only appears where nothing reads it:
the config's `created`, and file times inside the image. Python bytecode is switched to hash
checks (section 8), so it does not use file times.

### 4. `revision` is the git tree object name of the build inputs

`org.opencontainers.image.revision` is the name git gives a tree holding exactly the staged
build inputs: what `git write-tree` prints for an index holding these files and nothing else
(SHA-1, git's default object format). The harness computes it from the staged copies without
git (`git_tree_id`, tested against `git write-tree`).

- *OCI:* "Source control revision identifier for the packaged software." In git's own terms a
  revision parameter "typically, but not necessarily, names a commit object", and tree objects
  are among the names it lists (gitrevisions).
- *Stable and honest:* it changes exactly when a build input changes, whatever happens to the
  history; the same files in any checkout give the same name. It describes the build inputs,
  not the whole adapter directory, so it does not depend on `adapter.yaml` and is not circular.
- *Limit:* the tree is not stored as an object in the repository (the adapter directory also
  holds `adapter.yaml`, the README and the tests), so `git show <revision>` does not find it.
  Finding the commits whose build inputs have this name takes the same computation over the
  history.

*Alternatives:*
- HEAD's commit id (what `docker/metadata-action` writes): every commit changes every digest;
- the last commit that changed the inputs: resolvable with `git show`, but tied to the history
  (see section 3);
- the tree id of the whole adapter directory (`git rev-parse HEAD:adapters/<name>`): circular,
  because `adapter.yaml` holds the digest, and it changes with every README or test edit;
- a SHA-256 of a listing of the context: as stable, but not an identifier any source-control
  tool knows.

### 5. Labels in the image config, not manifest annotations

The four keys are written as labels of the image config (`--label`), with the OCI key names.

- The OCI image spec allows it: `config.Labels` "MUST use the annotation rules", so the
  `org.opencontainers.image.*` keys mean the same there.
- Docker documents that its image store "doesn't support loading images with annotations" and
  that annotations need the image pushed to a registry (Docker docs, annotations). These images
  are local until launch.
- A label is part of the image config, so the image digest covers it, `docker image inspect`
  shows it (the harness reads it back after every build, section 7), and a push carries it
  unchanged.
- GitHub's container registry reads `source`, `description` and `licenses` from labels and
  recommends them for single-platform images ("For most images, you can use Docker labels").
- At launch, manifest annotations can be added when the images are pushed; that is when a
  registry first sees them.

### 6. `source`: left out until the project has a public URL **(for the maintainer)**

OCI: "URL to get source code for building the image". The repository has no remote, so no
honest URL exists. The label is left out, not given a value that would mean something else:

- an empty string (allowed by the annotation rules) reads as "no source", not "not published
  yet";
- a `file://` path names one machine, puts a local path into every image, and changes the
  digest from machine to machine;
- an invented URL is ruled out.

The value comes from one place: `[project.urls]` "Source" in `pyproject.toml` (the label
matched as PEP 753 normalizes it). Adding that line at launch puts the URL into every image the
next build makes (and changes every digest once, which publishing does anyway).

### 7. `licenses`, `base.digest`, and what the harness checks

- **`licenses`** is the adapter's `license` from `adapter.yaml`, checked to be an SPDX license
  expression by syntax (identifiers, `AND`, `OR`, `WITH`, parentheses; not against the SPDX list,
  which grows). It names the engine's licence, as SPEC §4 asks `adapter.yaml` to; the base image,
  the Java runtime and the installed dependencies carry their own licences, which the licence
  review before publishing (ADR 0022 C3) covers.
- **`base.digest`** is the digest the final stage's `FROM` pins, followed through stage names.
  For these images it is the digest of an OCI image index; the platform's image within it follows
  from the image's own platform. (The platform manifest's digest would need a registry lookup at
  build time.)
- **Pins are enforced:** every `FROM`, `COPY --from`, `ADD --from` and `RUN --mount=…,from=` must
  name an earlier stage, `scratch`, or `name@sha256:<64 hex>`; an image named through a variable
  is refused; `ADD` of a remote file needs `--checksum`; heredocs are refused, because their
  bodies cannot be told from instructions without a full parser. What a `RUN` downloads cannot be
  checked by the harness and is locked in each Dockerfile (section 8).
- **After the build**, the image must carry each label with its value, and no other non-empty
  `org.opencontainers.image.*` label (a base image's would describe the base). Otherwise nothing
  is pinned.

### 8. Every install locked

| Adapter | Floating before | Locked now |
|---|---|---|
| `empty`, `raw-text` | nothing: base by index digest, no install | unchanged |
| `markitdown` | 21 packages pinned by version, not by file | `requirements.lock` with each file's SHA-256 for linux/arm64 and linux/amd64; `--require-hashes` |
| `docling` | 106 packages pinned by version, not by file (torch and torchvision from the CPU-only index) | the same, from both indexes |
| `xberg` | already hash-locked (ADR 0017) | unchanged lock |
| `tika` | both bases by index digest, the distribution by its published SHA-512 | unchanged |

No adapter installs an operating-system package. The hashes were read from pip's own
installation report (`pip install --dry-run --report`, `--no-deps --only-binary=:all:`) inside
the pinned base image, once natively for linux/arm64 and once under emulation for linux/amd64,
so each is the file pip picks for that platform. Versions are unchanged; the installed
distributions of the rebuilt images were compared with the M1 images (see Results).

The three adapters that install Python packages declare `ARG SOURCE_DATE_EPOCH` before the
install, so pip's bytecode compilation sees it and writes hash-checked `.pyc` files instead of
timestamped ones (Python's `py_compile`: "The default is `PycInvalidationMode.CHECKED_HASH` if
the `SOURCE_DATE_EPOCH` environment variable is set"). An `ARG` is not part of the image's
environment, so the engines run with the environment they had.

## Results

On 2026-12-01, Docker Desktop 4.92.0 (Engine 29.8.0, BuildKit v0.33.0, docker driver, containerd
image store), linux/arm64. Every build ran without the cache. "Builds" counts the builds with
the final build inputs: for all but `docling`, two from a copy of the adapter directory outside
the checkout and one in place after its README was edited. All gave one digest per adapter.

| Adapter | Digest (all builds) | Builds | Revision (git tree) | Conformance | Size |
|---|---|---|---|---|---|
| `empty` | `sha256:cda20cedebf9b336919f3e3168d5464fce4f01349cdcb49a1cafa93c3b4eb832` | 4 | `c536cef9` | 10/10 | 203 MB |
| `raw-text` | `sha256:da5707812a4e164f72c312bbc37a33368a2749a8d51691e35c6d582675b6ec30` | 3 | `f9e59233` | 10/10 | 203 MB |
| `markitdown` | `sha256:a26f8ef7b7f53bc94dc870fb1fb5290ad9329b48016725425889024d143e8911` | 3 | `52155b8d` | 10/10 | 435 MB |
| `xberg` | `sha256:d48e42c29ee2e98db3568aff59dd88cafbf48f3c3bb35ba9f49a54c8df08a79a` | 3 | `3ac5e364` | 10/10 | 477 MB |
| `tika` | `sha256:34216c244cc646f8c2839ed10f76d330e59a5b35f03ce244ef6e21bb82935f1e` | 3 | `83e12ebd` | 10/10 | 538 MB |
| `docling` | `sha256:bb942730cf86d8aa265a95c02305893d9d563472eab98c2b750747919ce805ac` | 2 (in place) | `7a6ed9c9` | 10/10 | 2.39 GB |

The engines do what they did. For `markitdown`, `xberg` and `docling` the rebuilt image
installs the same files as the M1 image (every `RECORD` entry except bytecode identical, the
same `pip freeze`, the same number of `.pyc` files); only the bytecode's invalidation mode
changed, from timestamp to checked hash. All four engine images convert the conformance samples
to byte-identical output (status, exit code and output SHA-256) as their M1 images. Checked-hash
bytecode costs no measurable time: one `docling` conversion took 4.2 to 4.5 s with either image
(three runs each, alternating). A `docling` build without the cache takes about 3.5 minutes here.

Only builds with the final design (`SOURCE_DATE_EPOCH=0`, no cache) are counted. The earlier
experimental builds of `empty` under the first design are described in point 4 of the context.

## The producer image (added 2026-12-03)

The LibreOffice producer image of ADR 0025 (`producers/libreoffice/`) is the second kind of
image the harness builds. It now takes the same path: `build_reproducibly`
(`adapters/reproducible.py`) holds what `adapter build` did after reading `adapter.yaml`, and both
`build_adapter` and the producer's `build_image` (`docularity corpus build-producer`) call it.
What differs is passed in:

- **What is not an input.** `producer.yaml` records the result of the build, as `adapter.yaml`
  does, so it is left out, with `README.md` and `tests/` for symmetry (the directory has
  neither). The inputs are `Dockerfile`, `convert.sh` and `snapshot.sources`.
- **The licence.** `producer.yaml` gains `license: MPL-2.0`, the image's `licenses` label.
  LibreOffice's licence page: "LibreOffice is made available subject to the terms of the Mozilla
  Public License v2.0" (https://www.libreoffice.org/about-us/licenses/, read 2026-12-03); third-party
  code it bundles and the Debian packages under it carry their own licences, which the licence
  review before publishing covers, as for the adapters (section 7). `producer.yaml` is not the
  adapter contract, so this was decided here.

An adapter's build sees and does exactly what it did (same arguments, same staged files, same
labels): `empty` rebuilt to `sha256:cda20ced…` after the change.

**Results**, same machine and Docker as above:

- Two builds without the cache gave one digest,
  `sha256:915c4618cfc7e3c56f1990b7b8eaba239df0ec4a9ce8dbba7ac22b417ba7de79`; revision (git tree)
  `b9e6465d`, base `debian:trixie-slim` index `sha256:8aa5a7bf…`. The `apt-get install` ran
  again in each (110 MB fetched from the snapshot); a Docker test builds the checkout's directory
  once more and requires the pinned digest.
- Nothing in the Dockerfile had to change. The snapshot archive fixes the packages, and the
  removal of logs, caches and package lists (ADR 0025) takes out what holds the time of the
  build; with `SOURCE_DATE_EPOCH=0` and `rewrite-timestamp` the rest is the same bytes. Checked
  in the image: no user is added (`/etc/shadow` is the base image's), and no text file holds the
  build date (a positive control found the snapshot date in the apt sources).
- The pin moved from `sha256:e6f3207b…` (a plain build) to `sha256:915c4618…`. The LibreOffice
  inside is the same: all 200 LibreOffice documents of the seed-2026 corpus are byte-identical
  when converted with either image.
- `docularity corpus generate --seed 2026 --size 200`, run twice into two directories: 400
  documents each, no fidelity refusal, the two directories byte-identical, manifest
  `sha256:12f95fd954411787b1e36d7344ecfb59c1fc1e7e607d14ba0a5316cdaab156d3`.

*What this does not show:* a build on another day. Two builds a minute apart rule out any time of
second or minute resolution; the checks above found no date of day resolution in the image.

## What this does not show

- **Another machine.** Digests are compared on one machine. Another machine with the same
  Docker, BuildKit and platform should give the same digests; that was not tried. The built-in
  Dockerfile frontend is not pinned (a `# syntax=` line would pin it, at the cost of pulling the
  frontend image); `compatibility-version` pins the exporter's assembly only.
- **linux/amd64.** No image was built for it. Its hashes in the locks are those of the files
  pip picked in its report under emulation, so an amd64 build should install them; that build
  has not been made.
- **Upstream files disappearing.** The locks pin files, not their availability. A file removed
  from PyPI (ADR 0017's retention note) makes the build fail; it never makes it different.
- **Downloads inside `RUN`.** The harness checks image pins and `ADD`; a `RUN` that downloads is
  locked by hand (the tika distribution by SHA-512, the wheels by SHA-256).
- **Cost.** Without the cache every build downloads and installs everything again (several
  minutes and about 1.5 GB of downloads for `docling`). Builds are rare; correctness was
  preferred. Option: a cached development build that is never pinned.

## Points for the maintainer, decided 2026-12-03

All three were decided (a): Q67, Q63 and Q68 in `docs/slices/s1-remainder-questions.md`.

- **`source` until launch** (section 6). Options: (a) leave the label out until
  `[project.urls] Source` exists; (b) write an empty value now. Recommendation: (a). Neither
  invents a URL; (a) says "unknown", (b) says "none".
- **What a Dockerfile may copy** (section 2). `adapter.yaml`, `README.md` and `tests/` are no
  longer in the build context, so a Dockerfile cannot `COPY` them; none does. SPEC §3.3 lists
  what an adapter directory holds but not what its build sees. Options: (a) keep the rule and
  name it in SPEC §3.3 at its next revision; (b) exclude only `adapter.yaml`, so that README and
  test edits change digests. Recommendation: (a).
- **Always without the cache** (section 1). Options: (a) keep; (b) add a cached development
  build that never pins. Recommendation: (a) for slice 1; builds are rare.

## Sources

Official documentation and specifications only, read on 2026-12-01:

- BuildKit, reproducible builds: https://github.com/moby/buildkit/blob/master/docs/build-repro.md
  (`SOURCE_DATE_EPOCH`, `rewrite-timestamp`, `compatibility-version`, the `context` value)
- Docker, attestations: https://docs.docker.com/build/metadata/attestations/ and SLSA provenance:
  https://docs.docker.com/build/metadata/attestations/slsa-provenance/ (min mode records
  `startedOn`, `finishedOn`, `invocationId`)
- Docker, image exporter options: https://docs.docker.com/build/exporters/image-registry/
- Docker, annotations: https://docs.docker.com/build/metadata/annotations/
- Docker, reproducible builds with GitHub Actions:
  https://docs.docker.com/build/ci/github-actions/reproducible-builds/
- OCI image spec, annotations: https://github.com/opencontainers/image-spec/blob/main/annotations.md
  and config: https://github.com/opencontainers/image-spec/blob/main/config.md
- reproducible-builds.org, `SOURCE_DATE_EPOCH`: https://reproducible-builds.org/docs/source-date-epoch/
- Jib FAQ ("Why is my image created 48+ years ago?"):
  https://github.com/GoogleContainerTools/jib/blob/master/docs/faq.md
- git, specifying revisions: https://git-scm.com/docs/gitrevisions
- Python, `py_compile`: https://docs.python.org/3.12/library/py_compile.html
- GitHub, labelling container images:
  https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry
- PEP 753, project URL labels: https://peps.python.org/pep-0753/
- SPDX 2.3, Annex D (license expressions): https://spdx.github.io/spdx-spec/v2.3/SPDX-license-expressions/
- Licences: the next section.

## Licences

Each `license` in `adapter.yaml` was checked against the engine's own repository and its
published package metadata for the pinned release, on 2026-12-01. None changed.

| Adapter | `license` | Engine's own statement |
|---|---|---|
| `empty`, `raw-text` | `MIT` | docularity's own code; the repository's `LICENSE` (MIT) |
| `markitdown` | `MIT` | `LICENSE` in github.com/microsoft/markitdown (GitHub reports SPDX `MIT`); PyPI `markitdown` 0.1.9: `license_expression: MIT` |
| `docling` | `MIT` | `LICENSE` in github.com/docling-project/docling (SPDX `MIT`); PyPI `docling` 2.155.0: `license_expression: MIT`. The README adds that individual models carry their own licences; this image holds no model weights (ADR 0010). |
| `xberg` | `MIT` | `LICENSE` in github.com/xberg-io/xberg (SPDX `MIT`); PyPI `xberg` 1.5.4: `license_expression: MIT` |
| `tika` | `Apache-2.0` | `LICENSE.txt` in github.com/apache/tika (SPDX `Apache-2.0`); tika.apache.org/download.html: "Apache Tika releases are available under the Apache License, Version 2.0." |
| producer `libreoffice` | `MPL-2.0` (in `producer.yaml`) | libreoffice.org/about-us/licenses: "LibreOffice is made available subject to the terms of the Mozilla Public License v2.0"; `COPYING.MPL` in github.com/LibreOffice/core is the MPL 2.0 text; bundled third-party code is under other licences (read 2026-12-03) |

Sources: https://api.github.com/repos/microsoft/markitdown/license,
https://api.github.com/repos/docling-project/docling/license,
https://api.github.com/repos/xberg-io/xberg/license,
https://api.github.com/repos/apache/tika/license, https://pypi.org/pypi/markitdown/0.1.9/json,
https://pypi.org/pypi/docling/2.155.0/json, https://pypi.org/pypi/xberg/1.5.4/json,
https://tika.apache.org/download.html.
