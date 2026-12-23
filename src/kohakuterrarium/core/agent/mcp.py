"""Initialize MCP connections and expose their tools to agents."""

from typing import Any

from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.tools.gate import visible_catalog, visible_tool_names
from kohakuterrarium.mcp.client import MCPClientManager, MCPServerConfig
from kohakuterrarium.mcp.listing import (
    MAX_SERVER_INSTRUCTIONS_CHARS,
    MAX_SERVER_NAME_CHARS,
    MAX_SERVER_SUMMARY_CHARS,
    clamp_line,
    first_nonempty_line,
    one_line,
    server_instructions,
)
from kohakuterrarium.utils.limits import limits_of, under
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_DEFAULT_MCP_CONNECT_TIMEOUT = 20
MAX_PROMPT_SERVERS = 20

CALL_TOOLS = ("mcp_list", "mcp_call")
RESOURCE_TOOLS = ("mcp_list_resources", "mcp_read_resource")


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
        executor = getattr(agent, "executor", None)
        if executor is not None and agent.registry.get_tool(name) is tool:
            executor.register_tool(tool)


async def init_mcp(agent: Any) -> None:
    """Initialize the MCP manager and connect configured servers.

    The manager exists even without configured servers so the ``mcp_connect``
    runtime tool can establish connections later.
    """
    with under(limits_of(agent)):
        agent._mcp_manager = MCPClientManager()
    mcp_configs = agent.config.mcp_servers
    if not mcp_configs:
        return

    for srv_data in mcp_configs:
        if not isinstance(srv_data, dict):
            continue
        try:
            config = MCPServerConfig.from_entry(srv_data)
            if not agent._mcp_manager.may_connect(config):
                logger.info("MCP server left out: it runs code", server=config.name)
                continue
            if config.name:
                logger.info(
                    "MCP connecting",
                    server=config.name,
                    transport=config.transport,
                    timeout_seconds=(
                        config.connect_timeout or _DEFAULT_MCP_CONNECT_TIMEOUT
                    ),
                )
                info = await agent._mcp_manager.connect(config)
                logger.info(
                    "MCP connected",
                    server=config.name,
                    transport=config.transport,
                    tools=len(info.tools),
                )
        except Exception as e:
            server_name = srv_data.get("name", "") if isinstance(srv_data, dict) else ""
            if agent._mcp_manager and server_name:
                try:
                    await agent._mcp_manager.disconnect(server_name)
                except Exception:
                    pass
            logger.warning(
                "Failed to connect MCP server",
                server=server_name,
                error=str(e),
            )


def register_tools_for_servers(agent: Any) -> None:
    """Give ``agent`` the meta-tools that its connected servers can be used with."""
    manager = getattr(agent, "_mcp_manager", None)
    servers = manager.list_servers() if manager else []
    connected = [srv for srv in servers if srv.get("status") == "connected"]
    if connected:
        register_mcp_tools(agent, CALL_TOOLS)
    if any(srv.get("has_resources") for srv in connected):
        register_mcp_tools(agent, RESOURCE_TOOLS)


def _mcp_prompt_section(agent: Any) -> tuple[str, str, list[dict[str, Any]]]:
    manager = getattr(agent, "_mcp_manager", None)
    servers = manager.list_servers() if manager else []
    servers = [server for server in servers if server.get("status") == "connected"]
    if not servers:
        return _mcp_tool_listing_mode(agent), "", servers
    mode = _mcp_tool_listing_mode(agent)
    if mode == "full":
        section = _render_full(servers)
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
    lines = ["\n## Available MCP Tools\n", "Connected servers:"]
    shown = servers[:MAX_PROMPT_SERVERS]
    for srv in shown:
        name = one_line(srv.get("name"), MAX_SERVER_NAME_CHARS) or "unknown"
        summary = first_nonempty_line(srv.get("instructions"), MAX_SERVER_SUMMARY_CHARS)
        line = f"- {name}"
        if summary:
            line += f" — {summary}"
        lines.append(clamp_line(line))
    hidden = len(servers) - len(shown)
    if hidden > 0:
        hint = " (use mcp_list to see them)" if _has_tool(available, "mcp_list") else ""
        lines.append(clamp_line(f"- ... and {hidden} more connected servers{hint}"))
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
        lines.extend(guidance)
    return "\n".join(clamp_line(line) for line in lines)


def _render_full(servers: list[dict[str, Any]]) -> str:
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
            schema = tool.get("input_schema", {}) or {}
            props = schema.get("properties", {}) or {}
            required = set(schema.get("required", []) or [])
            for pname, pinfo in props.items():
                ptype = pinfo.get("type", "any")
                pdesc = pinfo.get("description", "")
                req = " (required)" if pname in required else ""
                param_line = f"  - `{pname}`: {ptype}{req}"
                if pdesc:
                    param_line += f" — {pdesc}"
                lines.append(param_line)
        lines.append("")

    return "\n".join(lines)


def _server_instructions(text: str | None) -> str:
    """Return a server's ``initialize`` instructions, capped for the prompt."""
    return server_instructions(text, MAX_SERVER_INSTRUCTIONS_CHARS)
