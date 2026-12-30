"""Prepared inputs stay consistent through composition, scoring, and native logs."""

import base64
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest
from genius_bench import Criterion, Instruction, Reference, Rubric, SourceFile, TextRule
from inspect_ai import Task
from inspect_ai import eval as inspect_eval
from inspect_ai.log import EvalLog, read_eval_log
from inspect_ai.scorer import CORRECT, INCORRECT
from inspect_ai.scorer._scorer import scorer_create
from inspect_ai.solver import generate

from evals.python import datasets
from evals.python import evaluation as evaluation_api
from evals.python.evaluation import EvaluationSettings, InstructionDelivery
from evals.python.integrations.inspect import evaluation, profiles, scoring
from evals.python.integrations.inspect.tasks import build_task
from evals.python.tests.declarations import _copy_case, _declaration
from evals.python.tests.support import offline_options
from evals.python.tests.support import results as _results

PRIVATE_SENTINEL = "PRIVATE_DATASET_SNAPSHOT_7bb284"


def instruction_snapshot_survives_source_changes(
    tmp_path: Path, *, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = evaluation_api.resolve_settings()
    monkeypatch.setattr(profiles, "REPO_ROOT", tmp_path)
    material = {name: f"{name}: unchanged é\n".encode() for name in profiles.REASONING_DOCUMENTS}
    material["skills/reasoning/image.bin"] = b"\x00\xff\x80"
    for name, contents in material.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
    snapshot = profiles.load_documents(spec)
    (tmp_path / profiles.REASONING_DOCUMENTS[0]).write_text("changed")
    (tmp_path / profiles.REASONING_DOCUMENTS[1]).unlink()
    assert dict(snapshot) == {f"instructions/{name}": data for name, data in material.items()}


def composition_uses_supplied_bytes_without_filesystem_access() -> None:
    spec = evaluation_api.resolve_settings()
    profile = profiles.load_profile("genius", spec=spec)
    snapshot = profiles.load_documents(spec)
    case = datasets.list_cases()[0]
    expected_hash = profiles.content_hash(snapshot)
    with (
        patch.object(Path, "read_bytes", side_effect=AssertionError("late byte read")),
        patch.object(Path, "read_text", side_effect=AssertionError("late text read")),
        patch.object(Path, "rglob", side_effect=AssertionError("late directory scan")),
    ):
        sample = profiles.samples(profile, cases=(case,), documents=snapshot, delivery="inline")[0]
        mounted = cast(Mapping[str, str], sample.files)
        skill = base64.b64decode(mounted["instructions/skills/reasoning/SKILL.md"].split(",", 1)[1])
        assert skill == snapshot["instructions/skills/reasoning/SKILL.md"]
        assert skill.decode() in str(sample.input)
        assert profiles.content_hash(snapshot) == expected_hash


@pytest.mark.parametrize(
    ("deliveries", "task_count", "snapshot_count"),
    [
        pytest.param(None, 2, 2, id="baseline-and-genius"),
        pytest.param(("files", "manifest"), 4, 1, id="shared-delivery-snapshot"),
    ],
)
def evaluation_prepares_once_for_all_tasks(
    deliveries: tuple[InstructionDelivery, ...] | None,
    *,
    task_count: int,
    snapshot_count: int,
) -> None:
    spec = evaluation_api.resolve_settings(epochs=2)
    original = datasets.load_dataset()
    cohort = replace(original, records={"clear-task": original.records["clear-task"]})
    request = EvaluationSettings(model="mockllm/model", deliveries=deliveries)
    with (
        patch(
            "evals.python.datasets.smoke.cases", return_value=tuple(cohort.records.values())
        ) as load,
        patch.object(profiles, "load_documents", wraps=profiles.load_documents) as read,
    ):
        tasks = evaluation.evaluation_tasks(spec, request=request)
    hashes = {cast(Mapping[str, str], task.metadata)["instructions_sha256"] for task in tasks}
    load.assert_called_once()
    read.assert_called_once()
    assert len(tasks) == task_count
    assert len(hashes) == snapshot_count


@pytest.fixture
def private_tasks() -> list[Task]:
    definition = _copy_case(
        _declaration(code=False),
        instruction=Instruction(prompt='{"choice":"B","safe":true,"reason":"clear"}'),
        reference=Reference(
            edits=[SourceFile(path="main.py", contents=PRIVATE_SENTINEL)],
            completion=PRIVATE_SENTINEL,
        ),
    )
    snapshots = [
        datasets.compile_dataset(
            cases=(
                _copy_case(
                    definition,
                    criterion=Criterion.Answer(
                        rubric=Rubric(
                            expected=[
                                ("choice", choice),
                                ("safe", True),
                            ],
                            text_rule=TextRule(field="reason", min_words=1, max_words=5),
                        )
                    ),
                ),
            )
        )
        for choice in ("B", "A")
    ]
    spec = evaluation_api.resolve_settings(epochs=1)
    documents = profiles.load_documents(spec)
    tasks = [
        build_task(
            profile=profiles.load_profile("baseline", spec=spec),
            spec=spec,
            catalog=dataset,
            documents=documents,
            agent="codex",
            task_name=f"private-{index}",
        )
        for index, dataset in enumerate(snapshots)
    ]
    for task in tasks:
        task.solver = generate()
    return tasks


def native_logs_keep_private_snapshots_out_and_score_each_dataset(
    private_tasks: list[Task], *, tmp_path: Path
) -> None:
    with patch("evals.python.datasets._module", side_effect=AssertionError("late dataset read")):
        logs = inspect_eval(private_tasks, sandbox="local", epochs=1, **offline_options(tmp_path))
    assert [_results(read_eval_log(str(log.location))) for log in logs] == [
        [("external", CORRECT, CORRECT)],
        [("external", INCORRECT, CORRECT)],
    ]
    for log in logs:
        assert PRIVATE_SENTINEL not in Path(str(log.location)).read_text(), log.location


def registered_scorer_remains_reconstructible_after_binding(private_tasks: list[Task]) -> None:
    assert scorer_create("evaluation") is scoring.score_sample


def native_profiles_share_fingerprinted_codex_guidance(
    *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace  # noqa: PLC0415
    from hashlib import sha256  # noqa: PLC0415
    from unittest.mock import Mock  # noqa: PLC0415

    from inspect_ai.agent import Agent, AgentState, agent  # noqa: PLC0415
    from inspect_ai.model import ModelOutput  # noqa: PLC0415

    from evals.python.integrations.inspect.agents import AGENT_REGISTRY  # noqa: PLC0415

    seen: list[str] = []

    @agent
    def guided(*, system_prompt: str) -> Agent:
        async def execute(state: AgentState) -> AgentState:
            seen.append(system_prompt)
            state.output = ModelOutput.from_content(
                "mockllm/model", '{"choice":"B","safe":true,"reason":"clear"}'
            )
            return state

        return execute

    guidance = AGENT_REGISTRY["codex"].system_prompt
    factory = Mock(side_effect=lambda **kwargs: guided(system_prompt=kwargs["system_prompt"]))
    monkeypatch.setitem(
        AGENT_REGISTRY, "codex", replace(AGENT_REGISTRY["codex"], factory=lambda: factory)
    )
    spec = evaluation_api.resolve_settings(epochs=1)
    dataset = datasets.compile_dataset(cases=(_declaration(code=False),))
    documents = profiles.load_documents(spec)
    tasks = [
        build_task(
            profile=profile,
            spec=spec,
            agent="codex",
            catalog=dataset,
            documents=documents,
        )
        for profile in spec.profiles
    ]
    logs = inspect_eval(tasks, sandbox="local", epochs=1, **offline_options(tmp_path))
    digest = sha256(guidance.encode()).hexdigest()
    factory_prompts = [call.kwargs["system_prompt"] for call in factory.call_args_list]
    assert factory_prompts == seen == [guidance, guidance]
    summaries = list(map(_saved_guidance, logs))
    assert summaries == [("success", digest), ("success", digest)]


def _saved_guidance(log: EvalLog) -> tuple[str, object]:
    saved = read_eval_log(str(log.location))
    assert saved.eval.metadata is not None
    return saved.status, saved.eval.metadata["agent_system_prompt_sha256"]
