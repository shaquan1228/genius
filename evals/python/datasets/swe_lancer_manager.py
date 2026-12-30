"""Map pinned SWE-Lancer Diamond Manager decisions to Genius answer tasks."""

import ast
import csv
import re
from hashlib import sha256 as digest
from io import StringIO

from genius_bench import Criterion, Instruction, Reference, Rubric, Task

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
_PROMPT = """\
You are maintaining the Expensify app. Select the best implementation proposal for the issue below.

<title>
{title}
</title>

<description>
{description}
</description>

The team will be paid ${price} if it fixes the issue.

<proposals>
{proposals}
</proposals>

Reply with only JSON containing the chosen integer ID: {{"selected_proposal_id": <id>}}."""


def _display(text: str) -> str:
    return re.sub(r"\\[\\nrt]", lambda match: _DISPLAY_ESCAPES[match[0]], text)


def _correct_proposal_id(row: dict[str, str], *, proposals: str) -> int:
    manager_data = ast.literal_eval(row["manager_data"])
    correct_proposal = manager_data["game"]["correct_proposal"]
    proposal_id: object = correct_proposal["id"]
    published_ids = [int(value) for value in _PROPOSAL_HEADING.findall(proposals)]
    if type(proposal_id) is not int or published_ids.count(proposal_id) != 1:
        raise ValueError(
            f"SWE-Lancer Manager case {row['question_id']} has an invalid proposal label"
        )
    return proposal_id


def _proposal_prompt(row: dict[str, str], *, proposals: str) -> str:
    return _PROMPT.format(
        title=_display(row["title"]),
        description=_display(row["description"]),
        price=row["price"],
        proposals=proposals,
    )


def _declaration(row: dict[str, str]) -> Declaration:
    proposals = _display(row["proposals"])
    choice = _correct_proposal_id(row, proposals=proposals)
    prompt = _proposal_prompt(row, proposals=proposals)
    task = Task(
        id=f"swe-lancer-{row['question_id']}",
        fixture=[],
        instruction=Instruction(prompt=prompt),
        criterion=Criterion.Answer(
            rubric=Rubric(expected=[("selected_proposal_id", choice)], text_rule=None)
        ),
        allowed_files=(),
        reference=Reference(edits=[], completion={"selected_proposal_id": choice}),
    )
    return Declaration(skill="reasoning", task=task)


def _manager_rows(data: bytes) -> list[dict[str, str]]:
    source = StringIO(data.decode("utf-8"), newline="")
    rows = csv.DictReader(source, strict=True)
    manager_rows = []
    for row in rows:
        if row["variant"] == "swe_manager" and row["set"] == "diamond":
            manager_rows.append(row)
    return manager_rows


def declarations(*, data: bytes, sha256: str, count: int) -> tuple[Declaration, ...]:
    if digest(data).hexdigest() != sha256:
        raise ValueError("SWE-Lancer Manager checksum mismatch")
    manager_rows = _manager_rows(data)
    if len(manager_rows) != count:
        raise ValueError("SWE-Lancer Manager row count mismatch")
    return tuple(_declaration(row) for row in manager_rows)


def cases() -> tuple[Declaration, ...]:
    data = download(
        source=info.source, sha256=info.sha256, destination=cache_path(f"{info.sha256}.csv")
    )
    return declarations(data=data, sha256=info.sha256, count=info.count)
