"""DockerRuntime against canned docker CLI output, through the ``execute`` seam (no daemon)."""

from __future__ import annotations

import json
import re
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from docularity.adapters.docker import (
    CONTROL_TIMEOUT_S,
    DockerRuntime,
    ExecResult,
    ExecTimeout,
    build_argv,
    create_argv,
    parse_container_inspect,
    subprocess_attach,
    subprocess_execute,
    utc_timestamp,
)
from docularity.adapters.reproducible import BuildSettings
from docularity.adapters.runtime import ContainerRequest, ContainerRuntimeError, ImageInfo
from docularity.runner.attempts import STDERR_TAIL_BYTES

CID = "c" * 64
IMAGE = "docularity-test/alpha@sha256:" + "a" * 64
IMAGE_ID = "sha256:" + "b" * 64
TIMESTAMP = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")

type Response = ExecResult | ExecTimeout | KeyboardInterrupt
type Call = tuple[tuple[str, ...], float | None]


def ok(stdout: bytes = b"", stderr: bytes = b"") -> ExecResult:
    return ExecResult(0, stdout, stderr)


def failed(stderr: bytes, returncode: int = 1) -> ExecResult:
    return ExecResult(returncode, b"", stderr)


def container_json(**changes: Any) -> dict[str, Any]:
    """``docker inspect`` of a correctly isolated container (the fields the runtime reads)."""
    document: dict[str, Any] = {
        "Id": CID,
        "Name": "/docularity-run-alpha-default-doc-000-r0",
        "Image": IMAGE_ID,
        "Config": {"Cmd": ["--config", "default", "/in/input.docx", "/out/result.json"]},
        "HostConfig": {"NetworkMode": "none", "ReadonlyRootfs": True, "Tmpfs": {"/tmp": ""}},
        "NetworkSettings": {"Networks": {"none": {"NetworkID": "x"}}},
        "Mounts": [
            {"Type": "bind", "Source": "/host/out", "Destination": "/out", "RW": True},
            {"Type": "bind", "Source": "/host/in", "Destination": "/in", "RW": False},
        ],
        "State": {"Status": "exited", "ExitCode": 0, "OOMKilled": False},
    }
    document.update(changes)
    return document


def inspect_output(document: dict[str, Any]) -> ExecResult:
    return ok(json.dumps([document]).encode())


def _subcommand(argv: Sequence[str]) -> str:
    return f"image {argv[2]}" if argv[1] == "image" else argv[1]


class ScriptedDocker:
    """A fake ``execute``: answers each docker subcommand from a script, records every call.

    A subcommand's script is a list of responses consumed in order; the last one
    repeats. Unscripted subcommands succeed with sensible defaults.
    """

    def __init__(self, script: dict[str, list[Response]] | None = None) -> None:
        defaults: dict[str, list[Response]] = {
            "rm": [ok()],
            "create": [ok(CID.encode() + b"\n")],
            "start": [ok(stderr=b"engine log line\n")],
            "kill": [ok()],
            "inspect": [inspect_output(container_json())],
        }
        self.script = defaults | (script or {})
        self.calls: list[Call] = []

    def __call__(self, argv: Sequence[str], timeout: float | None) -> ExecResult:
        self.calls.append((tuple(argv), timeout))
        responses = self.script.get(_subcommand(argv))
        if responses is None:
            raise AssertionError(f"unscripted docker call: {list(argv)}")
        response = responses.pop(0) if len(responses) > 1 else responses[0]
        if isinstance(response, BaseException):
            raise response
        return response

    def commands(self) -> list[tuple[str, ...]]:
        return [argv[1:] for argv, _ in self.calls]


