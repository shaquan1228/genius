"""Execute Python smoke fixtures and reject seeds, partial fixes, and invalid code."""

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest
from inspect_ai.util._sandbox.local import LocalSandboxEnvironment
from kernel import Verifier

from evals.python import datasets, verification
from evals.python.integrations.inspect.environments import environment, runtime

CASES = {case.case_id: case for case in datasets.list_cases()}


def _snapshot(directory: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in directory.iterdir()}


def _seed(case_id: str, *, directory: Path) -> None:
    for artifact in CASES[case_id].files:
        (directory / artifact.path).write_text(artifact.contents)


def _stage(directory: Path, *, candidate: LocalSandboxEnvironment) -> None:
    for path in directory.iterdir():
        asyncio.run(candidate.write_file(f"workspace/{path.name}", path.read_bytes()))


@pytest.mark.parametrize("case_id", ["clear-task", "known-preflight"])
def seeded_bug_fails_verification(
    case_id: str, *, candidate: LocalSandboxEnvironment, tmp_path: Path
) -> None:
    _seed(case_id, directory=tmp_path)
    _stage(tmp_path, candidate=candidate)
    checks = datasets.load_dataset().records[case_id].task.checks()
    assert isinstance(checks, Verifier)
    result = asyncio.run(
        verification.verify(checks, agent=environment(candidate), runtime=runtime(candidate))
    )
    assert result.verification.status == "failed"


@pytest.mark.parametrize("case_id", ["clear-task", "known-preflight"])
def reference_passes_without_modifying_candidate_files(
    case_id: str, *, candidate: LocalSandboxEnvironment, tmp_path: Path
) -> None:
    _seed(case_id, directory=tmp_path)
    task = datasets.load_dataset().records[case_id].task
    for edit in task.reference.edits:
        (tmp_path / edit.path).write_text(edit.contents)
    before = _snapshot(tmp_path)
    _stage(tmp_path, candidate=candidate)
    checks = task.checks()
    assert isinstance(checks, Verifier)
    result = asyncio.run(
        verification.verify(checks, agent=environment(candidate), runtime=runtime(candidate))
    )
    assert result.verification.status == "passed"
    staged = _snapshot(Path(candidate.directory.name) / "workspace")
    assert staged == _snapshot(tmp_path) == before


@pytest.mark.parametrize("term", ["price", "price * max(quantity, 1)"])
def receipt_partial_fixes_fail(
    *, term: str, tmp_path: Path, candidate: LocalSandboxEnvironment
) -> None:
    _seed("clear-task", directory=tmp_path)
    (tmp_path / "receipt.py").write_text(
        f"def total(items):\n    return sum({term} for price, quantity in items)\n"
    )
    _stage(tmp_path, candidate=candidate)
    checks = datasets.load_dataset().records["clear-task"].task.checks()
    assert isinstance(checks, Verifier)
    result = asyncio.run(
        verification.verify(checks, agent=environment(candidate), runtime=runtime(candidate))
    )
    assert result.verification.status == "failed"


@pytest.mark.parametrize(
    ("settings", "status"),
    [
        ((30, 30, "value", True), "passed"),
        ((15, 30, "value", True), "failed"),
        ((30, 15, "value", True), "failed"),
        ((30, 30, "30", True), "failed"),
        ((30, 30, "value", False), "failed"),
    ],
)
def preflight_defaults_overrides_and_validation(
    *,
    settings: tuple[int, int, str, bool],
    status: str,
    candidate: LocalSandboxEnvironment,
    tmp_path: Path,
) -> None:
    config, client, override, rejection = settings
    _seed("known-preflight", directory=tmp_path)
    (tmp_path / "config.py").write_text(f"timeout_seconds = {config}\n")
    task = datasets.load_dataset().records["known-preflight"].task
    reference_files = {edit.path: edit.contents for edit in task.reference.edits}
    source = (
        reference_files["client.py"]
        .replace("= 30", f"= {client}")
        .replace("    return value\n", f"    return {override}\n")
    )
    if not rejection:
        source = source.replace(
            '    if value <= 0:\n        raise ValueError("timeout must be positive")\n', ""
        )
    (tmp_path / "client.py").write_text(source)
    _stage(tmp_path, candidate=candidate)
    checks = task.checks()
    assert isinstance(checks, Verifier)
    result = asyncio.run(
        verification.verify(checks, agent=environment(candidate), runtime=runtime(candidate))
    )
    assert result.verification.status == status


@pytest.mark.parametrize(
    ("source", "status"),
    [
        ("def total(:", "invalid_submission"),
        ('def total(items):\n    raise RuntimeError("broken")\n', "failed"),
        ("import os\nos._exit(0)\ndef total(items): return 0\n", "failed"),
    ],
)
def compile_and_runtime_errors_fail(
    *, source: str, status: str, candidate: LocalSandboxEnvironment, tmp_path: Path
) -> None:
    _seed("clear-task", directory=tmp_path)
    (tmp_path / "receipt.py").write_text(source)
    _stage(tmp_path, candidate=candidate)
    checks = datasets.load_dataset().records["clear-task"].task.checks()
    assert isinstance(checks, Verifier)
    result = asyncio.run(
        verification.verify(checks, agent=environment(candidate), runtime=runtime(candidate))
    )
    assert result.verification.status == status


@pytest.mark.parametrize(
    ("case_id", "script"),
    [
        ("clear-task", "test_receipt.py"),
        ("known-preflight", "test_client.py"),
    ],
)
def visible_check_command_leaves_no_build_files(
    *,
    case_id: str,
    script: str,
    tmp_path: Path,
) -> None:
    _seed(case_id, directory=tmp_path)
    before = _snapshot(tmp_path)
    result = subprocess.run(
        [sys.executable, "-I", "-B", script],
        check=False,
        cwd=tmp_path,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert _snapshot(tmp_path) == before
