"""Reproducible image builds: what goes into a build, and how it is described.

An image built twice from the same sources on the same machine must get the
same digest (ADR 0026). Five things stand in the way of that, and this module
holds the harness's answer to each:

1. **Timestamps.** BuildKit writes the build time into the image config and its
   history, and files a build creates carry the time they were written. Every
   build therefore gets ``SOURCE_DATE_EPOCH`` as a build argument and the image
   exporter's ``rewrite-timestamp`` option, which clamps the file timestamps of
   the new layers to it. The value is the constant :data:`BUILD_EPOCH`, never
   the clock and never anything that changes when unrelated files change.
2. **Attestations.** Docker's default provenance attestation records when the
   build started and finished, so it is turned off, and so is the SBOM.
3. **The build cache.** ``COPY`` keeps a file's time, the cache key ignores it,
   and ``rewrite-timestamp`` only lowers times later than ``SOURCE_DATE_EPOCH``,
   so a cached layer would carry the times of whichever build made it. A
   reproducible build therefore never uses the cache.
4. **The build context.** A build sees only its build inputs, staged into a
   fresh directory with fixed modes and times (:func:`stage_build_inputs`), so
   nothing about the checkout (umask, checkout time, an editor's state) reaches
   the image.
5. **Floating inputs.** Every ``FROM`` and every image a ``COPY --from`` or a
   ``RUN --mount`` names must be pinned by digest, and ``ADD`` of a remote file
   needs ``--checksum`` (:func:`dockerfile_base`). What a ``RUN`` instruction
   downloads cannot be checked here; it is locked in each Dockerfile.

The image is described with OCI image-spec keys, written as labels of the image
config (:func:`image_labels`): ``licenses``, ``revision`` (the git tree object
name of the build context, :func:`git_tree_id`), ``base.digest`` and, once the
project has a public URL, ``source``. All of them follow from the build inputs
alone, so an image's digest does too.

Nothing here knows any engine. The module is not specific to adapters either:
any image the harness builds (a producer container, for instance) can use it.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Final, Protocol, cast
from urllib.parse import urlsplit

from docularity.adapters.runtime import ContainerRuntimeError, ImageInfo

#: The build argument BuildKit reads as the timestamp of the build.
SOURCE_DATE_EPOCH: Final = "SOURCE_DATE_EPOCH"

#: The ``SOURCE_DATE_EPOCH`` of every image the harness builds: the Unix epoch,
#: 1970-01-01T00:00:00Z. A constant is the one value that depends on nothing but
#: itself; tools built for reproducible images do the same (Jib sets the creation
#: time to the Unix epoch, and Docker's reproducible-build guide passes 0).
BUILD_EPOCH: Final = 0

#: The OCI image-spec namespace (annotations.md, "Pre-Defined Annotation Keys").
OCI_PREFIX: Final = "org.opencontainers.image."
LICENSES_LABEL: Final = OCI_PREFIX + "licenses"
SOURCE_LABEL: Final = OCI_PREFIX + "source"
REVISION_LABEL: Final = OCI_PREFIX + "revision"
BASE_DIGEST_LABEL: Final = OCI_PREFIX + "base.digest"

#: BuildKit's image exporter option that pins how an image is assembled
#: (media types and similar), so that a newer BuildKit does not change a digest
#: by changing a default. ``30`` is the current path (BuildKit docs/build-repro.md).
COMPATIBILITY_VERSION: Final = "30"

#: Characters a tag passed to the image exporter may contain: the exporter's
#: options are one comma-separated value, so a comma or a quote would end it.
_TAG_CHARS = re.compile(r"^[A-Za-z0-9._/:@-]+\Z")
#: A label key in reverse domain notation, as the OCI annotation rules ask.
_LABEL_KEY = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*\Z")
_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}\Z")
_PINNED = re.compile(r"^(?P<name>[^@\s]+)@(?P<digest>sha256:[0-9a-f]{64})\Z")


class BuildInputError(Exception):
    """The sources of a build cannot be built reproducibly, so they are not built."""


# --------------------------------------------------------------------------
# What a build is asked to do
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class BuildSettings:
    """How a reproducible build is invoked (see ``docker.build_argv``)."""

    source_date_epoch: int
    """Seconds since the Unix epoch: the image's creation time and the upper
    bound of every file timestamp in the layers the build creates."""
    labels: Mapping[str, str] = field(default_factory=dict[str, str])
    """Labels of the image config, written in key order."""
    no_cache: bool = False
    """Build every step again instead of reusing the build cache."""

    def __post_init__(self) -> None:
        epoch = self.source_date_epoch
        if type(epoch) is not int or epoch < 0:  # bool is an int, and not a time
            raise ValueError(f"source_date_epoch must be a non-negative integer, got {epoch!r}")
        for key, value in self.labels.items():
            if not _LABEL_KEY.match(key):
                raise ValueError(f"label key {key!r} is not in reverse domain notation")
            if any(not char.isprintable() for char in value):
                raise ValueError(f"the value of label {key!r} holds a non-printable character")


def check_tag(tag: str) -> None:
    """Refuse a tag the image exporter's option string could not carry as it is."""
    if not _TAG_CHARS.match(tag):
        raise ValueError(f"{tag!r} cannot be passed to the image exporter as a name")


