"""Validate schemas and keep the comparison's inputs controlled."""

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest
from genius_bench import (
    Criterion,
    Instruction,
    Reference,
    SourceFile,
    Task,
    Verifier,
)
from genius_bench import (
    ValidationError as DomainValidationError,
)
from pydantic import ValidationError

from evals.python import REPO_ROOT, datasets, evaluation
from evals.python.datasets import Case, Dataset, Declaration
from evals.python.evaluation import Experiment, InstructionDelivery, Profile
from evals.python.integrations.inspect import profiles
from evals.python.integrations.inspect.profiles import (
    REASONING_DOCUMENTS,
    content_hash,
    load_profile,
)
from evals.python.integrations.inspect.tasks import build_task
from evals.python.tests.declarations import _copy_case, _files, _reference_files, _reference_text
from evals.python.tests.projections import public_case, reference, verifier
from evals.python.tests.support import (
    choice_case as _choice_case,
)
from evals.python.tests.support import (
    timeout_case as _timeout_case,
)


def public_projection_uses_native_types() -> None:
    cases = datasets.list_cases()
    assert cases
    for case in cases:
        assert isinstance(case, Case)


def native_dataset_paths_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "suite.ml"
    path.write_text("let cases = []")
    operation = cast(Callable[..., Dataset], datasets.load_dataset)
    with pytest.raises(ValidationError):
        operation(selection=path)


@pytest.mark.parametrize("path", ["../outside.ml", "/outside.ml"])
def generated_paths_are_validated(path: str) -> None:
    declaration = _choice_case(case_id="paths", a=1, b=2)
    with pytest.raises(DomainValidationError):
        _copy_case(declaration, fixture=[SourceFile(path=path, contents="bad")])


def genius_profile_matches_the_experiment_treatment() -> None:
    spec = evaluation.resolve_settings()
    assert load_profile("genius", spec=spec).name == spec.profiles[1].name


def profiles_share_fixture_files() -> None:
    spec = evaluation.resolve_settings()
    documents = profiles.load_documents(spec)
    case = public_case("clear-task")
    files = {}
    for name in ("baseline", "genius"):
        profile = load_profile(name, spec=spec)
        (sample,) = profiles.samples(profile, cases=(case,), documents=documents)
        files[name] = cast(Mapping[str, str], sample.files)
    assert "workspace/receipt.py" in files["baseline"]
    shared = {path: files["genius"][path] for path in files["baseline"]}
    assert shared == files["baseline"]


@pytest.mark.parametrize(("name", "expected"), [("baseline", False), ("genius", True)])
def profile_mounts_its_selected_instructions(name: str, *, expected: bool) -> None:
    spec = evaluation.resolve_settings()
    (sample,) = profiles.samples(
        load_profile(name, spec=spec),
        cases=(public_case("clear-task"),),
        documents=profiles.load_documents(spec),
    )
    assert sample.files is not None
    has_instructions = any(path.startswith("instructions/") for path in sample.files)
    assert has_instructions is expected


def baseline_prompt_contains_only_the_case_prompt() -> None:
    spec = evaluation.resolve_settings()
    case = public_case("clear-task")
    prompt = profiles.prompt(
        load_profile("baseline", spec=spec), case=case, documents=profiles.load_documents(spec)
    )
    assert prompt == case.prompt


def genius_prompt_names_the_reasoning_skill() -> None:
    spec = evaluation.resolve_settings()
    case = public_case("clear-task")
    prompt = profiles.prompt(
        load_profile("genius", spec=spec), case=case, documents=profiles.load_documents(spec)
    )
    assert "../instructions/skills/reasoning/SKILL.md" in prompt


def samples_keep_task_ids_and_metadata() -> None:
    spec = evaluation.resolve_settings()
    cases = datasets.list_cases()
    samples = profiles.samples(
        load_profile("genius", spec=spec), cases=cases, documents=profiles.load_documents(spec)
    )
    assert [sample.id for sample in samples] == [case.case_id for case in cases]
    for sample in samples:
        assert sample.metadata == {"case_id": sample.id, "profile": "genius", "dataset": "smoke"}


