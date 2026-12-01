"""What a reproducible build is made of: its inputs, its invocation, its description (ADR 0026)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from docularity.adapters.docker import build_argv
from docularity.adapters.registry import list_adapters
from docularity.adapters.reproducible import (
    BASE_DIGEST_LABEL,
    BUILD_EPOCH,
    LICENSES_LABEL,
    REVISION_LABEL,
    SOURCE_LABEL,
    BuildInputError,
    BuildSettings,
    SourceFile,
    StagedContext,
    check_license_expression,
    dockerfile_base,
    git_tree_id,
    image_labels,
    label_problems,
    stage_build_inputs,
)
from docularity.paths import repo_root
from support.checkouts import GIT, git

DIGEST = "sha256:" + "1" * 64
OTHER = "sha256:" + "2" * 64
EXCLUDED = ("adapter.yaml", "README.md", "tests")
EPOCH = 1_700_000_000


# --------------------------------------------------------------------------
# The invocation
# --------------------------------------------------------------------------


def test_a_plain_build_is_unchanged(tmp_path: Path) -> None:
    assert build_argv(tmp_path, "repo/x:1", None) == ["build", "-t", "repo/x:1", str(tmp_path)]


def test_a_reproducible_build_pins_time_drops_attestations_and_labels_the_image(
    tmp_path: Path,
) -> None:
    settings = BuildSettings(
        source_date_epoch=EPOCH,
        labels={"org.opencontainers.image.revision": "abc", "org.example.b": "x=y"},
    )
    assert build_argv(tmp_path, "repo/x:1", settings) == [
        "build",
        "--provenance=false",
        "--sbom=false",
        "--build-arg",
        f"SOURCE_DATE_EPOCH={EPOCH}",
        "--label",
        "org.example.b=x=y",
        "--label",
        "org.opencontainers.image.revision=abc",
        "--output",
        "type=image,name=repo/x:1,rewrite-timestamp=true,unpack=false,compatibility-version=30",
        str(tmp_path),
    ]


def test_no_cache_is_passed_on(tmp_path: Path) -> None:
    argv = build_argv(tmp_path, "repo/x:1", BuildSettings(source_date_epoch=0, no_cache=True))
    assert argv[-2:] == ["--no-cache", str(tmp_path)]


@pytest.mark.parametrize("tag", ["repo/x:1,push=true", 'repo/x:"1"', "repo/x 1", ""])
def test_a_tag_the_exporter_cannot_carry_is_refused(tmp_path: Path, tag: str) -> None:
    with pytest.raises(ValueError, match="cannot be passed to the image exporter"):
        build_argv(tmp_path, tag, BuildSettings(source_date_epoch=0))


@pytest.mark.parametrize("epoch", [-1, True, 1.5])
def test_source_date_epoch_must_be_a_non_negative_integer(epoch: object) -> None:
    with pytest.raises(ValueError, match="non-negative integer"):
        BuildSettings(source_date_epoch=epoch)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("labels", "phrase"),
    [
        ({"Org.Example": "x"}, "reverse domain notation"),
        ({"org..example": "x"}, "reverse domain notation"),
        ({"org.example": "two\nlines"}, "non-printable"),
    ],
)
def test_labels_are_checked(labels: dict[str, str], phrase: str) -> None:
    with pytest.raises(ValueError, match=phrase):
        BuildSettings(source_date_epoch=0, labels=labels)


# --------------------------------------------------------------------------
# The Dockerfile's images
# --------------------------------------------------------------------------


def test_the_base_is_the_digest_the_final_from_pins() -> None:
    assert dockerfile_base(f"FROM python:3.12@{DIGEST}\nRUN true\n") == DIGEST


def test_the_base_follows_stage_names_and_other_stages_may_be_copied_from() -> None:
    dockerfile = (
        f"FROM eclipse/jre:21@{OTHER} AS jre\n"
        f"FROM --platform=linux/arm64 python:3.12@{DIGEST} AS Builder\n"
        "RUN true\n"
        "FROM builder\n"
        "COPY --from=jre /opt/java /opt/java\n"
        "COPY --from=0 /a /b\n"
        f"COPY --from=busybox@{OTHER} /bin/sh /bin/sh\n"
        "RUN --mount=type=bind,from=jre,source=/x,target=/y true\n"
    )
    assert dockerfile_base(dockerfile) == DIGEST


def test_scratch_has_no_base() -> None:
    assert dockerfile_base("FROM scratch\nCOPY a /a\n") is None


def test_continuations_comments_and_directives_are_read_as_buildkit_reads_them() -> None:
    dockerfile = (
        "# syntax=docker/dockerfile:1\n"
        "# escape=`\n"
        "\n"
        "# FROM unpinned:latest is only a comment\n"
        "FROM `\n"
        "  # a comment inside a continuation\n"
        f"  python:3.12@{DIGEST}\n"
    )
    assert dockerfile_base(dockerfile) == DIGEST


@pytest.mark.parametrize(
    ("dockerfile", "phrase"),
    [
        ("FROM python:3.12\n", "not pinned by digest"),
        ("FROM python@sha256:abc\n", "not pinned by digest"),
        (f"FROM a@{DIGEST}\nFROM python:latest AS b\n", "not pinned by digest"),
        ("ARG BASE\nFROM ${BASE}\n", "through a variable"),
        (f"FROM a@{DIGEST}\nCOPY --from=busybox:1 /x /y\n", "COPY --from busybox:1"),
        (f"FROM a@{DIGEST}\nADD --from=busybox /x /y\n", "ADD --from busybox"),
        (f"FROM a@{DIGEST}\nRUN --mount=type=bind,from=busybox:1 true\n", "RUN --mount"),
        (f"FROM a@{DIGEST}\nADD https://example.org/x.zip /x.zip\n", "without --checksum"),
        (f"FROM a@{DIGEST}\nADD git@example.org:a/b.git /src\n", "without --checksum"),
        (f"FROM a@{DIGEST}\nRUN <<EOF\nFROM python:latest\nEOF\n", "heredoc"),
        ("# escape=x\nFROM scratch\n", "escape character"),
        ("RUN true\n", "no FROM"),
        ("FROM\n", "names no image"),
    ],
)
def test_floating_images_and_downloads_are_refused(dockerfile: str, phrase: str) -> None:
    with pytest.raises(BuildInputError, match=phrase):
        dockerfile_base(dockerfile)


def test_a_remote_add_with_a_checksum_is_accepted() -> None:
    dockerfile = f"FROM a@{DIGEST}\nADD --checksum=sha256:{'3' * 64} https://example.org/x /x\n"
    assert dockerfile_base(dockerfile) == DIGEST


def test_every_adapter_of_the_checkout_pins_its_images() -> None:
    adapters = repo_root() / "adapters"
    for name in list_adapters(adapters):
        base = dockerfile_base((adapters / name / "Dockerfile").read_text(encoding="utf-8"))
        assert base is not None, name
        assert base.startswith("sha256:"), name


# --------------------------------------------------------------------------
# The description
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "expression",
    [
        "MIT",
        "Apache-2.0",
        "GPL-2.0+",
        "MIT OR Apache-2.0",
        "(MIT AND BSD-3-Clause) OR GPL-2.0-only WITH Classpath-exception-2.0",
        "LicenseRef-Proprietary",
        "DocumentRef-spdx-tool-1.2:LicenseRef-MIT-Style-2",
    ],
)
def test_spdx_expressions_are_accepted(expression: str) -> None:
    check_license_expression(expression)


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "  ",
        "MIT License",
        "MIT and Apache-2.0",
        "(MIT",
        "MIT)",
        "MIT OR",
        "WITH",
        "MIT WITH",
        "MIT/Apache-2.0",
        "MIT OR (Apache-2.0",
        "()",
    ],
)
def test_other_values_are_not_spdx_expressions(expression: str) -> None:
    with pytest.raises(ValueError, match="SPDX license expression"):
        check_license_expression(expression)


def test_every_adapter_of_the_checkout_declares_an_spdx_license() -> None:
    for spec in list_adapters(repo_root() / "adapters").values():
        check_license_expression(spec.license)


def test_image_labels_hold_the_oci_keys() -> None:
    labels = image_labels(
        licenses="MIT", revision="abc", base_digest=DIGEST, source="https://example.org/repo"
    )
    assert labels == {
        BASE_DIGEST_LABEL: DIGEST,
        LICENSES_LABEL: "MIT",
        REVISION_LABEL: "abc",
        SOURCE_LABEL: "https://example.org/repo",
    }
    assert list(labels) == sorted(labels)


def test_an_unknown_source_or_base_is_left_out_not_invented() -> None:
    labels = image_labels(licenses="MIT", revision="abc", base_digest=None, source=None)
    assert labels == {LICENSES_LABEL: "MIT", REVISION_LABEL: "abc"}


@pytest.mark.parametrize(
    ("changes", "phrase"),
    [
        ({"licenses": "MIT License"}, "SPDX"),
        ({"base_digest": "sha256:abc"}, "not a sha256 digest"),
        ({"source": "git@example.org:a/b.git"}, "absolute http"),
        ({"source": "file:///home/someone/docularity"}, "absolute http"),
    ],
)
def test_image_labels_refuse_wrong_values(changes: dict[str, str], phrase: str) -> None:
    fields = {"licenses": "MIT", "revision": "abc", "base_digest": DIGEST, "source": None} | changes
    with pytest.raises(ValueError, match=phrase):
        image_labels(**fields)  # type: ignore[arg-type]


def test_label_problems() -> None:
    wanted = {LICENSES_LABEL: "MIT", REVISION_LABEL: "abc"}
    assert label_problems(wanted, {**wanted, "maintainer": "x", SOURCE_LABEL: ""}) == []
    assert label_problems(wanted, {LICENSES_LABEL: "MIT"}) == [
        f"label {REVISION_LABEL} is None, expected 'abc'"
    ]
    assert label_problems(wanted, {**wanted, LICENSES_LABEL: "Apache-2.0"}) == [
        f"label {LICENSES_LABEL} is 'Apache-2.0', expected 'MIT'"
    ]
    inherited = label_problems(wanted, {**wanted, "org.opencontainers.image.version": "24.04"})
    assert len(inherited) == 1
    assert "was not set by the harness" in inherited[0]


# --------------------------------------------------------------------------
# Staging the build inputs
# --------------------------------------------------------------------------


def _adapter_dir(root: Path) -> Path:
    """An adapter-like directory with inputs, excluded files and editor state."""
    adapter = root / "alpha"
    (adapter / "lib").mkdir(parents=True)
    (adapter / "tests").mkdir()
    (adapter / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    (adapter / "lib" / "run.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (adapter / "lib" / "run.sh").chmod(0o700)
    (adapter / "adapter.yaml").write_text("name: alpha\n", encoding="utf-8")
    (adapter / "README.md").write_text("# alpha\n", encoding="utf-8")
    (adapter / "tests" / "test_alpha.py").write_text("", encoding="utf-8")
    (adapter / "__pycache__").mkdir()
    (adapter / "__pycache__" / "entrypoint.cpython-312.pyc").write_bytes(b"cache")
    (adapter / ".DS_Store").write_bytes(b"finder")
    (adapter / "lib" / ".run.sh.swp").write_bytes(b"editor")
    return adapter


def _stage(adapter: Path, destination: Path) -> StagedContext:
    return stage_build_inputs(adapter, destination, excluded=EXCLUDED)


def test_the_context_holds_exactly_the_inputs_with_fixed_modes_and_times(tmp_path: Path) -> None:
    staged = _stage(_adapter_dir(tmp_path), tmp_path / "context")

    context = tmp_path / "context"
    assert staged.directory == context
    assert staged.files == (SourceFile("Dockerfile", False), SourceFile("lib/run.sh", True))
    listed = sorted(str(path.relative_to(context)) for path in context.rglob("*"))
    assert listed == ["Dockerfile", "lib", "lib/run.sh"]
    assert (context / "lib" / "run.sh").read_text(encoding="utf-8") == "#!/bin/sh\n"
    modes = {
        name: (context / name).stat().st_mode & 0o777
        for name in ("Dockerfile", "lib", "lib/run.sh")
    }
    assert modes == {"Dockerfile": 0o644, "lib": 0o755, "lib/run.sh": 0o755}
    for path in (context, context / "lib", context / "Dockerfile", context / "lib" / "run.sh"):
        assert path.stat().st_mtime == BUILD_EPOCH


def test_the_revision_follows_the_inputs_and_nothing_else(tmp_path: Path) -> None:
    adapter = _adapter_dir(tmp_path)
    first = _stage(adapter, tmp_path / "first").revision

    (adapter / "adapter.yaml").write_text("name: alpha\nimage: pinned\n", encoding="utf-8")
    (adapter / "README.md").write_text("# alpha, documented\n", encoding="utf-8")
    (adapter / "tests" / "test_beta.py").write_text("x = 1\n", encoding="utf-8")
    (adapter / ".DS_Store").write_bytes(b"finder, again")
    (adapter / "Dockerfile").chmod(0o600)
    os.utime(adapter / "Dockerfile", (1, 1))
    assert _stage(adapter, tmp_path / "second").revision == first

    (adapter / "lib" / "run.sh").write_text("#!/bin/sh\necho\n", encoding="utf-8")
    changed = _stage(adapter, tmp_path / "third").revision
    (adapter / "lib" / "run.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (adapter / "lib" / "run.sh").chmod(0o644)
    mode = _stage(adapter, tmp_path / "fourth").revision
    assert len({first, changed, mode}) == 3


def test_staging_refuses_links_and_other_kinds_of_files(tmp_path: Path) -> None:
    adapter = _adapter_dir(tmp_path)
    (tmp_path / "secret").write_text("x", encoding="utf-8")
    (adapter / "lib" / "link").symlink_to(tmp_path / "secret")
    with pytest.raises(BuildInputError, match="symbolic link"):
        _stage(adapter, tmp_path / "context")
    (adapter / "lib" / "link").unlink()
    os.mkfifo(adapter / "lib" / "pipe")
    with pytest.raises(BuildInputError, match="not a regular file"):
        _stage(adapter, tmp_path / "context-2")


def test_staging_refuses_a_directory_without_inputs(tmp_path: Path) -> None:
    adapter = tmp_path / "alpha"
    adapter.mkdir()
    (adapter / "adapter.yaml").write_text("name: alpha\n", encoding="utf-8")
    with pytest.raises(BuildInputError, match="no build input"):
        _stage(adapter, tmp_path / "context")


def test_the_revision_is_the_tree_git_writes_for_the_same_files(tmp_path: Path) -> None:
    if GIT is None:
        pytest.skip("git is not installed")
    files = {
        "Dockerfile": (False, b"FROM scratch\n"),
        "entrypoint.py": (True, b"print('x')\n"),
        "lib/a.txt": (False, b""),
        "lib.txt": (False, b"sorts before lib/ in git's order\n"),
        "lib-2/b.bin": (False, bytes(range(256))),
        "Z/upper.txt": (False, "ümlaut\n".encode()),
    }
    repo = tmp_path / "repo"
    repo.mkdir()
    for path, (executable, data) in files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o755 if executable else 0o644)
    git(repo, "init", "--quiet")
    git(repo, "-c", "core.fileMode=true", "add", "--all")
    assert git_tree_id(files) == git(repo, "write-tree")


def test_a_tree_needs_distinct_files() -> None:
    with pytest.raises(ValueError, match="below the file"):
        git_tree_id({"a": (False, b""), "a/b": (False, b"")})
