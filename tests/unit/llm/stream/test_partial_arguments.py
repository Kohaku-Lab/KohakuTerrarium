"""Unit tests for :mod:`kohakuterrarium.llm.stream.partial_arguments`."""

import json

import pytest

from kohakuterrarium.llm.stream.partial_arguments import partial_arguments

WHOLE = {
    "kind": "page",
    "data": {"a": [1, {"b": '"}'}], "n": None},
    "version": 12,
    "content": '<p class="x">\\ \n é 😀 </p>\u2028',
    "title": "End",
}


@pytest.mark.parametrize("ascii_only", [True, False])
def test_every_prefix_reads_as_a_prefix_of_the_whole(ascii_only):
    raw = json.dumps(WHOLE, ensure_ascii=ascii_only, indent=1)
    text = {key: value for key, value in WHOLE.items() if isinstance(value, str)}
    before: dict = {}
    for end in range(len(raw) + 1):
        found = partial_arguments(raw[:end])
        assert list(found) == list(text)[: len(found)]
        for key, value in found.items():
            assert text[key].startswith(value)
            assert value.startswith(before.get(key, ""))
            value.encode("utf-8")
        before = found
    assert before == text


@pytest.mark.parametrize(
    ("raw", "found"),
    [
        ("", {}),
        ("[1", {}),
        ('{"a": "x", b', {"a": "x"}),
        ('{"a": tru', {}),
        ('{"a": "one\ntwo', {"a": "one\ntwo"}),
        ('{"a": "\\ud83d', {"a": ""}),
        ('{"a": "\\q', {"a": ""}),
        ('{"a": ' + "[" * 100_000, {}),
    ],
)
def test_what_is_broken_ends_the_reading(raw, found):
    assert partial_arguments(raw) == found
