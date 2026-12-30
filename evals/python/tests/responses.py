import json
from pathlib import Path

import pytest
from genius_bench import Outcome, Verification
from pydantic import JsonValue

from evals.python.integrations.inspect.scoring import (
    decode_reply,
    decode_response,
    observed,
    representable,
    unrepresentable,
)


@pytest.mark.parametrize(
    "text",
    [
        '  {"choice":"B","reason":"Cheap"}  ',
        '```json\n{"choice":"B","reason":"Cheap"}\n```',
        '\u2003{"choice":"B","reason":"Cheap"}\u2003',
        'Cheap wins.\n\n{"choice":"B","reason":"Cheap"}',
        'TL;DR: B.\n\nObserved: cheap.\n\n```json\n{"choice":"B","reason":"Cheap"}\n```',
        '<think signature="[{&quot;text&quot;: {}}]">\n{"choice":"B","reason":"Cheap"}',
        'Need only JSON.{"choice":"B","reason":"Cheap"}',
        '{"choice":"A"} is wrong. {"choice":"B","reason":"Cheap"}',
    ],
    ids=[
        "plain",
        "fenced",
        "unicode-spaces",
        "final-paragraph",
        "final-fenced-paragraph",
        "leaked-reasoning",
        "same-line-prose",
        "restated-answer",
    ],
)
def json_and_fences_decode_to_native_values(text: str) -> None:
    assert decode_response(text) == {"choice": "B", "reason": "Cheap"}


@pytest.mark.parametrize(
    "text",
    [
        "```json\n{",
        "not JSON",
        "[" * 10_000 + "]" * 10_000,
        '{"choice":/*comment*/"B"}',
        '{"choice":"raw\nnewline"}',
        '{"choice":"B",}',
        '{"choice":"B"}\n\nThen I changed my mind.',
        "Prose first.\n\nnot JSON",
        "{" * 10_000,
    ],
    ids=[
        "unclosed-fence",
        "plain-text",
        "excessive-depth",
        "comment",
        "raw-newline",
        "trailing-comma",
        "trailing-prose",
        "invalid-final-paragraph",
        "unclosed-objects",
    ],
)
def malformed_candidates_produce_a_null_response(text: str) -> None:
    assert decode_response(text) is None


def ending_object_is_decoded_whole() -> None:
    assert decode_response('So: {"choice":{"id":"B"}}') == {"choice": {"id": "B"}}


def only_a_bare_or_fenced_reply_is_just_json() -> None:
    assert decode_reply('```json\n{"choice":"B"}\n```') == {"choice": "B"}
    assert decode_reply('Cheap wins.\n\n{"choice":"B"}') is None


@pytest.mark.parametrize("safe", [True, False])
def scalar_values_preserve_types_and_escaping(*, safe: bool) -> None:
    fields = {"state": 'quote" \\ \n é', "safe": safe, "empty": "", "count": 5, "ratio": 0.5}
    result = decode_response(json.dumps(fields))
    assert result == fields
    assert isinstance(result, dict)
    assert result["safe"] is safe


def duplicate_keys_keep_the_last_json_value() -> None:
    assert decode_response('{"choice":"A","choice":"B"}') == {"choice": "B"}


def nested_replies_decode_to_lists_and_records() -> None:
    reply = decode_response('{"items":[1,null,{"x":[]}]}')
    assert reply == {"items": [1, None, {"x": []}]}
    assert observed(reply) is reply


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (2**63, {"unrepresentable": "int"}),
        ({"count": -(2**64), "kept": 1}, {"count": {"unrepresentable": "int"}, "kept": 1}),
        ({1: "key"}, {"1": "key"}),
        ((1, 2**64), [1, {"unrepresentable": "int"}]),
        (object(), {"unrepresentable": "object"}),
    ],
)
def unrepresentable_parts_become_records_naming_their_type(
    data: object, *, expected: JsonValue
) -> None:
    assert observed(data) == expected


def _nested(depth: int, *, leaf: object) -> object:
    data = leaf
    for _ in range(depth):
        data = [data]
    return data


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (_nested(255, leaf=1), True),
        (_nested(255, leaf=[]), False),
        (_nested(254, leaf={"a": 1}), True),
        (_nested(254, leaf={"a": []}), False),
        (_nested(300, leaf=None), False),
        (-(2**63), True),
        (2**63 - 1, True),
        (2**63, False),
        (float("nan"), True),
        ({1: "key"}, False),
        (b"bytes", False),
        ({"set": {1}}, False),
    ],
    ids=[
        "deep-scalar",
        "deep-list",
        "deep-record",
        "deep-record-list",
        "too-deep",
        "min-int",
        "max-int",
        "overflow",
        "nan",
        "integer-key",
        "bytes",
        "nested-set",
    ],
)
def representability_matches_the_kernel(data: object, *, expected: bool) -> None:
    assert representable(data) is expected
    if expected:
        Outcome(changed_files=[], verification=Verification.Unchecked(), response=data, facts=[])
    else:
        with pytest.raises((TypeError, ValueError, OverflowError)):
            Outcome(
                changed_files=[], verification=Verification.Unchecked(), response=data, facts=[]
            )
    normalized = observed(data)
    Outcome(changed_files=[], verification=Verification.Unchecked(), response=normalized, facts=[])


def unrepresentable_names_the_channels_the_kernel_cannot_hold() -> None:
    channels = {"response": {"id": 2**64}, "trace": [], "state": {1: "key"}}
    assert unrepresentable(channels) == ["response", "state"]


def candidate_text_cannot_execute_code(tmp_path: Path) -> None:
    sentinel = tmp_path / "candidate-ran"
    assert decode_response(f'let () = let c = open_out "{sentinel}" in close_out c') is None
    assert not sentinel.exists()
