"""Public compilation retains trusted declarations and canonical dataset identity."""

from collections.abc import Callable
from dataclasses import FrozenInstanceError, replace
from typing import assert_type, cast
from unittest.mock import patch

import pytest
from genius_bench import (
    Criterion,
    Predicate,
    Record,
    Reference,
    SourceFile,
    Task,
    Value,
    Verification,
)
from genius_bench import (
    ValidationError as DomainValidationError,
)
from pydantic import ValidationError

from evals.python import datasets
from evals.python.dataset import DatasetInfo
from evals.python.datasets import Case, Dataset
from evals.python.provenance import fingerprint
from evals.python.tests.declarations import (
    _copy_case,
    _copy_verifier,
    _declaration,
    _public_snapshot,
    _reference_files,
)
from evals.python.tests.projections import reference, verifier


def compile_dataset_exposes_canonical_public_cases() -> None:
    definition = _declaration()
    dataset = assert_type(datasets.compile_dataset(cases=(definition,)), Dataset)
    assert isinstance(dataset, Dataset)
    cases = assert_type(datasets.list_cases(selection=dataset), tuple[Case, ...])
    assert cases[0] is dataset.cases[definition.task.id]


def compiled_cases_separate_construction_from_public_projection() -> None:
    dataset = datasets.compile_dataset(cases=(_declaration(),))
    (case,) = datasets.list_cases(selection=dataset)
    assert not isinstance(case, Task)
    assert isinstance(case, Case)
    assert not hasattr(case, "reference")
    assert "verify.py" not in {artifact.path: artifact.contents for artifact in case.files}


def compiled_selection_reuses_the_compilation_snapshot() -> None:
    dataset = datasets.compile_dataset(cases=(_declaration(),))
    assert datasets.load_dataset(selection=dataset) is dataset


def compiled_records_retain_canonical_values() -> None:
    definition = _declaration()
    dataset = datasets.compile_dataset(cases=(definition,))
    assert fingerprint(dataset.records[definition.task.id]) == fingerprint(definition)
    assert datasets.list_cases(selection=dataset) == tuple(dataset.cases.values())


def fingerprints_distinguish_completion_types() -> None:
    definition = _declaration()
    completions = ("1", 1, 1.0, True, None, [1], {"value": 1})
    typed = {
        fingerprint(
            _copy_case(
                definition,
                reference=Reference(edits=[], completion=completion),
            )
        )
        for completion in completions
    }
    assert len(typed) == len(completions)


def fingerprints_follow_kernel_record_equality() -> None:
    repeated = _completion(Record(fields=[("a", 1), ("b", 2), ("a", 3)]))
    reordered = _completion({"b": 2, "a": 1})
    assert repeated.equal(other=reordered)
    assert fingerprint(repeated) == fingerprint(reordered)
    assert fingerprint(_completion({"a": 3, "b": 2})) != fingerprint(reordered)


def fingerprints_distinguish_all_and_any_predicates() -> None:
    checks = [("a", Predicate.Present(path=["a"]))]
    assert fingerprint(Predicate.All(checks=checks)) != fingerprint(Predicate.Any(checks=checks))


def words_predicate_exposes_word_bounds() -> None:
    assert Predicate.Words(path=["a"], min_words=1, max_words=2).to_python() == {
        "kind": "words",
        "path": ["a"],
        "min_words": 1,
        "max_words": 2,
    }


def invalid_submission_exposes_verification_kind() -> None:
    assert Verification.InvalidSubmission().to_python() == {"kind": "invalid_submission"}


def _completion(value: object) -> Value:
    return Reference(edits=[], completion=value).completion


@pytest.mark.parametrize("value", [object(), {"a": object()}, [object()]])
def fingerprints_reject_values_without_a_json_view(value: object) -> None:
    with pytest.raises(TypeError, match="Unsupported value"):
        fingerprint(value)


def _independent_datasets() -> tuple[Dataset, Dataset]:
    first = _declaration()
    original = first.task.checks()
    assert original is not None
    checks = _copy_verifier(original, stdin="different private stdin")
    second = _copy_case(
        first,
        criterion=Criterion.Code(verifier=checks),
        reference=Reference(
            edits=[SourceFile(path="main.py", contents="another fixed solution")],
            completion="another answer",
        ),
    )
    return datasets.compile_dataset(cases=(first,)), datasets.compile_dataset(cases=(second,))


def compilation_preserves_independent_public_inputs() -> None:
    a, b = _independent_datasets()
    assert _public_snapshot(datasets.list_cases(selection=a)) == _public_snapshot(
        datasets.list_cases(selection=b)
    )


def compiled_datasets_keep_their_own_verifier_input() -> None:
    original, modified = _independent_datasets()
    first = verifier("external", selection=original)
    second = verifier("external", selection=modified)
    assert first is not None
    assert first.stdin == "private stdin"
    assert second is not None
    assert second.stdin == "different private stdin"


def compiled_datasets_keep_their_own_reference_files() -> None:
    original, modified = _independent_datasets()
    first = reference("external", selection=original)
    second = reference("external", selection=modified)
    assert _reference_files(first) == {"main.py": "fixed"}
    assert _reference_files(second) == {"main.py": "another fixed solution"}


def compiled_metadata_queries_do_not_download() -> None:
    a, b = _independent_datasets()
    with patch("evals.python.datasets.humanevalplus._download") as download:
        assert datasets.describe_dataset(selection=a) is None
        a_provenance = datasets.load_dataset(selection=a)
        b_provenance = datasets.load_dataset(selection=b)
    download.assert_not_called()
    assert a_provenance.info is None
    assert b_provenance.info is None


