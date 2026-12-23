"""``/memory``: show the creature's notes in full."""

from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.core.notes.model import TOOL_NAME
from kohakuterrarium.core.notes.render import author
from kohakuterrarium.core.notes.store import notes_of
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


@register_user_command(TOOL_NAME)
class MemoryCommand(BaseUserCommand):
    name = TOOL_NAME
    aliases = ["scratchpad", "pad"]
    description = "Show the creature's memory; add a name to see one note"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        notes = notes_of(context.agent)
        if notes is None:
            return UserCommandResult(error="no focused creature")
        current = notes.current()
        name = args.strip()
        if name:
            if name not in current:
                return UserCommandResult(error=f"There is no note '{name}'")
            return UserCommandResult(output=current[name].text)
        if not current:
            return UserCommandResult(output="The memory is empty")
        parts = []
        for note in reversed(list(current.values())):
            who = author(note)
            parts.append(f"## {note.name}{f' ({who})' if who else ''}\n{note.text}")
        return UserCommandResult(output="\n\n".join(parts))
