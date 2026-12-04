# 0010 — Docling adapter

- **Status:** accepted for M1
- **Date:** 2026-11-30
- **Scope:** `adapters/docling/` only. No core code depends on this decision.

## Context

SPEC §2 names Docling as the second engine, and M1 needs it to prove the adapter contract with an
engine other than the first. The contract is the one in SPEC §3.3 and
`src/docularity/adapters/contract.py`, and the adapter follows the template that
`adapters/markitdown/` and ADR 0005 set: one image, invoked as
`--config <name> /in/<file> /out/result.json` with networking disabled, a read-only root
filesystem and a tmpfs at `/tmp`, writing one `result.json`. Slice 1 runs only `default`
configs, meaning the engine's documented basic usage with no tuning. SPEC §3.3 also requires the
image to bake in every model and weight it needs and to run fully offline.

Docling is a document-understanding toolkit. For PDFs and images it runs layout, table-structure
and OCR models. Whether any of that runs for a DOCX had to be established, because it decides
whether gigabytes of weights belong in the image.

## Sources

All were read on 2026-11-30.

1. **PyPI:** <https://pypi.org/project/docling/> and its JSON API
   <https://pypi.org/pypi/docling/json>, plus <https://pypi.org/pypi/docling-slim/2.155.0/json>.
   - Latest release 2.155.0, uploaded 2026-11-30 12:01 UTC, not yanked, not a pre-release.
   - `license_expression: MIT`; `requires_python: <4.0,>=3.10`.
   - `docling` 2.155.0 is a thin distribution whose only unconditional requirement is
     `docling-slim[standard]==2.155.0`; the code ships in `docling-slim`.
   - The page's "Python usage (recommended)" block:
     `converter = DocumentConverter()`, `result = converter.convert(source)`,
     `print(result.document.export_to_markdown())`, with
     `source = "https://arxiv.org/pdf/2408.09869"  # a document via a local path or URL`.
2. **GitHub README:** <https://github.com/docling-project/docling>. The same install command
   (`pip install docling`) and the same Python block as the PyPI page; the release list shows
   v2.155.0 as "Latest", Nov 30, 2026; "The Docling codebase is under MIT license. For individual
   model usage, please refer to the model licenses found in the original packages."
3. **Documentation, Usage:** <https://docling-project.github.io/docling/usage/>, "Basic usage":
   ```python
   from docling.document_converter import DocumentConverter

   source = "https://arxiv.org/pdf/2408.09869"  # file path or URL
   converter = DocumentConverter()
   doc = converter.convert(source).document

   print(doc.export_to_markdown())  # output: "### Docling Technical Report[...]"
   ```
4. **Documentation, Installation:**
   <https://docling-project.github.io/docling/getting_started/installation/>.
   - "To use Docling, simply install `docling` from your Python package manager, e.g. pip:
     `pip install docling`".
   - "One common situation is the installation on Linux systems with cpu-only support. In this
     case, we suggest the installation of Docling with the following options:
     `pip install docling --extra-index-url https://download.pytorch.org/whl/cpu`".
   - "The `docling` package is designed to offer a working solution for the Docling default
     options."
5. **Documentation, Advanced options:**
   <https://docling-project.github.io/docling/usage/advanced_options/>, "Model prefetching and
   offline usage": "By default, models are downloaded automatically upon first usage." Prefetched
   models are used through `artifacts_path`, `--artifacts-path` or `DOCLING_ARTIFACTS_PATH`.
6. **Documentation, Supported formats:**
   <https://docling-project.github.io/docling/usage/supported_formats/>. DOCX is listed ("Default
   formats in MS Office 2007+, based on Office Open XML"). On e-mail footers it notes that text
   "is retained in the furniture content layer. Default Markdown exports omit this layer".
7. **Hugging Face Hub environment variables** (huggingface_hub 2.5.0, the version the lock
   installs): <https://huggingface.co/docs/huggingface_hub/package_reference/environment_variables>.
   `HF_HOME` sets where the hub stores data; with `HF_HUB_OFFLINE` "no HTTP calls will be made to
   the Hugging Face Hub"; `HF_HUB_DISABLE_TELEMETRY=1` "globally disable[s] telemetry".
   Transformers' installation page (v5.24.1, <https://huggingface.co/docs/transformers/installation>)
   names `HF_HUB_OFFLINE=1` for offline mode and no other variable.
