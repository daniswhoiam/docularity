# docularity adapter image for Xberg (DOCX -> Markdown).
# See README.md here and docs/decisions/0017-xberg-adapter.md.
#
# The harness runs this image with --network none, a read-only root filesystem and a
# tmpfs at /tmp. Everything the engine needs is installed at build time, and anything
# it writes at run time (HOME, its extraction cache, temporary files) goes to /tmp.
# Converting a DOCX with the default config loads no model and downloads nothing, so no
# model weights are baked in (see the ADR).

# python:3.12.16-slim-trixie; OCI image index digest read from registry-1.docker.io on 2026-11-30.
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# The documented install ("pip install xberg") with the release pinned exactly. The lock
# holds the complete set (the wheel has no Python dependencies) together with the SHA-256
# digests PyPI publishes for the linux/arm64 and linux/amd64 wheels, so pip verifies the
# download and refuses any other file; pip check proves the set is consistent. Bytecode is
# compiled here because the root filesystem is read-only at run time. SOURCE_DATE_EPOCH, which
# `docularity adapter build` passes, makes that bytecode hash-checked instead of timestamped
# (Python's py_compile), so it does not depend on when the image was built and stays valid
# after the build rewrites file times (ADR 0026).
COPY requirements.lock /opt/adapter/requirements.lock
ARG SOURCE_DATE_EPOCH
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore \
        --require-hashes --no-deps --only-binary=:all: --compile \
        -r /opt/adapter/requirements.lock \
    && pip check --disable-pip-version-check

# The engine fetches model weights from the Hugging Face Hub only for features this config
# does not use (OCR, layout detection, embeddings). Its documented offline setup is one cache
# root (XBERG_CACHE_DIR, HF_HUB_CACHE) plus HF_HUB_OFFLINE=1, which makes any Hub lookup fail
# at once instead of waiting on a network that is not there. Both caches live on the tmpfs.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    TMPDIR=/tmp \
    XDG_CACHE_HOME=/tmp/.cache \
    XBERG_CACHE_DIR=/tmp/.cache/xberg \
    HF_HUB_CACHE=/tmp/.cache/huggingface/hub \
    HF_HUB_OFFLINE=1

COPY entrypoint.py /opt/adapter/entrypoint.py

# nobody:nogroup. The engine needs no write access outside /tmp and /out.
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["/usr/local/bin/python", "/opt/adapter/entrypoint.py"]
