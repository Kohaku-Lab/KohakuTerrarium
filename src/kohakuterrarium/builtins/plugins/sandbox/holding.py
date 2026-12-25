"""What a sandbox leaves to programs that somebody else starts, and what it cannot hold."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.modules.tool.function import FunctionTool
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.policies import FolderLimits

# Attributes by which a tool says what it reaches.
_DECLARES = ("path_arguments", "url_arguments", "network_hosts", "network_access")
_OWN = "kohakuterrarium."


def limits_of_folder(
    folder: Path | None,
    *,
    network: bool,
    refuses: Any,
    denied: Iterable[Path],
    confined: bool,
    rules: str,
) -> FolderLimits:
    """The limits for a computer whose programs see ``folder``.

    ``refuses(folder, "read" | "write")`` gives the reasons against the folder itself.
    """
    if folder is None:
        return FolderLimits(network=network, confined=confined, rules=rules)
    folder = real_path(folder)
    hidden = (
        path.relative_to(folder).as_posix()
        for path in denied
        if path != folder and path.is_relative_to(folder) and path.exists()
    )
    return FolderLimits(
        network=network,
        reads=not refuses(folder, "read"),
        writes=not refuses(folder, "write"),
        hidden=tuple(sorted(set(hidden))),
        confined=confined,
        rules=rules,
    )


def _is_foreign(kind: type) -> bool:
    """Whether a class comes from outside KohakuTerrarium, as does a wrapped function."""
    return kind is FunctionTool or not kind.__module__.startswith(_OWN)


def _says_nothing(tool: Any) -> bool:
    """Whether a tool from outside leaves open what it reaches."""
    kind = type(tool)
    if not _is_foreign(kind) or any(getattr(tool, one, None) for one in _DECLARES):
        return False
    if isinstance(tool, FunctionTool):
        return not tool.says_more
    return getattr(kind, "touches", BaseTool.touches) is BaseTool.touches


def gaps_of(
    agent: Any, *, commands: bool, writes_free: bool, reads: bool, hosts: bool
) -> list[dict[str, Any]]:
    """What the rules do not reach, by a key that pages have words for.

    With ``agent`` only what this creature has, by name; without one everything that a
    creature may have. ``commands`` tells whether any may run, ``writes_free`` whether
    no system rule holds what they write; ``reads`` and ``hosts`` whether the rules
    leave every file and every host open. What touches every user comes ``first``.
    """
    found: list[dict[str, Any]] = []
    mcp = "mcp_free" if writes_free else "mcp"

    def add(
        what: str, names: Iterable[str] = (), always: bool = False, first: bool = False
    ) -> None:
        names = sorted(set(filter(None, names)))
        if names or always:
            found.append({"what": what, "names": names, "first": first})

    outside = bool(getattr(type(agent), "is_external_creature", False))
    held = "commands_free" if writes_free else "commands"
    add("harness" if outside else held, always=commands, first=True)
    add("reads", always=reads, first=True)
    add("hosts", always=hosts, first=True)
    if agent is None:
        for what in ("tools", "plugins", mcp, "computer"):
            add(what, always=True)
        add("harness", always=commands)
        add("provider", always=True)
        return found
    registry = getattr(agent, "registry", None)
    names = registry.list_tools() if registry is not None else []
    tools = {name: registry.get_tool(name) for name in names}
    native = {n for n, tool in tools.items() if getattr(tool, "is_provider_native", 0)}
    add("tools", (n for n in tools if n not in native and _says_nothing(tools[n])))
    plugins = _enabled(getattr(agent, "plugins", None))
    add("plugins", (one.name for one in plugins if _is_foreign(type(one))))
    servers = getattr(getattr(agent, "_mcp_manager", None), "servers", None) or {}
    add(mcp, servers)
    add("computer", _places(plugins))
    add("provider", native)
    return found


def _enabled(manager: Any) -> list[Any]:
    if manager is None:
        return []
    listed = (one["name"] for one in manager.list_plugins() if one["enabled"])
    return [manager.get_plugin(name) for name in listed]


def _places(plugins: Iterable[Any]) -> tuple[str, ...]:
    computer = next((one for one in plugins if one.name == "computer"), None)
    return tuple(computer.places()) if computer is not None else ()


__all__ = ["gaps_of", "limits_of_folder"]