def hash_tracks_contents_and_ignores_mapping_order() -> None:
    before = content_hash({"a": b"before", "b": b"before"})
    assert content_hash({"b": b"before", "a": b"before"}) == before
    assert content_hash({"a": b"after", "b": b"before"}) != before


def cases_200_cases_are_python_values() -> None:
    dataset = datasets.compile_dataset(
        cases=tuple(_timeout_case(case_id=f"timeout-{i}") for i in range(200))
    )
    cases = datasets.list_cases(selection=dataset)
    assert [case.case_id for case in cases] == [f"timeout-{i}" for i in range(200)]
    assert (
        _reference_files(reference(cases[199].case_id, selection=dataset))["config.py"]
        == "timeout_seconds = 30\n"
    )


def generated_artifacts_stay_out_of_sample_metadata() -> None:
    for sample in profiles.samples(
        load_profile(name="baseline", spec=evaluation.resolve_settings()),
        cases=datasets.list_cases(),
        documents=profiles.load_documents(evaluation.resolve_settings()),
    ):
        assert sample.metadata == {
            "case_id": sample.id,
            "profile": "baseline",
            "dataset": "smoke",
        }
        assert not any("heldout" in path for path in sample.files or {})


def duplicate_case_ids_are_rejected() -> None:
    definition = _choice_case(case_id="duplicate", a=10, b=8)
    with pytest.raises(ValueError, match="unique"):
        datasets.compile_dataset(cases=(definition, definition))


def native_projection_preserves_strings() -> None:
    text = 'quote" slash\\ newline\n tab\t return\r zero\x00 é'
    definition = _copy_case(
        _choice_case(case_id="escaped", a=10, b=8),
        instruction=Instruction(prompt=text),
    )
    dataset = datasets.compile_dataset(cases=(definition,))
    assert datasets.list_cases(selection=dataset)[0].prompt == text


def public_case_identity_cannot_be_reassigned() -> None:
    case = public_case("clear-task")
    with pytest.raises((AttributeError, TypeError)):
        case.case_id = "changed"  # type: ignore[misc]
    assert public_case("clear-task") is case


def public_case_files_are_immutable() -> None:
    case = public_case("clear-task")
    with pytest.raises(TypeError):
        case.files[0] = SourceFile(path="receipt.py", contents="changed")  # type: ignore[index]


def private_reference_files_are_immutable() -> None:
    edits = reference("clear-task").edits
    with pytest.raises(TypeError):
        edits[0] = SourceFile(path="receipt.py", contents="changed")  # type: ignore[index]


def verifier_input_is_immutable() -> None:
    checks = verifier("clear-task")
    assert checks is not None
    with pytest.raises((AttributeError, TypeError)):
        checks.stdin = "changed"  # type: ignore[misc]
    assert tuple(checks.inputs) == ("receipt.py",)


def compilation_cache_invalidates_when_declarations_change() -> None:
    definition = _choice_case(case_id="cache", a=10, b=8)
    first = datasets.compile_dataset(cases=(definition,))
    with patch(
        "subprocess.run",
        side_effect=AssertionError("Declarations must not compile code"),
    ) as compiler:
        assert datasets.compile_dataset(cases=(definition,)) is first
        assert compiler.call_count == 0
        changed = datasets.compile_dataset(cases=(_choice_case(case_id="cache", a=4, b=8),))
        assert json.loads(_reference_text(reference("cache", selection=changed)))["choice"] == "A"
        assert compiler.call_count == 0


def generic_python_case_exports_without_language_restriction() -> None:
    definition = Task(
        id="python-case",
        fixture=[SourceFile(path="solution.py", contents="print(42)")],
        instruction=Instruction(prompt="Return 42"),
        criterion=Criterion.Code(
            verifier=Verifier(
                inputs=("solution.py",),
                files=[SourceFile(path="grader.py", contents="trusted")],
                tools=[],
                command=("python3", "grader.py"),
                stdin="private",
                timeout_seconds=5,
            )
        ),
        allowed_files=("solution.py",),
        reference=Reference(edits=[], completion="done"),
    )
    dataset = datasets.compile_dataset(cases=(Declaration(skill="reasoning", task=definition),))
    case = datasets.list_cases(selection=dataset)[0]
    checks = verifier(case.case_id, selection=dataset)
    assert checks is not None
    assert (tuple(checks.inputs), tuple(checks.tools), tuple(checks.command)) == (
        ("solution.py",),
        (),
        ("python3", "grader.py"),
    )
    assert _files(checks.files) == {"grader.py": "trusted"}
    assert (checks.stdin, checks.timeout_seconds) == ("private", 5)


