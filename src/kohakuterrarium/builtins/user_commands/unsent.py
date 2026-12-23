"""List, send or drop the messages that never reached a turn."""

from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.terrarium.creature.kept_inputs import drop_unsent, send_unsent

USAGE = "/unsent | /unsent send [NUMBER] | /unsent drop [NUMBER]"
PREVIEW_CHARS = 70


def _unsent(agent: Any) -> list[dict[str, Any]]:
    waiting = getattr(agent, "waiting_events", None) or []
    return [one for one in waiting if one.get("unsent")]


def _short(entry: dict[str, Any]) -> str:
    text = " ".join(entry["preview"].split())
    return text if len(text) <= PREVIEW_CHARS else text[: PREVIEW_CHARS - 1] + "…"


def unsent_note(say: Say, agent: Any, to: str = "") -> str:
    """One line on what was not sent, or an empty string; ``to`` names the creature."""
    entries = _unsent(agent)
    if not entries:
        return ""
    note = say.many(
        len(entries),
        "{n} message was not sent: {first}",
        "{n} messages were not sent: {first}, …",
        first=_short(entries[0]),
    )
    how = say("(/unsent send sends, /unsent drop discards)")
    return f"{to}: {note}  {how}" if to else f"{note}  {how}"


@register_user_command("unsent")
class UnsentCommand(BaseUserCommand):
    name = "unsent"
    description = "Messages that were not sent: list, send [NUMBER] or drop [NUMBER]"
    layer = CommandLayer.AGENT
    needs_engine = True
    safe_while_busy = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        engine = context.extra.get("engine")
        if engine is None:
            return UserCommandResult(error=say("No creature selected"))
        creature = engine.get_creature(context.extra.get("creature_id"))
        entries = _unsent(creature.agent)
        action, _, number = args.strip().lower().partition(" ")
        number = number.strip()
        if action not in ("", "send", "drop"):
            return UserCommandResult(error=say.usage(USAGE))
        if not entries:
            return UserCommandResult(output=say("Every message was sent"))
        if not action:
            lines = [f"  {n}. {_short(one)}" for n, one in enumerate(entries, 1)]
            said = [say("Not sent:"), *lines, say.usage(USAGE)]
            return UserCommandResult(output="\n".join(said))
        if number:
            if not number.isdecimal() or not 1 <= int(number) <= len(entries):
                error = say("No unsent message {number}", number=number)
                return UserCommandResult(error=error)
            entries = [entries[int(number) - 1]]
        sending = action == "send"
        if sending:
            sent = send_unsent(engine, creature, [e["id"] for e in entries])
            done = [e for e in entries if e["id"] in sent]
        else:
            done = [e for e in entries if drop_unsent(creature, e["id"])]
        if not done:
            return UserCommandResult(output=say("Nothing left to do"))
        if len(done) == 1:
            text = _short(done[0])
            said = say("Sent: {text}" if sending else "Dropped: {text}", text=text)
        else:
            count = say.messages(len(done))
            said = say(
                "Sent {messages}" if sending else "Dropped {messages}", messages=count
            )
        return UserCommandResult(output=said)
