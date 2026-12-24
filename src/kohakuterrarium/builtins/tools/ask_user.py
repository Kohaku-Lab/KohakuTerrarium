"""Interactive free-text input through the output-event bus.

The tool waits for the renderer attached to the current agent and falls back
to stdin only when invoked without an output router.
"""

import asyncio
import sys
from typing import Any
from uuid import uuid4

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
    has_interactive_responder,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.stdin_line import next_line
from kohakuterrarium.utils.work_clock import waiting_for_person

logger = get_logger(__name__)


@register_builtin("ask_user")
class AskUserTool(BaseTool):
    """Request free-text input from the human interacting with the agent."""

    changes_nothing = True
    needs_context: bool = True

    @property
    def tool_name(self) -> str:
        return "ask_user"

    @property
    def description(self) -> str:
        return (
            "Ask the user a free-text question and wait for the answer. Use it "
            "whenever you need a fact or decision from the user. Not for a pick-one "
            "choice - use show_card."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def prompt_contribution(self) -> str | None:
        return (
            "Blocks the turn until the user answers; pass `timeout_s` to bound "
            "the wait. Returns at once where no user can answer."
        )

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        """Ask user via the output-event bus, falling back to stdin."""
        question = args.get("question", "") or args.get("body", "")
        if not question:
            return ToolResult(error="Question is required")

        # An omitted timeout deliberately leaves interactive prompts open-ended.
        raw_timeout = args.get("timeout_s")
        timeout_s = float(raw_timeout) if raw_timeout is not None else None
        placeholder = args.get("placeholder", "")
        multiline = bool(args.get("multiline", False))

        agent = getattr(context, "agent", None) if context else None
        router = getattr(agent, "output_router", None) if agent else None

        if router is None:
            # Direct tool callers may have no agent router but can still use stdin.
            return await self._stdin_fallback(question)

        if not has_interactive_responder(router):
            return ToolResult(
                output="(no responder: no interactive UI is attached to answer)",
                exit_code=0,
            )

        event_id = f"ask_{uuid4().hex[:12]}"
        event = OutputEvent(
            type="ask_text",
            interactive=True,
            surface=args.get("surface", "chat"),
            id=event_id,
            timeout_s=timeout_s,
            payload={
                "prompt": question,
                "placeholder": placeholder,
                "multiline": multiline,
                "asking_job": getattr(context, "job_id", ""),
            },
        )

        try:
            reply = await router.emit_and_wait(event, timeout_s=timeout_s)
        except Exception as e:
            logger.warning("ask_user bus emit failed", error=str(e), exc_info=True)
            return await self._stdin_fallback(question)

        if reply.is_timeout:
            return ToolResult(output="(no response within timeout)", exit_code=0)

        text = (reply.values or {}).get("text", "")
        if not text:
            return ToolResult(output="(no response)", exit_code=0)
        return ToolResult(output=text, exit_code=0)

    async def _stdin_fallback(self, question: str) -> ToolResult:
        """Read a reply from stdin when no output router is available."""
        try:
            sys.stderr.write(f"\n[Agent Question] {question}\n> ")
            sys.stderr.flush()
            isatty = getattr(sys.stdin, "isatty", None)
            with waiting_for_person(bool(isatty and isatty())):
                response = await next_line(sys.stdin.readline, asyncio.Event())
            response = response.strip()
            if not response:
                return ToolResult(output="(no response)", exit_code=0)
            return ToolResult(output=response, exit_code=0)
        except EOFError:
            return ToolResult(error="No input available (stdin closed)")
        except Exception as e:
            return ToolResult(error=f"Failed to get user input: {e}")
