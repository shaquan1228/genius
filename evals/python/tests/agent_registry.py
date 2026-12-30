"""Check that new Inspect SWE harnesses use the shared agent settings."""

import asyncio
import importlib
import inspect
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from inspect_ai.model import ModelName
from inspect_ai.solver import TaskState
from inspect_swe import claude_code, codex_cli

from evals.python import datasets, evaluation
from evals.python.evaluation import EvaluationSettings
from evals.python.integrations.inspect import profiles
from evals.python.integrations.inspect.agents import (
    AGENT_REGISTRY,
    CODEX_HF_PACKAGES,
    AgentKind,
    AgentSpec,
    cache_codex_package,
    coding_agent,
    contained_agent,
    truncated,
)
from evals.python.integrations.inspect.tasks import build_task
from evals.python.tests.scenarios import crashing as _crashing


def _install_crashing_agent(
    kind: AgentKind, *, message: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory = Mock(return_value=_crashing(message=message))
    monkeypatch.setitem(
        AGENT_REGISTRY, kind, replace(AGENT_REGISTRY[kind], factory=lambda: factory)
    )


@pytest.fixture
def agent_state() -> TaskState:
    return TaskState(
        model=ModelName("mockllm/model"), sample_id="case", epoch=1, input="task", messages=[]
    )


def registered_harness_uses_shared_and_custom_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = Mock(return_value=Mock())
    monkeypatch.setitem(
        AGENT_REGISTRY,
        "other",
        AgentSpec(
            default_version="1.0",
            factory=lambda: factory,
            options={"mode": "strict"},
            failure_prefix="Error executing other agent",
            skills_root="workspace/.other",
        ),
    )

    assert coding_agent("other", version="1.2") is factory.return_value
    factory.assert_called_once_with(cwd="workspace", version="1.2", attempts=1, mode="strict")


@pytest.mark.parametrize("kind", ["claude", "codex"])
def real_swe_bindings_accept_our_options(kind: AgentKind) -> None:
    assert callable(coding_agent(kind, version="sandbox"))
    assert callable(contained_agent(kind, version="sandbox"))


@pytest.mark.parametrize(
    ("kind", "module"),
    [
        ("claude", "inspect_swe._claude_code.claude_code"),
        ("codex", "inspect_swe._codex_cli.codex_cli"),
    ],
)
def failure_prefix_matches_inspect_swe(kind: AgentKind, *, module: str) -> None:
    source = inspect.getsource(importlib.import_module(module))
    assert f'f"{AGENT_REGISTRY[kind].failure_prefix} {{' in source


@pytest.mark.parametrize("kind", ["claude", "codex"])
def agent_crash_is_recorded_for_scoring(
    kind: AgentKind, *, agent_state: TaskState, monkeypatch: pytest.MonkeyPatch
) -> None:
    message = (
        f"{AGENT_REGISTRY[kind].failure_prefix} 1: tool 'apply_patch' was not in request.tools"
    )
    _install_crashing_agent(kind, message=message, monkeypatch=monkeypatch)
    state = asyncio.run(contained_agent(kind, version="test")(agent_state, Mock()))
    assert state.metadata["agent_failure"] == message


@pytest.mark.parametrize(
    ("kind", "message"),
    [
        ("claude", "Error executing sandbox command x: denied"),
        ("codex", "Error executing sandbox command x: denied"),
        ("claude", "Error executing codex cli agent 1: other kind"),
        ("codex", "Error executing claude code agent 1: other kind"),
    ],
)
def other_runtime_errors_still_abort(
    kind: AgentKind, *, message: str, monkeypatch: pytest.MonkeyPatch, agent_state: TaskState
) -> None:
    _install_crashing_agent(kind, message=message, monkeypatch=monkeypatch)
    with pytest.raises(RuntimeError, match=message):
        asyncio.run(contained_agent(kind, version="test")(agent_state, Mock()))


def long_failure_keeps_exit_code_and_provider_error() -> None:
    message = "Error executing codex cli agent 1: " + "log line\n" * 1000 + "HTTP 400 apply_patch"
    summary = truncated(message)
    assert summary.startswith("Error executing codex cli agent 1: ")
    assert summary.endswith("HTTP 400 apply_patch")
    assert len(summary) < len(message)


def claude_options_are_fixed() -> None:
    with patch(
        "evals.python.integrations.inspect.agents.claude_code", wraps=claude_code
    ) as factory:
        coding_agent("claude", version="2.1.278")
    assert factory.call_args.kwargs == {
        "cwd": "workspace",
        "version": "2.1.278",
        "attempts": 1,
        "effort": "medium",
        "disallowed_tools": ["WebSearch", "WebFetch"],
        "retry_refusals": 0,
        "retry_uncaught_errors": 0,
    }


def codex_options_disable_network() -> None:
    with patch("evals.python.integrations.inspect.agents.codex_cli", wraps=codex_cli) as factory:
        coding_agent("codex", version="0.137.0")
    assert factory.call_args.kwargs == {
        "cwd": "workspace",
        "version": "0.137.0",
        "attempts": 1,
        "web_search": "disabled",
        "home_dir": "/root/genius-codex",
        "network_access": False,
        "retry_refusals": 0,
        "system_prompt": (
            "Use only tools registered for this session. "
            "If apply_patch is not registered, edit files through exec_command with cmd "
            "as a shell command string, not an argv array. "
            "Do not call an unregistered apply_patch tool."
        ),
        "config_overrides": {
            "model_reasoning_effort": '"medium"',
            "allow_login_shell": "false",
        },
    }


def explicit_agent_version_is_logged() -> None:
    task = build_task(
        profile=profiles.load_profile("genius", spec=evaluation.resolve_settings()),
        spec=evaluation.resolve_settings(),
        agent="codex",
        version="0.137.0",
        catalog=datasets.load_dataset(selection="smoke"),
        documents=profiles.load_documents(evaluation.resolve_settings()),
    )
    spec = evaluation.resolve_settings()
    assert (task.epochs, task.message_limit, task.cost_limit, task.time_limit) == (
        spec.epochs,
        spec.message_limit,
        spec.cost_limit,
        spec.time_limit,
    )
    metadata = task.metadata
    assert metadata is not None
    assert (metadata["agent"], metadata["agent_version"]) == ("codex", "0.137.0")


def custom_agent_registry_stays_open_through_public_evaluation_and_tasks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        AGENT_REGISTRY, "other", replace(AGENT_REGISTRY["codex"], default_version="custom-version")
    )
    request = EvaluationSettings(model="mockllm/model", agent="other")
    spec = evaluation.resolve_settings()
    task = build_task(
        profile=profiles.load_profile("baseline", spec=spec),
        spec=spec,
        agent=request.agent,
        catalog=datasets.load_dataset(selection="smoke"),
        documents=profiles.load_documents(spec),
    )
    assert task.metadata is not None
    assert task.metadata["agent"] == "other"
    assert task.metadata["agent_version"] == "custom-version"