# --------------------------------------------------------------------------
# Where the sources come from
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceFile:
    path: str
    """POSIX path relative to the build context."""
    executable: bool


@dataclass(frozen=True)
class StagedContext:
    """A build context staged from a source directory: exactly the build inputs."""

    directory: Path
    revision: str
    """The git tree object name of the staged files (:func:`git_tree_id`)."""
    files: tuple[SourceFile, ...]
    """The build inputs, sorted by path."""


def stage_build_inputs(
    source_dir: Path, destination: Path, *, excluded: Sequence[str], epoch: int = BUILD_EPOCH
) -> StagedContext:
    """Copy the build inputs of ``source_dir`` into ``destination`` (which must not exist).

    The build inputs are the regular files under ``source_dir``, except the
    top-level names in ``excluded`` and anything whose name starts with ``.`` or
    is ``__pycache__`` (editor, operating system and interpreter state). A
    symbolic link or any other kind of file is refused rather than followed or
    skipped. Every staged file gets mode 0644, or 0755 if it is executable for
    its owner, every directory 0755, and all of them the time ``epoch``, so that
    the context does not depend on the checkout it came from (umask, checkout
    time). The revision is computed from the staged copies, so it describes
    exactly what the build is given.
    """
    root = source_dir.resolve()
    if not root.is_dir():
        raise BuildInputError(f"{source_dir} is not a directory")
    destination.mkdir(parents=True)
    found: list[SourceFile] = []
    _stage_tree(root, destination, PurePosixPath(), frozenset(excluded), found)
    if not found:
        raise BuildInputError(f"{source_dir} holds no build input")
    contents = {
        item.path: (item.executable, destination.joinpath(*item.path.split("/")).read_bytes())
        for item in found
    }
    directories = [destination, *(path for path in destination.rglob("*") if path.is_dir())]
    for path in [*(destination.joinpath(*item.path.split("/")) for item in found), *directories]:
        os.utime(path, (epoch, epoch))
    return StagedContext(
        directory=destination,
        revision=git_tree_id(contents),
        files=tuple(sorted(found, key=lambda item: item.path)),
    )


def _stage_tree(
    source: Path,
    target: Path,
    relative: PurePosixPath,
    excluded: frozenset[str],
    found: list[SourceFile],
) -> None:
    target.chmod(0o755)
    with os.scandir(source) as entries:
        listing = sorted(entries, key=lambda entry: entry.name)
    for entry in listing:
        name = entry.name
        path = relative / name
        if name.startswith(".") or name == "__pycache__":
            continue
        if not relative.parts and name in excluded:
            continue
        if entry.is_symlink():
            raise BuildInputError(f"{source / name} is a symbolic link; build inputs are files")
        if entry.is_dir(follow_symlinks=False):
            (target / name).mkdir()
            _stage_tree(source / name, target / name, path, excluded, found)
        elif entry.is_file(follow_symlinks=False):
            executable = bool(entry.stat(follow_symlinks=False).st_mode & stat.S_IXUSR)
            shutil.copyfile(source / name, target / name, follow_symlinks=False)
            (target / name).chmod(0o755 if executable else 0o644)
            found.append(SourceFile(path=path.as_posix(), executable=executable))
        else:
            raise BuildInputError(f"{source / name} is not a regular file or a directory")


def git_tree_id(files: Mapping[str, tuple[bool, bytes]]) -> str:
    """The name git gives the tree holding exactly ``files`` (path -> (executable, bytes)).

    It is what ``git write-tree`` prints for an index holding these files and
    nothing else, computed without git: SHA-1 object names (git's default object
    format) of ``blob`` and ``tree`` objects, entries in git's order. The same
    files always give the same name, whatever the history or state of the
    repository they come from.
    """
    root: dict[str, object] = {}
    for path, (executable, data) in files.items():
        *parents, name = path.split("/")
        node = root
        for parent in parents:
            child = node.setdefault(parent, {})
            if not isinstance(child, dict):
                raise ValueError(f"{path!r} lies below the file {parent!r}")
            node = cast("dict[str, object]", child)
        if name in node:
            raise ValueError(f"{path!r} is given twice")
        node[name] = (executable, _git_object(b"blob", data))
    return _git_tree(root).hex()


