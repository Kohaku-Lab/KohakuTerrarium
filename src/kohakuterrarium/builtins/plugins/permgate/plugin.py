"""Require interactive approval before selected tool calls execute.

The plugin is implemented entirely through standard plugin hooks and the
output-event bus. Empty ``gated_tools`` means every non-allowlisted tool.
"""

from copy import deepcopy
from typing import Any, Callable

import kohakuterrarium.builtins.plugins.permgate.asking as asking
import kohakuterrarium.builtins.plugins.permgate.own_word as own_word
import kohakuterrarium.builtins.plugins.permgate.refusal as refusal
import kohakuterrarium.builtins.plugins.permgate.remembered as remembered
from kohakuterrarium.builtins.plugins.permgate.arguments import shown_args
from kohakuterrarium.builtins.plugins.permgate.card import (
    ALLOW,
    ALWAYS,
    approval_card,
)
from kohakuterrarium.builtins.plugins.permgate.inherit import asks_less, child_options
from kohakuterrarium.builtins.plugins.permgate.ordered import is_ordered
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.modules.output.questions.calls import call_key
from kohakuterrarium.modules.output.widgets.legacy import nobody_answered
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
)
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.tool_names import (
    current_tool_name,
    current_tool_names,
    whole_tool_names,
)

logger = get_logger(__name__)


def _nothing() -> None:
    """Nobody wants to hear of the answer."""


def _only_reads(tool: Any, args: dict | None, context: Any) -> bool:
    """Whether ``tool`` says clearly that a call with ``args`` changes nothing."""
    if args is None or not isinstance(tool, BaseTool):
        return False
    try:
        return tool.only_reads(args, context) is True
    except Exception as e:
        logger.warning("A tool cannot tell what its call does", error=str(e))
        return False


def _explained(tool: Any, args: dict, context: Any) -> dict:
    """``args`` with what ``tool`` can say of them to the user."""
    if not isinstance(tool, BaseTool):
        return args
    try:
        return tool.explained(args, context)
    except Exception as e:
        logger.warning("A tool cannot explain its call", error=str(e))
        return args


def _place_of_call(ctx: Any, tool: Any) -> str:
    """The place where a call of ``tool`` runs; empty for this computer."""
    hands = hands_of(getattr(ctx, "host_agent", None))
    if hands is None or tool is None or hands.runs(tool) != "there":
        return ""
    return hands.place.base


def _allowed_as(tool: Any, name: str) -> str:
    """What an "Always allow" about ``name`` holds for when ``tool`` asks."""
    pattern = getattr(tool, "allowed_as", "")
    if pattern and remembered.covers([pattern], name):
        return pattern
    return remembered.kind_of(name)