8. **The engine's own code:** the `docling-slim` 2.155.0 wheel (sha256 `49706bb1…e77a`), read
   only to confirm what the default conversion of a DOCX does. This is the engine under test, not
   a benchmark harness.
   - `document_converter.py`: the default option for `InputFormat.DOCX` is `WordFormatOption()`,
     whose pipeline is `SimplePipeline` and whose backend is `MsWordDocumentBackend`. `convert()`
     raises `ConversionError` unless the status is success or partial success.
   - `pipeline/simple_pipeline.py`, `pipeline/base_pipeline.py` and
     `datamodel/pipeline_options.py`: the only models `SimplePipeline` can run are the picture
     classifier, picture description and chart extraction enrichments and speech recognition for
     embedded media; `do_picture_classification`, `do_picture_description`, `do_chart_extraction`,
     `do_media_conversion` and `keep_media` all default to `False`.
   - `datamodel/settings.py`: the engine's cache directory is `~/.cache/docling`.
   - `backend/msword_backend.py`: headers, footers, footnotes and endnotes go into the furniture
     layer.
9. **Base image:** the same `python:3.12.16-slim-trixie` index digest as ADR 0005.
10. **PyTorch on PyPI:** <https://pypi.org/pypi/torch/2.15.0/json>. Its requirements include
    `nvidia-cudnn-cu13==9.26.0.51; platform_system == "Linux"` and three more `nvidia-*` packages
    with the same marker.

## Decision

1. **Default config = the documented basic usage.** The entrypoint calls
   `DocumentConverter().convert(str(input_path)).document.export_to_markdown()` and writes the
   string, unmodified, as `output.content`. None of the three calls gets an argument beyond the
   source path, so no format, pipeline or backend option, OCR setting, enrichment, artifacts path
   or remote service is configured. The path is passed as a `str`, as in the documented example.
2. **Install what the installation guide says, with the CPU-only PyTorch it gives for Linux.**
   `docling==2.155.0` with `--extra-index-url=https://download.pytorch.org/whl/cpu`. The guide
   says the `docling` package is the working solution for the default options, so the image
   installs it whole (`docling-slim[standard]` and everything that pulls in) rather than a subset.
   The CPU index changes how PyTorch is packaged, not what the engine does: PyTorch 2.15.0 from
   PyPI requires the NVIDIA CUDA libraries on Linux (`nvidia-cudnn-cu13`, `nvidia-nccl-cu13` and
   others), in a container that never sees a GPU.