def _git_tree(node: Mapping[str, object]) -> bytes:
    entries: list[tuple[bytes, bytes]] = []
    for name, value in node.items():
        encoded = name.encode("utf-8")
        if isinstance(value, dict):
            subtree = _git_tree(cast("dict[str, object]", value))
            entries.append((encoded + b"/", b"40000 " + encoded + b"\0" + subtree))
        else:
            executable, blob = cast("tuple[bool, bytes]", value)
            mode = b"100755" if executable else b"100644"
            entries.append((encoded, mode + b" " + encoded + b"\0" + blob))
    # git orders tree entries by name, a directory as if its name ended in "/".
    body = b"".join(entry for _, entry in sorted(entries))
    return _git_object(b"tree", body)


def _git_object(kind: bytes, body: bytes) -> bytes:
    header = kind + b" " + str(len(body)).encode("ascii") + b"\0"
    return hashlib.sha1(header + body, usedforsecurity=False).digest()


# --------------------------------------------------------------------------
# The Dockerfile's images
# --------------------------------------------------------------------------

_DIRECTIVE = re.compile(r"^#\s*([A-Za-z][A-Za-z0-9_-]*)\s*=\s*(\S.*?)\s*$")
_HEREDOC = re.compile(r"<<-?\s*[\"']?[A-Za-z_][A-Za-z0-9_]*")
_MOUNT_FROM = re.compile(r"(?:^|,)from=([^,\s]+)")


def dockerfile_base(dockerfile: str) -> str | None:
    """The digest of the image the final stage of ``dockerfile`` is built on.

    That is the digest its ``FROM`` names, followed through stage names to the
    first external image; ``None`` for ``FROM scratch``. Every external image the
    Dockerfile names (in ``FROM``, ``COPY --from``, ``ADD --from`` and
    ``RUN --mount=...,from=``) must be pinned as ``name@sha256:<64 hex>`` and
    written without a variable, and ``ADD`` of a remote file must carry
    ``--checksum``; otherwise :class:`BuildInputError` is raised. Heredocs are
    refused, because their bodies cannot be told from instructions here.
    """
    named: dict[str, str | None] = {}
    bases: list[str | None] = []
    for instruction in _instructions(dockerfile):
        keyword, _, rest = instruction.partition(" ")
        keyword = keyword.upper()
        words = rest.split()
        if _HEREDOC.search(rest):
            raise BuildInputError(
                f"{keyword} uses a heredoc, which the harness cannot check for unpinned images"
            )
        flags = [word for word in words if word.startswith("--")]
        operands = [word for word in words if not word.startswith("--")]
        if keyword == "FROM":
            if not operands:
                raise BuildInputError("a FROM instruction names no image")
            base = _resolve(operands[0], named, bases, "FROM")
            bases.append(base)
            if len(operands) >= 3 and operands[1].upper() == "AS":
                named[operands[2].lower()] = base
        elif keyword in ("COPY", "ADD"):
            for flag in flags:
                if flag.startswith("--from="):
                    _resolve(flag.removeprefix("--from="), named, bases, f"{keyword} --from")
            if keyword == "ADD" and not any(flag.startswith("--checksum=") for flag in flags):
                sources = operands[:-1]
                if any("://" in source or source.startswith("git@") for source in sources):
                    raise BuildInputError(
                        "ADD of a remote source without --checksum: the download is not locked"
                    )
        elif keyword == "RUN":
            for flag in flags:
                if flag.startswith("--mount="):
                    for found in _MOUNT_FROM.finditer(flag.removeprefix("--mount=")):
                        _resolve(found.group(1), named, bases, "RUN --mount from")
    if not bases:
        raise BuildInputError("the Dockerfile has no FROM instruction")
    return bases[-1]


def _resolve(
    reference: str,
    named: Mapping[str, str | None],
    bases: Sequence[str | None],
    where: str,
) -> str | None:
    """The base digest behind ``reference``: an earlier stage, ``scratch`` or a pinned image."""
    if "$" in reference:
        raise BuildInputError(f"{where} {reference}: an image named through a variable")
    if reference.lower() in named:
        return named[reference.lower()]
    if where != "FROM" and reference.isdigit() and int(reference) < len(bases):
        # --from=<n> names an earlier stage by its index.
        return bases[int(reference)]
    if reference.lower() == "scratch":
        return None
    pinned = _PINNED.match(reference)
    if pinned is None:
        raise BuildInputError(
            f"{where} {reference}: an image that is not pinned by digest (name@sha256:<64 hex>)"
        )
    return pinned.group("digest")


