"""How the config of a sub-agent is read, and the settings that no longer do anything."""

import copy
import dataclasses

import pytest

from kohakuterrarium.modules.subagent.config import (
    ContextUpdateMode,
    OutputTarget,
    SubAgentConfig,
)


def test_a_config_survives_being_written_and_keeps_what_it_does_not_know():
    data = {
        "name": "x",
        "tools": ["read"],
        "modifying_tools": ["write", "edit", "write"],
        "extra": {"a": 1},
        "knob": 2,
    }
    before = copy.deepcopy(data)
    config = SubAgentConfig.from_dict(data)
    assert data == before
    assert config.modifying_tools == {"write", "edit"}
    assert config.extra == {"a": 1, "knob": 2}
    written = config.to_dict()
    assert written["modifying_tools"] == ["edit", "write"]
    again = SubAgentConfig.from_dict(written)
    assert (again.tools, again.modifying_tools) == (["read"], {"write", "edit"})


@pytest.mark.parametrize(
    "settings, parts",
    [
        ({"system_prompt": "BASE", "prompt_file": "sys.md"}, ["BASE"]),
        ({"prompt_file": "sys.md"}, ["FROM FILE"]),
        ({"prompt_file": "missing.md"}, ["You are a x sub-agent."]),
        ({}, ["You are a x sub-agent."]),
        ({"extra_prompt": "terse"}, ["You are a x sub-agent.", "terse"]),
        (
            {"prompt_file": "sys.md", "extra_prompt_file": "extra.md"},
            ["FROM FILE", "FROM EXTRA"],
        ),
        ({"memory_path": "mem"}, ["You are a x sub-agent.", "{folder}"]),
    ],
)
def test_where_the_prompt_comes_from(tmp_path, settings, parts):
    (tmp_path / "sys.md").write_text("FROM FILE", encoding="utf-8")
    (tmp_path / "extra.md").write_text("FROM EXTRA", encoding="utf-8")
    prompt = SubAgentConfig(name="x", **settings).load_prompt(tmp_path)
    places = [prompt.find(p.format(folder=tmp_path / "mem")) for p in parts]
    assert places[0] == 0 and places == sorted(places)
    assert (prompt == parts[0]) is (len(parts) == 1)


@pytest.mark.parametrize(
    "settings, warned",
    [
        ({"interactive": True, "context_mode": ContextUpdateMode.QUEUE_APPEND}, True),
        ({"interactive": True, "context_mode": "anything"}, True),
        ({"interactive": False, "context_mode": ContextUpdateMode.QUEUE_APPEND}, False),
        ({"return_as_context": True}, True),
        ({"return_as_context": False}, False),
        ({"output_to": OutputTarget.EXTERNAL, "output_module": "tts"}, True),
        ({"output_to": "anything"}, True),
        ({"output_module": "tts"}, True),
        ({}, False),
    ],
)
@pytest.mark.parametrize("build", [SubAgentConfig, None])
def test_a_setting_without_effect_is_said_once_and_left_out(
    settings, warned, build, caplog
):
    data = {"name": "chat", **settings}
    config = build(**data) if build else SubAgentConfig.from_dict(data)
    copy.deepcopy(config)
    dataclasses.replace(config, max_turns=2)
    SubAgentConfig.from_dict(config.to_dict())
    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(warnings) == warned
    assert all("chat" in r.getMessage() for r in warnings)
    assert config == SubAgentConfig(name="chat") and config.extra == {}
    assert not set(settings) & set(config.to_dict())
