"""A Python-owned dataset exercises the real kernel and generic verifier."""

import json
import runpy
from unittest.mock import AsyncMock, patch

import pytest
from genius_bench import Reference, Verification

from evals.python import datasets, verification
from evals.python.datasets import Case
from evals.python.datasets import smoke as declarations
from evals.python.integrations.smoke import __main__ as cli
from evals.python.tests.declarations import _copy_case, _files, _reference_files
from evals.python.tests.support import ANSWER_CASES, SMOKE
from evals.python.verification import VerificationResult


def python_smoke_compiles_to_public_cases() -> None:
    definitions = declarations.cases()
    dataset = datasets.compile_dataset(cases=definitions)
    cases = datasets.list_cases(selection=dataset)
    assert tuple(case.case_id for case in cases) == SMOKE
    assert all(isinstance(case, Case) for case in cases)


def default_smoke_uses_python_owned_cases() -> None:
    definitions = declarations.cases()
    dataset = datasets.load_dataset()
    assert dataset is datasets.compile_dataset(cases=definitions)
    assert tuple(dataset.cases) == SMOKE
    assert tuple(_files(dataset.cases["clear-task"].files)) == ("receipt.py", "test_receipt.py")


def python_smoke_keeps_checks_and_references_private() -> None:
    definitions = declarations.cases()
    dataset = datasets.compile_dataset(cases=definitions)
    cases = datasets.list_cases(selection=dataset)
    code = definitions[0].task
    checks = code.checks()
    assert checks is not None
    assert checks.stdin not in json.dumps(_files(cases[0].files))
    assert _reference_files(code.reference)["receipt.py"] not in _files(cases[0].files).values()
    assert "verifier.py" not in _files(cases[0].files)


def offline_cli_validates_real_references(*, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exited:
        runpy.run_path(cli.__file__, run_name="__main__")
    assert exited.value.code == 0
    output = capsys.readouterr().out
    rows = [json.loads(line) for line in output.splitlines()]
    assert rows == [
        {
            "id": case_id,
            "verification": "unchecked" if case_id in ANSWER_CASES else "passed",
            "scores": {"correctness": True, "scope": True},
        }
        for case_id in SMOKE
    ]


def offline_cli_exits_nonzero_on_grading_failure(*, capsys: pytest.CaptureFixture[str]) -> None:
    case = _copy_case(
        declarations.cases()[2],
        reference=Reference(edits=[], completion={}),
    )
    dataset = datasets.compile_dataset(cases=(case,))
    with (
        patch.object(datasets, "load_dataset", return_value=dataset),
        pytest.raises(SystemExit) as exited,
    ):
        runpy.run_path(cli.__file__, run_name="__main__")
    assert exited.value.code == 1
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows == [
        {
            "id": "small-decision",
            "verification": "unchecked",
            "scores": {"correctness": False, "scope": True},
        }
    ]


def offline_cli_reports_harness_failure_without_success(
    *, capsys: pytest.CaptureFixture[str]
) -> None:
    result = VerificationResult(verification=Verification.HarnessError(detail="private diagnostic"))
    with (
        patch.object(verification, "validate_reference", new=AsyncMock(return_value=result)),
        pytest.raises(SystemExit) as exited,
    ):
        runpy.run_path(cli.__file__, run_name="__main__")
    assert exited.value.code == 1
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows == [
        {"id": case_id, "verification": "harness_error", "scores": {}} for case_id in SMOKE
    ]
    assert "private diagnostic" not in json.dumps(rows)
