"""Grade routing choices from recorded tool calls, and install skills where agents find them."""

import asyncio
import posixpath
import re

import pytest
from inspect_ai._util.registry import registry_info
from inspect_ai.log import EvalSample
from inspect_ai.model import ChatMessageAssistant, ModelName
from inspect_ai.scorer import Score, Target
from inspect_ai.solver import TaskState
from inspect_ai.tool import ToolCall
from pydantic import JsonValue, ValidationError

from evals.python import GENIUS, REPO_ROOT, ROUTING, Declaration, Experiment, datasets, routing
from evals.python.integrations.inspect import profiles, results, scoring
from evals.python.integrations.inspect.agents import AGENT_REGISTRY
from evals.python.integrations.inspect.tasks import routing as routing_task

LINK = re.compile(r"`((?:\.\./)+[^`\s]+)`")


def _call(name: str, **arguments: JsonValue) -> routing.Call:
    return {"name": name, "arguments": arguments}


def _declaration(case_id: str) -> Declaration:
    return datasets.load_dataset(selection="smoke").records[case_id]


def _choice(*calls: routing.Call) -> str:
    return routing.assess(calls, declaration=_declaration("small-decision")).observed


@pytest.mark.parametrize(
    ("call", "skill"),
    [
        (_call("Skill", skill="bayesian"), "bayesian"),
        (_call("Skill", skill="genius:preflight", args="task"), "preflight"),
        (_call("Read", file_path="/w/workspace/.claude/skills/tcrei/SKILL.md"), "tcrei"),
        (_call("exec_command", cmd="sed -n 1,80p /root/x/skills/reasoning/SKILL.md"), "reasoning"),
        (_call("exec_command", cmd="cat /root/x/skills/.system/imagegen/SKILL.md"), "imagegen"),
        (_call("shell", command=["cat", "skills/preflight/SKILL.md"]), "preflight"),
        (_call("Read", file_path="../instructions/skills/bayesian/SKILL.md"), "bayesian"),
    ],
)
def skill_is_read_from_tool_or_skill_file(call: routing.Call, *, skill: str) -> None:
    assert _choice(call) == skill


@pytest.mark.parametrize(
    "call",
    [
        _call("Read", file_path="skills/bayesian/references/bounds.md"),
        _call("Read", file_path="docs/identity.md"),
        _call("exec_command", cmd="ls .claude/skills", timeout=3),
        _call("exec_command", cmd="cat myskills/reasoning/SKILL.md"),
        {"name": "Bash"},
    ],
)
def other_calls_load_no_skill(call: routing.Call) -> None:
    assert _choice(call) == routing.NO_SKILL


def first_loaded_skill_is_the_choice() -> None:
    skills = (_call("Skill", skill="preflight"), _call("Skill", skill="reasoning"))
    assert _choice(_call("Bash", command="ls"), *skills) == "preflight"


def declared_skill_is_the_default_accepted_choice() -> None:
    declaration = _declaration("small-decision")
    assert routing.assess([_call("Skill", skill="bayesian")], declaration=declaration).passed
    missed = routing.assess([], declaration=declaration)
    assert (missed.observed, missed.accepted, missed.passed) == ("none", ("bayesian",), False)


def declared_choices_can_accept_no_skill() -> None:
    declaration = _declaration("clear-task")
    for trace in ([], [_call("Skill", skill="reasoning")]):
        assert routing.assess(trace, declaration=declaration).passed
    assert not routing.assess([_call("Skill", skill="preflight")], declaration=declaration).passed


def accepted_skills_are_validated() -> None:
    task = _declaration("small-decision").task
    with pytest.raises(ValidationError):
        Declaration(skill="bayesian", task=task, accepted_skills=("Not-A-Skill",))


def _installed(agent: str) -> dict[str, bytes]:
    documents = profiles.load_documents(Experiment(profiles=(ROUTING,)))
    root = AGENT_REGISTRY[agent].skills_root
    return profiles.installed_files(ROUTING, documents=documents, skills_root=root)


def _links(installed: dict[str, bytes]) -> list[tuple[str, str]]:
    """Every relative link in an installed document, resolved from its containing file."""
    return [
        (path, posixpath.normpath(posixpath.join(posixpath.dirname(path), link)))
        for path, contents in installed.items()
        if path.endswith(".md")
        for link in LINK.findall(contents.decode())
    ]