def _instructions(dockerfile: str) -> list[str]:
    """The Dockerfile's instructions, continuation lines joined and comments dropped.

    Parser directives are read only at the very top, as BuildKit reads them; of
    them only ``escape`` matters here.
    """
    lines = dockerfile.splitlines()
    escape = "\\"
    start = 0
    while start < len(lines) and (directive := _DIRECTIVE.match(lines[start])) is not None:
        if directive.group(1).lower() == "escape":
            escape = directive.group(2)
            if escape not in ("\\", "`"):
                raise BuildInputError(f"unknown escape character {escape!r}")
        start += 1
    instructions: list[str] = []
    current: list[str] = []
    for line in lines[start:]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.endswith(escape):
            current.append(stripped[: -len(escape)])
            continue
        current.append(stripped)
        instructions.append(" ".join(current))
        current = []
    if current:
        instructions.append(" ".join(current))
    return instructions


# --------------------------------------------------------------------------
# How the image is described
# --------------------------------------------------------------------------

_SPDX_TOKEN = re.compile(r"\s*(\(|\)|[A-Za-z0-9.+:-]+)")
_SPDX_ID = re.compile(r"^(?:DocumentRef-[A-Za-z0-9.-]+:)?(?:LicenseRef-)?[A-Za-z0-9.-]+\+?\Z")


def check_license_expression(expression: str) -> None:
    """Refuse a value that is not an SPDX license expression (SPDX 2.3, Annex D).

    Only the syntax is checked: identifiers, ``AND``, ``OR``, ``WITH`` and
    parentheses. Whether an identifier is on the SPDX license list is not, because
    the list grows; a wrong identifier is a review finding, not a syntax error.
    """
    tokens: list[str] = []
    position = 0
    while position < len(expression):
        match = _SPDX_TOKEN.match(expression, position)
        if match is None:
            if expression[position:].strip():
                raise ValueError(f"{expression!r} is not an SPDX license expression")
            break
        tokens.append(match.group(1))
        position = match.end()
    if not tokens:
        raise ValueError("an empty value is not an SPDX license expression")
    rest = _spdx_compound(tokens, 0, expression)
    if rest != len(tokens):
        raise ValueError(f"{expression!r} is not an SPDX license expression")


def _spdx_compound(tokens: list[str], position: int, expression: str) -> int:
    position = _spdx_term(tokens, position, expression)
    while position < len(tokens) and tokens[position] in ("AND", "OR"):
        position = _spdx_term(tokens, position + 1, expression)
    return position


def _spdx_term(tokens: list[str], position: int, expression: str) -> int:
    if position >= len(tokens):
        raise ValueError(f"{expression!r} is not an SPDX license expression")
    token = tokens[position]
    if token == "(":
        position = _spdx_compound(tokens, position + 1, expression)
        if position >= len(tokens) or tokens[position] != ")":
            raise ValueError(f"{expression!r} is not an SPDX license expression")
        return position + 1
    if token in ("AND", "OR", "WITH", ")") or not _SPDX_ID.match(token):
        raise ValueError(f"{expression!r} is not an SPDX license expression")
    position += 1
    if position < len(tokens) and tokens[position] == "WITH":
        exception = tokens[position + 1] if position + 1 < len(tokens) else ""
        if not exception or exception in ("AND", "OR", "WITH", "(", ")"):
            raise ValueError(f"{expression!r} is not an SPDX license expression")
        position += 2
    return position


def check_source_url(url: str) -> None:
    """Refuse a ``source`` value that is not an absolute https or http URL."""
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.netloc or url != url.strip():
        raise ValueError(f"{url!r} is not an absolute http(s) URL")


def image_labels(
    *,
    licenses: str,
    revision: str,
    base_digest: str | None,
    source: str | None,
) -> dict[str, str]:
    """The OCI keys the harness writes on an image.

    ``base_digest`` is None for an image built ``FROM scratch`` and ``source``
    is None while the project has no public URL; the key is then left out
    rather than given a value that would mean something else.
    """
    check_license_expression(licenses)
    labels = {LICENSES_LABEL: licenses, REVISION_LABEL: revision}
    if base_digest is not None:
        if not _DIGEST.match(base_digest):
            raise ValueError(f"{base_digest!r} is not a sha256 digest")
        labels[BASE_DIGEST_LABEL] = base_digest
    if source is not None:
        check_source_url(source)
        labels[SOURCE_LABEL] = source
    return dict(sorted(labels.items()))


