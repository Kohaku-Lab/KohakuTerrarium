"""What the parts of the shelf add at most to every request of a creature."""

from functools import cache
from typing import Any

from kohakuterrarium.bootstrap.subagents import create_subagent_config
from kohakuterrarium.bootstrap.tools import create_tool
from kohakuterrarium.core.agent.prompt.sizes import offered_tokens
from kohakuterrarium.core.config.types import SubAgentConfigItem, ToolConfigItem
from kohakuterrarium.core.loader import CodeLeftOutError, ModuleLoader
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.catalog.builtins import (
    list_builtin_subagent_entries,
    list_builtin_tool_entries,
    list_universal_trigger_entries,
)
from kohakuterrarium.studio.catalog.catalog_sources import package_entries
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def shelf_sizes() -> dict[str, dict[str, int]]:
    """Tokens by name for ``tools``, ``subagents`` and ``triggers`` (requires blocking).

    They are those of KT and of the installed packages. One that does not load is not
    there. A plugin has no size before a creature has loaded it.
    """
    builtin = _of_kt()
    packaged = {
        kind: _sizes(kind, "package", [one["name"] for one in package_entries(kind)])
        for kind in ("tools", "subagents")
    }
    return {
        kind: {**packaged.get(kind, {}), **sizes} for kind, sizes in builtin.items()
    }


@cache
def _of_kt() -> dict[str, dict[str, int]]:
    tools = [one["name"] for one in list_builtin_tool_entries()]
    subagents = [one["name"] for one in list_builtin_subagent_entries()]
    triggers = [one["name"] for one in list_universal_trigger_entries()]
    return {
        "tools": _sizes("tools", "builtin", tools),
        "subagents": _sizes("subagents", "builtin", subagents),
        "triggers": _sizes("tools", "trigger", triggers),
    }


def _sizes(kind: str, source: str, names: list[str]) -> dict[str, int]:
    registry, loader = Registry(), ModuleLoader()
    for name in filter(None, names):
        made = _made(kind, source, name, loader)
        if made is not None and kind == "tools":
            registry.register_tool(made)
        elif made is not None:
            registry.register_subagent(name, made)
    return offered_tokens(registry)


def _made(kind: str, source: str, name: str, loader: ModuleLoader) -> Any:
    try:
        if kind == "tools":
            return create_tool(ToolConfigItem(name=name, type=source), loader)
        return create_subagent_config(
            SubAgentConfigItem(name=name, type=source), loader
        )
    except CodeLeftOutError:
        return None
    except (KTError, ImportError) as exc:
        logger.warning("Not counted", part=name, error=str(exc))
        return None


__all__ = ["shelf_sizes"]
