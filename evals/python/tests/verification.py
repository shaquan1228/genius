"""Public verification transformations preserve lifecycle and canonical evidence."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import assert_type, cast
from unittest.mock import AsyncMock, patch

import pytest
from inspect_ai.util import ExecResult
from inspect_ai.util._sandbox.docker.docker import DockerSandboxEnvironment
from inspect_ai.util._sandbox.docker.util import ComposeProject
from inspect_ai.util._sandbox.local import LocalSandboxEnvironment
from kernel import Criterion, Instruction, Reference, SourceFile, Task, Verification, Verifier
from kernel import (
    ValidationError as DomainValidationError,
)

from evals.python import datasets, verification
from evals.python.execution import Completion as ProcessCompletion
from evals.python.execution import Environment, Execution, Runtime
from evals.python.integrations.inspect.environments import environment, runtime
from evals.python.tests.declarations import _copy_case, _declaration
from evals.python.tests.projections import verifier
from evals.python.verification import VerificationResult

DRIVER = """import json, os, subprocess, sys
result = subprocess.run([sys.executable, 'solution.py'], capture_output=True, text=True)
print(json.dumps({'marker': os.environ['GENIUS_VERIFIER_MARKER'],
 'status': 'passed' if result.stdout.strip() == sys.stdin.read().strip() else 'failed',
 'detail': result.stderr, 'metadata': {'raw': result.stdout}}))
