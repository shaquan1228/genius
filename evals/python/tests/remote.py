"""Exercise typed remote sandbox operations without hosted calls."""

import asyncio
import subprocess
from collections.abc import Iterator
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

import pytest
from huggingface_hub import Sandbox, SandboxCommandResult
from inspect_ai.util import SandboxUserUnsupportedError
from inspect_ai.util._sandbox.events import SandboxEnvironmentProxy

from evals.python import execution
from evals.python.execution import Execution
from evals.python.integrations.hugging_face import sandbox as backend
from evals.python.integrations.inspect import environments
from evals.python.integrations.inspect.remote import HfSandboxEnvironment


def _result(code: int | None = 0, *, timed_out: bool = False) -> SandboxCommandResult:
    return SandboxCommandResult(exit_code=code, stdout="done", stderr="", timed_out=timed_out)


@pytest.fixture
def client() -> Mock:
    value = Mock()
    value.id = "sandbox-id"
    value.run.return_value = _result()
    return value


def _adapter() -> HfSandboxEnvironment:
    return HfSandboxEnvironment(backend.environment("sandbox-id"), backend.runtime())


@pytest.fixture(autouse=True)
def remote_commands(client: Mock) -> Iterator[Mock]:
    with (
        patch.object(Sandbox, "create", return_value=client) as create,
        patch.object(Sandbox, "connect", return_value=client),
    ):
        yield create


def lifecycle(client: Mock) -> None:
    environment = asyncio.run(HfSandboxEnvironment.sample_init("eval", None, {}))["default"]
    assert isinstance(environment, HfSandboxEnvironment)
    assert environments.environment(environment) is environment.environment
    assert environments.runtime(environment) is environment.runtime
    client.files.mkdir.assert_called_once_with("/eval")
    client.close.assert_not_called()
    asyncio.run(
        HfSandboxEnvironment.sample_cleanup(
            "eval", None, {"default": environment}, interrupted=False
        )
    )
    client.kill.assert_called_once_with()
    assert client.close.call_count == 1


@pytest.mark.parametrize("failure", ["exit", "mkdir"])
def setup_failure_kills_sandbox(failure: str, *, client: Mock) -> None:
    if failure == "exit":
        client.run.return_value = SandboxCommandResult(
            exit_code=100, stdout="", stderr="E: Failed to fetch ocaml-nox", timed_out=False
        )
    else:
        client.files.mkdir.side_effect = RuntimeError("mkdir failed")
    with pytest.raises(RuntimeError, match=r"exit 100\): E: Failed to fetch|mkdir failed"):
        asyncio.run(HfSandboxEnvironment.sample_init("eval", None, {}))
    client.kill.assert_called_once_with()
    client.close.assert_called_once_with()


@pytest.mark.parametrize(
    ("code", "expected", "success"),
    [(0, 0, True), (7, 7, False), (None, 1, False)],
    ids=["success", "nonzero-exit", "missing-exit-code"],
)
def exec_reports_remote_exit_status(
    code: int | None, *, expected: int, success: bool, client: Mock
) -> None:
    client.run.return_value = _result(code)
    completion = asyncio.run(
        _adapter().exec(
            ["python", "-V"], input="hello", cwd="workspace", env={"KEY": "value"}, timeout=3
        )
    )
    assert completion.returncode == expected
    assert completion.success is success
    assert completion.stdout == "done"
    assert client.run.call_args.kwargs == {
        "shell": False,
        "stdin": "hello",
        "cwd": "/eval/workspace",
        "env": {"KEY": "value"},
        "timeout": 3,
        "check": False,
    }
    client.close.assert_called_once_with()


@pytest.mark.parametrize("contents", [b"\x00\xff\r\n", b""])
def binary_stdin(contents: bytes, *, client: Mock, tmp_path: Path) -> None:
    def invoke(cmd: list[str], **kwargs: object) -> SandboxCommandResult:
        local_command = [
            str(tmp_path / Path(arg).name) if arg.startswith("/tmp/genius-stdin-") else arg
            for arg in cmd
        ]
        done = subprocess.run(local_command, capture_output=True, text=True, check=False)
        return SandboxCommandResult(
            exit_code=done.returncode, stdout=done.stdout, stderr=done.stderr
        )

    client.run.side_effect = invoke
    client.files.write.side_effect = lambda file, data, **_options: (
        tmp_path / Path(file).name
    ).write_bytes(data)
    client.files.delete.side_effect = lambda file: (tmp_path / Path(file).name).unlink()
    completion = asyncio.run(
        _adapter().exec(
            [
                "python3",
                "-c",
                "import sys; print(sys.stdin.buffer.read().hex()); print(sys.argv[1]); sys.exit(7)",
                "literal ; $HOME '",
            ],
            input=contents,
        )
    )
    assert completion.returncode == 7
    assert completion.stdout == contents.hex() + "\nliteral ; $HOME '\n"
    file = client.files.write.call_args.args[0]
    client.files.delete.assert_called_once_with(file)
    assert client.run.call_args.kwargs["stdin"] is None
    assert not (tmp_path / Path(file).name).exists()


