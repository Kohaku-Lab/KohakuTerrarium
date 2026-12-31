"""Per-agent registration of tools, commands, and sub-agents."""

from collections.abc import Iterable
from typing import Any, TypeVar

from kohakuterrarium.modules.tool.base import Tool, ToolInfo
from kohakuterrarium.modules.tool.origin import BUILTIN_ORIGIN, ToolOrigin
from kohakuterrarium.utils.limits import current_limits, runs_code
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.tool_names import (
    IMPLIED_ARGUMENTS,
    RENAMED_TOOLS,
    current_tool_name,
)

logger = get_logger(__name__)

T = TypeVar("T")


class Registry:
    """Store the callable modules exposed by one agent.

    Each tool carries a :class:`ToolOrigin`. Turned-off tool names are kept
    by name, so a tool that is unregistered and registered again stays off.
    Built under limits, it takes no tool that runs code and names it in ``left_out``.
    Every lookup also accepts the former name of a renamed tool.
    """

    def __init__(self):
        self._limited = current_limits() is not None
        self.left_out: set[str] = set()
        self._tools: dict[str, Tool] = {}
        self._tool_infos: dict[str, ToolInfo] = {}
        self._tool_origins: dict[str, ToolOrigin] = {}
        self._disabled_tools: set[str] = set()
        self._subagents: dict[str, Any] = {}  # SubAgent type defined later
        self._subagent_origins: dict[str, ToolOrigin] = {}
        # Tools and sub-agents that a small context has no room to describe.
        self.tools_aside: frozenset[str] = frozenset()
        # Of a creature that works at another place: which tools it has there.
        self.hands: Any = None
        self._asked_for: set[str] = set()

    def register_tool(self, tool: Tool, origin: ToolOrigin | None = None) -> None:
        """Register a tool instance; ``origin`` defaults to ``builtin``."""
        tool_name = tool.tool_name
        # At another place a tool runs nothing here.
        away = self.hands is not None and self.hands.runs(tool) == "there"
        if self._limited and runs_code(tool) and not away:
            self.left_out.add(tool_name)
            logger.info("Tool left out: it runs code", tool_name=tool_name)
            return
        self._tools[tool_name] = tool
        self._tool_infos[tool_name] = ToolInfo.from_tool(tool)
        self._tool_origins[tool_name] = origin or BUILTIN_ORIGIN
        logger.debug("Registered tool", tool_name=tool_name)

    def current_name(self, tool_name: str) -> str:
        """The name a tool is registered under, given that or a former name."""
        if tool_name in self._tools:
            return tool_name
        return current_tool_name(tool_name)

    def current_call(
        self, tool_name: str, args: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        """A call as one of the registered tool, with what a former name implied."""
        name = self.current_name(tool_name)
        if name == tool_name:
            return name, args
        return name, {**args, **IMPLIED_ARGUMENTS.get(tool_name, {})}

    def callable_names(self) -> set[str]:
        """Every name a call may use: the registered ones and their former names."""
        former = {old for old, new in RENAMED_TOOLS.items() if new in self._tools}
        return former.union(self._tools)

    def known_names(self) -> set[str]:
        """Every name a call may carry: of a tool or of a sub-agent."""
        return self.callable_names().union(self._subagents)

    def unregister_tool(self, tool_name: str) -> bool:
        """Remove a tool and report whether it was registered."""
        tool_name = self.current_name(tool_name)
        existed = tool_name in self._tools
        self._tools.pop(tool_name, None)
        self._tool_infos.pop(tool_name, None)
        self._tool_origins.pop(tool_name, None)
        if existed:
            logger.debug("Unregistered tool", tool_name=tool_name)
        return existed

    def get_origin(self, tool_name: str) -> ToolOrigin | None:
        """The origin of a registered tool, or None when it is not registered."""
        return self._tool_origins.get(self.current_name(tool_name))

    def set_tool_enabled(self, tool_name: str, enabled: bool) -> bool:
        """Turn the name of a tool or sub-agent on or off; return whether the state changed."""
        was_enabled = self.is_tool_enabled(tool_name)
        name = self.current_name(tool_name)
        others = {
            other for other in self._disabled_tools if self.current_name(other) != name
        }
        # Never changed but replaced: any thread may ask what is off.
        self._disabled_tools = others if enabled else others | {name}
        return was_enabled != bool(enabled)

    def is_tool_enabled(self, tool_name: str) -> bool:
        """Whether a tool or sub-agent is on (names never turned off are on)."""
        return self.current_name(tool_name) not in self.disabled_tools

    @property
    def disabled_tools(self) -> frozenset[str]:
        """The name of every turned-off tool and sub-agent, registered or not."""
        return frozenset(map(self.current_name, self._disabled_tools))

    def put_aside(self, names: Iterable[str]) -> None:
        """Only name these tools and sub-agents to the model; they still can be called."""
        self.tools_aside = frozenset(names)

    def ask_for(self, name: str) -> bool:
        """Describe a tool that was put aside from now on; whether it was."""
        name = self.current_name(name)
        if name not in self.tools_aside:
            return False
        self._asked_for.add(name)
        self.tools_aside -= {name}
        return True

    def was_asked_for(self, name: str) -> bool:
        """Whether the model wanted this one back."""
        return name in self._asked_for

    def get_tool(self, tool_name: str) -> Tool | None:
        """Get a registered tool by name."""
        return self._tools.get(self.current_name(tool_name))

    def get_tool_info(self, tool_name: str) -> ToolInfo | None:
        """Get tool info by name."""
        return self._tool_infos.get(self.current_name(tool_name))

    def list_tools(self) -> list[str]:
        """List all registered tool names."""
        return list(self._tools.keys())

    def get_tools_prompt(self) -> str:
        """Generate tool list for system prompt."""
        if not self._tool_infos:
            return ""

        lines = ["## Available Tools"]
        for info in self._tool_infos.values():
            lines.append(info.to_prompt_line())
        return "\n".join(lines)

    def register_subagent(
        self, subagent_name: str, subagent: Any, origin: ToolOrigin | None = None
    ) -> None:
        """Register a sub-agent; ``origin`` defaults to ``builtin``."""
        self._subagents[subagent_name] = subagent
        self._subagent_origins[subagent_name] = origin or BUILTIN_ORIGIN
        logger.debug("Registered subagent", subagent_name=subagent_name)

    def unregister_subagent(self, subagent_name: str) -> bool:
        """Remove a sub-agent and report whether it was registered."""
        self._subagent_origins.pop(subagent_name, None)
        return self._subagents.pop(subagent_name, None) is not None

    def get_subagent_origin(self, subagent_name: str) -> ToolOrigin | None:
        """Where a registered sub-agent comes from, None when there is none."""
        return self._subagent_origins.get(subagent_name)

    def get_subagent(self, subagent_name: str) -> Any | None:
        """Get sub-agent by name."""
        return self._subagents.get(subagent_name)

    def list_subagents(self) -> list[str]:
        """List all registered sub-agent names."""
        return list(self._subagents.keys())

    def clear(self) -> None:
        """Clear all registrations."""
        self._tools.clear()
        self._tool_infos.clear()
        self._tool_origins.clear()
        self._disabled_tools = set()
        self.tools_aside = frozenset()
        self._asked_for.clear()
        self._subagents.clear()
        self._subagent_origins.clear()