def label_problems(wanted: Mapping[str, str], found: Mapping[str, str]) -> list[str]:
    """What is wrong with the labels a built image carries, given those it was built with.

    Each wanted label must be there with its value. No other non-empty label of
    the OCI namespace may be: one a base image passed on would describe that
    image, not this one. A Dockerfile can clear such a key with an empty value.
    """
    problems = [
        f"label {key} is {found.get(key)!r}, expected {value!r}"
        for key, value in sorted(wanted.items())
        if found.get(key) != value
    ]
    problems += [
        f"label {key}={value!r} was not set by the harness (inherited from a base image or set "
        "in the Dockerfile); clear it with an empty value"
        for key, value in sorted(found.items())
        if key.startswith(OCI_PREFIX) and key not in wanted and value
    ]
    return problems


# --------------------------------------------------------------------------
# The build itself
# --------------------------------------------------------------------------

#: The Dockerfile an image is built from, at the top of its directory.
DOCKERFILE: Final = "Dockerfile"


class ImageBuilder(Protocol):
    """What a build needs from a container runtime (``DockerRuntime`` provides it)."""

    def build_image(
        self, context_dir: Path, tag: str, settings: BuildSettings | None = None
    ) -> None: ...

    def inspect_image(self, reference: str) -> ImageInfo | None: ...


class ImageBuildError(Exception):
    """The build failed, or did not give the image it was asked for."""


@dataclass(frozen=True)
class BuiltImage:
    image: ImageInfo
    """What the image store reports about the image just built."""
    revision: str
    """The git tree object name of the build inputs."""
    inputs: tuple[str, ...]
    """The build inputs, as paths relative to the built directory."""
    labels: Mapping[str, str]
    """The OCI labels the image was built with, and carries."""


def build_reproducibly(
    directory: Path,
    builder: ImageBuilder,
    *,
    tag: str,
    excluded: Sequence[str],
    licenses: str,
    source_url: str | None,
) -> BuiltImage:
    """Build the image in ``directory`` as ``tag`` so that its digest follows from its inputs.

    The one build path of every image the harness builds. The build inputs (the
    directory without the top-level names in ``excluded``, see
    :func:`stage_build_inputs`) are staged and built with ``SOURCE_DATE_EPOCH`` at
    :data:`BUILD_EPOCH`, without the build cache, after the Dockerfile's images
    are checked to be pinned (:func:`dockerfile_base`), and labelled with
    ``licenses`` (an SPDX expression), the inputs' revision, the base digest and
    ``source_url`` if there is one (:func:`image_labels`). The built image must
    carry exactly those labels (:func:`label_problems`).

    Raises :class:`BuildInputError` for inputs that cannot be built reproducibly,
    :class:`ValueError` for a licence or URL that is not what its label needs, and
    :class:`ImageBuildError` when the build fails or gives another image.
    """
    with tempfile.TemporaryDirectory(prefix="docularity-build-") as scratch:
        context = stage_build_inputs(directory, Path(scratch) / "context", excluded=excluded)
        if DOCKERFILE not in {item.path for item in context.files}:
            raise BuildInputError(f"there is no {DOCKERFILE} in {directory}")
        try:
            dockerfile = (context.directory / DOCKERFILE).read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise BuildInputError(f"the {DOCKERFILE} in {directory} is not UTF-8: {exc}") from exc
        labels = image_labels(
            licenses=licenses,
            revision=context.revision,
            base_digest=dockerfile_base(dockerfile),
            source=source_url,
        )
        settings = BuildSettings(source_date_epoch=BUILD_EPOCH, labels=labels, no_cache=True)
        try:
            builder.build_image(context.directory, tag, settings)
            image = builder.inspect_image(tag)
        except ContainerRuntimeError as exc:
            raise ImageBuildError(f"the build of {tag} failed: {exc}") from exc
    if image is None:
        raise ImageBuildError(f"the build of {tag} succeeded but the image store does not list it")
    problems = label_problems(labels, image.labels)
    if problems:
        raise ImageBuildError(
            f"the image built as {tag} is not described as it was built: {'; '.join(problems)}"
        )
    return BuiltImage(
        image=image,
        revision=context.revision,
        inputs=tuple(item.path for item in context.files),
        labels=labels,
    )