@pytest.mark.parametrize("failure", ["timeout", "exception"])
def exec_failure_cleans_binary_input(failure: str, *, client: Mock) -> None:
    if failure == "timeout":
        client.run.return_value = _result(timed_out=True)
    else:
        client.run.side_effect = TimeoutError("SDK timeout")
    with pytest.raises(TimeoutError):
        asyncio.run(_adapter().exec(["sleep", "10"], input=b""))
    client.files.delete.assert_called_once_with(client.files.write.call_args.args[0])
    client.close.assert_called_once_with()


def unsupported_user_precedes_command(client: Mock) -> None:
    with pytest.raises(SandboxUserUnsupportedError):
        asyncio.run(_adapter().exec(["id"], user="nobody"))
    client.run.assert_not_called()


@pytest.mark.parametrize(
    ("contents", "expected"),
    [("line\r\n", b"line\r\n"), (b"\x00\xff", b"\x00\xff")],
    ids=["text", "binary"],
)
def file_write_sends_bytes_to_workspace(
    contents: str | bytes, *, expected: bytes, client: Mock
) -> None:
    asyncio.run(_adapter().write_file("workspace/file", contents))
    client.files.write.assert_called_once_with("/eval/workspace/file", expected)


def absolute_file_read_decodes_text(client: Mock) -> None:
    client.files.read.return_value = b"line\r\n"
    result = asyncio.run(_adapter().read_file("/eval/workspace/file"))
    assert result == "line\r\n"
    client.files.read.assert_called_once_with("/eval/workspace/file")


def relative_file_read_preserves_bytes(client: Mock) -> None:
    client.files.read.return_value = b"line\r\n"
    result = asyncio.run(_adapter().read_file("workspace/file", text=False))
    assert result == b"line\r\n"
    client.files.read.assert_called_once_with("/eval/workspace/file")


def creation_cancellation_cleans_eventual_sandbox(client: Mock) -> None:
    started, release = Event(), Event()

    def create(**_options: object) -> Mock:
        started.set()
        assert release.wait(timeout=5)
        return client

    async def cancel() -> None:
        task = asyncio.create_task(HfSandboxEnvironment.sample_init("eval", None, {}))
        assert await asyncio.to_thread(started.wait, 5)
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task

    with patch.object(Sandbox, "create", side_effect=create):
        asyncio.run(cancel())
    client.kill.assert_called_once_with()


@pytest.mark.parametrize("stdin", [None, "", b""])
def stdin_preserves_absent_text_and_binary(stdin: str | bytes | None, *, client: Mock) -> None:
    async def execute() -> None:
        await backend.environment("sandbox-id").execute(Execution(command=("cat",), input=stdin))

    asyncio.run(execute())
    assert client.files.write.called == isinstance(stdin, bytes)
    assert client.run.call_args.kwargs["stdin"] == (None if isinstance(stdin, bytes) else stdin)


@pytest.mark.parametrize("fails", [False, True])
def backend_allocation_owns_eventual_handle_after_repeated_cancellation(
    *, fails: bool, client: Mock
) -> None:
    started, release = Event(), Event()

    def create(**_options: object) -> Mock:
        started.set()
        assert release.wait(timeout=5)
        if fails:
            raise RuntimeError("creation failed")
        return client

    async def cancel() -> None:
        runtime = execution.create_runtime(provider="hf")
        task = asyncio.ensure_future(runtime.create())
        assert await asyncio.to_thread(started.wait, 5)
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task

    with patch.object(Sandbox, "create", side_effect=create):
        asyncio.run(cancel())
    assert client.kill.call_count == (not fails)


def cleanup_waits_for_eventual_kill_after_repeated_cancellation(client: Mock) -> None:
    started, release = Event(), Event()

    def kill() -> None:
        started.set()
        assert release.wait(timeout=5)

    async def cancel() -> None:
        runtime = execution.create_runtime(provider="hf")
        environment = await runtime.create()
        task = asyncio.create_task(runtime.cleanup(environment, interrupted=False))
        assert await asyncio.to_thread(started.wait, 5)
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task

    client.kill.side_effect = kill
    asyncio.run(cancel())
    client.kill.assert_called_once_with()
    assert client.close.call_count == 1


def inspect_event_wrapper_reuses_its_canonical_capabilities() -> None:
    sandbox = _adapter()
    wrapped = SandboxEnvironmentProxy(sandbox)
    assert environments.environment(wrapped) is sandbox.environment
    assert environments.runtime(wrapped) is sandbox.runtime


def persistent_runtime_reuses_client(client: Mock) -> None:
    async def exercise() -> None:
        runtime = backend.runtime()
        target = await runtime.create()
        await target.execute(Execution(command=("true",)))
        await target.write_bytes("file", b"data")
        client.files.read.return_value = b"data"
        assert await target.read_bytes("file") == b"data"
        client.close.assert_not_called()
        await runtime.cleanup(target, interrupted=False)

    with patch.object(Sandbox, "connect") as connect:
        asyncio.run(exercise())
    connect.assert_not_called()
    client.close.assert_called_once_with()


