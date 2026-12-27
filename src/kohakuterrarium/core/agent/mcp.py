"""Initialize MCP connections and expose their tools to agents."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.config.creature_servers import servers_of
from kohakuterrarium.core.conversation.file_note import (
    FILE_NOTE,
    MCP_MISSING,
    file_note_text,
)
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.tools.gate import visible_catalog, visible_tool_names
from kohakuterrarium.errors import KTError
from kohakuterrarium.mcp.client import (
    ConnectReplaced,
    MCPClientManager,
    MCPServerConfig,
    no_program_here,
)
from kohakuterrarium.mcp.connect.guard import ServerGuard
from kohakuterrarium.mcp.listing import (
    MAX_SERVER_INSTRUCTIONS_CHARS,
    MAX_SERVER_NAME_CHARS,
    MAX_SERVER_SUMMARY_CHARS,
    clamp_line,
    first_nonempty_line,
    one_line,
    server_instructions,
    tool_names,
)
from kohakuterrarium.mcp.parameters import parameter_lines
from kohakuterrarium.mcp.transports import normalize_mcp_transport
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import limits_of, under
from kohakuterrarium.utils.logging import get_logger

said_no = deferred("kohakuterrarium.mcp.refused:said_no")
logger = get_logger(__name__)

MAX_PROMPT_SERVERS = 20

CALL_TOOLS = ("mcp_list", "mcp_call")
RESOURCE_TOOLS = ("mcp_list_resources", "mcp_read_resource")

# The states of a server that the prompt names.
_LISTED = ("connected", "restarting", "connecting")


def register_mcp_tools(agent: Any, names: tuple[str, ...]) -> None:
    """Give ``agent`` the named meta-tools it lacks.

    One that the config lists stays as it is, and one named in
    ``disable_provider_tools`` is not added.
    """
    unwanted = set(getattr(agent.config, "disable_provider_tools", None) or ())
    for name in names:
        if name in unwanted or agent.registry.get_tool(name) is not None:
            continue
        tool = get_builtin_tool(name)
        agent.registry.register_tool(tool)
        if (added := getattr(agent, "added_mcp_tools", None)) is not None:
            added.add(name)
        executor = getattr(agent, "executor", None)
        if executor is not None and agent.registry.get_tool(name) is tool:
            executor.register_tool(tool)


async def init_mcp(agent: Any) -> None:
    """Give ``agent`` an MCP manager and connect its configured servers."""
    make_mcp_manager(agent)
    await connect_servers(agent)


def make_mcp_manager(agent: Any) -> None:
    """Give ``agent`` an MCP manager.

    It exists without configured servers too, so the ``mcp_connect`` runtime tool
    can establish connections later.
    """
    with under(limits_of(agent)):
        agent._mcp_manager = MCPClientManager()
    agent._mcp_manager.folder = lambda: _working_folder(agent)
    agent._mcp_manager.guard = lambda: ServerGuard(_services(agent))


def _services(agent: Any) -> dict[str, Any]:
    """What the plugins of ``agent`` offer now, also before they are loaded."""
    plugins = getattr(agent, "plugins", None)
    return plugins.collect_runtime_services(None) if plugins is not None else {}


def _working_folder(agent: Any) -> Path | None:
    folder = getattr(getattr(agent, "executor", None), "_working_dir", None)
    return Path(folder).resolve() if folder else None


async def connect_servers(
    agent: Any,
    settled: Callable[[], None] = lambda: None,
    entries: list[dict[str, Any]] | None = None,
    wanted: Callable[[str], bool] = lambda name: True,
) -> None:
    """Connect servers of ``agent``, all at the same time; by default all that are on.

    ``settled`` runs after each server that connected or failed. One that is not
    ``wanted`` any more by then is let go.
    """
    if entries is None:
        there = servers_of(agent.config, getattr(agent, "mcp_switches", None))
        entries = [one.entry for one in there.values() if one.enabled]
    manager = agent._mcp_manager
    if (hands := hands_of(agent)) is not None:
        entries = _with_address(agent, entries, hands)

    async def connect(entry: dict[str, Any]) -> None:
        name = str(entry.get("name") or "")
        error = await _connect_entry(manager, entry) if wanted(name) else None
        if not wanted(name):
            await manager.disconnect(name)
        elif error is not None:
            _tell_missing(agent, name, error)
        settled()

    await asyncio.gather(*map(connect, entries))


def _with_address(
    agent: Any, entries: list[dict[str, Any]], hands: Any
) -> list[dict[str, Any]]:
    """The servers that need no program here, for a creature that works elsewhere."""
    kept = []
    for entry in entries:
        if not _is_program(entry):
            kept.append(entry)
            continue
        why = (
            f"it is a program of this computer, and its work is on {hands.place.label}"
        )
        _tell_missing(agent, str(entry.get("name") or ""), KTError(why))
    return kept


def _is_program(entry: dict[str, Any]) -> bool:
    """Whether connecting this server starts a program here; one with a fault in its
    entry starts none, and connecting it tells the fault."""
    try:
        config = MCPServerConfig.from_entry(entry, expand_env=False)
        return normalize_mcp_transport(config.transport) == "stdio"
    except KTError:
        return False


def _tell_missing(agent: Any, name: str, error: Exception) -> None:
    """Tell the user that the creature works without the server ``name``."""
    said = said_no(name, error)
    agent._mcp_manager.missing[name] = said
    router = getattr(agent, "output_router", None)
    if router is None or not name:
        return
    note = {"kind": MCP_MISSING, "server": name, "error": said}
    router.notify_activity(FILE_NOTE, file_note_text(note), metadata={"note": note})


async def _connect_entry(
    manager: MCPClientManager, entry: dict[str, Any]
) -> Exception | None:
    """Connect one configured server; a failure leaves it out and is returned."""
    try:
        manager.missing.pop(str(entry.get("name") or ""), None)
        config = MCPServerConfig.from_entry(entry)
        if not manager.may_connect(config):
            logger.info("MCP server left out: it runs code", server=config.name)
            manager.missing[config.name] = no_program_here(config.name)
            return None
        if not config.name:
            return None
        logger.info(
            "MCP connecting",
            server=config.name,
            transport=config.transport,
            timeout_seconds=config.connect_timeout,
        )
        try:
            info = await manager.connect(config)
        except ConnectReplaced:
            return None
        logger.info(
            "MCP connected",
            server=config.name,
            transport=config.transport,
            tools=len(info.tools),
        )
        return None
    except Exception as e:
        server_name = entry.get("name", "")
        if server_name:
            try:
                await manager.disconnect(server_name)
            except Exception:
                pass
        logger.warning("Failed to connect MCP server", server=server_name, error=str(e))
        return e


def register_tools_for_servers(agent: Any) -> None:
    """Give ``agent`` the meta-tools that its connected servers can be used with."""
    manager = getattr(agent, "_mcp_manager", None)
    servers = manager.list_servers() if manager else []
    connected = [srv for srv in servers if srv.get("status") == "connected"]
    if connected:
        register_mcp_tools(agent, CALL_TOOLS)
    if any(srv.get("has_resources") for srv in connected):
        register_mcp_tools(agent, RESOURCE_TOOLS)


def drop_mcp_tools(agent: Any) -> None:
    """Take from ``agent`` the meta-tools that KT gave it by itself."""
    for name in agent.added_mcp_tools:
        agent.registry.unregister_tool(name)
        if (executor := getattr(agent, "executor", None)) is not None:
            executor.unregister_tool(name)
    agent.added_mcp_tools.clear()


def _mcp_prompt_section(agent: Any) -> tuple[str, str, list[dict[str, Any]]]:
    manager = getattr(agent, "_mcp_manager", None)
    servers = manager.list_servers() if manager else []
    servers = [one for one in servers if one.get("status") in _LISTED]
    if not servers:
        return _mcp_tool_listing_mode(agent), "", servers
    mode = _mcp_tool_listing_mode(agent)
    if mode == "full":
        section = _render_full(servers, _available_tool_names(agent))
    else:
        section = _render_compact(servers, _available_tool_names(agent))
    return mode, section, servers


def inject_mcp_tools_into_prompt(agent: Any) -> None:
    """Inject available MCP tool descriptions into the system prompt."""
    mode, mcp_section, servers = _mcp_prompt_section(agent)
    if not servers:
        if "mcp" in getattr(agent, "_managed_prompt_sections", {}):
            agent.set_system_prompt_section("mcp", "")
        return
    agent._mcp_section = mcp_section
    agent.set_system_prompt_section("mcp", mcp_section)
    logger.info(
        "MCP tools injected into prompt",
        mode=mode,
        servers=len(servers),
        tools=sum(len(s.get("tools") or []) for s in servers),
    )


def sync_mcp_prompt_section(agent: Any) -> None:
    """Refresh the MCP section before prompt assembly.

    A section with a text of somebody else, such as a plugin, stays as it is.
    """
    manager = getattr(agent, "_mcp_manager", None)
    sections = getattr(agent, "_managed_prompt_sections", None)
    if manager is None or not isinstance(sections, dict):
        return
    if "mcp" not in sections or sections["mcp"] != getattr(agent, "_mcp_section", ""):
        return
    _, section, _ = _mcp_prompt_section(agent)
    if section:
        sections["mcp"] = agent._mcp_section = section
    else:
        sections.pop("mcp", None)


def _mcp_tool_listing_mode(agent: Any) -> str:
    config = getattr(agent, "config", None)
    mode = getattr(config, "mcp_tool_listing", "compact")
    return "full" if mode == "full" else "compact"


def _available_tool_names(agent: Any) -> set[str] | None:
    registry = getattr(agent, "registry", None)
    if registry is None or not hasattr(registry, "list_tools"):
        return None
    try:
        visibility = visible_catalog(
            registry,
            getattr(agent, "plugins", None),
            getattr(agent, "output_router", None),
        )
        return set(visible_tool_names(registry, visibility))
    except Exception:
        return None


def _has_tool(available: set[str] | None, name: str) -> bool:
    return available is None or name in available


def _render_compact(servers: list[dict[str, Any]], available: set[str] | None) -> str:
    servers, connecting = _by_status(servers)
    lines = ["\n## Available MCP Tools\n"]
    if servers:
        lines.append("Connected servers:")
    shown = servers[:MAX_PROMPT_SERVERS]
    for srv in shown:
        name = one_line(srv.get("name"), MAX_SERVER_NAME_CHARS) or "unknown"
        summary = first_nonempty_line(srv.get("instructions"), MAX_SERVER_SUMMARY_CHARS)
        line = f"- {name}"
        if summary:
            line += f" — {summary}"
        lines.append(f"{clamp_line(line)} ({tool_names(srv.get('tools') or [])})")
    hidden = len(servers) - len(shown)
    if hidden > 0:
        hint = " (use mcp_list to see them)" if _has_tool(available, "mcp_list") else ""
        lines.append(clamp_line(f"- ... and {hidden} more connected servers{hint}"))
    lines.extend(_connecting_lines(connecting, available))
    guidance = []
    if _has_tool(available, "mcp_list"):
        guidance.append(
            "Use mcp_list() to discover tools, "
            "mcp_list(query=<words>[, server=<name>]) to search, and "
            "mcp_list(server=<name>, tool=<tool>) to inspect a tool's "
            "parameters and server instructions."
        )
    if _has_tool(available, "mcp_call"):
        guidance.append(
            "Use mcp_call(server=<server>, tool=<tool>, args={...}) to call a "
            "discovered tool."
        )
    if any(srv.get("has_resources") for srv in servers):
        if _has_tool(available, "mcp_list_resources"):
            guidance.append(
                "Use mcp_list_resources(server=<name>) to find a server's readable "
                "state and documents."
            )
        if _has_tool(available, "mcp_read_resource"):
            guidance.append(
                "Use mcp_read_resource(server=<name>, uri=<uri>) to read one resource."
            )
    if guidance:
        lines.append("")
        lines.extend(clamp_line(line) for line in guidance)
    return "\n".join(lines)


def _by_status(
    servers: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The servers that are connected, and those still being connected."""
    connected = [one for one in servers if one.get("status") != "connecting"]
    return connected, [one for one in servers if one.get("status") == "connecting"]


