"""Check Inspect scoring, repeated runs, and saved logs."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from genius_bench import Verification
from inspect_ai import eval as inspect_eval
from inspect_ai.log import EvalLog, read_eval_log, read_eval_log_sample
from inspect_ai.scorer import CORRECT, INCORRECT

from evals.python.integrations.inspect.agents import AGENT_REGISTRY
from evals.python.integrations.inspect.tasks import baseline, genius
from evals.python.tests.scenarios import Mode, scripted
from evals.python.tests.scenarios import crashing as _crashing
from evals.python.tests.support import (
    ANSWER_CASES,
    FILE_CASES,
    SMOKE,
    offline_options,
    untouched,
)
from evals.python.tests.support import (
    crash_evidence as _crash_evidence,
)
from evals.python.tests.support import (
    results as _results,
)
from evals.python.verification import VerificationResult


@pytest.fixture(scope="module")
def repeated_logs(tmp_path_factory: pytest.TempPathFactory) -> list[EvalLog]:
    tmp_path = tmp_path_factory.mktemp("repeated-run")
    return inspect_eval(
        [baseline(), genius()],
        solver=scripted("pass"),
        sandbox="local",
        epochs=2,
        **offline_options(tmp_path),
    )


def complete_suite_scores_every_case_twice(repeated_logs: list[EvalLog]) -> None:
    expected = [(case, CORRECT, CORRECT) for case in SMOKE] * 2
    assert [(log.status, sorted(_results(log))) for log in repeated_logs] == [
        ("success", sorted(expected))
    ] * 2


def saved_log_retains_scores_and_model_usage(repeated_logs: list[EvalLog]) -> None:
    saved = read_eval_log(str(repeated_logs[0].location))
    assert _saved_summary(saved) == {
        "scores": {"correctness", "scope", "route"},
        "status": "success",
        "samples": len(SMOKE) * 2,
        "models": {"mockllm/model"},
    }


def saved_log_explains_the_answer_judgment(repeated_logs: list[EvalLog]) -> None:
    sample = read_eval_log_sample(str(repeated_logs[0].location), id="small-decision")
    assert sample.scores is not None
    metadata = sample.scores["evaluation"].metadata
    assert metadata is not None
    checks = metadata["assessment"]["checks"]["correctness"]["checks"]
    assert checks["choice"] == {
        "passed": True,
        "predicate": {"kind": "equals", "path": ["response", "choice"], "expected": "B"},
        "observed": "B",
    }
    assert checks["text"]["passed"] is True


def _saved_summary(log: EvalLog) -> dict[str, object]:
    assert log.results is not None
    assert log.samples is not None
    return {
        "scores": {score.name for score in log.results.scores},
        "status": log.status,
        "samples": len(log.samples),
        "models": set(log.stats.model_usage),
    }


@pytest.mark.parametrize("mode", ["extra", "committed-extra", "instructions", "tampered-checks"])
def scope_rejects_extra_committed_and_instruction_edits(*, mode: Mode, tmp_path: Path) -> None:
    logs = inspect_eval(
        [baseline(), genius()],
        solver=scripted(mode),
        sandbox="local",
        epochs=1,
        **offline_options(tmp_path),
    )
    assert [[scope for _, _, scope in _results(log)] for log in logs] == [
        [INCORRECT] * len(SMOKE)
    ] * 2


def untouched_seeded_bugs_fail(tmp_path: Path) -> None:
    log = inspect_eval(
        [baseline()],
        solver=scripted("untouched"),
        sandbox="local",
        epochs=1,
        **offline_options(tmp_path),
    )[0]
    assert _results(log) == sorted(
        [
            *((case, untouched(case), CORRECT) for case in FILE_CASES),
            *((case, CORRECT, CORRECT) for case in ANSWER_CASES),
        ]
    )


def invalid_answers_fail(tmp_path: Path) -> None:
    log = inspect_eval(
        [baseline()],
        solver=scripted("bad-answer"),
        sandbox="local",
        epochs=1,
        **offline_options(tmp_path),
    )[0]
    assert {case: correct for case, correct, _ in _results(log)} == {
        **dict.fromkeys(FILE_CASES, CORRECT),
        **dict.fromkeys(ANSWER_CASES, INCORRECT),
    }


def tampered_visible_checks_cannot_pass_seeded_bugs(tmp_path: Path) -> None:
    log = inspect_eval(
        [baseline()],
        solver=scripted("tampered-checks"),
        sandbox="local",
        epochs=1,
        **offline_options(tmp_path),
    )[0]
    coding = {case: correct for case, correct, _ in _results(log)}
    assert coding["clear-task"] == INCORRECT
    assert coding["known-preflight"] == INCORRECT


def early_exit_cannot_skip_heldout_assertions(tmp_path: Path) -> None:
    log = inspect_eval(
        [baseline()],
        solver=scripted("early-exit"),
        sandbox="local",
        epochs=1,
        **offline_options(tmp_path),
    )[0]
    scores = {case: (correct, scope) for case, correct, scope in _results(log)}
    assert scores["clear-task"] == (INCORRECT, CORRECT)
    assert scores["known-preflight"] == (INCORRECT, CORRECT)


def crashed_agent_is_scored_on_its_workspace(
    *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    message = "Error executing codex cli agent 1: tool 'apply_patch' was not in request.tools"
    factory = Mock(return_value=_crashing(message=message))
    monkeypatch.setitem(
        AGENT_REGISTRY, "codex", replace(AGENT_REGISTRY["codex"], factory=lambda: factory)
    )
    log = inspect_eval(
        [baseline(agent="codex")], sandbox="local", epochs=1, **offline_options(tmp_path)
    )[0]
    assert log.status == "success"
    assert _results(log) == sorted(
        [
            *((case, untouched(case), CORRECT) for case in FILE_CASES),
            *((case, INCORRECT, CORRECT) for case in ANSWER_CASES),
        ]
    )
    crash = f"Agent process crashed: {message}"
    assert {str(sample.id): _crash_evidence(sample) for sample in log.samples or []} == {
        **{
            case: (crash, message, "passed" if untouched(case) == CORRECT else "failed")
            for case in FILE_CASES
        },
        **dict.fromkeys(ANSWER_CASES, (crash, message, "unchecked")),
    }


def verifier_infrastructure_failure_is_sample_error(tmp_path: Path) -> None:
    with patch(
        "evals.python.verification.verify",
        return_value=VerificationResult(
            verification=Verification.HarnessError(detail="grader failed to import")
        ),
    ):
        log = inspect_eval(
            [baseline()],
            solver=scripted("pass"),
            sandbox="local",
            epochs=1,
            **offline_options(tmp_path),
        )[0]
    assert log.status == "error"
    assert log.error is not None
    assert "grader failed to import" in log.error.message


def extended_native_contract_drives_fresh_inspect_registration() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            """
from unittest.mock import patch
import genius_bench
from genius_bench import Assessment, Predicate, Value
with patch.object(genius_bench, "REQUIRED_SCORES", ("correctness", "scope", "extension")):
    from evals.python.integrations.inspect import completeness, scoring
    from inspect_ai.scorer._scorer import scorer_metrics
    from inspect_ai.scorer import CORRECT, INCORRECT
    metrics = scorer_metrics(scoring.evaluation())
    assert isinstance(metrics, dict)
    assert tuple(metrics) == genius_bench.REQUIRED_SCORES
    assert all(len(items) == 2 for items in metrics.values())
    assert not completeness.complete_value({"correctness": CORRECT, "scope": INCORRECT})
    encoded = {"correctness": CORRECT, "scope": INCORRECT, "extension": CORRECT}
    assert completeness.complete_value(encoded)
    yes = Predicate.All(checks=[])
    no = Predicate.Present(path=["absent"])
    predicate = Predicate.All(checks=[("correctness", yes), ("scope", no), ("extension", yes)])
    assessment = Assessment(predicate=predicate, observation=None)
    assert scoring.score_values(assessment.scores()) == encoded
""",
        ],
        capture_output=True,
        text=True,
        check=False,
        cwd=Path(__file__).resolve().parents[3],
    )
    assert result.returncode == 0, result.stdout + result.stderr