@pytest.fixture
def provision_prepared_image(remote_commands: Mock, *, monkeypatch: pytest.MonkeyPatch) -> Mock:
    monkeypatch.setenv("EVAL_SANDBOX_IMAGE", "private/prepared:fixed")
    monkeypatch.setenv("EVAL_RUN_ID", "run-123")
    monkeypatch.setenv("HF_NAMESPACE", "owner")
    return remote_commands


def prepared_sandbox_stays_open_until_destroyed(
    provision_prepared_image: Mock, *, client: Mock
) -> None:
    sandbox = backend.create()

    provision_prepared_image.assert_called_once_with(
        image="private/prepared:fixed",
        idle_timeout=900,
        namespace="owner",
        forward_hf_token=False,
        labels={"genius-run": "run-123"},
    )
    setup = client.run.call_args.args[0][2]
    assert "command -v" in setup
    assert "apt-get" not in setup
    client.close.assert_not_called()

    backend.destroy(sandbox)
    client.kill.assert_called_once_with()
    client.close.assert_called_once_with()


def failed_tool_check_destroys_prepared_sandbox_during_creation(
    provision_prepared_image: Mock, *, client: Mock
) -> None:
    client.run.return_value = SandboxCommandResult(
        exit_code=1, stdout="", stderr="missing ocaml", timed_out=False
    )
    with pytest.raises(RuntimeError, match=r"prepare eval tools.*\(exit 1\): missing ocaml"):
        backend.create()

    provision_prepared_image.assert_called_once_with(
        image="private/prepared:fixed",
        idle_timeout=900,
        namespace="owner",
        forward_hf_token=False,
        labels={"genius-run": "run-123"},
    )
    setup = client.run.call_args.args[0][2]
    assert "command -v" in setup
    assert "apt-get" not in setup
    client.kill.assert_called_once_with()
    client.close.assert_called_once_with()


def cleanup_failure_closes_client(client: Mock) -> None:
    client.kill.side_effect = RuntimeError("kill failed")

    async def exercise() -> None:
        runtime = backend.runtime()
        target = await runtime.create()
        with pytest.raises(RuntimeError, match="kill failed"):
            await runtime.cleanup(target, interrupted=False)

    asyncio.run(exercise())
    client.close.assert_called_once_with()


@pytest.mark.parametrize("cancel_operation", [False, True])
def cleanup_settles_pending_operations(*, cancel_operation: bool, client: Mock) -> None:
    started, release = Event(), Event()

    def blocked() -> bytes:
        started.set()
        assert release.wait(timeout=5)
        return b"data"

    async def exercise() -> None:
        runtime = backend.runtime()
        target = await runtime.create()
        client.files.read.side_effect = lambda _file: blocked()
        operation = asyncio.ensure_future(target.read_bytes("file"))
        assert await asyncio.to_thread(started.wait, 5)
        if cancel_operation:
            operation.cancel()
        cleanup = asyncio.create_task(runtime.cleanup(target, interrupted=True))
        await asyncio.sleep(0)
        cleanup.cancel()
        await asyncio.sleep(0)
        cleanup.cancel()
        client.kill.assert_not_called()
        release.set()
        if cancel_operation:
            with pytest.raises(asyncio.CancelledError):
                await operation
        else:
            assert await operation == b"data"
        with pytest.raises(asyncio.CancelledError):
            await cleanup

    asyncio.run(exercise())
    client.kill.assert_called_once_with()
    client.close.assert_called_once_with()


@pytest.mark.parametrize("missing", [None, "python", "ocamlfind"])
def prepared_check_requires_every_tool(missing: str | None, *, tmp_path: Path) -> None:
    for tool in ("python", "bash", "curl", "git", "ocaml", "ocamlfind", "rg"):
        if tool != missing:
            (tmp_path / tool).symlink_to("/bin/sh")
    checked = subprocess.run(
        ["/bin/sh", "-c", backend.prepared_check()],
        env={"PATH": str(tmp_path)},
        capture_output=True,
        check=False,
    )
    assert (checked.returncode == 0) == (missing is None)


@pytest.mark.parametrize("image", ["", "chosen/prepared:fixed"])
def request_image_overrides_host_environment(
    image: str, *, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EVAL_SANDBOX_IMAGE", "unrelated/environment:other")
    with patch.object(Sandbox, "create", wraps=Sandbox.create) as create:
        environment = asyncio.run(
            HfSandboxEnvironment.sample_init("eval", None, {"sandbox_image": image})
        )["default"]
        assert create.call_args.kwargs["image"] == (image or backend.IMAGE)
        asyncio.run(
            HfSandboxEnvironment.sample_cleanup(
                "eval", None, {"default": environment}, interrupted=False
            )
        )