def compiled_provenance_retains_python_metadata() -> None:
    definition = _declaration()
    info = DatasetInfo(
        source="python://external", revision="one", sha256="digest", count=1, attributes={}
    )
    original = datasets.compile_dataset(cases=(definition,), info=info)
    changed = datasets.compile_dataset(
        cases=(definition,), info=info.model_copy(update={"revision": "two"})
    )
    assert datasets.describe_dataset(selection=original) == info
    assert _public_snapshot(datasets.list_cases(selection=original)) == _public_snapshot(
        datasets.list_cases(selection=changed)
    )
    assert (
        datasets.load_dataset(selection=original).cases_hash
        != datasets.load_dataset(selection=changed).cases_hash
    )


def compilation_rejects_metadata_count_mismatch() -> None:
    info = DatasetInfo(
        source="python://external", revision="one", sha256="digest", count=1, attributes={}
    )
    with pytest.raises(ValueError, match="count"):
        datasets.compile_dataset(cases=(), info=info)


def compilation_provenance_retains_private_records() -> None:
    a, b = _independent_datasets()
    a_provenance = datasets.load_dataset(selection=a)
    b_provenance = datasets.load_dataset(selection=b)
    assert a_provenance.cases_hash != b_provenance.cases_hash


@pytest.fixture
def compiled() -> Dataset:
    return datasets.compile_dataset(cases=(_declaration(),))


def compiled_records_cannot_be_reassigned(compiled: Dataset) -> None:
    with pytest.raises(FrozenInstanceError):
        compiled.records = {}  # type: ignore[misc]


def compiled_record_map_rejects_writes(compiled: Dataset) -> None:
    with pytest.raises(TypeError):
        cast(dict[str, object], compiled.records)["external"] = "changed"


def compiled_case_map_rejects_writes(compiled: Dataset) -> None:
    with pytest.raises(TypeError):
        cast(dict[str, Case], compiled.cases)["external"] = compiled.cases["external"]


def compiled_case_files_reject_replacement(compiled: Dataset) -> None:
    with pytest.raises(TypeError):
        compiled.cases["external"].files[0] = SourceFile(path="main.py", contents="changed")  # type: ignore[index]


def empty_compilation_exposes_no_cases_or_records() -> None:
    dataset = datasets.compile_dataset(cases=())
    assert datasets.list_cases(selection=dataset) == ()
    assert dataset.records == {}


def compilation_rejects_duplicate_declarations() -> None:
    with pytest.raises(ValueError, match="unique"):
        datasets.compile_dataset(cases=(_declaration(), _declaration()))


def compilation_rejects_list_in_place_of_tuple() -> None:
    compile_dataset: Callable[..., Dataset] = datasets.compile_dataset
    with pytest.raises(ValidationError):
        compile_dataset(cases=[_declaration()])


def compilation_requires_private_declarations() -> None:
    compile_dataset: Callable[..., Dataset] = datasets.compile_dataset
    public_case = datasets.list_cases()[0]
    with pytest.raises(ValidationError):
        compile_dataset(cases=(public_case,))


def unknown_case_in_compiled_dataset_fails_closed() -> None:
    dataset = datasets.compile_dataset(cases=(_declaration(),))
    with pytest.raises(KeyError):
        datasets.load_dataset(selection=dataset).records["absent"]


def mismatched_record_identity_is_rejected() -> None:
    dataset = datasets.compile_dataset(cases=(_declaration(),))
    with pytest.raises(ValueError, match="record ID"):
        replace(dataset, records={"wrong-id": dataset.records["external"]})


def direct_dataset_construction_derives_public_cases_and_copies_records() -> None:
    definition = _declaration()
    records = {definition.task.id: definition}
    dataset = Dataset(records=records)
    before = dataset.cases_hash
    records.clear()
    assert datasets.list_cases(selection=dataset)[0].prompt == definition.task.instruction.prompt
    assert dataset.cases_hash == before
    with patch("evals.python.datasets._module", side_effect=AssertionError("reload")):
        assert datasets.load_dataset(selection=dataset) is dataset
        reference = datasets.get_reference(case_id=definition.task.id, selection=dataset)
        assert reference.completion == Value.String(value="done")


def direct_dataset_construction_validates_metadata_count() -> None:
    info = DatasetInfo(
        source="python://external", revision="one", sha256="digest", count=1, attributes={}
    )
    with pytest.raises(ValueError, match="count"):
        Dataset(records={}, info=info)


def native_task_rejects_reference_edits_outside_allowed_files() -> None:
    with pytest.raises(DomainValidationError, match="outside allowed_files"):
        _copy_case(_declaration(), allowed_files=())


def metadata_order_preserves_cached_provenance() -> None:
    case = _declaration()
    info = DatasetInfo(
        source="python://external",
        revision="one",
        sha256="digest",
        count=1,
        attributes={"first": "a", "second": "b"},
    )
    before = datasets.compile_dataset(cases=(case,), info=info)
    after = datasets.compile_dataset(
        cases=(case,),
        info=DatasetInfo(
            source=info.source,
            revision=info.revision,
            sha256=info.sha256,
            count=info.count,
            attributes={"second": "b", "first": "a"},
        ),
    )
    assert after is before
    assert after.cases_hash == before.cases_hash