"""


@pytest.fixture
def fixed_marker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verification, "token_hex", lambda *args: "secret")


def _checks(**updates: object) -> Verifier:
    values = {
        "inputs": ("solution.py",),
        "files": [SourceFile(path="grader.py", contents=DRIVER)],
        "tools": [SourceFile(path="visible.py", contents="raise Exception()")],
        "command": ("python3", "grader.py"),
        "stdin": "42",
        "timeout_seconds": 30,
        **updates,
    }
    constructor = cast(Callable[..., Verifier], Verifier)
    return constructor(**values)


def _reference_task(*, edits: list[SourceFile]) -> Task:
    return Task(
        id="reference",
        fixture=[SourceFile(path="solution.py", contents="")],
        instruction=Instruction(prompt="Print 42"),
        criterion=Criterion.Code(verifier=_checks()),
        allowed_files=["solution.py"],
        reference=Reference(edits=edits, completion=None),
    )


def _output(*, stdout: str = "", code: int = 0) -> ProcessCompletion:
    return ProcessCompletion(returncode=code, stdout=stdout)


def _envelope(**updates: object) -> str:
    return json.dumps({"marker": "secret", "status": "passed", "detail": "", **updates})


def _agent_port() -> Environment:
    return Environment(
        execute=AsyncMock(return_value=_output()),
        read_bytes=AsyncMock(return_value=b"print(42)"),
        write_bytes=AsyncMock(),
    )


def _grader_port(*, stdout: str | None = None, code: int = 0) -> Environment:
    result = _agent_port()
    cast(AsyncMock, result.execute).side_effect = [
        _output(),
        _output(stdout=_envelope() if stdout is None else stdout, code=code),
    ]
    return result


def _runtime_port(grader: Environment) -> Runtime:
    return Runtime(create=AsyncMock(return_value=grader), cleanup=AsyncMock())


@pytest.mark.parametrize("source", ["print(42)", "print(0)"])
def python_inputs_execute_in_fresh_workspace(source: str) -> None:

    async def execute() -> None:
        agent = LocalSandboxEnvironment()
        directory = Path(agent.directory.name)
        try:
            await agent.exec(["mkdir", "workspace"])
            await agent.write_file("workspace/solution.py", source)
            await agent.write_file("workspace/grader.py", "raise Exception('tampered')")
            result = assert_type(
                await verification.verify(
                    _checks(), agent=environment(agent), runtime=runtime(agent)
                ),
                VerificationResult,
            )
            assert isinstance(
                result.verification,
                Verification.Passed if source == "print(42)" else Verification.Failed,
            )
            assert result.metadata == {"raw": "42\n" if source == "print(42)" else "0\n"}
            assert (directory / "workspace/grader.py").read_text().endswith("tampered')")
        finally:
            await LocalSandboxEnvironment.sample_cleanup(
                "test", None, {"default": agent}, interrupted=False
            )
        assert not directory.exists()

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
@pytest.mark.parametrize(
    ("stdout", "code"),
    [
        ("", 0),
        ("not json", 0),
        (_envelope(marker="forged"), 0),
        (_envelope(), 1),
        (_envelope(status="unchecked"), 0),
        (_envelope(status="unknown"), 0),
        (_envelope(detail=True), 0),
        (_envelope(metadata=[]), 0),
        (_envelope(marker="forged", metadata={"untrusted": True}), 0),
    ],
)
def invalid_completion_discards_metadata(*, stdout: str, code: int) -> None:
    async def execute() -> None:
        result = await verification.verify(
            _checks(),
            agent=_agent_port(),
            runtime=_runtime_port(_grader_port(stdout=stdout, code=code)),
        )
        assert isinstance(result.verification, Verification.HarnessError)
        assert result.metadata == {}

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
def valid_completion_allows_prior_stdout_and_freezes_nested_metadata() -> None:
    async def execute() -> None:
        result = await verification.verify(
            _checks(),
            agent=_agent_port(),
            runtime=_runtime_port(
                _grader_port(
                    stdout="candidate output\n"
                    + _envelope(metadata={"nested": {"items": [True, None, 4.2]}})
                )
            ),
        )
        assert isinstance(result.verification, Verification.Passed)
        assert result.metadata == {"nested": {"items": (True, None, 4.2)}}
        with pytest.raises(TypeError):
            result.metadata["nested"]["items"] = ()  # type: ignore[index]
        with pytest.raises(FrozenInstanceError):
            result.verification = Verification.Failed()  # type: ignore[misc]

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
@pytest.mark.parametrize("missing", ["inspection", "read"])
def missing_candidate_is_invalid_before_allocation(missing: str) -> None:
    async def execute() -> None:
        agent = _agent_port()
        if missing == "inspection":
            cast(AsyncMock, agent.execute).return_value = _output(code=1)
        else:
            cast(AsyncMock, agent.read_bytes).side_effect = FileNotFoundError("solution.py")
        ports = _runtime_port(_grader_port())
        result = await verification.verify(_checks(), agent=agent, runtime=ports)
        assert isinstance(result.verification, Verification.InvalidSubmission)
        cast(AsyncMock, ports.create).assert_not_awaited()
        cast(AsyncMock, ports.cleanup).assert_not_awaited()
        if missing == "inspection":
            cast(AsyncMock, agent.read_bytes).assert_not_awaited()

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
@pytest.mark.parametrize("stage", ["inspection", "read", "provision", "mkdir", "transfer"])
@pytest.mark.parametrize("error", [TimeoutError("slow"), RuntimeError("server")])
def infrastructure_failures_are_harness_errors(*, stage: str, error: Exception) -> None:
    async def execute() -> None:
        agent, grader = _agent_port(), _grader_port()
        ports = _runtime_port(grader)
        effects = {
            "inspection": agent.execute,
            "read": agent.read_bytes,
            "provision": ports.create,
            "mkdir": grader.execute,
            "transfer": grader.write_bytes,
        }
        cast(AsyncMock, effects[stage]).side_effect = error
        result = await verification.verify(_checks(), agent=agent, runtime=ports)
        assert isinstance(result.verification, Verification.HarnessError)
        assert result.metadata == {}
        assert cast(AsyncMock, ports.cleanup).await_count == (stage in {"mkdir", "transfer"})

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
def workspace_creation_failure_is_reported_and_cleaned() -> None:
    async def execute() -> None:
        grader = _grader_port()
        cast(AsyncMock, grader.execute).side_effect = [_output(code=1)]
        ports = _runtime_port(grader)
        result = await verification.verify(_checks(), agent=_agent_port(), runtime=ports)
        assert isinstance(result.verification, Verification.HarnessError)
        assert "create verifier workspace" in result.detail
        cast(AsyncMock, ports.cleanup).assert_awaited_once_with(grader, interrupted=False)

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
def only_verifier_execution_deadline_is_timed_out() -> None:
    async def execute() -> None:
        grader = _grader_port()
        cast(AsyncMock, grader.execute).side_effect = [_output(), TimeoutError("command deadline")]
        ports = _runtime_port(grader)
        result = await verification.verify(_checks(), agent=_agent_port(), runtime=ports)
        assert isinstance(result.verification, Verification.TimedOut)
        assert result.detail == "command deadline"
        cast(AsyncMock, ports.cleanup).assert_awaited_once_with(grader, interrupted=False)

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
def same_environment_is_rejected_without_destroying_candidate() -> None:
    async def execute() -> None:
        agent = _agent_port()
        ports = _runtime_port(agent)
        result = await verification.verify(_checks(), agent=agent, runtime=ports)
        assert isinstance(result.verification, Verification.HarnessError)
        cast(AsyncMock, ports.cleanup).assert_not_awaited()

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
def cancellation_cleans_created_environment() -> None:
    async def execute() -> None:
        grader = _grader_port()
        cast(AsyncMock, grader.execute).side_effect = asyncio.CancelledError()
        ports = _runtime_port(grader)
        with pytest.raises(asyncio.CancelledError):
            await verification.verify(_checks(), agent=_agent_port(), runtime=ports)
        cast(AsyncMock, ports.cleanup).assert_awaited_once_with(grader, interrupted=True)

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
@pytest.mark.parametrize("fails", [False, True])
def cancelled_allocation_waits_for_eventual_environment(*, fails: bool) -> None:
    async def execute() -> None:
        started, release = asyncio.Event(), asyncio.Event()
        grader = _grader_port()

        async def create() -> Environment:
            started.set()
            await release.wait()
            if fails:
                raise RuntimeError("allocation failed")
            return grader

        ports = Runtime(create=create, cleanup=AsyncMock())
        pending = asyncio.create_task(
            verification.verify(_checks(), agent=_agent_port(), runtime=ports)
        )
        await started.wait()
        pending.cancel()
        await asyncio.sleep(0)
        pending.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await pending
        assert cast(AsyncMock, ports.cleanup).await_count == (not fails)
        if not fails:
            cast(AsyncMock, ports.cleanup).assert_awaited_once_with(grader, interrupted=True)

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
def cleanup_finishes_after_repeated_cancellation() -> None:
    async def execute() -> None:
        started, release, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def cleanup(target: Environment, *, interrupted: bool) -> None:
            started.set()
            await release.wait()
            finished.set()

        ports = Runtime(create=AsyncMock(return_value=_grader_port()), cleanup=cleanup)
        pending = asyncio.create_task(
            verification.verify(_checks(), agent=_agent_port(), runtime=ports)
        )
        await started.wait()
        pending.cancel()
        await asyncio.sleep(0)
        pending.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await pending
        assert finished.is_set()

    asyncio.run(execute())


@pytest.mark.parametrize(
    "updates",
    [
        {"inputs": ("../bad.py",)},
        {"inputs": ("/bad.py",)},
        {"command": ("",)},
        {"timeout_seconds": 0},
    ],
)
def invalid_executable_contract_is_rejected(updates: dict[str, object]) -> None:
    case = _declaration()
    with pytest.raises(DomainValidationError):
        datasets.compile_dataset(
            cases=(
                _copy_case(
                    case,
                    fixture=[SourceFile(path="solution.py", contents="print(42)")],
                    criterion=Criterion.Code(verifier=_checks(**updates)),
                    allowed_files=("solution.py",),
                    reference=Reference(edits=[], completion=None),
                ),
            )
        )


def private_artifacts_are_excluded_from_public_files() -> None:
    for case in datasets.list_cases():
        executable = verifier(case.case_id)
        if isinstance(executable, Verifier):
            assert (
                not {artifact.path: artifact.contents for artifact in executable.files}.keys()
                & {artifact.path: artifact.contents for artifact in case.files}.keys()
            )


def public_answer_only_verification_never_allocates() -> None:

    async def execute() -> None:
        ports = _runtime_port(_grader_port())
        result = await verification.verify(None, agent=_agent_port(), runtime=ports)
        assert isinstance(result.verification, Verification.Unchecked)
        assert result.metadata == {}
        cast(AsyncMock, ports.create).assert_not_awaited()

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
@pytest.mark.parametrize("code", [0, 1, 2])
def candidate_inspection_classifies_missing_and_infrastructure(code: int) -> None:
    async def execute() -> None:
        sandbox = AsyncMock(spec=LocalSandboxEnvironment)
        sandbox.exec.return_value = ExecResult(
            returncode=code, success=code == 0, stdout="", stderr="server"
        )
        sandbox.read_file.return_value = b"print(42)"
        result = await verification.verify(
            _checks(), agent=environment(sandbox), runtime=_runtime_port(_grader_port())
        )
        assert (
            result.verification.status
            == {
                0: "passed",
                1: "invalid_submission",
                2: "harness_error",
            }[code]
        )
        if code == 2:
            assert "inspect candidate" in result.detail

    asyncio.run(execute())


def execution_environment_is_immutable_snapshot() -> None:
    values = {"marker": "original"}
    request = Execution(command=("python3",), env=values)
    values["marker"] = "changed"
    assert request.env == {"marker": "original"}


def reference_uses_default_local_adapter_and_real_grader() -> None:
    async def execute() -> VerificationResult:
        return assert_type(
            await verification.validate_reference(
                datasets.load_dataset(selection="smoke").records["clear-task"].task
            ),
            VerificationResult,
        )

    result = asyncio.run(execute())
    assert isinstance(result.verification, Verification.Passed), result.detail


def reference_verifies_edited_and_unchanged_inputs() -> None:
    task = Task(
        id="reference-with-fixture",
        fixture=[
            SourceFile(path="solution.py", contents="print(0)"),
            SourceFile(path="answer.txt", contents="42"),
            SourceFile(path="notes.txt", contents="Unrelated fixture data"),
        ],
        instruction=Instruction(prompt="Print the answer from answer.txt"),
        criterion=Criterion.Code(verifier=_checks(inputs=("solution.py", "answer.txt"))),
        allowed_files=["solution.py"],
        reference=Reference(
            edits=[
                SourceFile(
                    path="solution.py",
                    contents=(
                        "from pathlib import Path\n"
                        "assert not Path('notes.txt').exists()\n"
                        "print(Path('answer.txt').read_text())\n"
                    ),
                ),
            ],
            completion=None,
        ),
    )

    result = asyncio.run(verification.validate_reference(task))

    assert isinstance(result.verification, Verification.Passed), result.detail
    assert dict(task.grade_reference(verification=result.verification)) == {
        "correctness": True,
        "scope": True,
    }


def answer_only_reference_never_allocates() -> None:
    ports = _runtime_port(_grader_port())
    result = asyncio.run(
        verification.validate_reference(
            datasets.load_dataset(selection="smoke").records["small-decision"].task, runtime=ports
        )
    )
    assert isinstance(result.verification, Verification.Unchecked)
    cast(AsyncMock, ports.create).assert_not_awaited()


def reference_uses_one_grader_and_cleans_up() -> None:
    async def execute() -> None:
        grader = _grader_port()
        ports = _runtime_port(grader)
        task = _reference_task(edits=[SourceFile(path="solution.py", contents="print(42)")])
        with patch("evals.python.verification.token_hex", return_value="secret"):
            result = await verification.validate_reference(task, runtime=ports)
        assert isinstance(result.verification, Verification.Passed)
        cast(AsyncMock, ports.create).assert_awaited_once_with()
        cast(AsyncMock, grader.read_bytes).assert_not_awaited()
        cast(AsyncMock, grader.write_bytes).assert_any_await("workspace/solution.py", b"print(42)")
        cast(AsyncMock, ports.cleanup).assert_awaited_once_with(grader, interrupted=False)

    asyncio.run(execute())


@pytest.mark.parametrize("stage", ["allocation", "mkdir", "transfer", "cancel"])
def reference_setup_failures_preserve_lifecycle(stage: str) -> None:
    async def execute() -> None:
        agent = _agent_port()
        ports = _runtime_port(agent)
        effects = {
            "allocation": ports.create,
            "mkdir": agent.execute,
            "transfer": agent.write_bytes,
            "cancel": agent.write_bytes,
        }
        error = asyncio.CancelledError() if stage == "cancel" else TimeoutError("setup")
        cast(AsyncMock, effects[stage]).side_effect = error
        task = _reference_task(edits=[SourceFile(path="solution.py", contents="")])
        if stage == "cancel":
            with pytest.raises(asyncio.CancelledError):
                await verification.validate_reference(task, runtime=ports)
        else:
            result = await verification.validate_reference(task, runtime=ports)
            assert isinstance(result.verification, Verification.HarnessError)
        assert cast(AsyncMock, ports.cleanup).await_count == (stage != "allocation")
        if stage != "allocation":
            cast(AsyncMock, ports.cleanup).assert_awaited_once_with(
                agent, interrupted=stage == "cancel"
            )

    asyncio.run(execute())


def reference_nonzero_mkdir_is_harness_error() -> None:
    async def execute() -> None:
        agent = _agent_port()
        cast(AsyncMock, agent.execute).return_value = _output(code=1)
        result = await verification.validate_reference(
            _reference_task(edits=[]), runtime=_runtime_port(agent)
        )
        assert isinstance(result.verification, Verification.HarnessError)
        assert "create verifier workspace" in result.detail

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
@pytest.mark.parametrize("cancelled", [False, True])
def cleanup_failure_preserves_cancellation(*, cancelled: bool) -> None:
    async def execute() -> None:
        grader = _grader_port()
        if cancelled:
            cast(AsyncMock, grader.execute).side_effect = asyncio.CancelledError()
        ports = _runtime_port(grader)
        cast(AsyncMock, ports.cleanup).side_effect = RuntimeError("cleanup failed")
        if cancelled:
            with pytest.raises(asyncio.CancelledError):
                await verification.verify(_checks(), agent=_agent_port(), runtime=ports)
        else:
            result = await verification.verify(_checks(), agent=_agent_port(), runtime=ports)
            assert isinstance(result.verification, Verification.HarnessError)
            assert result.detail == "cleanup failed"

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
def cancelled_cleanup_failure_still_propagates_cancellation() -> None:
    async def execute() -> None:
        started, release = asyncio.Event(), asyncio.Event()

        async def cleanup(target: Environment, *, interrupted: bool) -> None:
            started.set()
            await release.wait()
            raise RuntimeError("cleanup failed")

        ports = Runtime(create=AsyncMock(return_value=_grader_port()), cleanup=cleanup)
        pending = asyncio.create_task(
            verification.verify(_checks(), agent=_agent_port(), runtime=ports)
        )
        await started.wait()
        pending.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await pending

    asyncio.run(execute())


@pytest.mark.usefixtures("fixed_marker")
def cancelled_allocation_never_cleans_candidate() -> None:
    async def execute() -> None:
        started, release = asyncio.Event(), asyncio.Event()
        agent = _agent_port()

        async def create() -> Environment:
            started.set()
            await release.wait()
            return agent

        ports = Runtime(create=create, cleanup=AsyncMock())
        pending = asyncio.create_task(verification.verify(_checks(), agent=agent, runtime=ports))
        await started.wait()
        pending.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await pending
        cast(AsyncMock, ports.cleanup).assert_not_awaited()

    asyncio.run(execute())


def docker_grader_retains_candidate_configuration() -> None:
    async def execute() -> None:
        project = ComposeProject("candidate", "/restricted/compose.yaml", None, None, None)
        candidate = DockerSandboxEnvironment("default", project, "/home/evaluator")
        ports = runtime(candidate)
        allocated = {"default": candidate}
        with (
            patch.object(DockerSandboxEnvironment, "sample_init", return_value=allocated) as create,
            patch.object(DockerSandboxEnvironment, "sample_cleanup") as cleanup,
        ):
            grader = await ports.create()
            await ports.cleanup(grader, interrupted=True)
        create.assert_awaited_once_with("genius-verification", project.config, {})
        cleanup.assert_awaited_once_with(
            "genius-verification", project.config, allocated, interrupted=True
        )

    asyncio.run(execute())
