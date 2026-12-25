"""A tool that a phone cannot run is not there on one, and nowhere else hidden."""

import pytest

from kohakuterrarium.builtins import tool_catalog


@pytest.mark.parametrize(
    "profile, hidden, there",
    [("", {"bash"}, True), ("mobile", {"bash"}, False), ("mobile", set(), True)],
    ids=["computer", "phone", "phone that can run all"],
)
def test_a_tool_that_phones_cannot_run(monkeypatch, profile, hidden, there):
    monkeypatch.setenv("KT_PROFILE", profile)
    monkeypatch.setattr(tool_catalog, "_MOBILE_HIDDEN_TOOLS", frozenset(hidden))
    assert tool_catalog.is_builtin_tool("bash") is there
    assert (tool_catalog.get_builtin_tool("bash") is not None) is there
    assert ("bash" in tool_catalog.list_builtin_tools()) is there
    assert tool_catalog.is_builtin_tool("read")
    assert "read" in tool_catalog.list_builtin_tools()
