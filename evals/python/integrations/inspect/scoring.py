import json
import re
from collections.abc import Mapping, Sequence
from contextlib import suppress
from functools import partial, wraps
from typing import cast

from genius_bench import (
    NESTING_LIMIT,
    REQUIRED_SCORES,
    Assessment,
    AssessmentVariant,
    Outcome,
    Value,
    Verification,
)
from inspect_ai.model import ChatMessageAssistant
from inspect_ai.scorer import CORRECT, INCORRECT, Score, Scorer, Target, accuracy, scorer, stderr
from inspect_ai.solver import TaskState
from inspect_ai.util import sandbox
from pydantic import JsonValue

import evals.python.integrations.inspect.environments as environments_adapter
import evals.python.integrations.inspect.workspace as workspace_adapter
from evals.python import datasets, routing, verification
from evals.python.datasets import Dataset, Declaration
from evals.python.routing import Call

WORKSPACE = "workspace/"
# The kernel bounds value nesting, and its observation record takes the first level.
NESTING = NESTING_LIMIT - 1


def decode_reply(text: str) -> JsonValue:
    """Decode a reply that is only JSON, optionally fenced; anything else is a null response."""
    text = text.strip()
    fenced = text.startswith("```json\n") and text.endswith("\n```")
    with suppress(ValueError, RecursionError):
        return cast(JsonValue, json.loads(text[8:-4] if fenced else text))
    return None


def decode_response(text: str) -> JsonValue:
    """Decode a JSON reply, or the object that ends it after prose or leaked reasoning."""
    reply = decode_reply(text)
    return final_object(text) if reply is None else reply


def final_object(text: str) -> JsonValue:
    """The outermost JSON object that ends the text, or null when none does."""
    text = text.strip().removesuffix("\n```")
    for start in (match.start() for match in re.finditer("{", text)):
        with suppress(ValueError, RecursionError):
            value, end = json.JSONDecoder().raw_decode(text, start)
            if end == len(text):
                return cast(JsonValue, value)
    return None


def representable(data: object, *, depth: int = 0) -> bool:
    """Whether the kernel holds harness data as given, depth levels under an outcome channel."""
    for _ in range(depth + 1):
        data = [data]
    return Value.representable(value=data)


def observed(data: object, *, depth: int = 0) -> object:
    """Harness data the kernel can hold, as plain values.

    Data the kernel holds as given is returned unchanged. A part it cannot hold, such as an
    integer beyond signed 64 bits, becomes a record naming its type. The part stays present,
    so a negated check cannot pass on it.
    """
    if representable(data, depth=depth):
        return data
    part = partial(observed, depth=depth + 1)
    match data:
        case dict() if depth < NESTING - 1:
            return dict(zip(map(str, data), map(part, data.values()), strict=True))
        case list() | tuple() if depth < NESTING - 1:
            return [*map(part, data)]
    return {"unrepresentable": type(data).__name__}


def unrepresentable(channels: Mapping[str, object]) -> list[str]:
    """Channels the kernel cannot hold as given, so each arm's rate can be estimated."""
    return [name for name, data in channels.items() if not representable(data)]


def trace(state: TaskState) -> list[JsonValue]:
    """Every recorded tool call, as the agent's interaction trace."""
    return [
        {"name": call.function, "arguments": cast(JsonValue, call.arguments)}
        for message in state.messages
        if isinstance(message, ChatMessageAssistant)
        for call in message.tool_calls or []
    ]


def workspace_path(path: str) -> str:
    return path.removeprefix(WORKSPACE) if path.startswith(WORKSPACE) else f"../{path}"


def assessment_details(assessment: AssessmentVariant) -> dict[str, JsonValue]:
    if isinstance(assessment, Assessment.All):
        return {
            "passed": assessment.passed(),
            "checks": {name: assessment_details(check) for name, check in assessment.checks},
        }
    observed = assessment.observed()
    return {
        "passed": assessment.passed(),
        "predicate": assessment.predicate.to_python(),
        "observed": None if observed is None else observed.to_python(),
    }


def score_values(scores: Sequence[tuple[str, bool]]) -> dict[str, str]:
    return {name: CORRECT if passed else INCORRECT for name, passed in scores}


def with_failure(explanation: str, *, failure: str | None) -> str:
    if failure is None:
        return explanation
    return f"Agent process crashed: {failure}\n\n{explanation}"


def declaration(state: TaskState, *, dataset: Dataset | None) -> Declaration:
    selected = datasets.load_dataset(
        selection=dataset
        if dataset is not None
        else cast(str, state.metadata.get("dataset", "smoke"))
    )
    return selected.records[str(state.metadata["case_id"])]


async def score_sample(  # noqa: PLR0917 - Inspect calls scorers positionally
    state: TaskState, target: Target, *, dataset: Dataset | None = None
) -> Score:
    failure = state.metadata.get("agent_failure")
    completion = state.output.completion
    changed = tuple(sorted(map(workspace_path, await workspace_adapter.changed_files(state))))
    current = sandbox()
    task = declaration(state, dataset=dataset).task
    evidence = await verification.verify(
        task.checks(),
        agent=environments_adapter.environment(current),
        runtime=environments_adapter.runtime(current),
    )
    response = decode_response(completion)
    facts: dict[str, JsonValue] = {"trace": trace(state), "state": dict(state.store.items())}
    result = task.assess(
        outcome=Outcome(
            changed_files=changed,
            verification=evidence.verification,
            response=observed(response),
            facts=[(name, observed(fact)) for name, fact in facts.items()],
        )
    )
    explanation = (
        completion if isinstance(evidence.verification, Verification.Unchecked) else evidence.detail
    )
    return Score(
        value=score_values(result.scores()),
        explanation=with_failure(explanation, failure=failure),
        metadata={
            "verification": {
                "status": evidence.verification.status,
                "detail": evidence.detail,
            },
            "verifier_metadata": evidence.metadata_json(),
            "changed_files": changed,
            "only_json": decode_reply(completion) is not None,
            "facts": facts,
            "unrepresentable": unrepresentable({"response": response, **facts}),
            "agent_failure": failure,
            "assessment": assessment_details(result),
        },
    )


@scorer(metrics={name: [accuracy(), stderr()] for name in REQUIRED_SCORES})
def evaluation() -> Scorer:
    return score_sample


def bound_evaluation(*, dataset: Dataset) -> Scorer:
    # Copy only the public registration; private inputs stay in the bound callback.
    return wraps(evaluation())(partial(score_sample, dataset=dataset))


async def score_route(  # noqa: PLR0917 - Inspect calls scorers positionally
    state: TaskState, target: Target, *, dataset: Dataset | None = None
) -> Score:
    """Grade the agent's skill choice, separately from the kernel's grade."""
    calls = cast(list[Call], trace(state))
    route = routing.assess(calls, declaration=declaration(state, dataset=dataset))
    return Score(
        value=CORRECT if route.passed else INCORRECT,
        answer=route.observed,
        explanation=f"Loaded {route.observed}; accepts {', '.join(route.accepted)}",
    )


@scorer(metrics=[accuracy(), stderr()])
def route() -> Scorer:
    return score_route


def bound_route(*, dataset: Dataset) -> Scorer:
    return wraps(route())(partial(score_route, dataset=dataset))
