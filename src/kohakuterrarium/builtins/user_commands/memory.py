"""``/memory``: show and change the notes in the creature's memory."""

import re

from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.core.memory.model import TOOL_NAME, USER
from kohakuterrarium.core.memory.render import author_name
from kohakuterrarium.core.memory.store import Notes, notes_of
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.terrarium.creature.memory import agent_change_memory

# A name of several words stands in quotes.
_ARGS_RE = re.compile(r"\s*(?:\"([^\"]*)\"|(\S+))\s*(.*)", re.DOTALL)


@register_user_command(TOOL_NAME)
class MemoryCommand(BaseUserCommand):
    name = TOOL_NAME
    aliases = ["scratchpad", "pad"]
    description = (
        "Show or change the memory: [name] | set <name> <text> | delete <name> | clear"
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
            case "set" | "delete" if rest.strip():
                quoted, plain, text = _ARGS_RE.match(rest).groups()
                return _change(context.agent, verb, quoted or plain or "", text)
            case "set" | "delete":
                usage = "set <name> <text>" if verb == "set" else "delete <name>"
                return UserCommandResult(error=f"usage: /{self.name} {usage}")
            case "clear" if not rest.strip():
                names = list(notes.current())
                for name in names:
                    agent_change_memory(context.agent, name, None)
                return UserCommandResult(output=f"Deleted {len(names)} notes")
        return _show(notes, words.strip('"'))


def _change(agent: object, verb: str, name: str, text: str) -> UserCommandResult:
    if verb == "set" and not text.strip():
        return UserCommandResult(error=f"What should '{name}' say?")
    if verb == "delete" and notes_of(agent).get(name) is None:
        return UserCommandResult(error=f"There is no note '{name}'")
    try:
        agent_change_memory(agent, name, text if verb == "set" else None)
    except ValueError as exc:
        return UserCommandResult(error=str(exc))
    done = "Saved" if verb == "set" else "Deleted"
    return UserCommandResult(output=f"{done} note '{name}'")


def _show(notes: Notes, name: str) -> UserCommandResult:
    current = notes.current()
    if name:
        if name not in current:
            return UserCommandResult(error=f"There is no note '{name}'")
        return UserCommandResult(output=current[name].text)
    if not current:
        return UserCommandResult(output="The memory is empty")
    parts = []
    for note in reversed(list(current.values())):
        who = "you" if note.by == USER else author_name(note.by)
        parts.append(f"## {note.name}{f' ({who})' if who else ''}\n{note.text}")
    return UserCommandResult(output="\n\n".join(parts))
