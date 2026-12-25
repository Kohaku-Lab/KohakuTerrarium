"""``llm/openai/helpers.py``: usage, reasoning and stateful fields of compatible servers."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from openai.types import CompletionUsage

from kohakuterrarium.llm.openai.helpers import (
    delta_field,
    delta_field_present,
    extract_usage,
    merge_reasoning_detail_stream,
    normalize_stateful_assistant_fields,
    pack_reasoning_fields,
)

COUNTS = {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}
COUNTED = {**COUNTS, "cached_tokens": 0, "cache_write_tokens": 0}


@pytest.mark.parametrize(
    ("reported", "counted"),
    [
        ({}, {}),
        (
            {"prompt_tokens_details": {"cached_tokens": 2, "cache_write_tokens": 1}},
            {"cached_tokens": 2, "cache_write_tokens": 1},
        ),
        ({"completion_tokens_details": {"audio_tokens": 0}}, {}),
        (
            {"completion_tokens_details": {"reasoning_tokens": 1}},
            {"reasoning_tokens": 1},
        ),
        ({"cost": 0.0021}, {"cost_usd": 0.0021}),
        ({"cost": 0}, {"cost_usd": 0}),
        (
            {"cost": 0.001, "cost_details": {"upstream_inference_cost": 9}},
            {"cost_usd": 0.001},
        ),
        (
            {
                "cost": 0.001,
                "is_byok": True,
                "cost_details": {"upstream_inference_cost": 0.02},
            },
            {"cost_usd": 0.021},
        ),
        (
            {"cost": 0.001, "is_byok": True, "cost_details": None},
            {"cost_usd": 0.001},
        ),
        ({"cost": "free"}, {}),
    ],
)
def test_tokens_and_dollars_a_server_reports(reported, counted):
    usage = CompletionUsage.model_validate({**COUNTS, **reported})
    assert extract_usage(usage) == {**COUNTED, **counted}


def test_a_missing_count_is_zero_and_the_total_a_sum():
    assert extract_usage(None) == {}
    usage = SimpleNamespace(prompt_tokens=None, completion_tokens=2, total_tokens=None)
    assert extract_usage(usage) == {
        **COUNTED,
        "prompt_tokens": 0,
        "total_tokens": 2,
    }


FIELD = "reasoning_content"


@pytest.mark.parametrize(
    ("delta", "value", "present"),
    [
        (SimpleNamespace(model_extra={FIELD: "extra"}, **{FIELD: "a"}), "extra", True),
        (SimpleNamespace(model_extra={FIELD: ""}), "", True),
        ({FIELD: ""}, "", True),
        ({"other": 1}, None, False),
        (SimpleNamespace(**{FIELD: "a"}), "a", True),
        (SimpleNamespace(**{FIELD: None}), None, False),
        (SimpleNamespace(model_fields_set={FIELD}, **{FIELD: None}), None, True),
        (SimpleNamespace(), None, False),
    ],
)
def test_an_empty_field_that_was_sent_differs_from_none(delta, value, present):
    assert delta_field(delta, FIELD) == value
    assert delta_field_present(delta, FIELD) is present


def test_reasoning_is_kept_also_when_it_was_sent_empty():
    assert pack_reasoning_fields("", [], {}) == {}
    assert pack_reasoning_fields("t", [{"x": 1}], {"reasoning": "r"}) == {
        "reasoning_content": "t",
        "reasoning_details": [{"x": 1}],
        "reasoning": "r",
    }
    assert pack_reasoning_fields(
        "", [], {}, include_text=True, include_details=True
    ) == {"reasoning_content": "", "reasoning_details": []}


def test_a_field_one_answer_has_is_given_to_every_answer():
    first = {"role": "assistant", "content": "a1", "reasoning_details": [{"x": 1}]}
    user = {"role": "user", "content": "u"}
    second = {"role": "assistant", "content": "a2", "reasoning_content": "r"}
    messages = [first, user, second]
    before = deepcopy(messages)
    assert normalize_stateful_assistant_fields(messages) == [
        {**first, "reasoning_content": ""},
        user,
        {**second, "reasoning_details": []},
    ]
    assert messages == before
    for complete in ([user, {"role": "assistant", "content": "a"}], [user, second]):
        assert normalize_stateful_assistant_fields(complete) is complete


def words(text, index=0, **fields):
    return {"type": "reasoning.text", "index": index, "text": text, **fields}


def signature(value, index=0):
    return {"type": "reasoning.text", "index": index, "signature": value}


def hidden(call, data):
    return {"type": "reasoning.encrypted", "index": 0, "id": call, "data": data}


@pytest.mark.parametrize(
    ("pieces", "merged"),
    [
        ([words("I "), None, "garbage", words("think")], [words("I think")]),
        (
            [words("a", format="x"), signature("S"), signature("")],
            [words("a", format="x", signature="S")],
        ),
        (
            [words("a", id="r1"), words("b", id="r1")],
            [words("ab", id="r1")],
        ),
        (
            [words("a"), signature("A"), words("b", 1), signature("B", 1)],
            [words("a", signature="A"), words("b", 1, signature="B")],
        ),
        (
            [hidden("call_a", "A"), hidden("call_b", "B")],
            [hidden("call_a", "A"), hidden("call_b", "B")],
        ),
        (
            [words("a"), hidden("call_a", "A"), words("b")],
            [words("a"), hidden("call_a", "A"), words("b")],
        ),
    ],
)
def test_pieces_of_one_reasoning_block_are_joined_and_no_others(pieces, merged):
    before = deepcopy(pieces)
    blocks = []
    for piece in pieces:
        merge_reasoning_detail_stream(blocks, piece)
    assert blocks == merged
    assert pieces == before


@pytest.mark.parametrize(
    ("reported", "counts"),
    [
        # Reasoning that a service counts in the total alone is charged too.
        ({"completion_tokens": 5, "total_tokens": 90}, (10, 80, 0)),
        ({"completion_tokens": 5, "cached_tokens": 8}, (10, 5, 8)),
        ({"completion_tokens": 5, "prompt_cache_hit_tokens": 6}, (10, 5, 6)),
    ],
)
@pytest.mark.parametrize("as_dict", [True, False])
def test_what_services_count_in_their_own_way(reported, counts, as_dict):
    usage = {"prompt_tokens": 10, "total_tokens": 15, **reported}
    out = extract_usage(usage if as_dict else CompletionUsage(**usage))
    names = ("prompt_tokens", "completion_tokens", "cached_tokens")
    assert tuple(out[name] for name in names) == counts