@pytest.mark.parametrize(
    "case",
    [
        ("codex", "hf", "", 1),
        ("codex", "hf", "0.137.0", 1),
        ("codex", "hf", "9.9.9", 0),
        ("codex", "docker", "0.137.0", 0),
        ("claude", "hf", "", 0),
    ],
)
def codex_package_fills_the_inspect_swe_cache_once(
    case: tuple[AgentKind, str, str, int], *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kind, sandbox, version, downloads = case
    assert ("codex", "hf", AGENT_REGISTRY["codex"].default_version) in CODEX_HF_PACKAGES
    monkeypatch.setitem(CODEX_HF_PACKAGES, ("codex", "hf", "0.137.0"), sha256(b"pkg").hexdigest())
    monkeypatch.setattr("inspect_swe._codex_cli.agentbinary.package_cache_dir", lambda _: tmp_path)
    with patch(
        "evals.python.integrations.inspect.agents.urlopen",
        side_effect=lambda *_a, **_k: BytesIO(b"pkg"),
    ) as download:
        cache_codex_package(kind, version=version, sandbox=sandbox)
        cache_codex_package(kind, version=version, sandbox=sandbox)
    assert download.call_count == downloads
    assert [path.read_bytes() for path in tmp_path.iterdir()] == [b"pkg"] * downloads


def codex_package_rejects_a_tampered_download(
    *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("inspect_swe._codex_cli.agentbinary.package_cache_dir", lambda _: tmp_path)
    with (
        patch("evals.python.integrations.inspect.agents.urlopen", return_value=BytesIO(b"bad")),
        pytest.raises(ValueError, match="pinned checksum"),
    ):
        cache_codex_package("codex", version="0.137.0", sandbox="hf")
    assert not any(tmp_path.iterdir())