@pytest.fixture
def request_for(tmp_path: Path) -> Callable[..., ContainerRequest]:
    def make(timeout_s: float = 30.0, **changes: Any) -> ContainerRequest:
        (tmp_path / "in").mkdir(exist_ok=True)
        (tmp_path / "out").mkdir(exist_ok=True)
        fields: dict[str, Any] = {
            "image_ref": IMAGE,
            "args": ("--config", "default", "/in/input.docx", "/out/result.json"),
            "input_dir": tmp_path / "in",
            "output_dir": tmp_path / "out",
            "timeout_s": timeout_s,
            "name": "docularity-run-alpha-default-doc-000-r0",
            "labels": {"docularity.engine": "alpha", "docularity.doc_id": "doc-000"},
        }
        fields.update(changes)
        return ContainerRequest(**fields)

    return make


# --------------------------------------------------------------------------
# run()
# --------------------------------------------------------------------------


def test_run_issues_the_isolated_lifecycle(request_for: Callable[..., ContainerRequest]) -> None:
    docker = ScriptedDocker()
    request = request_for(timeout_s=42.0)
    outcome = DockerRuntime(execute=docker).run(request)

    in_dir = str(request.input_dir.resolve())
    out_dir = str(request.output_dir.resolve())
    assert docker.calls == [
        (("docker", "rm", "--force", "--volumes", request.name), CONTROL_TIMEOUT_S),
        (
            (
                "docker",
                "create",
                "--pull",
                "never",
                "--name",
                request.name,
                "--label",
                "docularity.doc_id=doc-000",
                "--label",
                "docularity.engine=alpha",
                "--network",
                "none",
                "--read-only",
                "--tmpfs",
                "/tmp",
                "-v",
                f"{in_dir}:/in:ro",
                "-v",
                f"{out_dir}:/out",
                IMAGE,
                "--config",
                "default",
                "/in/input.docx",
                "/out/result.json",
            ),
            CONTROL_TIMEOUT_S,
        ),
        (("docker", "start", "--attach", CID), 42.0),
        (("docker", "inspect", CID), CONTROL_TIMEOUT_S),
        (("docker", "rm", "--force", "--volumes", CID), CONTROL_TIMEOUT_S),
    ]
    assert outcome.timed_out is False
    assert outcome.exit_code == 0
    assert outcome.stderr_tail == "engine log line\n"
    assert outcome.wall_ms >= 0
    assert TIMESTAMP.match(outcome.started_at)
    assert TIMESTAMP.match(outcome.finished_at)
    facts = outcome.facts
    assert facts.container_id == CID
    assert facts.container_name == "docularity-run-alpha-default-doc-000-r0"
    assert facts.image_id == IMAGE_ID
    assert facts.args == ("--config", "default", "/in/input.docx", "/out/result.json")
    assert (facts.network_mode, facts.networks) == ("none", ("none",))
    assert facts.readonly_rootfs is True
    assert facts.tmpfs == ("/tmp",)
    assert [(m.destination, m.source, m.read_write, m.type) for m in facts.mounts] == [
        ("/in", "/host/in", False, "bind"),
        ("/out", "/host/out", True, "bind"),
    ]
    assert facts.oom_killed is False
    assert facts.removed is True


def test_timeout_kills_then_inspects_then_removes(
    request_for: Callable[..., ContainerRequest],
) -> None:
    exited = container_json(State={"Status": "exited", "ExitCode": 137, "OOMKilled": False})
    docker = ScriptedDocker(
        {
            "start": [ExecTimeout("too slow", stderr=b"partial output")],
            "inspect": [inspect_output(exited)],
        }
    )
    outcome = DockerRuntime(execute=docker).run(request_for(timeout_s=0.5))

    assert [command[0] for command in docker.commands()] == [
        "rm",
        "create",
        "start",
        "kill",
        "inspect",
        "rm",
    ]
    assert docker.commands()[3] == ("kill", CID)
    assert outcome.timed_out is True
    assert outcome.exit_code is None
    assert outcome.stderr_tail == "partial output"
    assert outcome.facts.removed is True


@pytest.mark.parametrize(
    "kill",
    [failed(b"Error response from daemon: container is not running"), ExecTimeout("no answer")],
)
def test_timeout_with_a_failed_kill_still_inspects_and_removes(
    request_for: Callable[..., ContainerRequest], kill: ExecResult | ExecTimeout
) -> None:
    docker = ScriptedDocker({"start": [ExecTimeout("too slow")], "kill": [kill]})
    outcome = DockerRuntime(execute=docker).run(request_for(timeout_s=0.5))
    assert [command[0] for command in docker.commands()][-3:] == ["kill", "inspect", "rm"]
    assert (outcome.timed_out, outcome.exit_code, outcome.facts.removed) == (True, None, True)


