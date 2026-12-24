"""``ask``: put a question, a choice or finished work to the user."""

import asyncio
import contextlib
import json
import sys
from typing import Any

from kohakuterrarium.builtins.plugins.permgate.arguments import (
    describe_args,
    shown_args,
)
from kohakuterrarium.builtins.tools.arguments import bool_arg
from kohakuterrarium.builtins.tools.ask.shown import is_diff, shown_items
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.questions.calls import MAX_CALLS, read_call
from kohakuterrarium.modules.output.questions.model import (
    MAX_TITLE,
    answer_words,
    as_text,
    in_full,
    new_question_id,
    read_answer,
    split_version_id,
    is_proposal,
    takes_yes,
    version_id,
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

_TEXTS = ("text", "yes", "undo", "until")


@register_builtin("ask")
class AskTool(BaseTool):
    """Ask the user, and either wait for the answer or go on until it comes."""

    changes_nothing = True
    needs_context: bool = True

    @property
    def tool_name(self) -> str:
        return "ask"

    @property
    def description(self) -> str:
        return (
            "Hand in finished work for the user's yes, or ask a question or a choice. "
            "Use it when the next step is theirs to decide. Not for a teammate - use "
            "send_channel."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def prompt_contribution(self) -> str | None:
        return (
            "End with `ask` when you finished work on a branch of its own, or a "
            "report, document or message that somebody else will get, and before "
            "you buy anything: the next step is the user's to order, and their yes "
            'orders it, a commit and a merge too. For a branch: title "Merge the '
            'faster search into main?", show ["git diff main"], then ["git add src '
            'tests && git commit -m ...", "git switch main && git merge '
            'faster-search"], yes "The change is in main; nothing is pushed." '
            "Commands in `then` are how you ask for them: none runs before the yes, "
            "and after it they run unasked. Where only the user can take the step, "
            "`yes` says so. The card is the report: add one sentence at most. A "
            "change right in the files the user works in needs no card. Ask a "
            "question when only the user has the fact or preference."
        )

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        agent = getattr(context, "agent", None) if context else None
        router = getattr(agent, "output_router", None) if agent else None
        title = _line(args.get("title") or args.get("question") or args.get("body"))
        desk = getattr(getattr(router, "widgets", None), "questions", None)
        former = None
        if asked := str(args.get("id") or "").strip():
            former = await desk.last(asked) if desk is not None else None
            if former is None:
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

        question_id = former.question_id if former else new_question_id()
        number = split_version_id(former.id)[1] + 1 if former else 1
        try:
            spec = await _spec(args, context, question_id, number)
        except ValueError as error:
            return ToolResult(error=str(error))
        spec["title"] = title or former.spec["title"]
        spec["prompt"] = as_text(spec)
        if former is not None:
            desk.replaced(former)
        event = OutputEvent(
            type="selection" if spec.get("options") else "ask_text",
            interactive=True,
            id=version_id(question_id, number),
            payload=spec,
        )
        if spec["wait"]:
            spec["job_id"] = str(getattr(context, "job_id", "") or "")
            return await self._wait(router, event, args.get("timeout_s"))
        await router.emit(event)
        said = f"Asked, id {question_id}. The answer comes as a message."
        if not has_interactive_responder(router):
            said += " Nobody is here now; the question waits in the session."
        return ToolResult(
            output=said, exit_code=0, metadata={"question": in_full(spec)}
        )

    async def _wait(self, router: Any, event: OutputEvent, timeout: Any) -> ToolResult:
        """Put the question and return what the user said to it."""
        if not has_interactive_responder(router):
            return ToolResult(
                output="(no responder: no interactive UI is attached to answer)",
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
        said = (
            "" if answer.kind == "no" and not answer.pressed else answer_words(answer)
        )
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


async def _spec(
    args: dict[str, Any], context: ToolContext | None, question_id: str, number: int
) -> dict[str, Any]:
    """What every client gets of the question; raises ``ValueError`` with a reason."""
    options = await _options(args.get("options"), context, question_id)
    then = _calls(args.get("then"), context)
    if then and options:
        raise ValueError("`then` runs after a yes, and picking an option is no yes")
    spec: dict[str, Any] = {
        "question_id": question_id,
        "number": number,
        # A sub-agent is gone before a message could reach it.
        "wait": bool_arg(args, "wait") or bool(getattr(context, "subagent", "")),
        "multiline": True,
        "placeholder": str(args.get("placeholder") or ""),
        **{
            name: text for name in _TEXTS if (text := str(args.get(name) or "").strip())
        },
    }
    shown = _entries(args.get("show"))
    if is_proposal({"show": shown, "options": options}) and not (
        then or spec.get("yes")
    ):
        raise ValueError("`yes` is missing: what happens after the user's yes")
    if args.get("then") is None and any(map(is_diff, shown)):
        raise ValueError(
            "`then` is missing: the commands that bring this change in after a yes, "
            "commit and merge; none runs before it"
        )
    if show := await shown_items(shown, context, question_id):
        spec["show"] = show
    if options:
        spec["options"] = options
    if then:
        spec["then"] = then
    if ran := [str(one) for one in _entries(args.get("ran"))]:
        spec["ran"] = ran
        spec["ran_worked"] = await _which_worked(ran, context)
    spec["takes_yes"] = takes_yes(spec)
    return spec


async def _which_worked(
    ran: list[str], context: ToolContext | None
) -> list[bool | None]:
    """Whether the recorded run of each command worked, None where there is none."""
    agent = getattr(context, "agent", None)
    store = getattr(agent, "session_store", None)
    if not hasattr(store, "runs_worked"):
        return [None] * len(ran)
    return await store.run(store.runs_worked, agent.config.name, ran)


async def _options(
    raw: Any, context: ToolContext | None, question_id: str
) -> list[dict[str, Any]]:
    found = []
    for number, one in enumerate(_entries(raw), 1):
        one = one if isinstance(one, dict) else {"name": one}
        name = _line(one.get("name") or one.get("label"))
        if not name:
            raise ValueError("Every option needs a `name`")
        option = {"id": str(number), "label": name}
        if note := str(one.get("note") or one.get("description") or "").strip():
            option["description"] = note
        if show := await shown_items(_entries(one.get("show")), context, question_id):
            option["show"] = show
        found.append(option)
    if len(found) == 1:
        raise ValueError("one option is no choice: leave `options` out, a yes is there")
    return found


def _calls(raw: Any, context: ToolContext | None) -> list[dict[str, str]]:
    entries = [str(one) for one in _entries(raw)]
    if len(entries) > MAX_CALLS:
        raise ValueError(f"`then` takes up to {MAX_CALLS} calls")
    registry = getattr(getattr(context, "agent", None), "registry", None)

    def current_call(name: str, args: dict[str, Any]) -> tuple[str, dict] | None:
        known = registry is not None and registry.get_tool(name) is not None
        return registry.current_call(name, args) if known else None

    cwd = str(getattr(context, "working_dir", "") or "")
    return [
        read_call(one, cwd, current_call, lambda args: describe_args(shown_args(args)))
        for one in entries
    ]


def _entries(raw: Any) -> list[Any]:
    """The entries of a list; a call written as text gives it as JSON."""
    if isinstance(raw, str) and raw.lstrip().startswith("["):
        with contextlib.suppress(ValueError):
            raw = json.loads(raw)
    return raw if isinstance(raw, list) else [raw] if raw else []


def _line(raw: Any) -> str:
    return " ".join(str(raw or "").split())[:MAX_TITLE]
