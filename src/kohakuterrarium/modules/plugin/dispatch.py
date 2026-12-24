"""Low-level plugin-method dispatch primitives.

Hook dispatch skips inherited no-ops and accepts synchronous or asynchronous methods.
"""

import inspect
from typing import Any

from kohakuterrarium.modules.plugin.base import BasePlugin


def has_override(plugin: BasePlugin, method_name: str) -> bool:
    """Return whether a plugin replaces the base no-op implementation."""
    method = getattr(type(plugin), method_name, None)
    base_method = getattr(BasePlugin, method_name, None)
    return method is not None and method is not base_method


# What a hook that changes a value returns, where another kind breaks the work.
_RETURNS: dict[str, type] = {
    "pre_llm_call": list,
    "post_llm_call": str,
    "pre_tool_execute": dict,
    "pre_subagent_run": str,
}


def checked(hook: str, value: Any) -> Any:
    """``value`` as ``hook`` returned it; TypeError when it returns another kind."""
    if value is None:
        return None
    wanted = _RETURNS.get(hook)
    if hook == "post_tool_execute" and not hasattr(value, "output"):
        wanted_name = "ToolResult"
    elif wanted is not None and not isinstance(value, wanted):
        wanted_name = wanted.__name__
    else:
        return value
    raise TypeError(f"it returned {type(value).__name__}, not {wanted_name} or None")


async def call_method(
    plugin: BasePlugin, method_name: str, *args: Any, **kwargs: Any
) -> Any:
    """Call a plugin method, handling both sync and async implementations."""
    method = getattr(plugin, method_name, None)
    if method is None:
        return None
    result = method(*args, **kwargs)
    return await result if inspect.isawaitable(result) else result


__all__ = ["call_method", "checked", "has_override"]
