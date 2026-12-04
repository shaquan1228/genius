"""Direct public commands validate inputs and own adapter composition."""

import asyncio
import runpy
import sys
from typing import Literal, assert_type
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from evals.python import EVALS_ROOT, evaluation, execution, verification
from evals.python.evaluation import EvaluationSettings
from evals.python.execution import Runtime


def runner_entrypoint_rejects_invalid_deliveries_before_evaluation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EVAL_MODEL", "openai/test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("EVAL_DELIVERIES", '["typo"]')
    monkeypatch.setattr(sys, "argv", ["job"])
    with (
        patch.object(evaluation, "evaluate") as evaluate,
        pytest.raises(ValidationError, match="deliveries"),
    ):
        runpy.run_path(
            str(EVALS_ROOT / "python/integrations/hugging_face/job.py"), run_name="__main__"
        )
    evaluate.assert_not_called()


def verify_requires_agent_and_runtime_capabilities() -> None:
    with pytest.raises(ValidationError) as refusal:
        asyncio.run(verification.verify(checks=None, agent=object(), runtime=object()))  # type: ignore[arg-type]
    assert [error["loc"] for error in refusal.value.errors()] == [("agent",), ("runtime",)]


def validate_reference_requires_task_and_runtime_capabilities() -> None:
    with pytest.raises(ValidationError) as refusal:
        asyncio.run(verification.validate_reference(task=object(), runtime=object()))  # type: ignore[arg-type]
    assert [error["loc"] for error in refusal.value.errors()] == [("task",), ("runtime",)]


@pytest.mark.parametrize(
    "settings",
    [object(), {"model": "openai/test"}],
    ids=["unrelated-object", "unvalidated-mapping"],
)
def evaluate_requires_validated_settings(settings: object) -> None:
    with pytest.raises(ValidationError, match="EvaluationSettings"):
        asyncio.run(evaluation.evaluate(settings=settings))  # type: ignore[arg-type]


def public_evaluation_preserves_validated_settings_at_the_sdk_edge() -> None:
    settings = EvaluationSettings(model="openai/test", sample_ids=("clear-task",))
    with patch(
        "evals.python.integrations.inspect.evaluation.evaluate_async",
        new_callable=AsyncMock,
        return_value=3,
    ) as evaluate:
        result = assert_type(asyncio.run(evaluation.evaluate(settings)), int)

    assert result == 3
    evaluate.assert_awaited_once_with(settings)
    (invocation,) = evaluate.await_args_list
    assert invocation.args[0] is settings
    assert settings.model == "openai/test"
    assert settings.sample_ids == ("clear-task",)


def validated_settings_refuse_model_reassignment() -> None:
    settings = EvaluationSettings(model="openai/test", sample_ids=("clear-task",))
    with pytest.raises(ValidationError, match="frozen_instance"):
        settings.model = "changed"


@pytest.mark.parametrize(
    ("arguments", "field"),
    [
        pytest.param({"limit": 0}, "limit", id="zero-limit"),
        pytest.param({"sample_ids": ()}, "sample_ids", id="empty-sample-ids"),
        pytest.param({"deliveries": ("files", "files")}, "deliveries", id="duplicate-deliveries"),
    ],
)
def invalid_settings_block_sdk_execution(arguments: dict[str, object], *, field: str) -> None:
    raw_settings = {"model": "openai/test", **arguments}
    with (
        patch("evals.python.integrations.inspect.evaluation.evaluate_async") as evaluate,
        pytest.raises(ValidationError) as refusal,
    ):
        asyncio.run(evaluation.evaluate(EvaluationSettings.model_validate(raw_settings)))

    assert [error["loc"] for error in refusal.value.errors()] == [(field,)]
    evaluate.assert_not_called()


@pytest.mark.parametrize("provider", ["hf", "local"])
def runtime_factory_returns_canonical_capability(provider: Literal["hf", "local"]) -> None:
    runtime = assert_type(execution.create_runtime(provider=provider), Runtime)
    assert isinstance(runtime, Runtime)


def runtime_factory_rejects_unknown_provider() -> None:
    with pytest.raises(ValidationError, match="provider"):
        execution.create_runtime(provider="unknown")  # type: ignore[arg-type]
