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
    {"parent_branch_path": [[1, 1], [2, 4]], "a": 1},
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
