# docularity producer image: LibreOffice converts an OpenDocument Text file to DOCX.
# See docs/decisions/0025-libreoffice-producer.md. It is not an engine adapter: it makes
# corpus documents from ground truth, it never sees an engine's output.
#
# The harness runs this image like every container it runs: --network none, a read-only root
# file system, a tmpfs at /tmp, the input read-only at /in and an empty output directory at
# /out. A conversion needs nothing at run time beyond what is installed here.

# debian:trixie-slim; OCI image index digest read from Docker Hub on 2026-12-01 (the index
# built 2026-11-23, with linux/amd64 and linux/arm64 among its platforms).
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0

# The exact LibreOffice of Debian 13 (trixie) with its security updates as of the snapshot:
# upstream 25.2.3, Debian revision 2+deb13u12. The nogui packages are the documented choice
# for headless conversion; --no-install-recommends keeps Java, the GUI and the other
# applications out. The snapshot (snapshot.sources) freezes every other package too.
# Logs, caches and the package lists, which hold the time of the build, are removed.
ARG LIBREOFFICE_DEBIAN_VERSION=4:25.2.3-2+deb13u12
COPY snapshot.sources /etc/apt/sources.list.d/debian.sources
RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        libreoffice-writer-nogui=${LIBREOFFICE_DEBIAN_VERSION} \
        libreoffice-core-nogui=${LIBREOFFICE_DEBIAN_VERSION} \
        libreoffice-common=${LIBREOFFICE_DEBIAN_VERSION} \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/* /var/cache/debconf/*-old \
        /var/cache/fontconfig/* /var/cache/ldconfig/aux-cache /var/log/* \
        /var/lib/dpkg/*-old

ENV HOME=/tmp \
    TMPDIR=/tmp \
    LANG=C.UTF-8 \
    TZ=UTC \
    SAL_USE_VCLPLUGIN=svp

COPY --chmod=0555 convert.sh /opt/producer/convert

# nobody:nogroup. A conversion writes only to /tmp and /out.
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["/opt/producer/convert"]
