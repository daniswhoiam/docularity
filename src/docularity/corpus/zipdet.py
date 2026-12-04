"""Deterministic ZIP repacking for OOXML packages.

Word processors and libraries write ZIP entries with the current time, the
host's file system type and whatever compression the local zlib produces, so
saving the same document twice gives different bytes. A corpus document is
pinned by its SHA-256, so every producer's output is repacked here into a
canonical form:

* entries keep the order the producer wrote them in (OOXML readers may rely
  on ``[Content_Types].xml`` coming first);
* every entry gets the same timestamp, ``(1980, 1, 1, 0, 0, 0)``, the
  earliest one ZIP can store;
* entries are stored uncompressed, so the bytes never depend on the zlib
  build or its compression level;
* system and attribute fields are fixed, and there are no extra fields and no
  archive comment.
"""

from __future__ import annotations

import io
import zipfile
from typing import Final

FIXED_DATE_TIME: Final = (1980, 1, 1, 0, 0, 0)
#: "Made by" Unix (3) with a regular-file mode of 0644. Both are set
#: explicitly and non-zero: ``zipfile`` defaults ``create_system`` to the
#: host platform and silently replaces an ``external_attr`` of 0 with its own
#: default, which would make the bytes depend on the host and Python version.
FIXED_CREATE_SYSTEM: Final = 3
FIXED_EXTERNAL_ATTR: Final = 0o100644 << 16
#: ZIP specification version 2.0: enough for stored entries without ZIP64.
FIXED_ZIP_VERSION: Final = 20


def repack(data: bytes) -> bytes:
    """Return ``data`` (a ZIP archive) in canonical, byte-reproducible form.

    Raises ``ValueError`` if the archive has duplicate entry names, which a
    canonical form cannot represent unambiguously.
    """
    with zipfile.ZipFile(io.BytesIO(data)) as source:
        infos = source.infolist()
        names = [info.filename for info in infos]
        if len(set(names)) != len(names):
            raise ValueError("ZIP archive has duplicate entry names")
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED, allowZip64=False) as out:
            for info in infos:
                entry = zipfile.ZipInfo(info.filename, date_time=FIXED_DATE_TIME)
                entry.compress_type = zipfile.ZIP_STORED
                entry.create_system = FIXED_CREATE_SYSTEM
                entry.create_version = FIXED_ZIP_VERSION
                entry.extract_version = FIXED_ZIP_VERSION
                entry.internal_attr = 0
                entry.external_attr = FIXED_EXTERNAL_ATTR
                entry.comment = b""
                entry.extra = b""
                out.writestr(entry, source.read(info))
            out.comment = b""
    return output.getvalue()
