import asyncio
import inspect
from collections.abc import Iterator
from pathlib import Path

import pytest
from inspect_ai.util._sandbox.local import LocalSandboxEnvironment

__test__ = False


def pytest_pycollect_makeitem(collector: object, name: str, obj: object) -> list[object] | None:
    module = getattr(collector, "obj", None)
    if getattr(module, "__test__", True) is False:
        return []
    if inspect.isfunction(obj):
        if obj.__module__ != getattr(module, "__name__", None):
            return []
    elif callable(obj) and not inspect.isclass(obj):
        return []
    return None


@pytest.fixture
def candidate() -> Iterator[LocalSandboxEnvironment]:
    agent = LocalSandboxEnvironment()
    root = Path(agent.directory.name)
    try:
        asyncio.run(agent.exec(["mkdir", "workspace"]))
        yield agent
    finally:
        asyncio.run(
            LocalSandboxEnvironment.sample_cleanup(
                "test", None, {"default": agent}, interrupted=False
            )
        )
        assert not root.exists()