def test_failed_create_is_an_infrastructure_error(
    request_for: Callable[..., ContainerRequest],
) -> None:
    docker = ScriptedDocker({"create": [failed(b"Error: No such image: x", 125)]})
    with pytest.raises(ContainerRuntimeError, match="No such image"):
        DockerRuntime(execute=docker).run(request_for())
    assert [command[0] for command in docker.commands()] == ["rm", "create"]


def test_create_without_a_container_id_is_an_infrastructure_error(
    request_for: Callable[..., ContainerRequest],
) -> None:
    docker = ScriptedDocker({"create": [ok(b"\n")]})
    with pytest.raises(ContainerRuntimeError, match="no container id"):
        DockerRuntime(execute=docker).run(request_for())


def test_failed_inspect_is_an_infrastructure_error_and_still_cleans_up(
    request_for: Callable[..., ContainerRequest],
) -> None:
    docker = ScriptedDocker({"inspect": [failed(b"Cannot connect to the Docker daemon")]})
    with pytest.raises(ContainerRuntimeError, match="Cannot connect"):
        DockerRuntime(execute=docker).run(request_for())
    assert docker.commands()[-1] == ("rm", "--force", "--volumes", CID)


@pytest.mark.parametrize("subcommand", ["create", "inspect"])
def test_a_daemon_that_does_not_answer_is_an_infrastructure_error(
    request_for: Callable[..., ContainerRequest], subcommand: str
) -> None:
    docker = ScriptedDocker({subcommand: [ExecTimeout("no answer")]})
    with pytest.raises(ContainerRuntimeError, match=f"docker {subcommand} did not answer"):
        DockerRuntime(execute=docker).run(request_for())
    if subcommand == "inspect":
        assert docker.commands()[-1] == ("rm", "--force", "--volumes", CID)


def test_failed_removal_is_reported_not_raised(
    request_for: Callable[..., ContainerRequest],
) -> None:
    docker = ScriptedDocker({"rm": [ok(), failed(b"removal in progress")]})
    outcome = DockerRuntime(execute=docker).run(request_for())
    assert outcome.facts.removed is False
    assert outcome.exit_code == 0


def test_inspect_is_authoritative_for_a_container_that_could_not_start(
    request_for: Callable[..., ContainerRequest],
) -> None:
    never_ran = container_json(
        State={"Status": "created", "ExitCode": 127, "OOMKilled": False, "Error": "exec: not found"}
    )
    docker = ScriptedDocker(
        {
            "start": [failed(b'exec: "/entrypoint.sh": no such file or directory')],
            "inspect": [inspect_output(never_ran)],
        }
    )
    outcome = DockerRuntime(execute=docker).run(request_for())
    assert outcome.timed_out is False
    assert outcome.exit_code == 127
    assert "no such file or directory" in outcome.stderr_tail


def test_stderr_tail_is_the_last_4096_bytes(request_for: Callable[..., ContainerRequest]) -> None:
    stderr = b"x" * 5000 + "ü".encode() * 3
    docker = ScriptedDocker({"start": [ok(stderr=stderr)]})
    outcome = DockerRuntime(execute=docker).run(request_for())
    assert outcome.stderr_tail.encode() == stderr[-4096:]

    # 4097 bytes: the last 4096 start with the second byte of the two-byte "ü".
    split = "ü".encode() + b"y" * 4095
    docker = ScriptedDocker({"start": [ok(stderr=split)]})
    tail = DockerRuntime(execute=docker).run(request_for()).stderr_tail
    assert tail == "�" + "y" * 4095