def _connecting_lines(
    servers: list[dict[str, Any]], available: set[str] | None
) -> list[str]:
    if not servers:
        return []
    names = [one_line(one.get("name"), MAX_SERVER_NAME_CHARS) for one in servers]
    shown = ", ".join(names[:MAX_PROMPT_SERVERS])
    hint = " (mcp_list shows when they are)" if _has_tool(available, "mcp_list") else ""
    return [clamp_line(f"Still connecting, not usable yet{hint}: {shown}")]


def _render_full(servers: list[dict[str, Any]], available: set[str] | None) -> str:
    servers, connecting = _by_status(servers)
    lines = ["\n## Available MCP Tools\n"]
    lines.append(
        "Call these with: mcp_call(server=<server>, tool=<tool>, args={...})\n"
    )

    for srv in servers:
        lines.append(f"### Server: {srv['name']}")
        instructions = _server_instructions(srv.get("instructions"))
        if instructions:
            lines.append(instructions)
        for tool in srv.get("tools") or []:
            desc = f" — {tool['description']}" if tool.get("description") else ""
            lines.append(f"- **{tool['name']}**{desc}")
            lines.extend(parameter_lines(tool.get("input_schema"), one_line=True))
        lines.append("")
    lines.extend(_connecting_lines(connecting, available))

    return "\n".join(lines)


def _server_instructions(text: str | None) -> str:
    """Return a server's ``initialize`` instructions, capped for the prompt."""
    return server_instructions(text, MAX_SERVER_INSTRUCTIONS_CHARS)
