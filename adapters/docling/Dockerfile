# docularity adapter image for Docling (DOCX -> Markdown).
# See README.md here and docs/decisions/0010-docling-adapter.md.
#
# The harness runs this image with --network none, a read-only root filesystem and a
# tmpfs at /tmp. Everything the engine needs is installed at build time, and anything
# it writes at run time (HOME, caches, temporary files) goes to /tmp. Converting a DOCX
# with the default options loads no model, so no model weights are baked in (see the ADR).

# python:3.12.16-slim-trixie; OCI image index digest read from registry-1.docker.io on 2026-11-30.
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# The installation guide's command for Linux CPU-only machines
# ("pip install docling --extra-index-url https://download.pytorch.org/whl/cpu"), with the
# engine pinned exactly, plus every package pip resolved for it on 2026-11-30 (the same 106
# names and versions for linux/amd64 and linux/arm64; torch and torchvision are the +cpu
# builds from that index), each with the SHA-256 of its file (requirements.lock). --no-deps
# turns the list into a lock, and --require-hashes makes pip refuse any other file, so a
# rebuild cannot swap the converter stack underneath an unchanged engine_version; pip check
# proves the set is consistent. Bytecode is compiled here because the root filesystem is
# read-only at run time. SOURCE_DATE_EPOCH, which `docularity adapter build` passes, makes that
# bytecode hash-checked instead of timestamped (Python's py_compile), so it does not depend on
# when the image was built and stays valid after the build rewrites file times (ADR 0026).
COPY requirements.lock /opt/adapter/requirements.lock
ARG SOURCE_DATE_EPOCH
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore \
        --require-hashes --no-deps --only-binary=:all: --compile \
        --extra-index-url=https://download.pytorch.org/whl/cpu \
        -r /opt/adapter/requirements.lock \
    && pip check --disable-pip-version-check

# The Hugging Face Hub is where the engine fetches model weights from when a pipeline needs
# them. HF_HUB_OFFLINE makes any such attempt fail at once instead of waiting on a network that
# is not there; the engine's own cache (~/.cache/docling) follows HOME.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    TMPDIR=/tmp \
    XDG_CACHE_HOME=/tmp/.cache \
    HF_HOME=/tmp/.cache/huggingface \
    HF_HUB_OFFLINE=1 \
    HF_HUB_DISABLE_TELEMETRY=1

COPY entrypoint.py /opt/adapter/entrypoint.py

# nobody:nogroup. The engine needs no write access outside /tmp and /out.
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["/usr/local/bin/python", "/opt/adapter/entrypoint.py"]