3. **Lock the whole dependency set.** pip resolved the install above on 2026-11-30 inside the base
   image, for linux/arm64 natively and for linux/amd64 under emulation (`pip install --dry-run
   --report`). Both gave the same 106 distributions at the same versions; PyTorch and torchvision
   are `2.15.0+cpu` and `0.29.2+cpu` from the CPU index for both. The Dockerfile lists all 106 and
   installs them with `--no-deps --only-binary=:all: --compile`, then runs `pip check` ("No broken
   requirements found"). The exact locked command was dry-run again for linux/amd64 and resolved
   to binary wheels for all 106. Without the lock, a rebuild could pick up a newer
   `docling-core`, which holds the Markdown serializer, and change the output while
   `engine_version` still read 2.155.0.
4. **No model weights in the image.** Converting a DOCX with the default options loads no model
   and downloads nothing; the evidence is under "Verification". Baking in the layout, table
   structure, picture classifier, code/formula and OCR models (`docling-tools models download`)
   would add weights that this config never reads, so they are left out. If a later config or
   format needs a model, it is downloaded at build time and pointed at with
   `DOCLING_ARTIFACTS_PATH`, the documented offline mechanism.
5. **Runtime environment.**
   - `HOME`, `TMPDIR`, `XDG_CACHE_HOME` and `HF_HOME` are under `/tmp`, so the engine's cache
     (`~/.cache/docling`) and the Hugging Face cache would land on the tmpfs.
   - `HF_HUB_OFFLINE=1` makes any attempt to fetch weights fail at once instead of waiting on a
     network that is not there; `HF_HUB_DISABLE_TELEMETRY=1` is set as well. Both are documented
     (source 7). They change nothing for a DOCX conversion, which never imports the hub client.
   - `PYTHONDONTWRITEBYTECODE=1`, with bytecode compiled at build time.
   - The container runs as `nobody` (65534:65534); the engine needs no write access outside
     `/tmp` and `/out`. The entrypoint is in exec form.
   - `PYTHONHASHSEED` is deliberately not set, as in ADR 0005.
6. **Format gate, error mapping and result writing as in ADR 0005.** Only a lower-cased `docx`
   extension reaches the engine; anything else is `unsupported`/`unsupported_format`. An unknown
   config is `unknown_config`. Any `Exception` from the import, the constructor, `convert()` or
   the export becomes `status: error` with the class name and the message cut at 2000 characters.
   The result is written atomically with mode 0644, and the exit code is 0 whenever it was
   written.
7. **`wall_ms` covers `convert()` and `export_to_markdown()`**, without the import and the
   constructor. For this engine both calls are needed to turn a document into Markdown. It is
   informational.
8. **`engine.version`** is read at run time from the `docling` distribution, the one the
   documentation tells users to install and the one `engine_version` names. `docling-slim` is
   pinned to the same version in the lock.
9. **`nondeterministic: false`.** The documentation makes no claim either way. Twelve documents
   gave byte-identical output in every fresh container they ran in (see "Verification").

## Alternatives considered

- **`docling-slim[format-docx]`** (only python-docx on top of the core). The image would be a
  fraction of the size, and the DOCX code path does not need PyTorch. But it is not the documented
  install, and it is not output-neutral by construction: with the full install the engine imports
  PyTorch, OpenCV, SciPy and pandas while it loads, and without them other import branches run.
  The Word backend also guards optional imports, for example `pylatexenc` for equations
  (`docling/backend/docx/latex/omml.py`), which that extra does not install. Equal output on a
  probe set would not prove equal output for every document. Left as an open point.
- **PyTorch from PyPI.** The guide's plain `pip install docling`. Rejected for the CUDA
  libraries it would add (decision 2); the engine code that runs is the same.
- **Baking the models in anyway.** Rejected (decision 4).
- **The `docling` CLI** (`docling --to md <file>`). It wraps the same converter but adds its own
  option defaults, file naming and output handling between the engine and the result.
- **Exporting with the furniture layer included**
  (`export_to_markdown(included_content_layers=...)`) so that headers, footers and footnotes
  appear. That is an option the documented basic usage does not pass, so it would be tuning.
  The default export leaves that content out, and the scores will show it.
- **`TRANSFORMERS_OFFLINE=1`.** The Transformers 5.24.1 installation page does not mention it;
  `HF_HUB_OFFLINE=1` is the switch it documents.
- **`OMP_NUM_THREADS`.** The Advanced options page documents it for limiting CPU threads; a
  DOCX conversion runs no model, and setting it would be tuning.
- **Running as root.** Not needed; see ADR 0004 rule 18 for how output directories are made
  writable for UID 65534.

## Verification

Docker 29.8.0 (Docker Desktop, containerd image store, linux/arm64, 10 CPUs).

- `docularity adapter build docling` built and pinned
  `docularity/adapter-docling@sha256:95d867d51be0fabe275dde072949b6ed01c01f9ed8bc9e27b028c04a73c2c893`.
  `docker image inspect` reports 2,392,393,707 bytes (about 2.4 GB). Site-packages take 1.6 GB, of
  which PyTorch is 688 MB, transformers 125 MB, SciPy 118 MB and pandas 84 MB.
- Every run below used the harness's flags exactly: `docker run --rm --network none --read-only
  --tmpfs /tmp -v <in>:/in:ro -v <out>:/out <image@digest> --config <name> /in/<file>
  /out/result.json`, each input staged alone as `input.<ext>` (mode 0444) and each output
  directory fresh with mode 0777. Every `result.json` validated against `schemas/result.v1.json`
  and `docularity.adapters.contract.parse_result`, every container exited 0, and every output
  directory held exactly `result.json`.
- Inputs: the five corpus documents (`corpus/docs/prose-000` to `prose-004`); probes written with
  python-docx covering Title, Heading 1–9, Subtitle and Quote styles, emphasis, hyperlinks (also
  inside a heading and a table cell), bulleted and numbered lists nested through `w:ilvl`, tables
  with and without a marked header row, horizontal, vertical and block merges, a merged first
  row, one-cell, one-row and one-column tables, empty rows and columns, a header, a footer, two
  footnotes added to the package by hand, German text with typographic quotes, U+00A0, U+202F,
  emoji, Markdown-significant characters and an empty document; and a 48,000-word document of
  60 sections with tables and lists.
- Failure inputs: a corrupt, an empty and a plain-text `input.docx` each gave `status: error`,
  `error.type: ConversionError`; `input.xyz` gave `unsupported`/`unsupported_format`; config
  `fancy` gave `error`/`unknown_config`.
- **No model, no download.** A diagnostic script run in the image with the harness's flags
  converted three of the probes with the default calls and then reported:
  - the pipeline was `SimplePipeline`;
  - `torch`, `cv2`, `scipy`, `pandas`, `docling_parse` and `pypdfium2` had been imported (PyTorch
    by `docling/datamodel/asr_model_specs.py`, which checks for Apple's MPS backend when the
    converter module is imported), while `transformers`, `huggingface_hub`, `safetensors`,
    `docling_ibm_models`, `rapidocr` and `onnxruntime` had not;
  - nothing at all had been written under `/tmp`, the only writable path besides `/out`.
  The same script run with networking enabled and the offline switches turned off again wrote
  nothing under `/tmp`, so nothing is fetched even when it could be.
- **Determinism.** The five corpus documents and five probes each ran five times in fresh
  containers (four times on a first build, once on the final image, which differs only in the
  entrypoint and the environment) and gave one output each. The edge-case probe gave the same
  output on both images and the long probe in all four of its runs. On the pinned image, the
  review ran `prose-000`, `prose-003` and three new probes three times each in fresh containers,
  one output each. `nondeterministic: false` stands.
- **Time.** One container takes 2.4 to 3.2 s from `docker run` to exit, of which importing the
  engine is about 2 s. The first runs after a build took 4 to 5 s, and one took 14 s. Conversion
  plus export (`wall_ms`) took 17 to 93 ms for the corpus documents and the probes. The largest
  corpus document, `prose-003` (about 7,000 words), took 65 to 93 ms inside a container run of
  2.4 to 3.0 s (3.9 s on its first, cold run). The 48,000-word document took about 0.5 s inside
  a run of 2.9 to 3.0 s. A twenty-page document is far inside the 60 s timeout.
- **Conformance.** The conformance suite in the main checkout (`run_conformance`, ADR 0011, run
  through the Python API because the CLI command was not wired up yet) passed all ten checks
  against the pinned image.
- **Independent review, same day, on the pinned image.**
  - `/opt/adapter/entrypoint.py` in the image is byte-identical to `entrypoint.py` here, and the
    installed distributions are exactly the 106 in the lock plus the base image's `pip`.
  - `pip check` does not follow extras, so the requirement graph was walked from `docling` with
    the extras each edge asks for (`docling-slim[standard]` and below), with markers evaluated
    once for aarch64 and once for x86_64. Both walks reach exactly the 106 locked distributions,
    and every specifier is satisfied.
  - The locked command, dry-run in the base image with explicit x86_64 and aarch64 manylinux
    tags, resolves a binary wheel for all 106 pins on both (PyTorch
    `torch-2.15.0+cpu-cp312-cp312-manylinux_2_28_x86_64.whl` and `..._aarch64.whl`).
  - A DOCX with an inline picture and one with an Office Math equation also convert offline.
    After converting both and a third probe in one container through the entrypoint's own
    `run`, nothing had been written under `/tmp`, and `transformers`, `huggingface_hub`,
    `docling_ibm_models`, `rapidocr` and `onnxruntime` had not been imported.
  - The conformance suite passed all ten checks again.
- `adapters/docling/tests/test_entrypoint.py` checks the entrypoint's rules with the engine
  replaced in-process, including that the `default` config makes exactly the three documented
  calls, and checks that the entrypoint's constants, `adapter.yaml` and the Dockerfile's lock,
  CPU index and offline settings agree.

## Observed output

`adapters/docling/README.md` ("Known behaviours") records how this engine's Markdown represents
each construct the probes covered, so that scorer fixtures can cover it. The points that matter
most for scoring:

- Heading levels are shifted by one (`Title` is `#`, `Heading 1` is `##`) and capped at
  `######`, so `Heading 5` to `Heading 9` share one level.
- Headers, footers and footnotes are absent from the default export.
- Merged cells are duplicated into every covered cell (policy §4.1, representation 3). The first
  table row always becomes the GFM header row. A one-cell table becomes a paragraph.
- Numbered items nested through `w:ilvl` inside one list carry the engine's hierarchical number
  (`1.1.`) as text after a bullet, even where the level's `lvlText` makes Word show `1.`; items
  of a separate list styled `List Number 2` are nested ordered items without such text.
- An inline picture becomes the HTML comment `<!-- image -->` (pictures are not in slice 1).
- `&`, `<` and `>` in text are written as HTML entities, `|` in cells as `&#124;`, and `_` as
  `\_`.

## Open points for the maintainer

- **Slim install.** Installing `docling-slim[format-docx]` instead of `docling` would leave out
  PyTorch, transformers, SciPy, pandas, OpenCV and more: over 1 GB of the 1.6 GB of installed
  packages. It is not the documented install and not output-neutral by construction (see
  "Alternatives considered"), so this adapter does not use it. Options: (a) keep the documented
  install; (b) switch to the slim install after showing identical output on the full corpus.
  Recommendation: (a).
- **Furniture content.** Headers, footers and footnotes are missing from this engine's default
  Markdown, so it will lose recall on the `header-footer` and `footnotes` categories. That is
  what the documented default does, and policy §2 counts omitted visible content as an error.
  Recommendation: no change; the per-category report shows it.
