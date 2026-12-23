"""``/memory``: show and change the notes in the creature's memory."""

import re

from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.core.memory.model import KEPT, SESSION, TEAM, TOOL_NAME, USER
from kohakuterrarium.core.memory.render import author_name
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.terrarium.creature.memory import agent_change_memory, read_memory

# What a verb that moves a note does to it: the place and what to say.
_MOVES = {
    "keep": (KEPT, "is kept: later sessions have it too"),
    "share": (TEAM, "is a team note: every creature of the graph has it"),
}

# A name of several words stands in quotes.
_ARGS_RE = re.compile(r"\s*(?:\"([^\"]*)\"|(\S+))\s*(.*)", re.DOTALL)


@register_user_command(TOOL_NAME)
class MemoryCommand(BaseUserCommand):
    name = TOOL_NAME
    aliases = ["scratchpad", "pad"]
    description = (
        "Show or change the memory: [name] | set <name> <text> | share <name> | "
        "keep <name> | delete <name> | clear"
    )
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        notes = notes_of(context.agent)
        if notes is None:
            return UserCommandResult(error="no focused creature")
        words = args.strip()
        verb, _, rest = words.partition(" ")
        match verb:
            case "set" | "delete" | "keep" | "share" if rest.strip():
                quoted, plain, text = _ARGS_RE.match(rest).groups()
                return await _change(context.agent, verb, quoted or plain or "", text)
            case "set" | "delete" | "keep" | "share":
                usage = "set <name> <text>" if verb == "set" else f"{verb} <name>"
                return UserCommandResult(error=f"usage: /{self.name} {usage}")
            case "clear" if not rest.strip():
                names = list(notes.current())
                for name in names:
                    await agent_change_memory(context.agent, name, None)
                left = [n["where"] for n in (await read_memory(context.agent))["notes"]]
                stay = "".join(
                    f"; {left.count(place)} {place} notes stay"
                    for place in (TEAM, KEPT)
                    if place in left
                )
                return UserCommandResult(output=f"Deleted {len(names)} notes{stay}")
        return _show((await read_memory(context.agent))["notes"], words.strip('"'))


async def _change(agent: object, verb: str, name: str, text: str) -> UserCommandResult:
    if verb == "set" and not text.strip():
        return UserCommandResult(error=f"What should '{name}' say?")
    notes = (await read_memory(agent))["notes"]
    note = next((note for note in notes if note["name"] == name), None)
    if note is None and verb != "set":
        return UserCommandResult(error=f"There is no note '{name}'")
    where = note["where"] if note else SESSION
    if verb in _MOVES:
        where, moved = _MOVES[verb]
        text = note["text"]
    base = note["change_id"] if note else ""
    text = None if verb == "delete" else text
    try:
        newer = await agent_change_memory(agent, name, text, base, where)
    except ValueError as exc:
        return UserCommandResult(error=str(exc))
    if newer["conflict"]:
        return UserCommandResult(
            error=f"Not done: '{name}' says something else already:\n"
            f"{newer['conflict']['text']}"
        )
    if verb in _MOVES:
        return UserCommandResult(output=f"'{name}' {moved}")
    kind = "note" if where == SESSION else f"{where} note"
    done = "Saved" if verb == "set" else "Deleted"
    return UserCommandResult(output=f"{done} {kind} '{name}'")


def _show(notes: list[dict], name: str) -> UserCommandResult:
    if name:
        note = next((note for note in notes if note["name"] == name), None)
        if note is None:
            return UserCommandResult(error=f"There is no note '{name}'")
        return UserCommandResult(output=note["text"])
    if not notes:
        return UserCommandResult(output="The memory is empty")
    parts = []
    for note in notes:
        who = "you" if note["by"] == USER else author_name(note["by"])
        facts = ", ".join(
            filter(None, ("" if note["where"] == SESSION else note["where"], who))
        )
        head = f"## {note['name']}{f' ({facts})' if facts else ''}"
        parts.append(f"{head}\n{note['text']}")
    return UserCommandResult(output="\n\n".join(parts))
