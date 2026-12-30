import hashlib
import json
from pathlib import Path

import pytest
from genius_bench import Criterion, Value
from pydantic import ValidationError

from evals.python import datasets
from evals.python.datasets import pokerbench


def _data(*rows: dict[str, object]) -> bytes:
    return json.dumps(list(rows), separators=(",", ":")).encode()


def declarations_assign_stable_ids_and_instruct_json_output() -> None:
    data = _data(
        {"instruction": "Preflop scenario", "output": "call"},
        {"instruction": "Another scenario", "output": "raise 2"},
    )
    records = pokerbench.declarations(
        split="preflop", data=data, sha256=hashlib.sha256(data).hexdigest(), count=2
    )
    first = records[0]
    assert tuple(record.task.id for record in records) == ("preflop-0000", "preflop-0001")
    assert first.task.instruction.prompt.endswith('Reply with only JSON: {"action":"<action>"}.')
    assert first.skill == "reasoning"


def answer_rubric_expects_the_annotated_action() -> None:
    data = _data({"instruction": "Scenario", "output": "call"})
    (record,) = pokerbench.declarations(
        split="preflop", data=data, sha256=hashlib.sha256(data).hexdigest(), count=1
    )
    assert isinstance(record.task.criterion, Criterion.Answer)
    assert record.task.criterion.rubric.expected == (("action", Value.String(value="call")),)


def answer_references_keep_the_annotated_action() -> None:
    data = _data({"instruction": "Scenario", "output": "call"})
    (record,) = pokerbench.declarations(
        split="preflop", data=data, sha256=hashlib.sha256(data).hexdigest(), count=1
    )
    completion = record.task.reference.completion
    assert isinstance(completion, Value.Record)
    assert dict(completion.fields)["action"] == Value.String(value="call")


def declarations_assign_ids_deterministically() -> None:
    data = _data({"instruction": "Scenario", "output": "check"})
    digest = hashlib.sha256(data).hexdigest()
    for _ in range(2):
        records = pokerbench.declarations(split="preflop", data=data, sha256=digest, count=1)
        ids = tuple(record.task.id for record in records)
        assert ids == ("preflop-0000",)


def public_projection_omits_private_answer_text() -> None:
    data = _data({"instruction": "Scenario", "output": "call"})
    (record,) = pokerbench.declarations(
        split="preflop", data=data, sha256=hashlib.sha256(data).hexdigest(), count=1
    )
    public = record.project()
    assert public.prompt.endswith('Reply with only JSON: {"action":"<action>"}.')
    assert "call" not in public.prompt


def public_projection_omits_private_answer_fields() -> None:
    data = _data({"instruction": "Scenario", "output": "call"})
    (record,) = pokerbench.declarations(
        split="preflop", data=data, sha256=hashlib.sha256(data).hexdigest(), count=1
    )
    public = record.project()
    assert len(public.files) == 0
    assert not hasattr(public, "criterion")
    assert not hasattr(public, "reference")


def declarations_reject_a_mismatched_checksum() -> None:
    data = _data({"instruction": "Scenario", "output": "check"})
    with pytest.raises(ValueError, match="PokerBench test split checksum mismatch"):
        pokerbench.declarations(split="postflop", data=data, sha256="0" * 64, count=1)


def declarations_reject_a_mismatched_row_count() -> None:
    data = _data({"instruction": "Scenario", "output": "check"})
    digest = hashlib.sha256(data).hexdigest()
    with pytest.raises(ValueError, match="PokerBench test split row count mismatch"):
        pokerbench.declarations(split="postflop", data=data, sha256=digest, count=2)


def postflop_declarations_use_postflop_ids() -> None:
    data = _data({"instruction": "Scenario", "output": "raise 2"})
    (record,) = pokerbench.declarations(
        split="postflop", data=data, sha256=hashlib.sha256(data).hexdigest(), count=1
    )
    assert record.task.id == "postflop-00000"


