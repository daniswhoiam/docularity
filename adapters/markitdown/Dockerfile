# docularity adapter image for MarkItDown (DOCX -> Markdown).
# See README.md here and docs/decisions/0005-markitdown-adapter.md.
#
# The harness runs this image with --network none, a read-only root filesystem and a
# tmpfs at /tmp. Everything the engine needs is installed at build time, and anything
# it writes at run time (HOME, caches, temporary files) goes to /tmp.

# python:3.12.16-slim-trixie; OCI image index digest read from registry-1.docker.io on 2026-11-30.
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# The engine pinned exactly, with the extra its README names for Word files, plus every
# package pip resolved for it on 2026-11-30 (the same set for linux/amd64 and linux/arm64).
# --no-deps turns the list into a lock, so a rebuild cannot swap the converter stack
# underneath an unchanged engine_version; pip check proves the set is complete.
# Bytecode is compiled here because the root filesystem is read-only at run time.
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore \
        --no-deps --only-binary=:all: --compile \
        'markitdown[docx]==0.1.9' \
        beautifulsoup4==4.15.0 \
        certifi==2026.11.20 \
        charset-normalizer==3.5.3 \
        click==8.5.1 \
        cobble==0.1.4 \
        defusedxml==0.7.1 \
        flatbuffers==25.12.19 \
        idna==3.20 \
        lxml==6.2.1 \
        magika==1.0.3 \
        mammoth==1.13.0 \
        markdownify==1.2.4 \
        numpy==2.5.5 \
        onnxruntime==1.32.0 \
        packaging==26.4 \
        protobuf==7.36.2 \
        requests==2.34.2 \
        soupsieve==4.1.3 \
        typing_extensions==4.16.0 \
        urllib3==2.8.0 \
    && pip check --disable-pip-version-check

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    TMPDIR=/tmp \
    XDG_CACHE_HOME=/tmp/.cache

COPY entrypoint.py /opt/adapter/entrypoint.py

# nobody:nogroup. The engine needs no write access outside /tmp and /out.
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["/usr/local/bin/python", "/opt/adapter/entrypoint.py"]
