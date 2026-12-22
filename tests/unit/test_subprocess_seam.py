"""Unit tests for :mod:`kohakuterrarium.testing.subprocess_seam`."""

import json

import pytest

from kohakuterrarium.testing import subprocess_seam as seam
from kohakuterrarium.testing.llm import ScriptEntry


def test_script_entries_may_be_strings_or_entry_fields(tmp_path):
    path = tmp_path / "script.json"
    path.write_text(
        json.dumps(
            {
                "script": [
                    "plain",
                    {"response": "gated", "match": "key", "delay_per_chunk": 0.5},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert seam._load_script(path) == [
        "plain",
        ScriptEntry("gated", match="key", delay_per_chunk=0.5),
    ]


def test_unreadable_or_malformed_scripts_fall_back_to_ok(tmp_path):
    assert seam._load_script(tmp_path / "missing.json") == ["OK"]
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    assert seam._load_script(bad) == ["OK"]
    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"script": "nope"}), encoding="utf-8")
    assert seam._load_script(wrong) == ["OK"]


def test_a_factory_needs_a_script_at_the_start_and_reads_it_again_later(tmp_path):
    path = tmp_path / "script.json"
    with pytest.raises(OSError):
        seam.scripted_factory(str(path))
    path.write_text(json.dumps({"script": "nope"}), encoding="utf-8")
    with pytest.raises(ValueError, match="script"):
        seam.scripted_factory(str(path))
    path.write_text(json.dumps({"script": ["one"]}), encoding="utf-8")
    build = seam.scripted_factory(str(path))
    assert build("any", llm="arguments").script == [ScriptEntry("one")]
    path.write_text(json.dumps({"script": ["two"]}), encoding="utf-8")
    assert build().script == [ScriptEntry("two")]
