"""Check the hosted runner without creating paid Hugging Face Jobs."""

import asyncio
import json
import os
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from typing import assert_type
from unittest.mock import AsyncMock, Mock, patch

import pytest
from inspect_ai.model import GenerateConfig, get_model
from inspect_ai.model._providers.hf_inference_providers import HFInferenceProvidersAPI
from inspect_ai.scorer import Score

from evals.python import REPO_ROOT, datasets, evaluation
from evals.python.evaluation import EvaluationSettings, ModelPricing, VariantSettings
from evals.python.integrations.hugging_face import dispatch
from evals.python.integrations.hugging_face.job import configuration, run
from evals.python.integrations.inspect.evaluation import HfChatAPI


@pytest.fixture(autouse=True)
def explicit_test_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "EVAL_MODEL_COST",
        json.dumps(
            {"input": 1.0, "output": 2.0, "input_cache_write": 1.0, "input_cache_read": 0.1}
        ),
    )


@pytest.fixture(autouse=True)
def cached_codex_package() -> Iterator[Mock]:
    with patch(
        "evals.python.integrations.inspect.evaluation.agent_adapter.cache_codex_package"
    ) as cache:
        yield cache


def _configured_request() -> EvaluationSettings:
    environment = {"EVAL_MODEL": "openai/test-model", **os.environ}
    return configuration(environment)


def hf_job_calls_evaluation_with_validated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVAL_MODEL", "openai/test-model")
    monkeypatch.setenv("EVAL_SAMPLE_IDS", '["clear-task"]')
    monkeypatch.setenv("EVAL_DELIVERIES", '["files", "manifest"]')
    monkeypatch.setenv("EVAL_EPOCHS", "2")
    monkeypatch.setenv("EVAL_COST_LIMIT", "0.25")
    before = dict(os.environ)
    with patch.object(evaluation, "evaluate", new_callable=AsyncMock, return_value=7) as execute:
        exit_code = run()

    assert exit_code == 7
    (invocation,) = execute.await_args_list
    request = invocation.args[0]
    assert isinstance(request, EvaluationSettings)
    expected = {
        "sample_ids": ("clear-task",),
        "deliveries": ("files", "manifest"),
        "epochs": 2,
        "cost_limit": 0.25,
        "sandbox": "hf",
        "instruction_root": "/eval/instructions",
    }
    assert request.model_dump(include=set(expected)) == expected
    assert dict(os.environ) == before


@pytest.mark.parametrize(
    "variant",
    [
        VariantSettings(name="instructions"),
        VariantSettings(name="plain", instructions=(), preamble=""),
        None,
    ],
)
def hosted_variant_settings_survive_environment_transport(variant: VariantSettings | None) -> None:
    settings = EvaluationSettings(
        model="hf-inference-providers/test-model",
        agent="codex",
        variant=variant,
        sandbox="hf",
        instruction_root="/eval/instructions",
        sample_ids=("clear-task",),
    )
    assert configuration(dispatch.environment(settings)) == settings


@pytest.mark.parametrize("value", ["", "null"])
def empty_variant_environment_preserves_default_profiles(value: str) -> None:
    settings = configuration({"EVAL_MODEL": "openai/test-model", "EVAL_VARIANT": value})
    assert settings.variant is None


@pytest.mark.parametrize(
    "variant",
    ['{"name":1,"instructions":[]}', '{"name":"invalid","instructions":["../secret"]}'],
)
def hosted_variant_transport_retains_validation(variant: str) -> None:
    with pytest.raises(ValueError, match=r"name|Instruction paths"):
        configuration({"EVAL_MODEL": "openai/test-model", "EVAL_VARIANT": variant})


def inspect_evaluation_uses_request_without_reading_job_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = EvaluationSettings(
        model="openai/explicit",
        model_cost=ModelPricing.model_validate_json(os.environ["EVAL_MODEL_COST"]),
    )
    monkeypatch.setenv("EVAL_MODEL", "invalid-environment-model")
    monkeypatch.setenv("EVAL_AGENT", "invalid-environment-agent")
    monkeypatch.setenv("EVAL_SAMPLE_IDS", "invalid")
    monkeypatch.setenv("EVAL_DELIVERIES", "invalid")
    with (
        patch(
            "evals.python.integrations.inspect.evaluation.get_model",
            return_value=get_model("mockllm/model"),
        ) as model,
        patch(
            "evals.python.integrations.inspect.evaluation.eval_async", return_value=[]
        ) as evaluate,
    ):
        result = assert_type(asyncio.run(evaluation.evaluate(request)), int)
        assert result == 1
        assert evaluate.call_args.args[0] is not None
    model.assert_called_once_with("openai/explicit")
    tasks = evaluate.call_args.args[0]
    assert [
        (task.name, task.metadata["agent"], task.metadata["instruction_delivery"]) for task in tasks
    ] == [
        ("baseline", "claude", "files"),
        ("genius", "claude", "files"),
    ]
    assert evaluate.call_args.kwargs["sandbox"] == "local"