def experiment_configuration_reaches_tasks_and_profiles() -> None:
    before = evaluation.resolve_settings()
    spec = Experiment(
        profiles=tuple(
            Profile(
                name=item.name,
                preamble=item.preamble.replace("Apply that", "Follow that"),
                instructions=item.instructions,
            )
            for item in before.profiles
        ),
        epochs=7,
        message_limit=before.message_limit,
        cost_limit=before.cost_limit,
        time_limit=before.time_limit,
        cache=before.cache,
    )
    task = build_task(
        profile=profiles.load_profile("genius", spec=spec),
        spec=spec,
        agent="codex",
        catalog=datasets.load_dataset(selection="smoke"),
        documents=profiles.load_documents(spec),
    )
    assert (
        spec.epochs,
        task.epochs,
        "Follow that" in str(task.dataset[0].input),
        "Follow that" in profiles.load_profile("genius", spec=spec).preamble,
    ) == (7, 7, True, True)
    assert evaluation.resolve_settings().epochs == before.epochs


def record_updates_cannot_bypass_kernel_validation() -> None:
    definition = _timeout_case(case_id="updated")
    with pytest.raises(DomainValidationError, match="read files missing from the fixture"):
        _copy_case(definition, fixture=[])


@pytest.mark.parametrize(("mode", "includes_contents"), [("manifest", False), ("inline", True)])
@pytest.mark.parametrize("name", REASONING_DOCUMENTS)
def delivery_prompt_references_each_document(
    mode: InstructionDelivery, *, includes_contents: bool, name: str
) -> None:
    spec = evaluation.resolve_settings()
    case = datasets.list_cases()[0]
    prompt = profiles.prompt(
        load_profile("genius", spec=spec),
        case=case,
        delivery=mode,
        instruction_root="/eval/instructions",
        documents=profiles.load_documents(spec),
    )
    assert prompt.endswith(case.prompt)
    assert f"/eval/instructions/{name}" in prompt
    document = (REPO_ROOT / name).read_text()
    assert (document in prompt) is includes_contents


@pytest.mark.parametrize("mode", ["manifest", "inline"])
def baseline_prompt_is_the_case_prompt_in_each_delivery_mode(mode: InstructionDelivery) -> None:
    spec = evaluation.resolve_settings()
    case = datasets.list_cases()[0]
    prompt = profiles.prompt(
        load_profile("baseline", spec=spec),
        case=case,
        delivery=mode,
        documents=profiles.load_documents(spec),
    )
    assert prompt == case.prompt


@pytest.mark.parametrize("mode", ["manifest", "inline"])
def rendering_a_delivery_prompt_preserves_mounted_files(mode: InstructionDelivery) -> None:
    spec = evaluation.resolve_settings()
    case = datasets.list_cases()[0]
    profile = load_profile("genius", spec=spec)
    documents = profiles.load_documents(spec)
    (before,) = profiles.samples(profile, cases=(case,), documents=documents)
    profiles.prompt(
        profile,
        case=case,
        delivery=mode,
        instruction_root="/eval/instructions",
        documents=documents,
    )
    (after,) = profiles.samples(profile, cases=(case,), documents=documents)
    assert before.files is not None
    assert after.files == before.files


def delivery_rejects_unimplemented_skill_instead_of_silently_changing_it() -> None:
    with pytest.raises(ValueError, match="reasoning only"):
        profiles.prompt(
            load_profile(name="genius", spec=evaluation.resolve_settings()),
            case=datasets.list_cases()[1],
            delivery="inline",
            documents=profiles.load_documents(evaluation.resolve_settings()),
        )


def cases_hash_tracks_the_installed_kernel_source() -> None:
    dataset = datasets.load_dataset()
    with patch("evals.python.dataset.source_hash", return_value="changed"):
        assert Dataset(records=dataset.records).cases_hash != dataset.cases_hash
