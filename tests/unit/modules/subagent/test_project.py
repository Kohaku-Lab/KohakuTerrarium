"""Files of ``.kt/subagents`` as people write them."""

from pathlib import Path

import pytest

from kohakuterrarium.modules.subagent.project import read_project_subagents

READING = ["read", "glob", "grep", "tree"]


def _read(folder: Path, text: str, name: str = "a"):
    file = folder / ".kt/subagents" / f"{name}.md"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    found, notes = read_project_subagents([folder])
    return {key: one.config for key, one in found.items()}, notes


@pytest.mark.parametrize(
    ("lines", "wanted", "noted"),
    [
        ("", {"tools": READING, "can_modify": False, "model": None}, ""),
        ("tools: read, bash", {"tools": ["read", "bash"], "can_modify": True}, ""),
        ("tools: [read, read]", {"tools": ["read"]}, ""),
        ("tools: []", {"tools": []}, ""),
        ("tools: {read: true}", {"tools": READING}, "`tools`"),
        ("tools: [bash]\ncan_modify: false", {"can_modify": False}, ""),
        ("max_turns: 4\ntimeout: 2.5", {"max_turns": 4, "timeout": 2.5}, ""),
        ("max_turns: many", {"max_turns": 0}, "`max_turns`"),
        ("model: inherit", {"model": "inherit"}, ""),
        ("model: nobody-has-this", {"model": None}, "nobody-has-this"),
        ("plugins: [x]", {"plugins": []}, "`plugins`"),
        ("module: ./x.py", {"tools": READING}, "`module`"),
    ],
)
def test_a_setting_counts_or_the_user_hears_why_not(tmp_path, lines, wanted, noted):
    found, notes = _read(tmp_path, f"---\ndescription: b\n{lines}\n---\nDo it.")
    assert {key: getattr(found["a"], key) for key in wanted} == wanted
    assert (noted in " ".join(notes)) if noted else notes == []


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Just words.",
        "---\ndescription: b\n---\n",
        "---\nname: a b\ndescription: b\n---\nDo it.",
    ],
)
def test_a_file_that_cannot_be_used_is_left_out_with_a_reason(tmp_path, text):
    found, notes = _read(tmp_path, text)
    assert found == {} and len(notes) == 1


def test_a_readme_beside_them_is_none(tmp_path):
    assert _read(tmp_path, "What lies here.", "README") == ({}, [])
