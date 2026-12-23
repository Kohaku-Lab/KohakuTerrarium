"""``/memory``: show and change the notes in the creature's memory."""

import re

from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.core.memory.model import KEPT, SESSION, TOOL_NAME, USER
from kohakuterrarium.core.memory.render import author_name
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.terrarium.creature.memory import agent_change_memory, read_memory

# A name of several words stands in quotes.
_ARGS_RE = re.compile(r"\s*(?:\"([^\"]*)\"|(\S+))\s*(.*)", re.DOTALL)


@register_user_command(TOOL_NAME)
class MemoryCommand(BaseUserCommand):
    name = TOOL_NAME
    aliases = ["scratchpad", "pad"]
    description = (
        "Show or change the memory: [name] | set <name> <text> | keep <name> | "
        "delete <name> | clear"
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
            case "set" | "delete" | "keep" if rest.strip():
                quoted, plain, text = _ARGS_RE.match(rest).groups()
                return await _change(context.agent, verb, quoted or plain or "", text)
            case "set" | "delete" | "keep":
                usage = "set <name> <text>" if verb == "set" else f"{verb} <name>"
                return UserCommandResult(error=f"usage: /{self.name} {usage}")
            case "clear" if not rest.strip():
                names = list(notes.current())
                for name in names:
                    await agent_change_memory(context.agent, name, None)
                kept = len((await read_memory(context.agent))["notes"])
                stay = f"; {kept} kept notes stay" if kept else ""
                return UserCommandResult(output=f"Deleted {len(names)} notes{stay}")
        return _show((await read_memory(context.agent))["notes"], words.strip('"'))


async def _change(agent: object, verb: str, name: str, text: str) -> UserCommandResult:
    if verb == "set" and not text.strip():
        return UserCommandResult(error=f"What should '{name}' say?")
    notes = (await read_memory(agent))["notes"]
    note = next((note for note in notes if note["name"] == name), None)
    if note is None and verb != "set":
        return UserCommandResult(error=f"There is no note '{name}'")
    where = KEPT if verb == "keep" else note["where"] if note else SESSION
    base = note["change_id"] if note else ""
    text = {"set": text, "keep": note and note["text"]}.get(verb)
    try:
        newer = await agent_change_memory(agent, name, text, base, where)
    except ValueError as exc:
        return UserCommandResult(error=str(exc))
    if newer["conflict"]:
        return UserCommandResult(
            error=f"Not done: '{name}' says something else already:\n"
            f"{newer['conflict']['text']}"
        )
    kind = "kept note" if where == KEPT else "note"
    done = {"set": f"Saved {kind} '{name}'", "delete": f"Deleted {kind} '{name}'"}
    return UserCommandResult(
        output=done.get(verb, f"'{name}' is kept: later sessions have it too")
    )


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
        facts = ", ".join(filter(None, ("kept" if note["where"] == KEPT else "", who)))
        head = f"## {note['name']}{f' ({facts})' if facts else ''}"
        parts.append(f"{head}\n{note['text']}")
    return UserCommandResult(output="\n\n".join(parts))