def test_interruption_during_the_attempt_removes_the_container(
    request_for: Callable[..., ContainerRequest],
) -> None:
    docker = ScriptedDocker({"start": [KeyboardInterrupt()]})
    with pytest.raises(KeyboardInterrupt):
        DockerRuntime(execute=docker).run(request_for())
    assert docker.commands()[-1] == ("rm", "--force", "--volumes", CID)


def test_paths_docker_cannot_mount_are_refused(
    tmp_path: Path, request_for: Callable[..., ContainerRequest]
) -> None:
    odd = tmp_path / "a:b"
    odd.mkdir()
    docker = ScriptedDocker()
    with pytest.raises(ContainerRuntimeError, match="':'"):
        DockerRuntime(execute=docker).run(request_for(output_dir=odd))
    assert docker.calls == []


def test_adapter_arguments_cannot_become_docker_flags(
    request_for: Callable[..., ContainerRequest],
) -> None:
    request = request_for(args=("--network", "host", "-v", "/:/host"))
    argv = create_argv(request, input_dir="/i", output_dir="/o")
    image_at = argv.index(IMAGE)
    assert argv[image_at + 1 :] == ["--network", "host", "-v", "/:/host"]
    flags = argv[:image_at]
    assert flags.count("--network") == 1
    assert flags[flags.index("--network") + 1] == "none"
    assert "--read-only" in flags
    assert [flags[i + 1] for i, flag in enumerate(flags) if flag == "-v"] == [
        "/i:/in:ro",
        "/o:/out",
    ]


# --------------------------------------------------------------------------
# Parsing docker inspect
# --------------------------------------------------------------------------


def _parse(document: dict[str, Any]) -> Any:
    return parse_container_inspect(json.dumps([document]).encode())


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"Id": None}, "container.Id"),
        ({"Name": 5}, "container.Name"),
        ({"State": {"OOMKilled": False}}, "State.ExitCode"),
        ({"State": {"ExitCode": "0", "OOMKilled": False}}, "State.ExitCode"),
        ({"State": {"ExitCode": True, "OOMKilled": False}}, "State.ExitCode"),
        ({"HostConfig": {"NetworkMode": "none", "Tmpfs": None}}, "HostConfig.ReadonlyRootfs"),
        (
            {"HostConfig": {"NetworkMode": "none", "ReadonlyRootfs": "yes", "Tmpfs": None}},
            "HostConfig.ReadonlyRootfs",
        ),
        ({"Config": {"Cmd": "--config default"}}, "Config.Cmd"),
        ({"Config": {"Cmd": ["--config", 1]}}, "Config.Cmd"),
        ({"Mounts": {"/in": {}}}, "container.Mounts"),
        ({"Mounts": [{"Type": "bind", "Source": "/x", "Destination": "/in"}]}, "Mounts[].RW"),
        ({"NetworkSettings": {"Networks": ["none"]}}, "NetworkSettings.Networks"),
        ({"NetworkSettings": None}, "container.NetworkSettings"),
    ],
)
def test_inspect_fields_are_checked(changes: dict[str, Any], field: str) -> None:
    with pytest.raises(ContainerRuntimeError, match=re.escape(f"'{field}'")):
        _parse(container_json(**changes))


def test_inspect_accepts_docker_nulls_for_empty_collections() -> None:
    facts, exit_code = _parse(
        container_json(
            Config={"Cmd": None},
            HostConfig={"NetworkMode": "none", "ReadonlyRootfs": True, "Tmpfs": None},
            NetworkSettings={"Networks": None},
            Mounts=None,
            State={"ExitCode": 2, "OOMKilled": True},
        )
    )
    assert (facts.args, facts.tmpfs, facts.networks, facts.mounts) == ((), (), (), ())
    assert (facts.oom_killed, exit_code) == (True, 2)


def test_inspect_sorts_networks_and_tmpfs() -> None:
    facts, _ = _parse(
        container_json(
            HostConfig={
                "NetworkMode": "custom",
                "ReadonlyRootfs": False,
                "Tmpfs": {"/var/run": "", "/tmp": "rw"},
            },
            NetworkSettings={"Networks": {"zeta": {}, "alpha-net": {}}},
        )
    )
    assert facts.networks == ("alpha-net", "zeta")
    assert facts.tmpfs == ("/tmp", "/var/run")


