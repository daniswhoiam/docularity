#!/bin/sh
# The entrypoint of the LibreOffice producer image: converts /in/input.odt to /out/input.docx.
#
# The harness runs it as it runs every container: --network none, a read-only root file
# system, a tmpfs at /tmp, the input directory read-only at /in and a fresh, empty output
# directory at /out. LibreOffice keeps its user profile on /tmp, so every conversion starts
# from the same, newly created profile and no conversion sees another one's state.
#
#   convert              convert /in/input.odt to /out/input.docx
#   convert --version    write the version of LibreOffice in this image to /out/version.txt
set -eu

SOFFICE=/usr/lib/libreoffice/program/soffice

if [ "$#" -eq 1 ] && [ "$1" = "--version" ]; then
    "$SOFFICE" --version > /out/version.txt
    exit 0
fi
if [ "$#" -ne 0 ]; then
    echo "usage: convert [--version]" >&2
    exit 64
fi

# LibreOffice's documented command-line conversion ("soffice --convert-to"), with the Word
# 2007-365 filter named explicitly, headless, without restoring or opening anything else.
exec "$SOFFICE" --headless --norestore --nologo --nolockcheck --nodefault \
    -env:UserInstallation=file:///tmp/libreoffice-profile \
    --convert-to "docx:MS Word 2007 XML" --outdir /out /in/input.odt
