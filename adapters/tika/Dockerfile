# docularity adapter image for Apache Tika (DOCX -> the engine's default Markdown).
# See README.md here and docs/decisions/0016-tika-adapter.md.
#
# The harness runs this image with --network none, a read-only root filesystem and a
# tmpfs at /tmp. Everything the engine needs is in the image, and anything it writes at
# run time (HOME, caches, temporary files) goes to /tmp. Converting a DOCX loads no model
# and downloads nothing, so nothing beyond the application's distribution is baked in
# (see the ADR).

# eclipse-temurin:21.0.13_9-jre; OCI image index digest read from Docker Hub on 2026-11-30.
# The same Java build (21.0.13+9) for linux/amd64 and linux/arm64. Only its JRE is used.
# Tika 4.x requires Java 17 or later and is compiled with --release 17.
FROM eclipse-temurin:21.0.13_9-jre@sha256:ca73b4d3961703d6d7830a4361f49ef0478f8f28b39defc07bb72f4cc7f834f6 AS jre

# python:3.12.16-slim-trixie; OCI image index digest read from registry-1.docker.io on 2026-11-30.
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS tika

# The Tika application of the latest release (4.2.0, 2026-10-25), which ships as a zip: a
# launcher jar with lib/ and plugins/ beside it. It comes from the Apache distribution
# archive, which keeps every release. The build fails unless the file matches the SHA-512
# the project publishes next to it
# (https://downloads.apache.org/tika/4.2.0/tika-app-4.2.0.zip.sha512, read 2026-11-30).
# The zip has no top-level directory, so it is unpacked into one, as the documentation shows.
RUN python -c "import urllib.request; urllib.request.urlretrieve('https://archive.apache.org/dist/tika/4.2.0/tika-app-4.2.0.zip', '/tika-app-4.2.0.zip')" \
    && echo "a9966e238fc0178a4ba3e7dd870c7b59894a16ec7759fc5582d62d0ecf9006b84e8ec97270ec2c3c0171acd57ef6ed351d55fa6884a4e52f2635fd148652bf0f  /tika-app-4.2.0.zip" \
        | sha512sum --check --strict - \
    && python -m zipfile --extract /tika-app-4.2.0.zip /opt/tika/tika-app-4.2.0

FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# The documented way to put a Temurin runtime on another base image (Docker Hub,
# eclipse-temurin, "Using a different base Image").
ENV JAVA_HOME=/opt/java/openjdk
COPY --from=jre /opt/java/openjdk /opt/java/openjdk
COPY --from=tika /opt/tika/tika-app-4.2.0 /opt/tika/tika-app-4.2.0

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
