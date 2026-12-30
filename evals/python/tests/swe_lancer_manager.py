import csv
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from genius_bench import Outcome, Verification

from evals.python import Declaration, datasets
from evals.python.dataset import DatasetInfo
from evals.python.datasets import swe_lancer_manager
from evals.python.integrations.inspect.tasks import baseline


def _row(*, variant: str, split: str, choice: object = 7) -> dict[str, str]:
    return {
        "question_id": "12345-manager-0",
        "variant": variant,
        "set": split,
        "title": "Fix résumé rendering",
        "description": r"Rendering fails.\nKeep the public API stable.",
        "price": "250",
        "proposals": (
            r"Proposal: 0:\nRewrite it.\nProposal: 0:\nRetry.\n" r"Proposal: 7:\nKeep the API."
        ),
        "manager_data": repr({"game": {"correct_proposal": {"id": choice, "private": "gold"}}}),
    }


def _encode_csv(rows: tuple[dict[str, str], ...]) -> bytes:
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


def _csv(*, choice: object = 7) -> bytes:
    rows = (
        _row(variant="ic_swe", split="diamond"),
        _row(variant="swe_manager", split="other"),
        _row(variant="swe_manager", split="diamond", choice=choice),
    )
    return _encode_csv(rows)


@pytest.fixture
def manager_case() -> Declaration:
    data = _csv()
    (record,) = swe_lancer_manager.declarations(data=data, sha256=sha256(data).hexdigest(), count=1)
    return record


def _pin_test_release(
    data: bytes, *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> DatasetInfo:
    info = swe_lancer_manager.info.model_copy(
        update={"sha256": sha256(data).hexdigest(), "count": 1}
    )
    monkeypatch.setattr(swe_lancer_manager, "info", info)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    return info


def cases_use_the_standard_inspect_path(tmp_path: Path, *, monkeypatch: pytest.MonkeyPatch) -> None:
    data = _csv()
    info = _pin_test_release(data, tmp_path=tmp_path, monkeypatch=monkeypatch)
    with patch("urllib.request.urlopen", return_value=BytesIO(data)) as download:
        catalog = datasets.load_dataset(selection="swe_lancer_manager")
        inspect_task = baseline(dataset="swe_lancer_manager")
    download.assert_called_once_with(info.source, timeout=60)
    (sample,) = inspect_task.dataset
    assert sample.id == "swe-lancer-12345-manager-0"
    assert sample.target == ""
    assert sample.input == catalog.cases["swe-lancer-12345-manager-0"].prompt


def public_prompt_preserves_the_issue_and_proposals_without_the_label(
    manager_case: Declaration,
) -> None:
    prompt = manager_case.project().prompt
    expected = (
        "résumé",
        "Rendering fails.\nKeep the public API stable.",
        "Proposal: 0:\nRewrite it.\nProposal: 0:\nRetry.",
        '"selected_proposal_id"',
    )
    assert all(text in prompt for text in expected)
    assert "gold" not in prompt
    assert "manager_data" not in prompt


def native_rubric_scores_the_selected_proposal_id(manager_case: Declaration) -> None:
    task = manager_case.task
    assert dict(task.grade_reference(verification=Verification.Unchecked())) == {
        "correctness": True,
        "scope": True,
    }
    wrong = Outcome(
        response={"selected_proposal_id": 0},
        changed_files=[],
        verification=Verification.Unchecked(),
        facts=(),
    )
    assert dict(task.grade(outcome=wrong)) == {"correctness": False, "scope": True}


def declarations_check_the_checksum_and_manager_split_count() -> None:
    data = _csv()
    with pytest.raises(ValueError, match="checksum"):
        swe_lancer_manager.declarations(data=data, sha256="wrong", count=1)
    with pytest.raises(ValueError, match="count"):
        swe_lancer_manager.declarations(data=data, sha256=sha256(data).hexdigest(), count=2)


@pytest.mark.parametrize("choice", [True, 99, 0])
def declarations_require_one_unambiguous_integer_answer(*, choice: object) -> None:
    data = _csv(choice=choice)
    with pytest.raises(ValueError, match="proposal"):
        swe_lancer_manager.declarations(data=data, sha256=sha256(data).hexdigest(), count=1)
