"""Who is asked before a creature changes something, and who is not."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin
from kohakuterrarium.builtins.tool_catalog import (
    get_builtin_tool,
    list_builtin_tools,
)
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.studio.identity.module_defaults import (
    defaults_path,
    load_defaults,
    patch_defaults,
)
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.utils.config_dir import config_dir


def _gate(*, watched: bool) -> dict:
    return load_defaults(watched=watched).get("plugin", {}).get("permgate", {})


def _save_a_session() -> Path:
    folder = config_dir() / "sessions"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "a.kohakutr"
    file.write_bytes(b"")
    return file


def test_a_new_install_asks_only_where_a_person_watches():
    assert approvals.asks() and not defaults_path().exists()
    assert approvals.decide()
    assert _gate(watched=True)["enabled"] is True
    assert _gate(watched=False) == {}
    _save_a_session()
    assert approvals.decide() and approvals.asks()


def test_an_install_in_use_keeps_working_without_questions():
    _save_a_session()
    assert not approvals.asks() and not approvals.decide()
    assert approvals.gate_defaults() == {}
    assert approvals.answered()


@pytest.mark.parametrize("enabled", [True, False])
def test_a_setting_made_by_hand_is_kept_for_every_session(enabled):
    options = {"allowlist": ["read"]}
    patch_defaults("plugin", "permgate", options, enabled=enabled)
    assert approvals.decide() is enabled
    for watched in (True, False):
        assert _gate(watched=watched)["options"]["allowlist"] == ["read"]
        assert _gate(watched=watched)["enabled"] is enabled


def test_turning_it_off_and_on_keeps_what_the_user_allowed():
    approvals.decide()
    patch_defaults("plugin", "permgate", {"allowlist": ["bash"]})
    approvals.choose(False)
    assert not approvals.asks()
    approvals.choose(True)
    assert approvals.asks()
    assert _gate(watched=True)["options"]["allowlist"] == ["bash"]
    assert _gate(watched=False) == {}


def test_the_question_of_setup_is_open_until_it_was_answered():
    assert not approvals.answered()
    approvals.decide()
    assert not approvals.answered() and approvals.asks()
    approvals.choose(True)
    assert approvals.answered()


def test_the_gate_edited_in_settings_ends_never():
    approvals.choose(False)
    patch_defaults("plugin", "permgate", {}, enabled=True)
    approvals.default_changed("tool", "bash", True)
    assert not approvals.asks()
    approvals.default_changed("plugin", "permgate", True)
    assert approvals.asks() and approvals.answered()


def test_other_defaults_stay_out_of_the_gate_and_of_nobody():
    patch_defaults("plugin", "budget", {}, enabled=True)
    assert set(approvals.gate_defaults()["plugin"]) == {"permgate"}
    assert load_defaults()["plugin"] == {"budget": {"options": {}, "enabled": True}}


@pytest.mark.parametrize("name", ["canvas", "canvas_image", "show_app"])
async def test_showing_something_is_never_asked_about(name):
    approvals.decide()
    gate = PermGatePlugin(**_gate(watched=True)["options"])
    agent = SimpleNamespace(output_router=None)
    asked = []
    context = PluginContext(agent_name="a", _host_agent=agent)
    context.emit_and_wait = lambda event, **_: asked.append(event)
    gate._context = context
    for tool in (get_builtin_tool(name), None):
        assert await gate.pre_tool_execute({}, tool_name=name, tool=tool) is None
    assert asked == []


def test_tools_that_run_or_change_something_are_asked_about():
    approvals.decide()
    gate = PermGatePlugin(**_gate(watched=True)["options"])
    tools = {name: get_builtin_tool(name) for name in list_builtin_tools()}
    passing = {name for name, tool in tools.items() if not gate._gates_tool(name, tool)}
    assert {"read", "glob", "grep", "tree", "info", "ask"} <= passing
    assert {"send_channel", "group_send", "web_search", "web_fetch"} <= passing
    assert {"group_channel", "group_wire"} <= passing
    changing = {"bash", "python", "write", "edit", "multi_edit", "notebook_edit"}
    changing |= {"mcp_call", "group_add_node", "group_remove_node", "browser_act"}
    assert changing <= set(tools) - passing
    # a harness names its own tools after ours and has no object for them
    assert not gate._gates_tool("read") and gate._gates_tool("bash")
    # a tool that takes the name of a reading one is judged by itself
    assert gate._gates_tool("read", tools["bash"])
    assert PermGatePlugin()._gates_tool("read", tools["read"])
    named = PermGatePlugin(gated_tools=["*", "read"], skip_unchanging=True)
    assert named._gates_tool("read", tools["read"])
