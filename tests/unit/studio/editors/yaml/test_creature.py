"""Unit tests for :mod:`kohakuterrarium.studio.editors.yaml.creature`."""

import pytest

from kohakuterrarium.studio.editors.yaml.creature import (
    load_creature_file,
    merge_yaml_text,
    save_creature_merged,
)

FORMER = """\
name: probe
# What it remembers
memory:
  embedding:
    provider: api  # hosted
    model: big

# What it can do
tools: []
"""


@pytest.mark.parametrize(
    "keys, left",
    [
        (["look"], ["look: onyx  # dark\n"]),
        (["tools"], ["tools:\n  - name: read\n"]),
        (["text"], ["text: |\n  one\n\n  # two\n"]),
        (["engine", "model"], ["  model: big\n"]),
        (["only", "one"], ["only:\n  one: 1\n"]),
        (["nothing", "here"], []),
    ],
)
def test_a_removed_setting_leaves_the_comments_of_the_others(tmp_path, keys, left):
    text = (
        "name: probe\n"
        "text: |\n  one\n\n  # two\n"
        "# How it looks\nlook: onyx  # dark\n\n"
        "# What it can do\ntools:\n  - name: read\n"
        "# How it thinks\nengine:\n  model: big\n  # Rarely needed\n  effort: low\n"
        "only:\n  one: 1\n# The end\n"
    )
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    save_creature_merged(path, {}, [keys])
    for gone in left:
        text = text.replace(gone, "")
    assert path.read_text(encoding="utf-8") == text


class TestFormerEmbeddingPlace:
    def test_a_file_reads_as_history(self, tmp_path):
        path = tmp_path / "config.yaml"
        path.write_text(FORMER, encoding="utf-8")
        data = load_creature_file(path)
        assert data["history"] == {"embedding": {"provider": "api", "model": "big"}}
        assert "memory" not in data
        assert path.read_text(encoding="utf-8") == FORMER

    @pytest.mark.parametrize("key", ["history", "memory"])
    def test_a_save_writes_history_and_keeps_order_and_comments(self, tmp_path, key):
        path = tmp_path / "config.yaml"
        path.write_text(FORMER, encoding="utf-8")
        patch = {key: {"embedding": {"model": "small"}}}
        save_creature_merged(path, patch)
        assert path.read_text(encoding="utf-8") == FORMER.replace(
            "memory:", "history:"
        ).replace("big", "small")
        assert patch == {key: {"embedding": {"model": "small"}}}

    def test_other_memory_settings_stay(self):
        text = "memory:\n  embedding:\n    provider: api\n  path: notes\ntools: []\n"
        assert merge_yaml_text(text, {"name": "x"}) == (
            "memory:\n  path: notes\nhistory:\n  embedding:\n    provider: api\n"
            "tools: []\nname: x\n"
        )

    def test_history_in_the_same_file_wins(self):
        text = (
            "memory:\n  embedding:\n    provider: api\n"
            "history:\n  embedding:\n    provider: none\n"
        )
        assert merge_yaml_text(text, {}) == (
            "history:\n  embedding:\n    provider: none\n"
        )

    def test_a_new_file_is_only_the_patch(self, tmp_path):
        path = tmp_path / "config.yaml"
        save_creature_merged(path, {"name": "x"})
        assert path.read_text(encoding="utf-8") == "name: x\n"
        assert load_creature_file(path) == {"name": "x"}