@pytest.fixture(params=["openai", "hf-inference-providers"])
def hosted_provider(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def hosted_eval(hosted_provider: str, *, monkeypatch: pytest.MonkeyPatch) -> Iterator[AsyncMock]:
    monkeypatch.setenv("EVAL_MODEL", f"{hosted_provider}/test-model")
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("EVAL_AGENT", "codex")
    logs = [
        SimpleNamespace(
            eval=SimpleNamespace(task=name),
            status="success",
            location=f"/results/{name}",
            samples=[],
        )
        for name in ("baseline", "genius")
    ]
    with patch(
        "evals.python.integrations.inspect.evaluation.eval_async", return_value=logs
    ) as inspect_eval:
        yield inspect_eval


def hf_job_returns_failure_when_logs_have_no_samples(hosted_eval: AsyncMock) -> None:
    assert run() == 1


def hf_job_runs_both_profiles_with_the_hosted_sandbox(
    hosted_eval: AsyncMock, *, cached_codex_package: Mock
) -> None:
    run()
    (invocation,) = hosted_eval.await_args_list
    tasks = invocation.args[0]
    assert [task.name for task in tasks] == ["baseline", "genius"]
    assert invocation.kwargs["sandbox"] == "hf"
    assert invocation.kwargs["epochs"] == 5
    cached_codex_package.assert_called_once_with("codex", version="", sandbox="hf")


def hf_job_selects_the_requested_provider(hosted_eval: AsyncMock, *, hosted_provider: str) -> None:
    run()
    (invocation,) = hosted_eval.await_args_list
    model_api = invocation.kwargs["model"].api
    assert isinstance(model_api, HFInferenceProvidersAPI) == (
        hosted_provider == "hf-inference-providers"
    )
    assert getattr(model_api, "strict_tools", False) is False
    if isinstance(model_api, HFInferenceProvidersAPI):
        assert model_api.stream is False


@pytest.mark.parametrize("extra_body", [None, {"prompt_cache_key": "codex-session", "top_k": 5}])
def hf_chat_omits_codex_cache_key(extra_body: dict[str, object] | None) -> None:
    api = HfChatAPI(model_name="openai/gpt-oss-20b", api_key="hf_test")
    config = GenerateConfig(extra_body=extra_body)
    params = api.completion_params(config, tools=False)
    assert params.get("extra_body", {}) == ({"top_k": 5} if extra_body else {})
    assert config.extra_body == extra_body


def hf_job_reports_failed_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVAL_MODEL", "openai/test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    logs = [
        SimpleNamespace(
            eval=SimpleNamespace(task="baseline"), status="error", location="log", samples=None
        )
    ]
    with patch("evals.python.integrations.inspect.evaluation.eval_async", return_value=logs):
        assert run() == 1


@pytest.mark.parametrize(
    ("failures", "summary"),
    [
        ((None, None), "baseline: 0 of 3 samples had an agent crash"),
        (
            ("Error executing codex cli agent 1: x", None),
            "baseline: 1 of 3 samples had an agent crash",
        ),
    ],
)
def hf_job_counts_crashed_samples(
    failures: tuple[str | None, ...],
    *,
    summary: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("EVAL_MODEL", "openai/test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    scored = [
        SimpleNamespace(
            id=str(index),
            epoch=1,
            error=None,
            limit=None,
            scores={"evaluation": Score(value={}, metadata={"agent_failure": failure})},
        )
        for index, failure in enumerate(failures)
    ]
    samples = [
        *scored,
        SimpleNamespace(id="unscored", epoch=1, error=None, limit=None, scores=None),
    ]  # A sample error leaves no score.
    log = SimpleNamespace(
        eval=SimpleNamespace(task="baseline"), status="success", location="log", samples=samples
    )
    with patch("evals.python.integrations.inspect.evaluation.eval_async", return_value=[log]):
        assert run() == 1
    assert summary in capsys.readouterr().out.splitlines()


@dataclass(frozen=True)
class HostLaunch:
    returncode: int
    calls: list[list[str]]


@pytest.fixture(scope="module", params=["repository", "external"])
def launcher_cwd(
    request: pytest.FixtureRequest, *, tmp_path_factory: pytest.TempPathFactory
) -> Path:
    if request.param == "repository":
        return REPO_ROOT
    return tmp_path_factory.mktemp("external-cwd")


@pytest.fixture(scope="module", params=[0, 7], ids=["job-succeeds", "job-fails"])
def job_exit(request: pytest.FixtureRequest) -> int:
    return int(request.param)


@pytest.fixture(scope="module")
def recorded_launch(
    launcher_cwd: Path, *, job_exit: int, tmp_path_factory: pytest.TempPathFactory
) -> HostLaunch:
    tmp_path = tmp_path_factory.mktemp("host-launch")
    calls = tmp_path / "uvx.jsonl"
    launcher = tmp_path / "uvx"
    launcher.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "with open(os.environ['HF_CALLS'], 'a') as log:\n"
        "    print(json.dumps(sys.argv[1:]), file=log)\n"
        f"if sys.argv[4:6] == ['jobs', 'run']:\n    sys.exit({job_exit})\n"
    )
    launcher.chmod(0o755)
    environment = os.environ | {
        "HF_CALLS": str(calls),
        "HF_NAMESPACE": "example",
        "EVAL_MODEL": "openai/test-model",
        "OPENAI_API_KEY": "private-test-key",
        "EVAL_VERSION": "test-pinned-version",
        "GIT_TEST_ASSUME_DIFFERENT_OWNER": "1",
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
    }
    result = subprocess.run(
        ["bash", str(REPO_ROOT / "evals/bin/huggingface-run")],
        cwd=launcher_cwd,
        env=environment,
        capture_output=True,
        check=False,
    )
    return HostLaunch(
        returncode=result.returncode,
        calls=[json.loads(line) for line in calls.read_text().splitlines()],
    )


def host_script_propagates_job_exit_status(recorded_launch: HostLaunch, *, job_exit: int) -> None:
    assert recorded_launch.returncode == job_exit


def host_script_uses_the_pinned_cli_for_each_operation(
    recorded_launch: HostLaunch,
) -> None:
    assert len(recorded_launch.calls) == 4
    for arguments in recorded_launch.calls:
        assert arguments[:3] == ["--from", "huggingface_hub==2.2.0", "hf"]


def host_script_uploads_an_immutable_dataset_snapshot(
    recorded_launch: HostLaunch,
) -> None:
    upload = recorded_launch.calls[2]
    source_repo = upload[4]
    assert source_repo.startswith("example/genius-evals-")
    assert upload[3] == "upload"
    assert upload[-4:] == [
        "--repo-type",
        "dataset",
        "--commit-message",
        "Immutable Genius evaluation source",
    ]


def host_script_mounts_source_read_only_and_results_writable(recorded_launch: HostLaunch) -> None:
    _, _, upload, job = recorded_launch.calls
    source_repo = upload[4]
    volumes = [value for flag, value in pairwise(job) if flag == "--volume"]
    assert volumes == [
        f"hf://datasets/{source_repo}:/source:ro",
        "hf://buckets/example/genius-eval-results:/results:rw",
    ]


def host_script_runs_the_bootstrap_with_the_configured_version(
    recorded_launch: HostLaunch,
) -> None:
    job = recorded_launch.calls[-1]
    assert job[-2:] == ["bash", "/source/evals/scripts/huggingface-bootstrap.sh"]
    assert ("--env", "EVAL_VERSION=test-pinned-version") in pairwise(job)
    assert "--detach" not in job


def host_script_never_exposes_the_provider_key(
    recorded_launch: HostLaunch,
) -> None:
    for arguments in recorded_launch.calls:
        assert "private-test-key" not in " ".join(arguments)


def host_script_uses_hf_model_without_provider_key(
    *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher = tmp_path / "uvx"
    launcher.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$HF_CALLS"\n')
    launcher.chmod(0o755)
    calls = tmp_path / "calls.txt"
    monkeypatch.setenv("HF_CALLS", str(calls))
    monkeypatch.setenv("HF_NAMESPACE", "example")
    monkeypatch.setenv("EVAL_MODEL", "hf-inference-providers/openai/gpt-oss-20b:nscale")
    monkeypatch.delenv("EVAL_AGENT", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")

    result = subprocess.run(
        ["bash", "evals/bin/huggingface-run"],
        cwd=REPO_ROOT,
        env=os.environ.copy(),
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode()
    commands = calls.read_text()
    assert "--secrets HF_TOKEN --env EVAL_AGENT=codex" in commands
    assert "--env EVAL_MODEL=hf-inference-providers/openai/gpt-oss-20b:nscale" in commands
    assert "OPENAI_API_KEY" not in commands


def host_script_rejects_empty_provider_key(
    *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher = tmp_path / "uvx"
    launcher.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$HF_CALLS"\n')
    launcher.chmod(0o755)
    calls = tmp_path / "calls.txt"
    monkeypatch.setenv("HF_CALLS", str(calls))
    monkeypatch.setenv("HF_NAMESPACE", "example")
    monkeypatch.setenv("EVAL_MODEL", "openai/test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")

    result = subprocess.run(
        ["bash", "evals/bin/huggingface-run"],
        cwd=REPO_ROOT,
        env=os.environ.copy(),
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert not calls.exists()
    assert b"Set OPENAI_API_KEY" in result.stderr


def hf_inference_provider_initializes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    model = get_model("genius-hf/openai/gpt-oss-20b:nscale")
    assert model.name == "openai/gpt-oss-20b:nscale"
    assert model.api.canonical_name() == "openai/gpt-oss-20b"


@pytest.mark.parametrize(("value", "expected"), [("3", 3), ("", None), (None, None)])
def hf_sample_limit(
    *, monkeypatch: pytest.MonkeyPatch, value: str | None, expected: int | None
) -> None:
    monkeypatch.delenv("EVAL_LIMIT", raising=False)
    if value is not None:
        monkeypatch.setenv("EVAL_LIMIT", value)
    assert _configured_request().limit == expected


@pytest.mark.parametrize("value", ["0", "-1", "invalid"])
def hf_sample_limit_rejects_invalid(*, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("EVAL_LIMIT", value)
    with pytest.raises(ValueError, match=r"greater than 0|invalid literal"):
        _configured_request()


def hf_epoch_override_is_shared_with_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVAL_MODEL", "openai/test-model")
    monkeypatch.setenv("EVAL_EPOCHS", "3")
    with (
        patch(
            "evals.python.integrations.inspect.evaluation.get_model",
            return_value=get_model("mockllm/model"),
        ),
        patch(
            "evals.python.integrations.inspect.evaluation.eval_async", return_value=[]
        ) as inspect_eval,
    ):
        assert run() == 1
    tasks = inspect_eval.call_args.args[0]
    assert [task.epochs for task in tasks] == [3, 3]
    assert inspect_eval.call_args.kwargs["epochs"] == 3


@pytest.mark.parametrize("value", ["[]", '["x", "x"]', "[1]", '"x"', "invalid"])
def explicit_cohort_rejects_invalid_json_or_duplicates(
    value: str, *, monkeypatch: pytest.MonkeyPatch
) -> None:

    monkeypatch.setenv("EVAL_SAMPLE_IDS", value)
    with pytest.raises(ValueError, match=r"unique|validation error|Expecting|JSON list"):
        _configured_request()


@pytest.mark.parametrize("deliveries", ["[]", '["files"]', '["files", "files"]', '["typo"]'])
def delivery_comparison_rejects_invalid_modes(
    deliveries: str, *, monkeypatch: pytest.MonkeyPatch
) -> None:

    monkeypatch.setenv("EVAL_DELIVERIES", deliveries)
    with pytest.raises(ValueError, match=r"unique|validation error|Expecting"):
        _configured_request()


@pytest.mark.parametrize("setting", ["EVAL_SAMPLE_IDS", "EVAL_DELIVERIES"])
@pytest.mark.parametrize("value", ["null", "{}", '"files"', "1", "true"])
def explicit_non_list_selection_never_reaches_evaluation(
    setting: str, *, value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EVAL_MODEL", "openai/test-model")
    monkeypatch.setenv(setting, value)
    with (
        patch("evals.python.integrations.hugging_face.job.evaluation.evaluate") as dispatch,
        patch(
            "evals.python.integrations.inspect.evaluation.get_model",
            return_value=get_model("mockllm/model"),
        ) as model,
        patch("evals.python.integrations.inspect.evaluation.eval_async") as evaluate,
        pytest.raises(ValueError, match="JSON list"),
    ):
        run()
    dispatch.assert_not_called()
    model.assert_not_called()
    evaluate.assert_not_called()


@pytest.mark.parametrize("limit", ["", "1"])
def explicit_cohort_validation_precedes_sandbox_allocation(
    limit: str, *, monkeypatch: pytest.MonkeyPatch
) -> None:

    monkeypatch.setenv("EVAL_SAMPLE_IDS", '["missing-case"]')
    monkeypatch.setenv("EVAL_LIMIT", limit)
    monkeypatch.setenv("EVAL_MODEL", "openai/test-model")
    with (
        patch(
            "evals.python.integrations.inspect.evaluation.get_model",
            return_value=get_model("mockllm/model"),
        ),
        patch("evals.python.integrations.inspect.evaluation.eval_async") as evaluate,
        pytest.raises(ValueError, match=r"Unknown sample|Choose EVAL_SAMPLE_IDS"),
    ):
        run()
    evaluate.assert_not_called()


def counterbalanced_delivery_comparison_keeps_limits_and_exact_cohort(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    monkeypatch.setenv("EVAL_SAMPLE_IDS", '["clear-task"]')
    monkeypatch.setenv("EVAL_DELIVERIES", '["files", "manifest"]')
    monkeypatch.setenv("EVAL_EPOCHS", "2")
    monkeypatch.setenv("EVAL_COST_LIMIT", "0.25")
    monkeypatch.setenv("EVAL_MODEL", "openai/test-model")
    catalog = datasets.load_dataset()
    cohort = replace(catalog, records={"clear-task": catalog.records["clear-task"]})
    with (
        patch(
            "evals.python.integrations.inspect.evaluation.get_model",
            return_value=get_model("mockllm/model"),
        ),
        patch("evals.python.datasets.load_dataset", return_value=cohort),
        patch(
            "evals.python.integrations.inspect.evaluation.eval_async", return_value=[]
        ) as evaluate,
    ):
        assert run() == 1
    tasks = evaluate.call_args.args[0]
    assert [
        (t.name, t.epochs, t.cost_limit, t.time_limit, t.metadata["diagnostic_epoch"])
        for t in tasks
    ] == [
        ("genius-files-r1", 1, 0.25, 300, 1),
        ("genius-manifest-r1", 1, 0.25, 300, 1),
        ("genius-manifest-r2", 1, 0.25, 300, 2),
        ("genius-files-r2", 1, 0.25, 300, 2),
    ]
    options = evaluate.call_args.kwargs
    assert {k: options[k] for k in ["sample_id", "epochs", "max_tasks", "max_samples"]} == {
        "sample_id": ["clear-task"],
        "epochs": 1,
        "max_tasks": 1,
        "max_samples": 1,
    }


@pytest.mark.parametrize("value", ["0", "-1", "17", "invalid", "999999999999999999999999999999"])
def host_rejects_invalid_concurrency(value: str, *, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HF_NAMESPACE", "example")
    monkeypatch.setenv("EVAL_MODEL", "mockllm/model")
    monkeypatch.setenv("EVAL_MAX_SAMPLES", value)
    result = subprocess.run(
        ["bash", "evals/bin/huggingface-run"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert b"EVAL_MAX_SAMPLES must be an integer from 1 to 16" in result.stderr


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "invalid"])
def job_rejects_invalid_dollar_limit(value: str) -> None:
    with pytest.raises(ValueError, match=r"validation error|could not convert"):
        configuration({"EVAL_MODEL": "mockllm/model", "EVAL_COST_LIMIT": value})


def job_parses_explicit_cache_prices() -> None:
    prices = {"input": 0.26, "output": 0.38, "input_cache_write": 0.26, "input_cache_read": 0.026}
    request = configuration({"EVAL_MODEL": "mockllm/model", "EVAL_MODEL_COST": json.dumps(prices)})
    assert request.model_cost is not None
    assert request.model_cost.model_dump() == prices


@pytest.mark.parametrize("prices", ["{}", '{"input": -1}', '{"input": "0.26"}', "[]"])
def job_rejects_incomplete_or_invalid_prices(prices: str) -> None:
    with pytest.raises(ValueError, match="validation error"):
        configuration({"EVAL_MODEL": "mockllm/model", "EVAL_MODEL_COST": prices})


def host_requires_routed_prices_before_launch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HF_NAMESPACE", "example")
    monkeypatch.setenv("EVAL_MODEL", "hf-inference-providers/vendor/model:provider")
    monkeypatch.delenv("EVAL_MODEL_COST")
    result = subprocess.run(
        ["bash", "evals/bin/huggingface-run"], cwd=REPO_ROOT, capture_output=True, check=False
    )
    assert result.returncode != 0
    assert b"Set EVAL_MODEL_COST" in result.stderr
