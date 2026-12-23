"""Unit tests for :mod:`kohakuterrarium.core.config.history`."""

import copy
import json

import pytest

from kohakuterrarium.core.config.history import history_embedding
from kohakuterrarium.core.config.load import build_agent_config, load_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config, unpack_agent_config

A, B, C = (
    {"provider": "model2vec"},
    {"provider": "api", "model": "m"},
    {"provider": "none"},
)


@pytest.mark.parametrize(
    "blocks, expected",
    [
        ({"history": {"embedding": A}}, A),
        ({"memory": {"embedding": A}}, A),
        ({"history": {"embedding": B}, "memory": {"embedding": A}}, B),
        ({"memory": {"path": "notes"}}, None),
        ({"history": {"embedding": None}, "memory": None}, None),
        ({}, None),
    ],
)
def test_the_settings_a_config_gives(tmp_path, blocks, expected):
    config = build_agent_config({"name": "a", **blocks}, tmp_path)
    assert history_embedding(config) == expected
    moved = unpack_agent_config(pack_agent_config(config))
    assert history_embedding(moved) == expected


@pytest.mark.parametrize("child_key", ["memory", "history"])
@pytest.mark.parametrize("middle_key", ["memory", "history"])
@pytest.mark.parametrize("base_key", ["memory", "history"])
def test_the_nearest_config_wins_whatever_its_block_is_called(
    tmp_path, base_key, middle_key, child_key
):
    def write(name: str, key: str, embedding: dict, base: str | None) -> None:
        (tmp_path / name).mkdir()
        data = {"name": name, key: {"embedding": embedding}}
        if base:
            data["base_config"] = f"../{base}"
        (tmp_path / name / "config.json").write_text(json.dumps(data), encoding="utf-8")

    write("base", base_key, C, None)
    write("middle", middle_key, B, "base")
    write("child", child_key, A, "middle")

    assert history_embedding(load_agent_config(tmp_path / "middle")) == B
    assert history_embedding(load_agent_config(tmp_path / "child")) == A


def test_only_the_former_embedding_key_moves(tmp_path):
    given = {"name": "a", "memory": {"embedding": A, "path": "notes"}}
    before = copy.deepcopy(given)
    config = build_agent_config(given, tmp_path)
    assert (config.memory, config.history) == ({"path": "notes"}, {"embedding": A})
    assert given == before


def test_a_config_packed_by_an_older_version_is_read(tmp_path):
    packed = pack_agent_config(build_agent_config({"name": "a"}, tmp_path))
    packed.pop("history")
    packed["memory"] = {"embedding": A, "path": "notes"}
    before = copy.deepcopy(packed)
    config = unpack_agent_config(packed)
    assert (config.memory, config.history) == ({"path": "notes"}, {"embedding": A})
    assert packed == before
