"""List, send or drop the messages that never reached a turn."""

from typing import Any

from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.terrarium.creature.kept_inputs import drop_unsent, send_unsent

USAGE = "Usage: /unsent | /unsent send [NUMBER] | /unsent drop [NUMBER]"
PREVIEW_CHARS = 70


def _unsent(agent: Any) -> list[dict[str, Any]]:
    waiting = getattr(agent, "waiting_events", None) or []
    return [one for one in waiting if one.get("unsent")]


def _short(entry: dict[str, Any]) -> str:
    text = " ".join(entry["preview"].split())
    return text if len(text) <= PREVIEW_CHARS else text[: PREVIEW_CHARS - 1] + "…"


def _count(entries: list[dict[str, Any]]) -> str:
    return "1 message" if len(entries) == 1 else f"{len(entries)} messages"


def unsent_note(agent: Any, to: str = "") -> str:
    """One line on what was not sent, or an empty string; ``to`` names the creature."""
    entries = _unsent(agent)
    if not entries:
        return ""
    whom = f" to {to}" if to else ""
    were = "was" if len(entries) == 1 else "were"
    more = ", …" if len(entries) > 1 else ""
    return (
        f"{_count(entries)}{whom} {were} not sent: {_short(entries[0])}{more}"
        "  (/unsent send sends, /unsent drop discards)"
    )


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
        engine = context.extra.get("engine")
        if engine is None:
            return UserCommandResult(error="No creature selected")
        creature = engine.get_creature(context.extra.get("creature_id"))
        entries = _unsent(creature.agent)
        action, _, number = args.strip().lower().partition(" ")
        if action not in ("", "send", "drop"):
            return UserCommandResult(error=USAGE)
        if not entries:
            return UserCommandResult(output="Every message was sent")
        if not action:
            lines = [f"  {n}. {_short(one)}" for n, one in enumerate(entries, 1)]
            return UserCommandResult(output="\n".join(["Not sent:", *lines, USAGE]))
        if number:
            if not number.strip().isdecimal() or not 1 <= int(number) <= len(entries):
                return UserCommandResult(error=f"No unsent message {number.strip()}")
            entries = [entries[int(number) - 1]]
        if action == "send":
            sent = send_unsent(engine, creature, [e["id"] for e in entries])
            done = [e for e in entries if e["id"] in sent]
        else:
            done = [e for e in entries if drop_unsent(creature, e["id"])]
        if not done:
            return UserCommandResult(output="Nothing left to do")
        said = "Sent" if action == "send" else "Dropped"
        if len(done) == 1:
            return UserCommandResult(output=f"{said}: {_short(done[0])}")
        return UserCommandResult(output=f"{said} {_count(done)}")
