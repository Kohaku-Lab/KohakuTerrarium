"""Ask a private side question without interrupting the main conversation."""

import re

from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.turn_error import GOES_ON, said_beside
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.modules.subagent.record import way_on
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)

# What an action needs the newest side conversation to be able to do.
_ACTIONS = {"--continue": "", "--more": "more", "--open": "", "--stop": "stop"}
_USAGE = (
    "/btw QUESTION | /btw --continue QUESTION | /btw --more | /btw --open | /btw --stop"
)
_ID = re.compile(r"agent_fork_\w+")
_PRIVATE = "[Private context fork instructions]"


@register_user_command("btw")
class BtwCommand(BaseUserCommand):
    name = "btw"
    description = (
        "Ask something beside the conversation; --continue QUESTION, --more, --open "
        "and --stop go on with the newest one"
    )
    layer = CommandLayer.AGENT
    safe_while_busy = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if context.agent is None:
            return UserCommandResult(error=say("No creature selected"))
        manager, text = context.agent.subagent_manager, args.strip()
        try:
            manager.check_sides()
            if not text:
                return UserCommandResult(output=_listed(say, manager.sides()))
            if text.startswith("--"):
                action, _, rest = text.partition(" ")
                return await _act(say, manager, action, rest.strip())
            job_id = await manager.start_side(text)
        except (ValueError, ConflictError) as exc:
            return UserCommandResult(error=say(str(exc)))
        _, meta = manager.side_conversation(job_id)
        output = say(
            '"{title}" is asked beside the conversation. /btw --open shows it.',
            title=meta["title"],
        )
        return _result(output, meta, told=True)


def _listed(say: Say, sides: list[dict[str, Any]]) -> str:
    """How it is used, and every side conversation with the ID that stands for it."""
    lines = [say.usage(_USAGE)]
    if sides:
        lines += [
            "",
            say(
                "Asked here, the newest first; every command also takes one of the IDs:"
            ),
            *(f"- {meta['title']} · {meta['job_id']}" for meta in sides),
        ]
    return "\n".join(lines)


async def _act(say: Say, manager: Any, action: str, rest: str) -> UserCommandResult:
    """Do ``action`` to the side conversation that ``rest`` names, else to the newest."""
    if action not in _ACTIONS:
        return UserCommandResult(error=say.usage(_USAGE))
    asks = action == "--continue"
    first, _, question = rest.partition(" ")
    if rest and (not asks or _ID.fullmatch(first)):
        job_id, question = first, question.strip()
    else:
        job_id, question = manager.newest_side(_ACTIONS[action]), rest
    if asks and not question:
        return UserCommandResult(error=say("A follow-up question is required"))
    if not job_id and action in ("--continue", "--open"):
        return UserCommandResult(error=say("Nothing was asked with /btw here yet"))
    match action:
        case "--continue":
            await manager.continue_side(job_id, question)
        case "--more" if not job_id or not await manager.side_goes_on(job_id):
            return UserCommandResult(
                error=say("The money limit is not reached, so nothing was changed.")
            )
        case "--stop" if not job_id or not await manager.cancel(job_id):
            return UserCommandResult(output=say("Side conversation is not running"))
    conversation, meta = manager.side_conversation(job_id)
    match action:
        case "--open":
            inherited = meta.get("inherited_message_count", 0)
            said = _said(conversation.get_messages()[inherited:])
            return _result(said_beside(said, meta) or say("running"), meta)
        case "--stop":
            meta = {**meta, "status": "cancelled"}
            meta["way_on"] = way_on(meta)
            return _result(say("Side conversation stopped"), meta, told=True)
    return _result(say(GOES_ON, title=meta["title"]), meta, told=True)


def _said(messages: list[Any]) -> str:
    """What was asked, quoted, and answered."""
    said = []
    for message in messages:
        text = message.get_text_content().strip()
        if not text or text.startswith(_PRIVATE):
            continue
        if message.role == "user":
            text = "\n".join(f"> {line}" for line in text.splitlines())
        elif message.role != "assistant":
            continue
        said.append(text)
    return "\n\n".join(said)


def _result(output: str, meta: dict[str, Any], told: bool = False) -> UserCommandResult:
    """``told``: its own events show it to who watches the creature."""
    data = {"type": "side_conversation", **meta, "told": told}
    return UserCommandResult(output=output, data=data)
