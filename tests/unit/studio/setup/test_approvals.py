"""Who is asked before a creature changes something, and who is not."""

from pathlib import Path

import pytest

from kohakuterrarium.builtins.tool_catalog import list_builtin_tools
from kohakuterrarium.studio.identity.module_defaults import (
    defaults_path,
    load_defaults,
    patch_defaults,
)
from kohakuterrarium.studio.setup import approvals, state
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
    assert state.load().approvals == "own"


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


def test_other_defaults_stay_out_of_the_gate_and_of_nobody():
    patch_defaults("plugin", "budget", {}, enabled=True)
    assert set(approvals.gate_defaults()["plugin"]) == {"permgate"}
    assert load_defaults()["plugin"] == {"budget": {"options": {}, "enabled": True}}


def test_tools_that_run_or_change_something_are_asked_about():
    known = set(list_builtin_tools())
    changing = {"bash", "python", "write", "edit", "multi_edit", "notebook_edit"}
    assert changing <= known
    assert not changing & set(approvals.UNASKED)
    assert not {"mcp_call", "group_add_node", "browser_act"} & set(approvals.UNASKED)
