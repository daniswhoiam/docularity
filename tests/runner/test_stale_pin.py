"""The run refuses to start when a pinned image was not built from its adapter's current files.

Question Q104, decided 2026-12-03 (option c): every image the harness builds
carries the label ``org.opencontainers.image.revision``, the git tree object name
of exactly the adapter's build inputs (ADR 0026, section 4). Before any attempt
runs, the runner computes that name from each adapter directory as it is now and
compares it with the label of the pinned image. A difference, or an image
without the label, is a refusal that names the adapter, both values and the
rebuild command, like a corpus manifest that differs from its pin.

The fake images of these tests claim to be built from the fake build inputs that
``support.factories`` writes into every fake adapter directory.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docularity.adapters.build import build_inputs_revision
from docularity.adapters.reproducible import REVISION_LABEL
from docularity.runner.execute import RunError
from support.factories import RunEnv, make_run_env, pinned_reference
from support.fake_runtime import FAKE_REVISION, FakeRuntime, fake_image, ok_by_doc


def _assert_nothing_ran(env: RunEnv, runtime: FakeRuntime) -> None:
    assert runtime.requests == []
    assert not env.runs_root.exists()


def test_the_fake_adapters_are_at_the_revision_their_fake_images_claim(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, engines=("alpha", "beta"))
    for name in ("alpha", "beta"):
        assert build_inputs_revision(env.adapters_dir / name) == FAKE_REVISION


def test_an_untouched_adapter_runs(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=2)
    runtime = FakeRuntime(ok_by_doc)
    assert env.execute(runtime).complete
    assert len(runtime.requests) == 2


@pytest.mark.parametrize(
    ("path", "content"),
    [
        ("Dockerfile", b"# edited after the build\nFROM scratch\n"),
        ("entrypoint.py", b"print('a new build input')\n"),
        ("lib/helper.py", b"# a build input in a subdirectory\n"),
    ],
    ids=["edited-input", "new-input", "new-input-in-a-subdirectory"],
)
def test_an_adapter_file_changed_after_the_build_is_refused_and_nothing_runs(
    tmp_path: Path, path: str, content: bytes
) -> None:
    env = make_run_env(tmp_path)
    target = env.adapters_dir / "alpha" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    current = build_inputs_revision(env.adapters_dir / "alpha")
    assert current != FAKE_REVISION
    runtime = FakeRuntime(ok_by_doc)

    with pytest.raises(RunError) as refusal:
        env.execute(runtime)

    message = str(refusal.value)
    assert "adapter images were not built from the adapters' current files" in message
    assert (
        f"adapter 'alpha': the pinned image was built from build inputs at revision {FAKE_REVISION}"
        in message
    )
    assert f"the adapter's files are now at revision {current}" in message
    assert "'docularity adapter build alpha'" in message
    _assert_nothing_ran(env, runtime)


def test_a_removed_build_input_is_refused(tmp_path: Path) -> None:
    """With its only build input gone, the adapter has nothing an image could be built from."""
    env = make_run_env(tmp_path)
    (env.adapters_dir / "alpha" / "Dockerfile").unlink()
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match="the revision of its build inputs cannot be computed"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_a_build_input_that_is_a_link_is_refused(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    (env.adapters_dir / "alpha" / "entrypoint.sh").symlink_to(tmp_path / "elsewhere")
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match="is a symbolic link"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


@pytest.mark.parametrize(
    "path",
    ["adapter.yaml", "README.md", "tests/test_alpha.py", ".editor-state", "__pycache__/x.pyc"],
)
def test_a_change_to_a_file_that_is_not_a_build_input_runs(tmp_path: Path, path: str) -> None:
    """``adapter.yaml``, the README and ``tests/`` never reach the image (ADR 0026, section 2)."""
    env = make_run_env(tmp_path, docs=1)
    target = env.adapters_dir / "alpha" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("ab") as handle:
        handle.write(b"\n# an edit that does not change the image\n")
    assert env.execute(FakeRuntime(ok_by_doc)).complete


def test_an_image_without_the_revision_label_is_refused(tmp_path: Path) -> None:
    """An image built by the plain path cannot be shown to come from the adapter's files."""
    env = make_run_env(tmp_path)
    reference = pinned_reference("alpha")
    runtime = FakeRuntime(ok_by_doc, images={reference: fake_image(reference, revision=None)})
    with pytest.raises(RunError) as refusal:
        env.execute(runtime)
    message = str(refusal.value)
    assert f"adapter 'alpha': the pinned image carries no {REVISION_LABEL} label" in message
    assert f"(their revision is {FAKE_REVISION})" in message
    assert "'docularity adapter build alpha'" in message
    _assert_nothing_ran(env, runtime)


def test_an_image_with_an_empty_revision_label_is_refused(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    reference = pinned_reference("alpha")
    runtime = FakeRuntime(ok_by_doc, images={reference: fake_image(reference, revision="")})
    with pytest.raises(RunError, match="carries no"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_every_stale_adapter_is_named_in_one_refusal(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, engines=("alpha", "beta", "gamma"))
    for name in ("alpha", "gamma"):
        (env.adapters_dir / name / "Dockerfile").write_bytes(b"FROM scratch\n# changed\n")
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError) as refusal:
        env.execute(runtime)
    message = str(refusal.value)
    assert "adapter 'alpha'" in message
    assert "adapter 'gamma'" in message
    assert "adapter 'beta'" not in message
    _assert_nothing_ran(env, runtime)


def test_a_resumed_run_is_refused_too_when_an_adapter_changed_meanwhile(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=2)
    first = env.execute(FakeRuntime(ok_by_doc))
    (env.adapters_dir / "alpha" / "Dockerfile").write_bytes(b"FROM scratch\n# changed\n")
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match="not built from the adapters' current files"):
        env.execute(runtime, run_dir=first.run_dir)
    assert runtime.requests == []
