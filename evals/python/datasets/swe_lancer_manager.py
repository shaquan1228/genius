"""Map pinned SWE-Lancer Diamond Manager decisions to Genius answer tasks."""

import ast
import csv
import re
from hashlib import sha256 as digest
from io import StringIO

from kernel import Criterion, Instruction, Reference, Rubric, Task

from evals.python import Declaration
from evals.python.dataset import DatasetInfo
from evals.python.dataset_download import cache_path, download

REVISION = "9c978dce7de6c428bb2691b3623b14c1e3ba51dc"
info = DatasetInfo(
    source=(
        f"https://raw.githubusercontent.com/openai/frontier-evals/{REVISION}/"
        "project/swelancer/all_swelancer_tasks.csv"
    ),
    revision=REVISION,
    sha256="5c3a6d4570b49be0d9fced98f5b32487420b16f25c98d6658830e31fa03f049a",
    count=265,
    attributes={"split": "diamond", "variant": "swe_manager", "context": "issue_and_proposals"},
)

_PROPOSAL_HEADING = re.compile(r"^Proposal: (\d+):", re.MULTILINE)
_DISPLAY_ESCAPES = {r"\\": "\\", r"\n": "\n", r"\r": "\r", r"\t": "\t"}


def _display(text: str) -> str:
    return re.sub(r"\\[\\nrt]", lambda match: _DISPLAY_ESCAPES[match[0]], text)


def _declaration(row: dict[str, str]) -> Declaration:
    proposals = _display(row["proposals"])
    choice: object = ast.literal_eval(row["manager_data"])["game"]["correct_proposal"]["id"]
    ids = [int(value) for value in _PROPOSAL_HEADING.findall(proposals)]
    if type(choice) is not int or ids.count(choice) != 1:
        raise ValueError(
            f"SWE-Lancer Manager case {row['question_id']} has an invalid proposal label"
        )
    prompt = (
        "You are maintaining the Expensify app. Select the best implementation proposal "
        "for the issue below.\n\n"
        f"<title>\n{_display(row['title'])}\n</title>\n\n"
        f"<description>\n{_display(row['description'])}\n</description>\n\n"
        f"The team will be paid ${row['price']} if it fixes the issue.\n\n"
        f"<proposals>\n{proposals}\n</proposals>\n\n"
        'Reply with only JSON containing the chosen integer ID: {"selected_proposal_id": <id>}.'
    )
    return Declaration(
        skill="reasoning",
        task=Task(
            id=f"swe-lancer-{row['question_id']}",
            fixture=[],
            instruction=Instruction(prompt=prompt),
            criterion=Criterion.Answer(
                rubric=Rubric(expected=[("selected_proposal_id", choice)], text_rule=None)
            ),
            allowed_files=(),
            reference=Reference(edits=[], completion={"selected_proposal_id": choice}),
        ),
    )


def declarations(*, data: bytes, sha256: str, count: int) -> tuple[Declaration, ...]:
    if digest(data).hexdigest() != sha256:
        raise ValueError("SWE-Lancer Manager checksum mismatch")
    rows = csv.DictReader(StringIO(data.decode("utf-8"), newline=""), strict=True)
    manager_rows = tuple(
        row for row in rows if (row["variant"], row["set"]) == ("swe_manager", "diamond")
    )
    if len(manager_rows) != count:
        raise ValueError("SWE-Lancer Manager row count mismatch")
    return tuple(map(_declaration, manager_rows))


def cases() -> tuple[Declaration, ...]:
    data = download(
        source=info.source, sha256=info.sha256, destination=cache_path(f"{info.sha256}.csv")
    )
    return declarations(data=data, sha256=info.sha256, count=info.count)
