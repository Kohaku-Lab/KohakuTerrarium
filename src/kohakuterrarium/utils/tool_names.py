"""Current names of tools that were renamed or merged.

A configuration, a recorded session or a model that still says the former name
reaches the same tool. Only the current name is listed and shown.
"""

from collections.abc import Iterable

# Former name of one action of a merged tool -> the arguments the name stood for.
IMPLIED_ARGUMENTS = {
    f"group_{action}_node": {"action": action}
    for action in ("start", "stop", "pause", "resume", "kill")
} | {
    "canvas_image": {"action": "make", "kind": "image"},
    "ask_user": {"wait": True},
}

# Former name -> the options it stood for, which a configuration may still name.
IMPLIED_OPTIONS = {
    "grok_image_gen": {"model": "grok-subscription/grok-imagine-image-2.0"}
}

# Former names of a part of a tool: one that was turned off leaves the tool on.
PARTS = frozenset({"canvas_image"})

# Former names with implied arguments that stood for the whole tool all the same.
_WHOLE = frozenset({"ask_user"})

# Former name -> what the model is told that still calls it. A configuration may
# name it; nothing is loaded for it.
REMOVED_TOOLS = {
    "show_card": (
        "`show_card` is gone: write what you want to show into your answer, and use "
        "`ask` for a choice or a yes."
    ),
}

# Former name -> current name.
RENAMED_TOOLS = {
    **{
        f"group_{action}_node": "group_control_node"
        for action in ("start", "stop", "pause", "resume", "kill")
    },
    "group_spawn_child": "group_add_node",
    "search_memory": "search_history",
    "show_app": "canvas",
    "canvas_image": "canvas",
    "ask_user": "ask",
    "grok_image_gen": "image_gen",
}


def current_tool_name(name: str) -> str:
    """The name a tool has now; any other name is returned as it is."""
    return RENAMED_TOOLS.get(name, name)


def current_tool_names(names: Iterable[str]) -> list[str]:
    """The current names, in order and without repeats."""
    return list(dict.fromkeys(map(current_tool_name, names)))


def whole_tool_names(names: Iterable[str]) -> list[str]:
    """The current names, without those that stood for one action of a tool."""
    actions = IMPLIED_ARGUMENTS.keys() - _WHOLE
    return current_tool_names(name for name in names if name not in actions)
