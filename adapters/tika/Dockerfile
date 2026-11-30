# docularity adapter image for Apache Tika (DOCX -> the engine's default XHTML).
# See README.md here and docs/decisions/0016-tika-adapter.md.
#
# The harness runs this image with --network none, a read-only root filesystem and a
# tmpfs at /tmp. Everything the engine needs is in the image, and anything it writes at
# run time (HOME, caches, temporary files) goes to /tmp. Converting a DOCX loads no model
# and downloads nothing, so nothing beyond the application jar is baked in (see the ADR).

# eclipse-temurin:21.0.13_9-jre; OCI image index digest read from Docker Hub on 2026-11-30.
# The same Java build (21.0.13+9) for linux/amd64 and linux/arm64. Only its JRE is used.
FROM eclipse-temurin:21.0.13_9-jre@sha256:ca73b4d3961703d6d7830a4361f49ef0478f8f28b39defc07bb72f4cc7f834f6 AS jre

# python:3.12.16-slim-trixie; OCI image index digest read from registry-1.docker.io on 2026-11-30.
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS tika

# The Tika application, the runnable jar of the current release that ships one (3.4.0,
# 2026-11-20), from the Apache distribution archive, which keeps every release. The build
# fails unless the file matches the SHA-512 the project publishes next to it
# (https://downloads.apache.org/tika/3.4.0/tika-app-3.4.0.jar.sha512, read 2026-11-30).
RUN python -c "import urllib.request; urllib.request.urlretrieve('https://archive.apache.org/dist/tika/3.4.0/tika-app-3.4.0.jar', '/tika-app.jar')" \
    && echo "023e7cd72f8e07a44e8dd49a168b5ae44ad9eaf1d4178319803c35057becad7b21f3cbcb35df5f7f5df1e111322c7a3bab077d122e5790d0c4ff7d6a30857e81  /tika-app.jar" \
        | sha512sum --check --strict -

FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# The documented way to put a Temurin runtime on another base image (Docker Hub,
# eclipse-temurin, "Using a different base Image").
ENV JAVA_HOME=/opt/java/openjdk
COPY --from=jre /opt/java/openjdk /opt/java/openjdk
COPY --from=tika /tika-app.jar /opt/tika/tika-app.jar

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
