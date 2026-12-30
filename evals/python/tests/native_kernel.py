"""Exercise native types and real kernel policy through the installed package."""

from operator import itemgetter

import pytest
from genius_bench import (
    REQUIRED_SCORES,
    Case,
    Criterion,
    Instruction,
    Outcome,
    Reference,
    Rubric,
    SourceFile,
    Task,
    Value,
    Verification,
    Verifier,
)
from pydantic import JsonValue

from evals.python.tests.declarations import _files


def _outcome(
    *, changed_files: list[str], verification: Verification, response: JsonValue = None
) -> Outcome:
    return Outcome(
        changed_files=changed_files,
        verification=verification,
        response=response,
        facts=[],
    )


def _answer_task() -> Task:
    expected: JsonValue = {"choice": "B"}
    return Task(
        id="native-answer",
        fixture=[SourceFile(path="context.txt", contents="Public context")],
        instruction=Instruction(prompt="Choose B"),
        criterion=Criterion.Answer(rubric=Rubric(expected=[("choice", "B")], text_rule=None)),
        allowed_files=[],
        reference=Reference(edits=[], completion=expected),
    )


def answer_task_uses_native_kernel_types() -> None:
    task = _answer_task()
    assert isinstance(task, Task)
    assert isinstance(task.reference.completion, Value)
    assert isinstance(task.project(), Case)


def answer_projection_exposes_only_public_files() -> None:
    task = _answer_task()
    public = task.project()
    assert public.case_id == "native-answer"
    assert not hasattr(public, "reference")
    assert task.checks() is None
    assert list(_files(public.files).items()) == [("context.txt", "Public context")]


@pytest.mark.parametrize(
    ("response", "correct"),
    [({"choice": "B"}, True), (None, False)],
    ids=["matching-answer", "silent"],
)
def answer_grading_scores_response(response: JsonValue, *, correct: bool) -> None:
    outcome = _outcome(changed_files=[], verification=Verification.Unchecked(), response=response)
    scores = _answer_task().grade(outcome=outcome)
    assert tuple(map(itemgetter(0), scores)) == REQUIRED_SCORES
    assert dict(scores) == {"correctness": correct, "scope": True}


@pytest.fixture
def code_task() -> Task:
    checks = Verifier(
        inputs=["solution.py"],
        files=[SourceFile(path="verify.py", contents="private check")],
        tools=[],
        command=["python3", "verify.py"],
        stdin="private input",
        timeout_seconds=5,
    )
    return Task(
        id="native-code",
        fixture=[SourceFile(path="solution.py", contents="pass")],
        instruction=Instruction(prompt="Fix solution.py"),
        criterion=Criterion.Code(verifier=checks),
        allowed_files=["solution.py"],
        reference=Reference(
            edits=[SourceFile(path="solution.py", contents="fixed")],
            completion=None,
        ),
    )


def code_projection_keeps_the_verifier_private(code_task: Task) -> None:
    assert code_task.checks() is not None
    assert [file.path for file in code_task.project().files] == ["solution.py"]


@pytest.mark.parametrize(
    ("changed", "status", "correctness", "scope"),
    [
        ("solution.py", Verification.Passed(), True, True),
        ("solution.py", Verification.Failed(), False, True),
        ("other.py", Verification.Passed(), True, False),
    ],
    ids=["verified", "failed-verification", "outside-scope"],
)
def code_grading_scores_verification_and_scope(
    changed: str, *, status: Verification, correctness: bool, scope: bool, code_task: Task
) -> None:
    outcome = _outcome(changed_files=[changed], verification=status)
    scores = code_task.grade(outcome=outcome)
    assert tuple(map(itemgetter(0), scores)) == REQUIRED_SCORES
    assert dict(scores) == {"correctness": correctness, "scope": scope}
