"""What a recipe entry says of a creature that differs from its own config.

The expected entries are written by hand. ``base_config`` and the reader of recipes
are the real ones.
"""

from dataclasses import fields, replace

import pytest
import yaml

from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    OutputConfigItem,
    SpawnConfig,
    SubAgentConfigItem,
    ToolConfigItem,
    TriggerConfig,
)
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.terrarium.graph.manifest import parse_manifest
from kohakuterrarium.terrarium.recipe.written.differences import (
    config_differences,
    spawn_differences,
)
from kohakuterrarium.terrarium.recipe.written.graph import written_recipe
from kohakuterrarium.terrarium.recipe.written.own import OwnConfig, own_configs

OWN = """name: ann
system_prompt_file: prompt.md
llm: codex/gpt-6-astra
controller: {temperature: 0.5, llm: codex/gpt-6-astra}
tools: [read, {name: look, type: custom, module: look.py, class: Look}]
plugins: [{name: budget, options: {turns: 5}}]
compact: {threshold: 0.8, keep_recent_turns: 4}
memory: false
max_iterations: 9
skills: [a, b]
input: {type: cli, prompt: "> "}
triggers: [{type: context, prompt: Look.}]
"""


@pytest.fixture
def own(tmp_path):
    folder = tmp_path / "ann"
    folder.mkdir()
    (folder / "config.yaml").write_text(OWN, encoding="utf-8")
    (folder / "look.py").write_text("", encoding="utf-8")
    (folder / "prompt.md").write_text("You are ann.", encoding="utf-8")
    config = build_agent_config({"name": "ann", "base_config": "./ann"}, tmp_path)
    return OwnConfig("./ann", config, "You are ann.")


# What a person would write for the creature that they want.
@pytest.mark.parametrize(
    "entry",
    [
        "{}",
        "controller: {llm: codex/gpt-6-lumen}",
        "controller: {temperature: null, max_tokens: 100}",
        "system_prompt: Be brief.",
        "{prompt_mode: replace, system_prompt: You are bob.}",
        "tools: [bash]",
        "tools: [{name: read, options: {lines: 5}}]",
        "{tools: [bash], no_inherit: [tools]}",
        "no_inherit: [tools]",
        "plugins: [{name: budget, options: {turns: 7}}]",
        "compact: {threshold: 0.5}",
        "{compact: {threshold: 0.8}, no_inherit: [compact]}",
        "memory: {enabled: true}",
        "no_inherit: [max_iterations]",
        "skills: [c]",
        "{input: {type: none}, no_inherit: [input]}",
        "triggers: [{type: timer, name: t, options: {interval: 5}}]",
        "output_wiring: [bob, {to: cat, with_content: false}]",
        "subagents: [explore, {name: critic, tools: []}]",
    ],
)
def test_an_entry_says_only_what_differs(own, tmp_path, entry):
    wanted = yaml.safe_load(entry)
    live = build_agent_config(
        {"name": "ann", "base_config": "./ann", **wanted}, tmp_path
    )
    # Every creature of a terrarium has this one.
    live.default_plugins.append("goal")
    assert config_differences(live, own, {}) == wanted


_OTHER = {
    "variation_selections": {"speed": "fast"},
    "extra_body": {"a": {"b": 1}},
    "retry_policy": {"max_retries": 2},
    "outage": {"tries": 3},
    "tool_doc_mode": "full",
    "mcp_tool_listing": "full",
    "pwd_guard": "off",
    "service_tier": "flex",
    "reasoning_effort": "high",
    "startup_trigger": {"prompt": "Go."},
    "termination": {"max_turns": 3},
    "session_key": "here",
    "attention": {"shop": {"mode": "everyone"}},
    "memory": {"enabled": True},
    "history": {"embedding": {"provider": "none"}},
    "compact": {"threshold": 0.1},
    "framework_hint_overrides": {"output": "x"},
    "subagent_models": {"explore": "codex/gpt-6-lumen"},
    "child_models": {"kid": "codex/gpt-6-lumen"},
    "input": InputConfig(type="none", options={"a": 1}),
    "output": OutputConfig(
        type="none", named_outputs={"tts": OutputConfigItem(type="none")}
    ),
    "tools": [ToolConfigItem(name="bash", doc_mode="full")],
    "subagents": [SubAgentConfigItem(name="explore", description="d", tools=["read"])],
    "triggers": [TriggerConfig(type="context", prompt="p", options={"debounce_ms": 5})],
    "plugins": [{"name": "sandbox", "options": {"profile": "off"}}],
    "mcp_servers": [{"name": "s", "transport": "stdio", "command": "c"}],
    "output_wiring": [OutputWiringEntry(to="bob", prompt="p", allow_self_trigger=True)],
}
_PLACES = "name agent_path package_config_refs config_place notes llm_is_picked fallback_settings"
_TOLD_ELSEWHERE = "of_session spawn system_prompt_file prompt_context_files"


