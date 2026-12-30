"""Enforce the concern and integration dependency seams."""

import ast
import os
import re
import subprocess
import sys
from importlib import import_module
from importlib.metadata import distribution
from pathlib import Path

import genius_bench as native
import pytest

from evals.python import datasets, evaluation
from evals.python.datasets import Case
from evals.python.evaluation import Experiment

PYTHON_ROOT = Path(__file__).resolve().parents[1]


PUBLIC_OPERATIONS = {
    "datasets": {
        "clear_cache",
        "compile_dataset",
        "describe_dataset",
        "get_reference",
        "list_cases",
        "load_dataset",
    },
    "verification": {"verify", "validate_reference"},
    "execution": {"create_runtime", "allocated", "settle"},
    "evaluation": {
        "evaluate",
        "prepare_run",
        "validate_run",
        "resolve_settings",
        "resolve_experiment",
    },
    "comparison": {
        "compare_runs",
        "compare_summaries",
        "render_report",
    },
    "estimation": {"differences", "estimates"},
    "routing": {"assess"},
}
OWNER_TYPES = {
    "datasets": {"Case", "Dataset", "DatasetInfo", "Declaration", "Selection"},
    "verification": {"Diagnostic", "VerificationResult"},
    "execution": {"Execution", "Completion", "Environment", "Runtime", "Cleanup"},
    "evaluation": {
        "EvaluationSettings",
        "Experiment",
        "ModelPricing",
        "InstructionDelivery",
        "Profile",
        "VariantSettings",
    },
    "comparison": {
        "ComparisonRequest",
        "ComparisonReport",
        "RunSummary",
        "Contrast",
        "VariantRequest",
        "Measurement",
        "Objective",
    },
    "estimation": {"Estimate", "Metrics", "Trials"},
    "routing": {"NO_SKILL", "Call", "Route"},
}
PUBLIC_NAMES = {
    owner: names | PUBLIC_OPERATIONS.get(owner, set()) for owner, names in OWNER_TYPES.items()
}


def _nodes[T: ast.AST](path: Path, *, kind: type[T]) -> list[T]:
    return [node for node in ast.walk(ast.parse(path.read_text())) if isinstance(node, kind)]


def _imported(path: Path) -> set[str]:
    plain = {alias.name for node in _nodes(path, kind=ast.Import) for alias in node.names}
    named = {
        f"{node.module}.{alias.name}"
        for node in _nodes(path, kind=ast.ImportFrom)
        for alias in node.names
    }
    return plain | named


def _runtime_files() -> tuple[Path, ...]:
    return tuple(path for path in PYTHON_ROOT.rglob("*.py") if "tests" not in path.parts)


def only_standalone_drivers_use_subprocess() -> None:
    callers = {
        str(path.relative_to(PYTHON_ROOT))
        for path in _runtime_files()
        if "subprocess" in _imported(path)
    }
    assert callers == {
        "integrations/evalplus/verifier.py",
        "integrations/smoke/verifier.py",
        "integrations/hugging_face/source.py",
    }


def core_cannot_import_integrations_or_sdks() -> None:
    dependencies = {
        name
        for file in (
            "dataset.py",
            "datasets/__init__.py",
            "verification.py",
        )
        for name in _imported(PYTHON_ROOT / file)
    }
    assert not any(
        name.startswith(("evals.python.integrations", "inspect_ai", "huggingface_hub"))
        for name in dependencies
    )


def dataset_loader_has_no_provider_dispatch() -> None:
    assert not re.search(
        r"humaneval|evalplus|hugging|inspect_ai",
        (PYTHON_ROOT / "datasets/__init__.py").read_text(),
        re.I,
    )


def kernel_is_the_installed_package() -> None:
    installed = distribution("genius-bench-kernel").locate_file("genius_bench/__init__.py")
    assert Path(native.__file__).resolve() == Path(str(installed)).resolve()


def dataset_ingestion_has_no_global_drivers() -> None:
    assert not re.search(
        r"humaneval|evalplus|DRIVERS", (PYTHON_ROOT / "datasets/__init__.py").read_text()
    )


def inspect_integration_does_not_select_hugging_face() -> None:
    imports = {
        name
        for path in (PYTHON_ROOT / "integrations/inspect").glob("*.py")
        for name in _imported(path)
    }
    assert not any(name.startswith("evals.python.integrations.hugging_face") for name in imports)


@pytest.mark.parametrize(
    "prefix", ["evals.python.datasets._", "evals.python.tests", "genius_bench._"]
)
def runtime_consumers_use_public_namespaces(prefix: str) -> None:
    names = {name for path in _runtime_files() for name in _imported(path)}
    assert not any(name.startswith(prefix) for name in names)