@pytest.mark.parametrize(
    ("data", "location", "error_type"),
    [
        pytest.param(b"not-json", (), "json_invalid", id="malformed-json"),
        pytest.param(
            _data({"instruction": "Scenario", "output": 7}),
            (0, "output"),
            "string_type",
            id="non-string-output",
        ),
    ],
)
def declarations_identify_invalid_input(
    data: bytes, *, location: tuple[int | str, ...], error_type: str
) -> None:
    digest = hashlib.sha256(data).hexdigest()
    with pytest.raises(ValidationError) as refusal:
        pokerbench.declarations(split="preflop", data=data, sha256=digest, count=1)

    errors = [(error["loc"], error["type"]) for error in refusal.value.errors()]
    assert errors == [(location, error_type)]


def dataset_metadata_pins_revision_total_count_and_license() -> None:
    assert pokerbench.info.revision == "7ac61f961c81a50fc0f667820b2fb0e432dfec0d"
    assert pokerbench.info.count == 11000
    assert pokerbench.info.attributes["license"] == "apache-2.0"


@pytest.mark.parametrize(
    ("split", "count", "filename", "checksum"),
    [
        pytest.param(
            "preflop",
            "1000",
            "preflop_1k_test_set_prompt_and_label.json",
            "221027a6dace36d4ab13eb6c54431d4522f33c24cc9390b36eb31baf2eb825b4",
            id="preflop",
        ),
        pytest.param(
            "postflop",
            "10000",
            "postflop_10k_test_set_prompt_and_label.json",
            "ba4fdbe4dbd0efa1f33b1a5c73fb4e194da3504bcb1a83e68d26392cd27f348c",
            id="postflop",
        ),
    ],
)
def split_metadata_pins_row_count_filename_and_checksum(
    split: str, *, count: str, filename: str, checksum: str
) -> None:
    attributes = pokerbench.info.attributes
    assert attributes[f"{split}_count"] == count
    assert attributes[f"{split}_filename"] == filename
    assert attributes[f"{split}_sha256"] == checksum


def cases_load_both_splits_through_the_dataset_loader(
    tmp_path: Path, *, monkeypatch: pytest.MonkeyPatch
) -> None:
    preflop = _data({"instruction": "Preflop scenario", "output": "call"})
    postflop = _data({"instruction": "Postflop scenario", "output": "raise 2"})
    sources = {
        "preflop": pokerbench.SplitSource(
            "preflop.json", hashlib.sha256(preflop).hexdigest(), 1, 4
        ),
        "postflop": pokerbench.SplitSource(
            "postflop.json", hashlib.sha256(postflop).hexdigest(), 1, 5
        ),
    }
    (tmp_path / "preflop.json").write_bytes(preflop)
    (tmp_path / "postflop.json").write_bytes(postflop)
    downloads: list[tuple[str, str, str, str]] = []

    def download(*, repo_id: str, filename: str, repo_type: str, revision: str) -> str:
        downloads.append((repo_id, filename, repo_type, revision))
        return str(tmp_path / filename)

    monkeypatch.setattr(pokerbench, "_SPLITS", sources)
    monkeypatch.setattr(pokerbench, "hf_hub_download", download)
    monkeypatch.setattr(
        pokerbench,
        "info",
        datasets.DatasetInfo(
            source="test",
            revision="test",
            sha256="test",
            count=2,
            attributes={},
        ),
    )
    datasets.clear_cache()
    try:
        dataset = datasets.load_dataset(selection="pokerbench")
    finally:
        datasets.clear_cache()
    assert tuple(dataset.records) == ("preflop-0000", "postflop-00000")
    assert downloads == [
        ("RZ412/PokerBench", "preflop.json", "dataset", "7ac61f961c81a50fc0f667820b2fb0e432dfec0d"),
        (
            "RZ412/PokerBench",
            "postflop.json",
            "dataset",
            "7ac61f961c81a50fc0f667820b2fb0e432dfec0d",
        ),
    ]
