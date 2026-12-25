"""Unit tests for :mod:`kohakuterrarium.modules.sandbox.inherit`."""

import sys

import pytest

from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.modules.sandbox.inherit import child_options
from kohakuterrarium.modules.sandbox.presets import READ_ONLY, SHELL, WORKSPACE

PARENT = {
    "enabled": True,
    "backend": "auto",
    "profile": "WORKSPACE",
    "fs_read": "broad",
    "fs_write": "workspace",
    "network": "default",
    "syscall": "default",
    "fs_deny": ["~/secret"],
    "fs_write_allow": ["~/.ssh/sockets"],
    "network_allowlist": [],
    "os_enforce": "auto",
    "locked": True,
    "blocked_tools": ["bash"],
}


def _child(configured, child_profile=WORKSPACE, parent=PARENT, may_write=False):
    return child_options(
        parent,
        configured,
        parent_profile=WORKSPACE,
        child_profile=child_profile,
        parent_may_write=lambda path: may_write,
        parent_dir="/work/lead",
        child_dir="/work/kid",
    )


class TestChildOptions:
    def test_a_child_that_sets_nothing_gets_the_parents_options(self):
        assert _child({}) == PARENT

    def test_a_child_cannot_loosen_an_axis(self):
        got = _child({"fs_write": "broad", "profile": "SHELL"}, child_profile=SHELL)
        assert got["fs_write"] == "workspace"
        assert got["fs_read"] == "broad"
        assert got["network"] == "allow"
        assert got["syscall"] == "fs"
        assert got["profile"] == "WORKSPACE"

    def test_a_child_can_tighten_an_axis(self):
        got = _child({"profile": "READ_ONLY"}, child_profile=READ_ONLY)
        assert got["fs_write"] == READ_ONLY.fs_write == "deny"
        assert got["network"] == READ_ONLY.network

    def test_only_the_axes_the_child_sets_are_compared(self):
        configured = {"network": "deny"}
        got = _child(configured, child_profile=WORKSPACE.with_overrides(network="deny"))
        assert got["network"] == "deny"
        assert got["fs_write"] == "workspace"
        assert got["fs_read"] == "broad"

    def test_enforcement_can_only_get_stricter(self):
        got = _child({"backend": "off", "os_enforce": "off", "locked": False})
        assert (got["backend"], got["os_enforce"], got["locked"]) == (
            "auto",
            "auto",
            True,
        )
        loose_parent = {**PARENT, "backend": "audit", "os_enforce": "off"}
        got = _child({"backend": "auto", "os_enforce": "require"}, parent=loose_parent)
        assert (got["backend"], got["os_enforce"]) == ("auto", "require")

    def test_a_child_can_lock_itself_under_an_unlocked_parent(self):
        got = _child({"locked": True}, parent={**PARENT, "locked": False})
        assert got["locked"] is True

    def test_deny_lists_and_blocked_tools_add_up(self):
        got = _child({"fs_deny": ["~/more", "~/secret"], "blocked_tools": ["write"]})
        assert got["fs_deny"] == ["~/secret", "~/more"]
        assert got["blocked_tools"] == ["bash", "write"]

    def test_a_write_exception_needs_the_parents_reach(self):
        configured = {"fs_write_allow": ["~/elsewhere"]}
        assert _child(configured)["fs_write_allow"] == ["~/.ssh/sockets"]
        assert _child(configured, may_write=True)["fs_write_allow"] == [
            "~/.ssh/sockets",
            "~/elsewhere",
        ]

    def test_allowlists_intersect(self):
        parent = {**PARENT, "network_allowlist": ["a.test", "B.test"]}
        assert _child({}, parent=parent)["network_allowlist"] == ["a.test", "b.test"]
        got = _child({"network_allowlist": ["b.test", "c.test"]}, parent=parent)
        assert got["network_allowlist"] == ["b.test"]
        got = _child({"network_allowlist": ["c.test"]})
        assert got["network_allowlist"] == ["c.test"]

    def test_allowlists_with_no_common_host_close_the_network(self):
        parent = {**PARENT, "network_allowlist": ["a.test"]}
        got = _child({"network_allowlist": ["c.test"]}, parent=parent)
        assert got["network_allowlist"] == []
        assert got["network"] == "deny"

    def test_an_option_the_parent_lacks_is_not_invented(self):
        assert "host_api" not in _child({"host_api": "allow"})
        got = _child({"host_api": "allow"}, parent={**PARENT, "host_api": "deny"})
        assert got["host_api"] == "deny"

    def test_an_unknown_level_keeps_the_parents_value(self):
        assert _child({"backend": "strange"})["backend"] == "auto"

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX path literals")
    def test_relative_write_exceptions_name_the_same_place_for_both(self):
        parent = {**PARENT, "fs_write_allow": ["build", "~/.ssh/sockets", "/abs"]}
        asked = []

        def may_write(path):
            asked.append(path)
            return True

        got = child_options(
            parent,
            {"fs_write_allow": ["out", "../lead/x", "$HOME/y", "${SECRET}"]},
            parent_profile=WORKSPACE,
            child_profile=WORKSPACE,
            parent_may_write=may_write,
            parent_dir="/work/lead",
            child_dir="/work/kid",
        )
        assert asked == ["/work/kid/out", "/work/lead/x"]
        assert got["fs_write_allow"] == [
            "/work/lead/build",
            "~/.ssh/sockets",
            "/abs",
            "/work/kid/out",
            "/work/lead/x",
        ]

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX path literals")
    def test_a_parents_variable_is_expanded_where_the_parent_runs(self, monkeypatch):
        monkeypatch.setenv("KT_TEST_SCRATCH", "/scratch")
        monkeypatch.setenv("KT_TEST_REL", "rel")
        parent = {
            **PARENT,
            "fs_write_allow": ["$KT_TEST_SCRATCH/out", "$KT_TEST_REL/out"],
        }
        assert _child({}, parent=parent)["fs_write_allow"] == [
            "/scratch/out",
            "/work/lead/rel/out",
        ]


@pytest.mark.parametrize(
    ("change", "more"),
    [
        ({}, False),
        ({"enabled": False}, True),
        ({"profile": "SHELL"}, True),
        ({"profile": "READ_ONLY"}, False),
        ({"fs_write": "broad"}, True),
        ({"fs_write": "deny"}, False),
        ({"network": "allow"}, True),
        ({"network_allowlist": ["a.org"]}, False),
        ({"network_allowlist": ["a.org", "b.org"]}, True),
        ({"network_allowlist": []}, True),
        ({"fs_deny": []}, True),
        ({"fs_deny": ["~/secret", "~/more"]}, False),
        ({"fs_write_allow": ["/etc"]}, True),
        ({"blocked_tools": []}, True),
        ({"backend": "off"}, True),
    ],
)
def test_options_that_hold_back_less_let_more_through(change, more):
    now = {
        "profile": "WORKSPACE",
        "network": "deny",
        "fs_deny": ["~/secret"],
        "network_allowlist": ["a.org", "c.org"],
        "blocked_tools": ["bash"],
    }
    sandbox = SandboxPlugin(**now)
    assert sandbox.lets_more_through({**sandbox.options, **change}) is more
