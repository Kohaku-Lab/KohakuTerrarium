"""Unit tests for :mod:`kohakuterrarium.utils.tool_names`."""

from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.builtins.tool_manifest import TOOL_MODULES
from kohakuterrarium.terrarium.tools import group  # noqa: F401  (registers its tools)
from kohakuterrarium.utils.tool_names import (
    RENAMED_TOOLS,
    current_tool_name,
    current_tool_names,
)


def test_a_former_name_leads_to_a_tool_that_exists():
    for former, current in RENAMED_TOOLS.items():
        assert former not in TOOL_MODULES
        assert get_builtin_tool(current).tool_name == current
        assert current_tool_name(former) == current_tool_name(current) == current


def test_other_names_stay_and_repeats_are_dropped():
    assert current_tool_name("read") == "read"
    assert current_tool_names(["*", "search_memory", "read", "search_history"]) == [
        "*",
        "search_history",
        "read",
    ]