@pytest.mark.parametrize("raw", [b"not json", b"{}", b"[]", b"[{}, {}]", b"[1]"])
def test_inspect_output_shape_is_checked(raw: bytes) -> None:
    with pytest.raises(ContainerRuntimeError):
        parse_container_inspect(raw)


# --------------------------------------------------------------------------
# Images and runtime info
# --------------------------------------------------------------------------


def _image_json(*digests: str) -> ExecResult:
    return ok(json.dumps([{"Id": IMAGE_ID, "RepoDigests": list(digests)}]).encode())


VERSION_JSON = ok(
    json.dumps({"Client": {"Version": "27.3.1"}, "Server": {"Version": "27.3.0"}}).encode()
)
INFO_JSON = ok(
    json.dumps(
        {"OperatingSystem": "Example Linux", "Architecture": "aarch64", "NCPU": 8, "MemTotal": 1024}
    ).encode()
)


def test_resolve_image_found_locally() -> None:
    docker = ScriptedDocker({"image inspect": [_image_json("z/b@sha256:2", IMAGE)]})
    image = DockerRuntime(execute=docker).resolve_image(IMAGE)
    assert image == ImageInfo(IMAGE, IMAGE_ID, (IMAGE, "z/b@sha256:2"))
    assert docker.commands() == [("image", "inspect", IMAGE)]


def test_resolve_image_pulls_when_absent() -> None:
    docker = ScriptedDocker(
        {
            "image inspect": [failed(b"No such image"), _image_json(IMAGE)],
            "pull": [ok()],
        }
    )
    image = DockerRuntime(execute=docker).resolve_image(IMAGE)
    assert image is not None
    assert image.repo_digests == (IMAGE,)
    assert docker.calls[1] == (("docker", "pull", IMAGE), None)


def test_resolve_image_returns_none_when_it_cannot_be_found() -> None:
    docker = ScriptedDocker(
        {
            "image inspect": [failed(b"No such image")],
            "pull": [failed(b"pull access denied")],
            "version": [VERSION_JSON],
            "info": [INFO_JSON],
        }
    )
    assert DockerRuntime(execute=docker).resolve_image(IMAGE) is None


def test_resolve_image_with_the_daemon_down_is_an_infrastructure_error() -> None:
    down = failed(b"Cannot connect to the Docker daemon at unix:///var/run/docker.sock")
    docker = ScriptedDocker({"image inspect": [down], "pull": [down], "version": [down]})
    with pytest.raises(ContainerRuntimeError, match="not reachable"):
        DockerRuntime(execute=docker).resolve_image(IMAGE)


def test_info() -> None:
    docker = ScriptedDocker({"version": [VERSION_JSON], "info": [INFO_JSON]})
    info = DockerRuntime(execute=docker).info()
    assert (info.runtime, info.client_version, info.server_version) == (
        "docker",
        "27.3.1",
        "27.3.0",
    )
    assert (info.os, info.arch, info.cpus, info.mem_bytes) == ("Example Linux", "aarch64", 8, 1024)
    assert docker.commands() == [
        ("version", "--format", "{{json .}}"),
        ("info", "--format", "{{json .}}"),
    ]


@pytest.mark.parametrize(
    "script",
    [
        {"version": [ExecResult(1, b'{"Client": {"Version": "27"}, "Server": null}', b"")]},
        {"version": [ok(b'{"Client": {"Version": "27"}, "Server": null}')]},
        {
            "version": [VERSION_JSON],
            "info": [ok(b'{"ServerErrors": ["Cannot connect to the Docker daemon"]}')],
        },
    ],
)
def test_info_reports_an_unreachable_daemon_plainly(script: dict[str, list[Response]]) -> None:
    with pytest.raises(ContainerRuntimeError, match="Docker daemon is not reachable"):
        DockerRuntime(execute=ScriptedDocker(script)).info()


