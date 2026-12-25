"""Low-level plugin-method dispatch primitives.

Hook dispatch skips inherited no-ops and accepts synchronous or asynchronous methods.
"""

import inspect
from collections.abc import Callable, Iterable
from typing import Any

from kohakuterrarium.modules.plugin.base import BasePlugin, ToolVisibility


def has_override(plugin: BasePlugin, method_name: str) -> bool:
    """Return whether a plugin replaces the base no-op implementation."""
    method = getattr(type(plugin), method_name, None)
    base_method = getattr(BasePlugin, method_name, None)
    return method is not None and method is not base_method


# What a hook returns, where another kind breaks the work.
_RETURNS: dict[str, tuple[type, ...]] = {
    "pre_llm_call": (list,),
    "post_llm_call": (str,),
    "pre_tool_execute": (dict,),
    "pre_subagent_run": (str,),
    "get_prompt_content": (str, dict),
    "presentation_contribution": (str,),
    "get_tool_visibility": (ToolVisibility,),
    "runtime_services": (dict,),
    "contribute_commands": (dict,),
    "contribute_user_commands": (dict,),
    "contribute_tools": (Iterable,),
    "contribute_termination_check": (Callable,),
    "option_schema": (dict,),
    "get_options": (dict,),
    "standing": (str,),
    "gaps": (list, tuple),
    "allow_more": (bool,),
    "money_limit": (dict,),
}
# The same by an attribute, where the type is of a layer above.
_CARRIES = {
    "pre_tool_dispatch": ("args", "ToolCallEvent"),
    "post_tool_execute": ("output", "ToolResult"),
}


def checked(hook: str, value: Any) -> Any:
    """``value`` as ``hook`` returned it; TypeError when it returns another kind."""
    if value is None:
        return None
    wanted = _RETURNS.get(hook)
    attribute, name = _CARRIES.get(hook, ("", ""))
    if wanted is not None and not isinstance(value, wanted):
        name = " or ".join(kind.__name__ for kind in wanted)
    elif not attribute or hasattr(value, attribute):
        return value
    raise TypeError(f"it returned {type(value).__name__}, not {name} or None")


def call_now(plugin: BasePlugin, hook: str, *args: Any, **kwargs: Any) -> Any:
    """What a hook that cannot be awaited returns."""
    value = getattr(plugin, hook)(*args, **kwargs)
    if inspect.iscoroutine(value):
        value.close()
        raise TypeError("it is `async def`, and only a plain `def` runs here")
    return checked(hook, value)


async def call_method(
    plugin: BasePlugin, method_name: str, *args: Any, **kwargs: Any
) -> Any:
    """Call a plugin method, handling both sync and async implementations."""
    method = getattr(plugin, method_name, None)
    if method is None:
        return None
    result = method(*args, **kwargs)
    return await result if inspect.isawaitable(result) else result


__all__ = ["call_method", "call_now", "checked", "has_override"]
