# Reference image for the table metrics (S1.5 WP1): the official TEDS code (PubTabNet) and
# GriTS code (table-transformer), run on committed table pairs to produce reference values.
# See README.md one directory up; regenerate.py there builds and runs this image.
#
# Built and run on the development machine only, never as part of a benchmark run. It runs
# with --network none, a read-only root filesystem and a tmpfs at /tmp, as the harness runs
# adapters; the table pairs come in read-only at /in and the scores go out at /out.
#
# Licences: Distance (GPL) and PyMuPDF (AGPL) are installed here and nowhere else. They are
# not dependencies of docularity and never enter pyproject.toml or uv.lock.

# python:3.10.9-slim, the Python version table-transformer's environment.yml pins at 16d124f;
# OCI image index digest read from registry-1.docker.io on 2026-12-05.
FROM python:3.10.9-slim@sha256:76dd18d90a3d8710e091734bf2c9dd686d68747a51908db1e1f41e9a5ed4e2c5

# Every package pinned by version and by the SHA-256 of its file (requirements.lock);
# --no-deps turns the list into a lock and pip check proves it complete. Distance has no
# wheel, so it alone is built from its source distribution, with the setuptools of the pinned
# base image (--no-build-isolation: nothing is fetched for the build).
# No bytecode is written: on this Python the .pyc files that pip writes, for its own imports
# and with --compile, differed between two builds of the same inputs, so the image digest did
# not repeat. Without them it does (README.md). Python compiles in memory at each start.
COPY requirements.lock /opt/reference/requirements.lock
ARG SOURCE_DATE_EPOCH
RUN PYTHONDONTWRITEBYTECODE=1 pip install --no-cache-dir --disable-pip-version-check \
        --root-user-action=ignore --require-hashes --no-deps --no-build-isolation \
        --only-binary=:all: --no-binary=Distance --no-compile \
        -r /opt/reference/requirements.lock \
    && PYTHONDONTWRITEBYTECODE=1 pip check --disable-pip-version-check

# The two official source files, each fetched at its pinned commit and refused unless its
# SHA-256 is the one written here. Nothing else of either repository is in the image.
# The directory is made first: ADD would create it with the files' mode 644, which the
# unprivileged user cannot enter.
RUN mkdir -m 0755 /opt/official
# PubTabNet, Apache-2.0: https://github.com/ibm-aur-nlp/PubTabNet
ADD --chmod=644 --checksum=sha256:a9aedd313678b42e55b06c4b0a365d658ef495aaf3abb7fd6012a6e9f334f9f9 \
    https://raw.githubusercontent.com/ibm-aur-nlp/PubTabNet/8ffde9024bd331f5a61c3c549fdf30dd3c3e43a5/src/metric.py \
    /opt/official/metric.py
# table-transformer, MIT: https://github.com/microsoft/table-transformer
ADD --chmod=644 --checksum=sha256:75c13031657252c251f5d0b483aca2601e229a06d46e60d0aa3c739418f543d7 \
    https://raw.githubusercontent.com/microsoft/table-transformer/16d124f616109746b7785f03085100f1f6247575/src/grits.py \
    /opt/official/grits.py

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    TMPDIR=/tmp

# docularity's own runner: reads the pairs, calls the official functions, writes the scores.
COPY runner.py /opt/reference/runner.py

# nobody:nogroup. Nothing is written outside /tmp and /out.
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["/usr/local/bin/python", "/opt/reference/runner.py"]