class PermGatePlugin(BasePlugin):
    """Block risky tool calls until the user explicitly approves."""

    name = "permgate"
    listed = False
    description = "Asks you before a tool runs, and waits for your answer."
    priority = 100  # Approval sees the arguments after earlier plugins rewrite them.
    inherit_fork_policy = True
    guards_calls = True
    copied_to_subagents = False  # Only the parent has an output to ask on.

    @classmethod
    def option_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "gated_tools": {
                "type": "list",
                "item_type": "string",
                "default": [],
                "doc": "Tools you are asked about. Empty = every tool but ask.",
            },
            "allowlist": {
                "type": "list",
                "item_type": "string",
                "default": [],
                "doc": "Tools you are never asked about, also when listed above.",
            },
            "skip_unchanging": {
                "type": "bool",
                "default": False,
                "doc": (
                    "Do not ask about calls that change nothing: reading, "
                    "searching, memory and messages. A tool named in "
                    "gated_tools is asked about all the same."
                ),
            },
            "timeout_s": {
                "type": "float",
                "default": None,
                "min": 0,
                "doc": "Seconds to wait for your answer. Empty = as long as it takes.",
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
        skip_unchanging: bool = False,
        **_extra: Any,
    ) -> None:
        super().__init__()
        self.options = {
            "gated_tools": list(gated_tools or []),
            "allowlist": list(allowlist or []),
            "skip_unchanging": bool(skip_unchanging),
            "timeout_s": float(timeout_s) if timeout_s is not None else None,
            "surface": surface if surface in ("modal", "chat") else "modal",
        }
        self.refresh_options()
        # What "Always allow" let through where no session can keep it.
        self._session_approvals: set[str] = set()
        self._context: PluginContext | None = None
        # What the user chose by hand before the gate was loaded.
        self._chosen = ""

    def fork_tool_policy(self) -> Callable[..., Any]:
        """Gate a sub-agent with live options and the approvals of the session."""

        async def gate(args: dict, **kwargs: Any) -> None:
            policy = PermGatePlugin(**deepcopy(self.get_options()))
            policy._session_approvals = self._session_approvals
            policy._context = self._context
            if policy._asked_name(args, **kwargs) is None:
                return
            host = self._context.host_agent if self._context is not None else None
            if getattr(host, "output_router", None) is None:
                raise PluginBlockError("permgate: approval output is unavailable")
            await policy.pre_tool_execute(args, **kwargs)

        return gate

    def options_for_child(
        self, configured: dict[str, Any], working_dir: str, *, active: bool
    ) -> dict[str, Any] | None:
        """This gate's options, with what the child's own gate asks about added."""
        return child_options(self.options, configured if active else None)

    def lets_more_through(self, options: dict[str, Any]) -> bool:
        """Whether some call would run unasked that this gate asks about now."""
        return asks_less(self.options, options)

    def refresh_options(self) -> None:
        """Re-derive cached fields from :attr:`options`."""
        self._gated = current_tool_names(self.options.get("gated_tools") or [])
        self._allowlist = set(whole_tool_names(self.options.get("allowlist") or []))
        self._skip_unchanging = bool(self.options.get("skip_unchanging"))
        ts = self.options.get("timeout_s")
        self._timeout_s = float(ts) if ts is not None else None
        surface = self.options.get("surface", "modal")
        self._surface = surface if surface in ("modal", "chat") else "modal"

    def turned_on_by_hand(self) -> None:
        self._choose(asking.ASK)

    def turned_off_by_hand(self) -> None:
        self._choose(asking.FREE)

    def is_kept_on_by_hand(self) -> bool:
        return self._context is not None and own_word.read(self._context)[0] == (
            asking.ASK
        )

    def _choose(self, word: str) -> None:
        """This creature asks, or goes ahead, whatever holds for the others."""
        if self._context is None:
            self._chosen = word
        else:
            asking.say_for_one(self._context, word)

    async def on_load(self, context: PluginContext) -> None:
        self._context = context
        if self._chosen:
            asking.say_for_one(context, self._chosen)
            self._chosen = ""
        host = context.host_agent
        if host is not None and getattr(host, "output_router", None) is None:
            logger.warning(
                "permgate has nobody to ask here, so it refuses every tool it "
                "gates; set it on the parent, whose permgate also asks for its "
                "sub-agents",
                agent_name=context.agent_name,
            )

    def _gates_tool(
        self,
        tool_name: str,
        tool: Any = None,
        args: dict | None = None,
        context: Any = None,
    ) -> bool:
        """Return whether a tool, or its call with ``args``, requires approval.

        ``tool`` is None for a call that another harness runs under the name of
        the built-in tool it resembles.
        """
        tool_name = current_tool_name(tool_name)
        if tool_name in self._allowlist:
            return False
        if tool_name in self._gated:
            return True
        if self._gated and "*" not in self._gated:
            return False
        if is_ordered(tool, args, context):
            return False
        known = tool or get_builtin_tool(tool_name)
        if getattr(known, "asks_the_user", False):
            return False
        if not self._skip_unchanging:
            return True
        if _only_reads(tool, args, context):
            return False
        return not getattr(known, "changes_nothing", False)

    def _asks_about(
        self,
        tool_name: str,
        tool: Any = None,
        args: dict | None = None,
        context: Any = None,
        base: str = "",
    ) -> bool:
        """Whether this call, which runs at the place ``base``, needs an answer that
        nobody has given yet."""
        if not tool_name or not self._gates_tool(tool_name, tool, args, context):
            return False
        ctx = self._context
        saved = remembered.allowed_tools(ctx) if ctx is not None else ()
        if remembered.covers((*self._session_approvals, *saved), tool_name, base):
            return False
        return ctx is None or not asking.never_asks(ctx)

    def _asked_name(
        self,
        args: dict,
        *,
        tool_name: str = "",
        tool: Any = None,
        context: Any = None,
        **_: Any,
    ) -> str | None:
        """The tool to ask about before this call: its own, or one it stands for."""
        name = current_tool_name(tool_name)
        base = _place_of_call(self._context, tool)
        if self._asks_about(name, tool, args, context, base):
            return name
        others = tool.stands_for(args) if isinstance(tool, BaseTool) else ()
        return next(
            (other for other in others if self._asks_about(other, base=base)), None
        )

    def _always_allow(self, allowed: str) -> None:
        """Remember a tool or a pattern for every creature and sub-agent of the session."""
        if not remembered.allow(self._context, allowed):
            self._session_approvals.add(allowed)

    def _was_allowed(self, tool_name: str, args: dict, cwd: str) -> bool:
        """Whether the user said yes to exactly this call on a card of ``ask``."""
        router = getattr(self._context.host_agent, "output_router", None)
        questions = getattr(getattr(router, "widgets", None), "questions", None)
        if questions is None:
            return False
        name = current_tool_name(tool_name)
        return questions.take_grant(name, call_key(name, args, cwd), cwd)

    async def pre_tool_execute(self, args: dict, **kwargs: Any) -> dict | None:
        """Gate the tool call on user consent.

        ``agreed`` among ``kwargs`` is called when the user said yes to this very call,
        for whoever runs it and would ask about it too.
        """
        tool_name = self._asked_name(args, **kwargs)
        if tool_name is None:
            return None

        ctx = self._context
        if ctx is None or ctx.host_agent is None:
            # Lifecycle races must not block tools before a host can render consent.
            return None

        tool, context = kwargs.get("tool"), kwargs.get("context")
        cwd = str(getattr(context, "working_dir", "") or "")
        agreed = kwargs.get("agreed") or _nothing
        if self._was_allowed(kwargs.get("tool_name") or tool_name, args, cwd):
            agreed()
            return None

        shown = shown_args(_explained(tool, args, context))
        always = _allowed_as(tool, tool_name)
        choice_file = asking.file_for(ctx)
        place = hands_of(ctx.host_agent) if _place_of_call(ctx, tool) else None
        folder = cwd if place is None else place.folder
        event = approval_card(
            tool_name,
            shown,
            at="" if place is None else place.place.label,
            always=always,
            ends_asking=asking.reach_of(ctx) if choice_file is not None else "",
            cwd=folder if getattr(tool, "runs_in_folder", True) else "",
            job_id=str(kwargs.get("job_id") or ""),
            subagent=kwargs.get("subagent") or "",
            surface=self._surface,
            timeout_s=self._timeout_s,
        )

        try:
            router = getattr(ctx.host_agent, "output_router", None)

            def still_asks() -> bool:
                return self._asked_name(args, **kwargs) is not None

            with asking.on_screen(event.id, still_asks, router):
                reply = await ctx.emit_and_wait(event, timeout_s=self._timeout_s)
        except Exception as e:
            # Approval failures are fail-closed so tools never execute implicitly.
            raise PluginBlockError(
                f"permgate: bus error while gating {tool_name}: {e}"
            ) from e

        action = reply.action_id

        if action == ALWAYS:
            self._always_allow(remembered.at_place(always, _place_of_call(ctx, tool)))
            asking.let_through()
            return agreed()
        if action == asking.NEVER_ASK and choice_file is not None:
            asking.never_ask_again(ctx, choice_file, event.id)
            return agreed()
        if action == ALLOW:
            return agreed()
        if action == "__timeout__":
            if not router.attended:
                raise PluginBlockError(
                    refusal.nobody_here(
                        tool_name, nobody_answered(event.payload["prompt"])
                    )
                )
            timeout_label = f"{self._timeout_s}s" if self._timeout_s else "timeout"
            raise PluginBlockError(refusal.unanswered(tool_name, timeout_label))
        # Every non-allow action, including cancellation or supersession, denies.
        raise PluginBlockError(refusal.blocked(tool_name, action))
