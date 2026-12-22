"""Unit tests for :mod:`kohakuterrarium.session.history.record_json`."""

import json

import pytest

from kohakuterrarium.session.history.record_json import RecordEncoder

PATH = [[1, 1], [2, 3]]
RECORDS = [
    {},
    {"parent_branch_path": PATH},
    {"type": "a", "parent_branch_path": PATH, "zz": 1},
    {"parent_branch_path": PATH, "a": {"é": [1.5, None, True]}},
    {"zz": "\u2028", "a": "x", "parent_branch_path": PATH},
    {"parent_branch_path": [], "a": 1},
    {"parent_branch_path": None, "a": 1},
    {"parent_branch_path": [[1, 1], "odd"], "a": 1},
    {"parent_branch_path": PATH, 1: "int key"},
    [1, 2],
    "text",
    None,
]
OPTIONS = [
    {},
    {"ensure_ascii": False},
    {"separators": (",", ":")},
    {"sort_keys": True, "default": str},
]


@pytest.mark.parametrize("options", OPTIONS)
def test_text_is_what_json_dumps_writes(options):
    encoder = RecordEncoder(**options)
    for record in RECORDS:
        try:
            expected = json.dumps(record, **options)
        except TypeError:
            with pytest.raises(TypeError):
                encoder.encode(record)
            continue
        assert encoder.encode(record) == expected


def test_a_shared_path_is_encoded_once(monkeypatch):
    encoder = RecordEncoder(sort_keys=True)
    encoded = []
    original = encoder._encoder.encode

    def counting(value):
        if isinstance(value, dict) and "parent_branch_path" in value:
            encoded.append(value)
        return original(value)

    monkeypatch.setattr(encoder._encoder, "encode", counting)
    other = [list(pair) for pair in PATH]
    for path in (PATH, PATH, PATH, other, other):
        record = {"content": "x", "parent_branch_path": path}
        assert encoder.encode(record) == json.dumps(record, sort_keys=True)
    assert len(encoded) == 2