def test_info_fields_are_checked() -> None:
    bad = ok(json.dumps({"OperatingSystem": "x", "Architecture": "y", "NCPU": "8"}).encode())
    docker = ScriptedDocker({"version": [VERSION_JSON], "info": [bad]})
    with pytest.raises(ContainerRuntimeError, match=re.escape("'docker info.NCPU'")):
        DockerRuntime(execute=docker).info()


def test_build_image_streams_docker_build(tmp_path: Path) -> None:
    streamed: list[list[str]] = []

    def stream(argv: Sequence[str]) -> int:
        streamed.append(list(argv))
        return 0

    DockerRuntime(execute=ScriptedDocker(), stream=stream).build_image(tmp_path, "repo/x:1")
    assert streamed == [["docker", "build", "-t", "repo/x:1", str(tmp_path)]]

    settings = BuildSettings(source_date_epoch=7, labels={"org.example.a": "b"})
    DockerRuntime(execute=ScriptedDocker(), stream=stream).build_image(
        tmp_path, "repo/x:1", settings
    )
    assert streamed[1] == ["docker", *build_argv(tmp_path, "repo/x:1", settings)]
    assert "SOURCE_DATE_EPOCH=7" in streamed[1]

    failing = DockerRuntime(execute=ScriptedDocker(), stream=lambda _argv: 1)
    with pytest.raises(ContainerRuntimeError, match="exit status 1"):
        failing.build_image(tmp_path, "repo/x:1")
    with pytest.raises(ContainerRuntimeError, match="cannot be passed to the image exporter"):
        failing.build_image(tmp_path, "repo/x:1,push=true", settings)


def test_image_labels_are_read_from_the_image_config() -> None:
    labeled = {"Id": IMAGE_ID, "RepoDigests": [IMAGE], "Config": {"Labels": {"a.b": "c"}}}
    docker = ScriptedDocker({"image inspect": [ok(json.dumps([labeled]).encode())]})
    image = DockerRuntime(execute=docker).inspect_image(IMAGE)
    assert image is not None
    assert image.labels == {"a.b": "c"}


@pytest.mark.parametrize(
    "config", [None, {}, {"Labels": None}, {"Labels": {}}], ids=["none", "empty", "null", "{}"]
)
def test_an_image_without_labels_has_none(config: dict[str, Any] | None) -> None:
    document: dict[str, Any] = {"Id": IMAGE_ID, "RepoDigests": [IMAGE]}
    if config is not None:
        document["Config"] = config
    docker = ScriptedDocker({"image inspect": [ok(json.dumps([document]).encode())]})
    image = DockerRuntime(execute=docker).inspect_image(IMAGE)
    assert image is not None
    assert image.labels == {}


def test_image_labels_must_be_strings() -> None:
    labeled = {"Id": IMAGE_ID, "RepoDigests": [IMAGE], "Config": {"Labels": {"a.b": 1}}}
    docker = ScriptedDocker({"image inspect": [ok(json.dumps([labeled]).encode())]})
    with pytest.raises(ContainerRuntimeError, match=re.escape("'image.Config.Labels.a.b'")):
        DockerRuntime(execute=docker).inspect_image(IMAGE)


# --------------------------------------------------------------------------
# The default execute seam (real subprocesses, no docker)
# --------------------------------------------------------------------------


def test_subprocess_execute_captures_output() -> None:
    script = "import sys; sys.stdout.write('out'); sys.stderr.write('err'); sys.exit(3)"
    assert subprocess_execute([sys.executable, "-c", script], 30) == ExecResult(3, b"out", b"err")


def test_subprocess_execute_kills_on_timeout() -> None:
    script = "import sys, time; sys.stderr.write('started'); sys.stderr.flush(); time.sleep(30)"
    began = time.monotonic()
    with pytest.raises(ExecTimeout) as raised:
        subprocess_execute([sys.executable, "-c", script], 1.0)
    assert time.monotonic() - began < 15
    assert raised.value.stderr in (b"", b"started")