@pytest.mark.parametrize(
    "field",
    [
        one.name
        for one in fields(AgentConfig)
        if one.name not in f"{_PLACES} {_TOLD_ELSEWHERE}".split()
    ],
)
@pytest.mark.parametrize("based", [True, False])
def test_no_setting_of_a_creature_is_lost(own, tmp_path, field, based):
    """A field nobody taught the writer would start with its default instead."""
    if not based:
        own = OwnConfig("", build_agent_config({"name": "ann"}, tmp_path))
    before = getattr(own.config, field)
    if field in _OTHER:
        value = _OTHER[field]
    elif isinstance(before, bool):
        value = not before
    elif isinstance(before, list):
        value = ["other"]
    else:
        value = {"max_messages": 7, "skill_index_budget_bytes": 7}.get(field)
        numbers = {"temperature": 0.1, "max_tokens": 7, "max_iterations": 7}
        value = value or numbers.get(field, "other")
    live = replace(own.config, **{field: value})
    entry = {"name": "ann", **config_differences(live, own, {})}
    if based:
        entry["base_config"] = own.ref
    text = yaml.safe_dump(entry)
    again = build_agent_config(yaml.safe_load(text), tmp_path)
    assert pack_agent_config(again)[field] == pack_agent_config(live)[field]


def test_a_picked_model_wins_over_what_the_config_states(own):
    stated = replace(
        own.config, variation_selections={"reasoning": "low", "speed": "fast"}
    )
    live = replace(
        stated, llm_profile="codex/gpt-6-astra@reasoning=max", llm_is_picked=True
    )
    assert config_differences(live, OwnConfig("./ann", stated), {}) == {
        "controller": {
            "llm": "codex/gpt-6-astra@reasoning=max",
            "variation_selections": {"speed": "fast"},
        }
    }


@pytest.mark.parametrize(
    ("live", "own", "above", "wanted"),
    [
        ({}, {}, None, {}),
        ({"first": 6}, {}, {"first": 6}, {}),
        ({"first": 6}, {}, None, {"first": 6}),
        ({"first": 4}, {"first": 9}, {"first": 6}, {"first": 4}),
        ({"first": 6, "limit": 2}, {}, {"first": 6}, {"limit": 2}),
        ({}, {"limit": 99}, {}, {"limit": None}),
    ],
)
def test_limits_are_told_where_the_line_does_not_give_them(live, own, above, wanted):
    line = None if above is None else SpawnConfig(**above)
    found = spawn_differences(SpawnConfig(**live), SpawnConfig(**own), line)
    assert found == wanted


def _member(cid, folder, **more):
    config = build_agent_config({"name": cid, "base_config": "./ann"}, folder)
    return {
        "creature_id": f"{cid}_1",
        "name": cid,
        "config_snapshot": pack_agent_config(config) | more.pop("config", {}),
        "config_ref": "./ann",
        "pwd": str(folder),
        "is_privileged": False,
        **more,
    }


def test_names_channels_and_generations_of_an_older_graph(own, tmp_path):
    """Renamed creatures, a direct channel that was opened, a creator that left."""
    wires = [{"to": "ben_1"}, {"to": "ann"}, {"to": "root"}]
    raw = {
        "kind": "kohakuterrarium.live_graph",
        "version": 1,
        "revision": 1,
        "graph_id": "g",
        "creatures": [
            _member("ann", tmp_path, display_name="chief", generation=3),
            _member(
                "ben",
                tmp_path,
                parent_creature_id="ann_1",
                generation=4,
                output_log_size=100,
                config={"output_wiring": wires, "system_prompt": "Say ${HOME}."},
            ),
        ],
        "channels": [
            {"name": "ann", "direct": True, "creator": "ann_1"},
            {"name": "ben", "direct": True, "creator": "ben_1", "closed": False},
            {"name": "gone", "direct": True, "creator": "ann_1"},
        ],
        "listen": [["ann_1", "ann"], ["ben_1", "ben"], ["ben_1", "gone"]],
        "send": [["ben_1", "ann"]],
    }
    manifest = parse_manifest(raw)
    written = written_recipe(manifest, own_configs(manifest, tmp_path), name="old")
    chief, ben = written["terrarium"]["creatures"]
    assert chief == {"name": "chief", "base_config": "./ann", "generation": 3}
    prompt = ben.pop("system_prompt")
    assert ben == {
        "name": "ben",
        "base_config": "./ann",
        "parent": "chief",
        "channels": {"listen": ["gone"], "can_send": ["chief"]},
        "output_log": True,
        "prompt_mode": "replace",
        "output_wiring": ["ben", "chief", "root"],
    }
    assert written["terrarium"]["channels"] == {
        "ben": {"creator": "ben"},
        "gone": {"creator": "chief", "closed": True},
    }
    again = build_agent_config({"name": "ben", "system_prompt": prompt}, tmp_path)
    assert again.system_prompt == "Say ${HOME}."


def test_a_config_that_is_gone_is_written_whole(tmp_path):
    folder = tmp_path / "ann"
    folder.mkdir()
    (folder / "config.yaml").write_text("name: ann\ntools: [read]\n", "utf-8")
    member = _member("ann", tmp_path)
    (folder / "config.yaml").unlink()
    raw = {"kind": "kohakuterrarium.live_graph", "version": 1, "revision": 1}
    raw |= {"graph_id": "g", "creatures": [member], "channels": []}
    manifest = parse_manifest(raw | {"listen": [], "send": []})
    written = written_recipe(manifest, own_configs(manifest, tmp_path), name="old")
    assert written["terrarium"]["creatures"] == [{"name": "ann", "tools": ["read"]}]