@pytest.mark.parametrize("owner", PUBLIC_OPERATIONS)
def public_operations_use_native_calls_without_a_transport_layer(owner: str) -> None:
    path = PYTHON_ROOT / ("datasets/__init__.py" if owner == "datasets" else f"{owner}.py")
    assert "subprocess" not in _imported(path)


def integrations_do_not_import_sibling_implementations() -> None:
    for path in _runtime_files():
        if "integrations" not in path.parts:
            continue
        owner = path.relative_to(PYTHON_ROOT / "integrations").parts[0]
        prefix = f"evals.python.integrations.{owner}"
        assert all(
            not name.startswith("evals.python.integrations.") or name.startswith(prefix + ".")
            for name in _imported(path)
        ), str(path)


def hugging_face_owns_only_its_sdk() -> None:
    dependencies = {
        name
        for path in (PYTHON_ROOT / "integrations/hugging_face").glob("*.py")
        for name in _imported(path)
    }
    assert not any(
        name.startswith(("inspect_ai", "inspect_swe", "evals.python.contracts"))
        for name in dependencies
    )


@pytest.mark.parametrize(
    ("owner", "filename"), [("evalplus", "verifier.py"), ("smoke", "verifier.py")]
)
def framework_driver_is_standalone(owner: str, *, filename: str) -> None:
    path = PYTHON_ROOT / "integrations" / owner / filename
    assert {name.split(".")[0] for name in _imported(path)} <= sys.stdlib_module_names


def integrations_use_typed_public_operations_without_legacy_facades() -> None:
    obsolete = (
        "command.py",
        "commands.py",
        "queries.py",
        "evaluation_settings.py",
        "catalog.py",
        "transport.py",
        "_kernel.py",
        "contracts.py",
        "integrations/datasets/catalog.py",
        "integrations/datasets/commands.py",
        "integrations/inspect/commands.py",
        "integrations/inspect/datasets.py",
        "integrations/inspect/verification.py",
        "integrations/inspect/benchmarks.py",
    )
    assert not [name for name in obsolete if (PYTHON_ROOT / name).exists()]


@pytest.mark.parametrize("path", sorted((PYTHON_ROOT / "integrations").rglob("*.py")))
@pytest.mark.parametrize("owner", PUBLIC_NAMES)
def integrations_import_only_public_operations_and_types(path: Path, *, owner: str) -> None:
    allowed = {f"evals.python.{owner}.{name}" for name in PUBLIC_NAMES[owner]}
    owned = {name for name in _imported(path) if name.startswith(f"evals.python.{owner}.")}
    assert owned <= allowed


@pytest.mark.parametrize("path", sorted((PYTHON_ROOT / "integrations").rglob("*.py")))
def integrations_use_supported_owner_import_style(path: Path) -> None:
    source = path.read_text()
    assert _direct_owner_imports(source) == set()


