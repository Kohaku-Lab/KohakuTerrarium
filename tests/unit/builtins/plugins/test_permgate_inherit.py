"""Unit tests for :mod:`kohakuterrarium.builtins.plugins.permgate.inherit`."""

from itertools import product
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.permgate.inherit import child_options
from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin

TOOLS = ("bash", "write", "read", "glob")
READING = ("read", "glob")
GATED = ([], ["*"], ["bash"], ["bash", "write"], ["*", "read"])
ALLOWED = ([], ["bash"], ["write", "read"], ["bash", "write"])
CONFIGS = [
    {"gated_tools": gated, "allowlist": allowed}
    for gated, allowed in product(GATED, ALLOWED)
]


def _asks(options):
    gate = PermGatePlugin(**options)
    return {
        name
        for name in (*TOOLS, "other")
        if gate._gates_tool(name, SimpleNamespace(changes_nothing=name in READING))
    }


@pytest.mark.parametrize("parent", CONFIGS)
def test_a_child_asks_wherever_either_of_the_two_asks(parent):
    for own in CONFIGS:
        assert _asks(child_options(parent, own)) == _asks(parent) | _asks(own), own


@pytest.mark.parametrize("parent", CONFIGS)
def test_tools_that_change_nothing_pass_only_where_both_let_them(parent):
    parent = {**parent, "skip_unchanging": True}
    for own in CONFIGS:
        skipping = {**own, "skip_unchanging": True}
        asked = _asks(child_options(parent, skipping))
        assert asked == _asks(parent) | _asks(skipping), own
        for one, other in ((parent, own), (own, parent)):
            assert _asks(child_options(one, other)) >= _asks(one) | _asks(other), own


@pytest.mark.parametrize("parent", CONFIGS)
def test_a_child_without_a_gate_asks_as_its_parent_does(parent):
    options = PermGatePlugin(**parent, timeout_s=5, surface="chat").options
    got = child_options(options, None)
    assert got == options
    got["allowlist"].append("rm")
    assert "rm" not in options["allowlist"]


@pytest.mark.parametrize(
    ("ours", "theirs", "expected"),
    [(None, None, None), (60, None, 60), (None, 30, 30), (60, 30, 30), (30, 60, 30)],
)
def test_the_shorter_wait_counts(ours, theirs, expected):
    assert child_options({"timeout_s": ours}, {"timeout_s": theirs})["timeout_s"] == (
        expected
    )


def test_the_child_may_choose_where_it_asks():
    assert child_options({"surface": "modal"}, {"surface": "chat"})["surface"] == "chat"
    assert child_options({"surface": "chat"}, {})["surface"] == "chat"


@pytest.mark.parametrize("called", ["search_history", "search_memory"])
@pytest.mark.parametrize("written", ["search_history", "search_memory"])
def test_a_renamed_tool_is_gated_under_either_name(called, written):
    assert PermGatePlugin(gated_tools=[written])._gates_tool(called)
    assert not PermGatePlugin(allowlist=[written])._gates_tool(called)
    # Allowed by the parent under one name, by the child under the other.
    options = child_options({"allowlist": [written]}, {"allowlist": [called]})
    assert not PermGatePlugin(**options)._gates_tool(called)
    options = child_options({"gated_tools": [written]}, {"gated_tools": ["read"]})
    assert PermGatePlugin(**options)._gates_tool(called)


def test_allowing_one_action_of_a_merged_tool_does_not_allow_the_others():
    gate = PermGatePlugin(allowlist=["group_stop_node"])
    assert gate._gates_tool("group_control_node")
    assert PermGatePlugin(
        gated_tools=["group_kill_node"], allowlist=["group_stop_node"]
    )._gates_tool("group_control_node")
    allowed = {"allowlist": ["group_stop_node"]}
    child = PermGatePlugin(**child_options(allowed, allowed))
    assert child._gates_tool("group_control_node")
    assert not PermGatePlugin(allowlist=["group_control_node"])._gates_tool(
        "group_stop_node"
    )


@pytest.mark.parametrize("now", CONFIGS)
@pytest.mark.parametrize("skips", [(False, False), (False, True), (True, True)])
def test_options_with_which_a_tool_passes_unasked_let_more_through(now, skips):
    now = {**now, "skip_unchanging": skips[0]}
    for then in CONFIGS:
        then = {**then, "skip_unchanging": skips[1]}
        more = PermGatePlugin(**now).lets_more_through(PermGatePlugin(**then).options)
        assert more >= bool(_asks(now) - _asks(then)), then
        if not any(skips):
            assert more == bool(_asks(now) - _asks(then)), then
