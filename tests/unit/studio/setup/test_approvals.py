"""Who is asked before a creature changes something, and who is not."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.plugin.base import PluginBlockError, PluginContext
from kohakuterrarium.studio.identity.module_defaults import (
    defaults_path,
    load_defaults,
    patch_defaults,
)
from kohakuterrarium.studio.setup import approvals


def _gate(*, watched: bool) -> dict:
    return load_defaults(watched=watched).get("plugin", {}).get("permgate", {})


def _save_a_session(sessions) -> None:
    sessions.mkdir()
    (sessions / "a.kohakutr").write_bytes(b"")


def test_a_new_install_asks_only_where_a_person_watches(sessions):
    assert approvals.asks() and not defaults_path().exists()
    assert approvals.decide()
    assert _gate(watched=True)["enabled"] is True
    assert _gate(watched=False) == {}
    _save_a_session(sessions)
    assert approvals.decide() and approvals.asks()


def test_an_install_in_use_keeps_working_without_questions(sessions):
    _save_a_session(sessions)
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


async def _asks(options: dict, name: str, tool=None) -> bool:
    """Whether a gate with ``options`` asks before the call; the user says no."""

    async def refuse(event, **_):
        return UIReply(event_id=event.id, action_id="deny")

    host = SimpleNamespace(output_router=None)
    context = PluginContext(agent_name="a", _host_agent=host)
    context.emit_and_wait = refuse
    gate = PermGatePlugin(**options)
    await gate.on_load(context)
    try:
        await gate.pre_tool_execute({}, tool_name=name, tool=tool)
    except PluginBlockError:
        return True
    return False


UNASKED = (
    "read glob grep tree info ask canvas canvas_image show_app"
    " send_channel group_send group_channel group_wire web_search web_fetch"
)
ASKED = (
    "bash python write edit multi_edit notebook_edit mcp_call group_add_node"
    " group_remove_node browser_act"
)


@pytest.mark.parametrize(
    "name, asked",
    [
        (name, asked)
        for asked in (False, True)
        for name in (UNASKED, ASKED)[asked].split()
    ],
)
async def test_only_what_runs_or_changes_something_is_asked_about(name, asked):
    approvals.decide()
    usual = _gate(watched=True)["options"]
    # A harness names its own tools after ours and has no object for them.
    for tool in (get_builtin_tool(name), None):
        assert await _asks(usual, name, tool) is asked


async def test_a_tool_is_judged_by_itself_and_one_that_is_named_is_asked_about():
    approvals.decide()
    usual, read = _gate(watched=True)["options"], get_builtin_tool("read")
    assert await _asks(usual, "read", get_builtin_tool("bash"))
    assert await _asks({}, "read", read)
    named = {"gated_tools": ["*", "read"], "skip_unchanging": True}
    assert await _asks(named, "read", read)