def test_a_missing_docker_binary_is_an_infrastructure_error(tmp_path: Path) -> None:
    runtime = DockerRuntime(binary=str(tmp_path / "no-such-docker"))
    with pytest.raises(ContainerRuntimeError, match="cannot execute"):
        runtime.info()


def test_utc_timestamp_format() -> None:
    assert utc_timestamp(datetime(2026, 5, 6, 7, 8, 9, 999999, tzinfo=UTC)) == (
        "2026-05-06T07:08:09.999Z"
    )
    assert TIMESTAMP.match(utc_timestamp())


# --------------------------------------------------------------------------
# Added by the orchestrator after the M0 reviews
# --------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["running", "paused", "restarting"])
def test_a_container_still_alive_after_attach_is_an_infrastructure_error(
    request_for: Callable[..., ContainerRequest], status: str
) -> None:
    """The docker client lost its connection: that is not something the engine did."""
    alive = container_json(State={"Status": status, "ExitCode": 0, "OOMKilled": False})
    docker = ScriptedDocker({"inspect": [inspect_output(alive)]})
    with pytest.raises(ContainerRuntimeError, match=f"still {status}"):
        DockerRuntime(execute=docker).run(request_for())
    assert docker.commands()[-1] == ("rm", "--force", "--volumes", CID)


def test_a_container_that_never_started_without_an_error_is_an_infrastructure_error(
    request_for: Callable[..., ContainerRequest],
) -> None:
    silent = container_json(State={"Status": "created", "ExitCode": 0, "OOMKilled": False})
    docker = ScriptedDocker({"inspect": [inspect_output(silent)]})
    with pytest.raises(ContainerRuntimeError, match="never started"):
        DockerRuntime(execute=docker).run(request_for())
    assert docker.commands()[-1] == ("rm", "--force", "--volumes", CID)


def test_a_container_that_could_not_start_and_says_why_is_an_outcome(
    request_for: Callable[..., ContainerRequest],
) -> None:
    broken = container_json(
        State={"Status": "created", "ExitCode": 0, "OOMKilled": False, "Error": "no such file"}
    )
    docker = ScriptedDocker({"inspect": [inspect_output(broken)]})
    outcome = DockerRuntime(execute=docker).run(request_for())
    assert outcome.timed_out is False


def test_running_a_container_goes_through_the_attach_seam(
    request_for: Callable[..., ContainerRequest],
) -> None:
    attached: list[tuple[tuple[str, ...], float | None]] = []

    def attach(argv: Sequence[str], timeout: float | None) -> ExecResult:
        attached.append((tuple(argv), timeout))
        return ok(stderr=b"from the container\n")

    docker = ScriptedDocker()
    outcome = DockerRuntime(execute=docker, attach=attach).run(request_for(timeout_s=9.0))
    assert attached == [(("docker", "start", "--attach", CID), 9.0)]
    assert "start" not in [command[0] for command in docker.commands()]
    assert outcome.stderr_tail == "from the container\n"


def test_default_attach_keeps_only_the_tail_of_stderr_and_no_stdout() -> None:
    noisy = (
        "import sys\n"
        "sys.stdout.write('o' * 3_000_000)\n"
        "sys.stderr.write('e' * 3_000_000 + 'END')\n"
        "sys.exit(7)\n"
    )
    result = subprocess_attach([sys.executable, "-c", noisy], 60.0)
    assert result.returncode == 7
    assert result.stdout == b""
    assert len(result.stderr) == STDERR_TAIL_BYTES
    assert result.stderr.endswith(b"END")


def test_default_attach_times_out_and_keeps_what_was_written() -> None:
    slow = "import sys, time\nsys.stderr.write('started\\n')\nsys.stderr.flush()\ntime.sleep(60)\n"
    with pytest.raises(ExecTimeout) as caught:
        subprocess_attach([sys.executable, "-c", slow], 1.5)
    assert caught.value.stderr == b"started\n"


def test_default_attach_reports_a_missing_binary_as_an_infrastructure_error() -> None:
    with pytest.raises(ContainerRuntimeError, match="cannot execute"):
        subprocess_attach(["/nonexistent/docker-binary"], 1.0)