def _direct_owner_imports(source: str) -> set[str]:
    plain = {
        alias.name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    return plain.intersection(f"evals.python.{owner}" for owner in PUBLIC_NAMES)


def _owner_aliases(source: str) -> dict[str, str]:
    aliases = {}
    for node in ast.walk(ast.parse(source)):
        match node:
            case ast.ImportFrom(module="evals.python", names=names):
                for alias in names:
                    aliases[alias.asname or alias.name] = alias.name
            case _:
                pass
    return aliases


def _qualified_attributes(source: str) -> list[tuple[str, str]]:
    return [
        (node.value.id, node.attr)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
    ]


def _unsupported_owner_attributes(
    qualified: list[tuple[str, str]], *, aliases: dict[str, str]
) -> set[str]:
    return {
        f"{aliases[name]}.{attribute}"
        for name, attribute in qualified
        if aliases.get(name) in PUBLIC_NAMES
        and attribute not in PUBLIC_OPERATIONS.get(aliases[name], set())
    }


@pytest.mark.parametrize("path", sorted((PYTHON_ROOT / "integrations").rglob("*.py")))
def integrations_qualify_only_public_operations(path: Path) -> None:
    source = path.read_text()
    violations = _unsupported_owner_attributes(
        _qualified_attributes(source), aliases=_owner_aliases(source)
    )
    assert violations == set()


@pytest.mark.parametrize(
    ("source", "direct", "unsupported"),
    [
        ("import evals.python.verification as v\nv.verify()", {"evals.python.verification"}, set()),
        ("from evals.python import verification as v\nv.verify()", set(), set()),
        ("from evals.python import execution as e\ne.Runtime()", set(), {"execution.Runtime"}),
        ("from evals.python.execution import Runtime", set(), set()),
        ("from evals.python import datasets as d\nd.record()", set(), {"datasets.record"}),
    ],
    ids=["direct-module-import", "public-call", "qualified-type", "type-import", "private-call"],
)
def owner_access_rules_identify_offending_imports_and_attributes(
    source: str, *, direct: set[str], unsupported: set[str]
) -> None:
    assert _direct_owner_imports(source) == direct
    violations = _unsupported_owner_attributes(
        _qualified_attributes(source), aliases=_owner_aliases(source)
    )
    assert violations == unsupported


@pytest.mark.parametrize("owner", PUBLIC_OPERATIONS)
def public_operations_are_defined_by_their_concern(owner: str) -> None:
    module = import_module(f"evals.python.{owner}")
    for name in PUBLIC_OPERATIONS[owner]:
        operation = getattr(module, name)
        assert operation.__module__ == module.__name__


@pytest.mark.parametrize("owner", PUBLIC_OPERATIONS)
def public_concerns_export_only_their_operations_and_types(owner: str) -> None:
    module = import_module(f"evals.python.{owner}")
    assert set(module.__all__) == PUBLIC_NAMES[owner]


@pytest.mark.parametrize("filename", ["dataset.py", "datasets/__init__.py"])
def query_concerns_do_not_import_execution_workflows(filename: str) -> None:
    imports = _imported(PYTHON_ROOT / filename)
    assert not any(
        name.startswith(
            tuple(f"evals.python.{owner}" for owner in ("execution", "evaluation", "verification"))
        )
        for name in imports
    )


def public_concerns_have_no_direct_sdk_imports() -> None:
    imports = {
        name
        for owner in PUBLIC_OPERATIONS
        for name in _imported(
            PYTHON_ROOT / ("datasets/__init__.py" if owner == "datasets" else f"{owner}.py")
        )
    }
    assert not any(
        name.startswith(("inspect_ai", "inspect_swe", "huggingface_hub")) for name in imports
    )


def query_concerns_do_not_compose_execution_adapters() -> None:
    assert not any(
        name.startswith("evals.python.integrations")
        for filename in ("datasets/__init__.py",)
        for name in _imported(PYTHON_ROOT / filename)
    )


@pytest.mark.parametrize("path", sorted((PYTHON_ROOT / "integrations").rglob("*.py")))
def integrations_import_public_namespaces_or_owned_types(path: Path) -> None:
    imports = [
        node
        for node in _nodes(path, kind=ast.ImportFrom)
        if str(node.module).startswith("evals.python")
    ]
    allowed = {f"evals.python.{owner}": names for owner, names in OWNER_TYPES.items()}
    allowed["evals.python"] = set(PUBLIC_NAMES) | {
        "FROZEN",
        "Identifier",
        "EVALS_ROOT",
        "REPO_ROOT",
        "Case",
        "Declaration",
        "Experiment",
        "Profile",
        "BASELINE",
        "GENIUS",
        "ROUTING",
    }
    assert all(
        len(node.names) == 1
        or {name.name for name in node.names} <= allowed.get(str(node.module), set())
        for node in imports
    )


def case_query_does_not_load_runner_sdks() -> None:
    script = """from evals.python import datasets, evaluation
from evals.python import execution, verification
import sys
assert datasets.list_cases()
assert not {'inspect_ai', 'inspect_swe', 'huggingface_hub'}.intersection(sys.modules)
print('kernel-only')
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=PYTHON_ROOT.parent.parent,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "kernel-only"


def native_import_preserves_child_environment_and_working_directory(tmp_path: Path) -> None:
    script = """import ctypes
import pathlib
import subprocess
import sys
libc = ctypes.CDLL(None)
libc.getenv.restype = ctypes.c_char_p
names = (b"PATH", b"PYTHONHOME", b"PYTHONPATH")
before = tuple(libc.getenv(name) for name in names)
from genius_bench import Predicate
assert Predicate.Present(path=["a"]).holds(observation={"a": 1})
assert tuple(libc.getenv(name) for name in names) == before
assert list(pathlib.Path.cwd().iterdir()) == []
subprocess.run([sys.executable, "-c", "import re, pathlib"], check=True)
"""
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(PYTHON_ROOT.parent.parent)},
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )


def public_domain_values_are_owner_types() -> None:
    assert not (PYTHON_ROOT / "_kernel.py").exists()
    assert isinstance(datasets.list_cases()[0], Case)
    assert isinstance(evaluation.resolve_settings(), Experiment)


@pytest.mark.parametrize("owner", PUBLIC_OPERATIONS)
def public_operations_do_not_reexport_native_types(owner: str) -> None:
    module = import_module(f"evals.python.{owner}")
    exported = set(vars(native)["__all__"]) & set(module.__all__)
    assert all(getattr(native, name) is not getattr(module, name) for name in exported)
