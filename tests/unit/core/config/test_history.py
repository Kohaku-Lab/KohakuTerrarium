"""Unit tests for :mod:`kohakuterrarium.core.config.history`."""

import pytest

from kohakuterrarium.core.config.history import history_embedding
from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config, unpack_agent_config

A, B = {"provider": "model2vec"}, {"provider": "api", "model": "m"}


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
