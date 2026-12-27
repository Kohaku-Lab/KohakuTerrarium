"""Model-facing tool catalog: plugin visibility, renderer availability and turned-off tools.

Native schemas and every prompt section that names tools read the catalog
through :func:`visible_catalog`, so a tool hidden here is hidden everywhere.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.modules.plugin.base import ToolVisibility
from kohakuterrarium.modules.plugin.tool_visibility import merge_visibility
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def router_renderers(router: Any) -> dict[str, int]:
    """Return the renderer ids the router's attached outputs can draw."""
    probe = getattr(router, "ui_renderers", None)
    if not callable(probe):
        return {}
    try:
        renderers = probe()
    except Exception as e:  # pragma: no cover - defensive
        logger.warning("ui_renderers raised", error=str(e), exc_info=True)
        return {}
    return dict(renderers or {})


def tool_available(tool: Any, renderers: dict[str, int]) -> bool:
    """Whether every renderer the tool requires is attached."""
    required = getattr(tool, "requires_renderers", None) or ()
    return all(renderer in renderers for renderer in required)


def renderer_visibility(
    registry: Any, renderers: dict[str, int]
) -> ToolVisibility | None:
    """Restriction hiding tools whose renderers are missing; None when nothing is hidden."""
    if registry is None:
        return None
    names = list(registry.list_tools())
    available = [
        name for name in names if tool_available(registry.get_tool(name), renderers)
    ]
    if len(available) == len(names):
        return None
    return ToolVisibility(allowed_tools=frozenset(available))


def tool_turned_off_message(name: str, what: str = "Tool") -> str:
    """The result an agent gets for calling a tool or sub-agent that is turned off."""
    return (
        f"The user turned '{name}' off. Use another {what.lower()}, or ask the user "
        f"to turn it on with /module enable {name}."
    )


def tool_unavailable_message(name: str) -> str:
    """The result an agent gets for calling a tool that it does not have now."""
    return (
        f"'{name}' is not available to this agent now, so it did not run. "
        "Use another way."
    )


def enabled_visibility(registry: Any) -> ToolVisibility | None:
    """Restriction hiding turned-off tools and sub-agents; None when all are on."""
    disabled = getattr(registry, "disabled_tools", None)
    if not isinstance(disabled, (set, frozenset)) or not disabled:
        return None
    names = list(registry.list_tools())
    enabled = [name for name in names if name not in disabled]
    subagents = frozenset(registry.list_subagents())
    some_off = len(enabled) < len(names)
    if not some_off and subagents.isdisjoint(disabled):
        return None
    return ToolVisibility(
        allowed_tools=frozenset(enabled) if some_off else None,
        allowed_subagents=(
            None if subagents.isdisjoint(disabled) else subagents - disabled
        ),
    )


def place_visibility(registry: Any) -> ToolVisibility | None:
    """Restriction hiding tools that a creature has not at the place it works at; None
    for one that works here."""
    hands = hands_of(registry)
    if hands is None:
        return None
    tools = [registry.get_tool(name) for name in registry.list_tools()]
    off = frozenset(hands.off(tools))
    return ToolVisibility(hidden_tools=off) if off else None


def aside_visibility(registry: Any) -> ToolVisibility | None:
    """Restriction hiding what a small context has no room for; None when all fits."""
    aside = getattr(registry, "tools_aside", None)
    if not isinstance(aside, frozenset) or not aside:
        return None
    subagents = frozenset(registry.list_subagents())
    return ToolVisibility(
        allowed_subagents=subagents - aside if subagents & aside else None,
        hidden_tools=aside - subagents,
    )


def all_put_aside(agent: Any, names: Iterable[str]) -> bool:
    """Whether ``agent`` has tools of these ``names`` and room for none of them."""
    registry = getattr(agent, "registry", None)
    aside = getattr(registry, "tools_aside", None)
    if not isinstance(aside, frozenset) or not aside:
        return False
    there = [name for name in names if registry.get_tool(name) is not None]
    return bool(there) and aside.issuperset(there)


def visible_catalog(
    registry: Any,
    plugins: Any = None,
    router: Any = None,
    context: Any = None,
    *,
    aside: bool = False,
) -> ToolVisibility | None:
    """Intersect plugin tool visibility, renderer availability and turned-off tools.

    ``aside`` keeps the tools that were put aside, which the model may call as well.
    """
    visibility = None
    collect = getattr(plugins, "collect_tool_visibility", None)
    if callable(collect):
        visibility = collect() if context is None else collect(context)
    for restriction in (
        renderer_visibility(registry, router_renderers(router)),
        enabled_visibility(registry),
        place_visibility(registry),
        None if aside else aside_visibility(registry),
    ):
        if restriction is not None:
            visibility = merge_visibility(visibility, restriction)
    return visibility


def is_tool_visible(name: str, visibility: ToolVisibility | None) -> bool:
    """Check a tool name against a catalog restriction."""
    return visibility is None or visibility.allows_tool(name)


def is_subagent_visible(name: str, visibility: ToolVisibility | None) -> bool:
    """Check a sub-agent name against a catalog restriction."""
    if visibility is None or visibility.allowed_subagents is None:
        return True
    return name in visibility.allowed_subagents


def visible_tool_names(registry: Any, visibility: ToolVisibility | None) -> list[str]:
    """Registered tool names the model may see, in registry order."""
    if registry is None:
        return []
    return [name for name in registry.list_tools() if is_tool_visible(name, visibility)]


def visible_subagent_names(
    registry: Any, visibility: ToolVisibility | None
) -> list[str]:
    """Registered sub-agent names the model may see, in registry order."""
    if registry is None:
        return []
    return [
        name
        for name in registry.list_subagents()
        if is_subagent_visible(name, visibility)
    ]
