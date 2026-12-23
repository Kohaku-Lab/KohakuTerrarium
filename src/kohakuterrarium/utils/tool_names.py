"""Current names of tools that were renamed.

A configuration, a recorded session or a model that still says the former name
reaches the same tool. Only the current name is listed and shown.
"""

from collections.abc import Iterable

# Former name -> current name.
RENAMED_TOOLS = {"search_memory": "search_history"}


def current_tool_name(name: str) -> str:
    """The name a tool has now; any other name is returned as it is."""
    return RENAMED_TOOLS.get(name, name)


def current_tool_names(names: Iterable[str]) -> list[str]:
    """The current names, in order and without repeats."""
    return list(dict.fromkeys(map(current_tool_name, names)))