@pytest.mark.parametrize("agent", sorted(AGENT_REGISTRY))
def discoverable_skills_install_under_the_agent_root(agent: str) -> None:
    root = AGENT_REGISTRY[agent].skills_root
    assert {path for path in _installed(agent) if path.endswith("/SKILL.md")} == {
        f"{root}/skills/{path.parent.name}/SKILL.md" for path in REPO_ROOT.glob("skills/*/SKILL.md")
    }


@pytest.mark.parametrize("agent", sorted(AGENT_REGISTRY))
def discoverable_skill_links_resolve_to_installed_files(agent: str) -> None:
    installed = _installed(agent)
    folders = {posixpath.dirname(path) for path in installed}
    links = _links(installed)
    assert links
    assert [
        (path, target) for path, target in links if not {target} & (installed.keys() | folders)
    ] == []


def instruction_placement_is_unchanged() -> None:
    documents = profiles.load_documents(Experiment(profiles=(GENIUS,)))
    installed = profiles.installed_files(GENIUS, documents=documents, skills_root="ignored")
    assert installed == profiles.document_files(GENIUS, documents=documents)


def routing_prompt_names_no_skill() -> None:
    case = _declaration("known-preflight").project()
    documents = profiles.load_documents(Experiment(profiles=(ROUTING,)))
    assert profiles.prompt(ROUTING, case=case, documents=documents) == case.prompt
    with pytest.raises(ValueError, match="only as files"):
        profiles.prompt(ROUTING, case=case, documents=documents, delivery="manifest")


def _sample(*, status: str, **scores: Score) -> EvalSample:
    metadata = {"verification": {"status": status}, "only_json": False}
    evaluation = Score(value={"correctness": "C", "scope": "C"}, metadata=metadata)
    return EvalSample(
        id="small-decision",
        epoch=1,
        input="",
        target="",
        total_time=1.0,
        scores={"evaluation": evaluation, **scores},
    )


def skill_choice_and_reply_format_become_trial_metrics() -> None:
    trial = results.trial(_sample(status="unchecked", route=Score(value="I")))
    assert (trial["route.skill"], trial["only_json"]) == (0.0, 0.0)


def code_cases_and_unrouted_runs_omit_those_metrics() -> None:
    trial = results.trial(_sample(status="passed"))
    assert not {"route.skill", "only_json"} & trial.keys()


def _state(case_id: str, *calls: tuple[str, dict[str, JsonValue]]) -> TaskState:
    message = ChatMessageAssistant(
        content="",
        tool_calls=[
            ToolCall(id=str(index), function=name, arguments=arguments)
            for index, (name, arguments) in enumerate(calls)
        ],
    )
    return TaskState(
        model=ModelName("mockllm/model"),
        sample_id=case_id,
        epoch=1,
        input="",
        messages=[message],
        metadata={"case_id": case_id, "dataset": "smoke"},
    )


@pytest.mark.parametrize(
    ("calls", "value"),
    [
        ((("Bash", {"command": "ls"}), ("Skill", {"skill": "bayesian"})), "C"),
        ((("Skill", {"skill": "preflight"}),), "I"),
        ((), "I"),
    ],
)
def route_scorer_grades_the_recorded_trace(
    calls: tuple[tuple[str, dict[str, JsonValue]], ...], *, value: str
) -> None:
    score = asyncio.run(scoring.score_route(_state("small-decision", *calls), Target("")))
    assert score.value == value
    assert "accepts bayesian" in (score.explanation or "")


def routing_task_records_its_placement() -> None:
    assert (routing_task().metadata or {})["instruction_placement"] == "discoverable"


def routing_task_installs_only_discoverable_skills() -> None:
    files = set(routing_task().dataset[0].files or {})
    assert {name.split("/")[0] for name in files} == {"workspace"}
    assert "workspace/.claude/skills/bayesian/SKILL.md" in files


def routing_task_scores_correctness_and_skill_choice() -> None:
    names = [registry_info(scorer).name for scorer in routing_task().scorer or []]
    assert names == ["evaluation", "route"]
