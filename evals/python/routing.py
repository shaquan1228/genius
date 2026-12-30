"""Grade which skill an agent chose, read back from its recorded tool calls."""

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from pydantic import JsonValue

from evals.python import Declaration

__all__ = ["NO_SKILL", "Call", "Route", "assess"]

type Call = Mapping[str, JsonValue]

NO_SKILL = "none"
# Codex keeps its bundled skills under skills/.system.
SKILL_FILE = re.compile(r"(?:^|[/\s'\"])skills/(?:\.system/)?([a-z][a-z0-9-]*)/SKILL\.md\b")


@dataclass(frozen=True, kw_only=True)
class Route:
    """The first skill the agent loaded and the skills its case accepts."""

    observed: str
    accepted: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return self.observed in self.accepted


def strings(value: JsonValue) -> Iterator[str]:
    """Every string inside a tool argument value, depth first."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list):
        for item in value.values() if isinstance(value, dict) else value:
            yield from strings(item)


def loaded_skills(call: Call) -> Iterator[str]:
    """The skills a call loads: a Skill tool's argument, or each SKILL.md path it names."""
    arguments = call.get("arguments")
    if call.get("name") == "Skill" and isinstance(arguments, dict):
        yield str(arguments.get("skill")).rpartition(":")[2]
    for text in strings(arguments):
        yield from SKILL_FILE.findall(text)


def assess(trace: Sequence[Call], *, declaration: Declaration) -> Route:
    """Grade the first skill loaded in a recorded trace."""
    return Route(
        observed=next((skill for call in trace for skill in loaded_skills(call)), NO_SKILL),
        accepted=declaration.accepted_skills or (declaration.skill,),
    )
