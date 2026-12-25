"""``ask``: put a question, a choice or finished work to the user."""

import asyncio
import sys
from typing import Any

from kohakuterrarium.builtins.tools.ask.shown import shelf_of
from kohakuterrarium.builtins.tools.ask.spec import (
    files_of,
    left_out,
    question_event,
    title_of,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.questions.model import (
    in_short,
    is_question_id,
    read_answer,
    split_version_id,
    told,
)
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


@register_builtin("ask")
class AskTool(BaseTool):
    """Ask the user, and either wait for the answer or go on until it comes."""

    changes_nothing = True
    asks_the_user = True
    needs_context: bool = True

    @property
    def tool_name(self) -> str:
        return "ask"

    @property
    def description(self) -> str:
        return (
            "Put finished work, versions to pick from or a question to the user. Use it "
            "when you would end by waiting for their word. Not for a teammate - use "
            "send_channel."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def prompt_contribution(self) -> str | None:
        return (
            "Before your closing words, look at what they leave to the user: whether to "
            "merge or commit, which version to take, whether a draft may go out. Each "
            'of these is a call of `ask` first; "say if you want it merged", "tell me '
            'which one" and "once you have seen them" never stand in the text alone. '
            "So work on a branch of its own ends with `ask`, versions to pick from, "
            "and a report, document or message that somebody else will get; and it "
            "comes before you buy anything. Their yes orders the next step, a commit "
            'and a merge too. For a branch: title "Merge the faster search into '
            'main?", show ["git diff main"], then ["git add src tests && git commit '
            '-m ...", "git switch main && git merge faster-search"], yes "The change '
            'is in main; nothing is pushed." When they want to pick from '
            "versions, also of a text of a few lines, write each into a file and ask "
            "with `options`, each with its file in `show`. Commands in `then` are "
            "how you ask for them: none runs before the yes, and after it they run "
            "unasked. Where only the user can take the step, `yes` says so. The card "
            "is the report: add one sentence at most. A change right in the files the "
            "user works in needs no card."
        )

    def touches(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> list[tuple[str, Any]]:
        return [("read", path) for path in files_of(args, context)]

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        agent = getattr(context, "agent", None) if context else None
        router = getattr(agent, "output_router", None) if agent else None
        title = title_of(args)
        desk = getattr(getattr(router, "widgets", None), "questions", None)
        former = None
        if asked := str(args.get("id") or "").strip():
            former = await desk.last(asked) if desk is not None else None
            # A name of the asker's own for a first question names no earlier one.
            if former is None and (is_question_id(asked) or args.get("close")):
                return ToolResult(error=f"There is no question {asked!r}")
        if close := str(args.get("close") or "").strip():
            if former is None:
                return ToolResult(error="`close` needs the `id` of a question")
            desk.settle(former, close)
            return ToolResult(output=f"{former.question_id} is closed", exit_code=0)
        if not title and former is None:
            return ToolResult(error="`title` is required: the question in one line")
        if router is None:
            return await self._stdin_fallback(title)

        if desk is not None and not desk.sent_back and (said := left_out(args)):
            desk.sent_back = True
            return ToolResult(output=said, exit_code=0)
        try:
            event = await question_event(args, former, shelf_of(agent, context))
        except ValueError as error:
            if desk is not None:
                desk.sent_back = True
            return ToolResult(error=str(error))
        if desk is not None:
            desk.sent_back = False
        spec = event.payload
        is_open = former is not None and desk.find(former.id) is not None
        if former is not None:
            desk.replaced(former)
        if spec["wait"]:
            spec["job_id"] = str(getattr(context, "job_id", "") or "")
            return await self._wait(router, event, args.get("timeout_s"))
        await router.emit(event)
        said = f"Asked, id {spec['question_id']}. The answer comes as a message."
        if not has_interactive_responder(router):
            said += " Nobody is here now; the question waits in the session."
        asked = {
            "version": event.id,
            "title": spec["title"],
            "text": in_short(spec),
            "renews": former.id if is_open else "",
        }
        return ToolResult(output=said, exit_code=0, metadata={"question": asked})

    async def _wait(self, router: Any, event: OutputEvent, timeout: Any) -> ToolResult:
        """Put the question and return what the user said to it."""
        if not has_interactive_responder(router):
            return ToolResult(
                output=(
                    "(no responder: nobody can choose an answer here. Put the question "
                    "and its choices into your reply)"
                ),
                exit_code=0,
            )
        timeout_s = float(timeout) if timeout is not None else None
        try:
            reply: UIReply = await router.emit_and_wait(event, timeout_s=timeout_s)
        except Exception as error:
            logger.warning("A question failed", error=str(error), exc_info=True)
            return await self._stdin_fallback(event.payload["prompt"])
        if reply.is_timeout:
            asked, _ = split_version_id(event.id)
            return ToolResult(
                output=(
                    f"(no answer yet; {asked} stays open, and the answer comes as a "
                    "message)"
                ),
                exit_code=0,
            )
        answer = read_answer(event.payload, reply.action_id, reply.values)
        unsaid = answer.kind == "no" and not answer.pressed
        said = "" if unsaid else told(event.payload, answer)
        return ToolResult(output=said or "(no response)", exit_code=0)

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
