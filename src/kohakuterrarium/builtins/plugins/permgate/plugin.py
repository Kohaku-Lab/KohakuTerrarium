"""Require interactive approval before selected tool calls execute.

The plugin is implemented entirely through standard plugin hooks and the
output-event bus. Empty ``gated_tools`` means every non-allowlisted tool.
"""

import json
import unicodedata
from copy import deepcopy
from textwrap import indent
from types import SimpleNamespace
from typing import Any, Callable
from uuid import uuid4

from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Call bookkeeping the framework adds beside the tool's own arguments.
_FRAMEWORK_KEYS = frozenset({"_tool_call_id"})
# Control, format, surrogate, line- and paragraph-separator characters.
_HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})


class PermGatePlugin(BasePlugin):
    """Block risky tool calls until the user explicitly approves."""

    name = "permgate"
    description = (
        "Pause tool execution and ask the user to approve via a confirm "
        "dialog. Default config gates every tool with a never-timeout "
        "wait — configure ``gated_tools`` / ``allowlist`` to scope it."
    )
    priority = 100  # Approval sees the arguments after earlier plugins rewrite them.
    inherit_fork_policy = True
    copied_to_subagents = False  # Only the parent has an output to ask on.

    @classmethod
    def option_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "gated_tools": {
                "type": "list",
                "item_type": "string",
                "default": [],
                "doc": (
                    "Tool names that require approval. Empty list = gate "
                    'every tool. Use ``"*"`` to match all tools.'
                ),
            },
            "allowlist": {
                "type": "list",
                "item_type": "string",
                "default": [],
                "doc": (
                    "Tools that never require approval, even if listed in "
                    "gated_tools."
                ),
            },
            "timeout_s": {
                "type": "float",
                "default": None,
                "min": 0,
                "doc": (
                    "Seconds to wait for the user. Null = wait forever "
                    "(default — humans walk away from keyboards)."
                ),
            },
            "surface": {
                "type": "enum",
                "values": ["modal", "chat"],
                "default": "modal",
                "doc": "Where the prompt appears.",
            },
        }

    def __init__(
        self,
        gated_tools: list[str] | None = None,
        allowlist: list[str] | None = None,
        timeout_s: float | None = None,
        surface: str = "modal",
        **_extra: Any,
    ) -> None:
        super().__init__()
        self.options = {
            "gated_tools": list(gated_tools or []),
            "allowlist": list(allowlist or []),
            "timeout_s": float(timeout_s) if timeout_s is not None else None,
            "surface": surface if surface in ("modal", "chat") else "modal",
        }
        self.refresh_options()
        # Session approvals intentionally disappear when the plugin instance ends.
        self._session_approvals: set[str] = set()
        self._context: PluginContext | None = None

    def fork_tool_policy(self) -> Callable[..., Any]:
        """Gate a sub-agent with live options and approvals private to its run."""
        approvals: set[str] = set()

        async def gate(args: dict, **kwargs: Any) -> None:
            policy = PermGatePlugin(**deepcopy(self.get_options()))
            policy._session_approvals = self._session_approvals | approvals
            tool_name = kwargs.get("tool_name", "")
            if (
                not policy._gates_tool(tool_name)
                or tool_name in policy._session_approvals
            ):
                return
            parent_context = self._context
            host = parent_context.host_agent if parent_context is not None else None
            router = getattr(host, "output_router", None)
            if router is None:
                raise PluginBlockError("permgate: approval output is unavailable")
            policy._context = PluginContext(
                _host_agent=SimpleNamespace(output_router=router)
            )
            await policy.pre_tool_execute(args, **kwargs)
            approvals.update(policy._session_approvals - self._session_approvals)

        return gate

    def refresh_options(self) -> None:
        """Re-derive cached fields from :attr:`options`."""
        self._gated = list(self.options.get("gated_tools") or [])
        self._allowlist = set(self.options.get("allowlist") or [])
        ts = self.options.get("timeout_s")
        self._timeout_s = float(ts) if ts is not None else None
        surface = self.options.get("surface", "modal")
        self._surface = surface if surface in ("modal", "chat") else "modal"

    async def on_load(self, context: PluginContext) -> None:
        self._context = context
        host = context.host_agent
        if host is not None and getattr(host, "output_router", None) is None:
            logger.warning(
                "permgate has nobody to ask here, so it refuses every tool it "
                "gates; set it on the parent, whose permgate also asks for its "
                "sub-agents",
                agent_name=context.agent_name,
            )

    def _gates_tool(self, tool_name: str) -> bool:
        """Return whether a tool requires interactive approval."""
        if tool_name in self._allowlist:
            return False
        if not self._gated:
            return True  # An empty selection gates every non-allowlisted tool.
        if "*" in self._gated:
            return True
        return tool_name in self._gated

    async def pre_tool_execute(self, args: dict, **kwargs: Any) -> dict | None:
        """Gate the tool call on user consent."""
        tool_name = kwargs.get("tool_name", "")
        if not tool_name or not self._gates_tool(tool_name):
            return None
        if tool_name in self._session_approvals:
            return None

        ctx = self._context
        if ctx is None or ctx.host_agent is None:
            # Lifecycle races must not block tools before a host can render consent.
            return None

        subagent = kwargs.get("subagent")
        asker = f" (sub-agent {subagent})" if subagent else ""
        event_id = f"permgate_{uuid4().hex[:12]}"
        event = OutputEvent(
            type="confirm",
            interactive=True,
            surface=self._surface,
            id=event_id,
            timeout_s=self._timeout_s,
            payload={
                "prompt": f"Allow tool: {tool_name}?{asker}",
                "detail": describe_args(args),
                "options": [
                    {
                        "id": "allow_once",
                        "label": "Allow once",
                        "style": "primary",
                    },
                    {
                        "id": "allow_session",
                        "label": (
                            "Always allow in this run" if subagent else "Always allow"
                        ),
                        "style": "secondary",
                    },
                    {
                        "id": "deny",
                        "label": "Deny",
                        "style": "danger",
                    },
                ],
                "default": "deny",
            },
        )

        try:
            reply = await ctx.emit_and_wait(event, timeout_s=self._timeout_s)
        except Exception as e:
            # Approval failures are fail-closed so tools never execute implicitly.
            raise PluginBlockError(
                f"permgate: bus error while gating {tool_name}: {e}"
            ) from e

        action = reply.action_id

        if action == "allow_session":
            self._session_approvals.add(tool_name)
            return None
        if action == "allow_once":
            return None
        if action == "__timeout__":
            timeout_label = f"{self._timeout_s}s" if self._timeout_s else "timeout"
            raise PluginBlockError(
                f"permgate: no response for {tool_name} within "
                f"{timeout_label} — denied."
            )
        # Every non-allow action, including cancellation or supersession, denies.
        raise PluginBlockError(
            f"permgate: tool {tool_name} blocked by user ({action})."
        )


def describe_args(args: dict[str, Any]) -> str:
    """Every argument of the call in full, one ``name: value`` entry per line.

    Values of several lines are indented under their name, and characters that
    a display would hide or act on are written as escapes.
    """
    entries = []
    for key, value in args.items():
        if key in _FRAMEWORK_KEYS:
            continue
        text = _visible(_as_text(value))
        name = _visible(str(key)).replace("\n", "\\n")
        if "\n" in text:
            entries.append(f"{name}:\n{indent(text, '  ', lambda line: True)}")
        else:
            entries.append(f"{name}: {text}")
    return "\n".join(entries)


def _as_text(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, indent=2, default=str)
    return str(value)


def _visible(text: str) -> str:
    """``text`` with control and invisible format characters escaped."""
    return "".join(
        (
            char
            if char in "\n\t" or unicodedata.category(char) not in _HIDDEN_CATEGORIES
            else char.encode("unicode_escape").decode("ascii")
        )
        for char in text.replace("\r\n", "\n")
    )
