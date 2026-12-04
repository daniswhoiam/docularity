# docularity adapter image for the raw-text baseline (SPEC 3.7).
# See README.md here and docs/decisions/0009-baseline-adapters.md.
#
# The harness runs this image with --network none, a read-only root filesystem and a
# tmpfs at /tmp. The entrypoint needs only the Python standard library, so nothing is
# installed, and anything written at run time goes to /tmp.

# python:3.12.16-slim-trixie; OCI image index digest read from registry-1.docker.io on 2026-11-30.
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    TMPDIR=/tmp \
    XDG_CACHE_HOME=/tmp/.cache

COPY entrypoint.py /opt/adapter/entrypoint.py

# nobody:nogroup. The baseline needs no write access outside /tmp and /out.
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["/usr/local/bin/python", "/opt/adapter/entrypoint.py"]
