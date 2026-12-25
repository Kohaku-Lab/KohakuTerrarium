"""List each active trigger's name, kind, state, and creation time."""

from rich.cells import set_cell_size

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.trigger import trigger_kind, trigger_name
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


@register_user_command("triggers")
class TriggersCommand(BaseUserCommand):
    name = "triggers"
    aliases = ["trigger"]
    description = "List active triggers (read-only)."
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        if agent is None:
            return UserCommandResult(error=say("There is no creature here."))
        tm = getattr(agent, "trigger_manager", None)
        if tm is None:
            return UserCommandResult(output=say("This creature cannot use triggers."))
        try:
            entries = list(tm.list())
        except Exception as exc:
            return UserCommandResult(
                error=say("Failed to list triggers: {error}", error=exc)
            )
        if not entries:
            return UserCommandResult(output=say("No active triggers."))
        lines = [say("Active triggers ({n}):", n=len(entries))]
        for info in entries:
            status = f"● {say('running')}" if info.running else f"○ {say('idle')}"
            created = info.created_at.isoformat(timespec="seconds")
            name = trigger_name(info.trigger_id, info.trigger_type, say)
            kind = trigger_kind(info.trigger_type, say)
            shown = name if name.startswith(kind) else f"{name} · {kind}"
            lines.append(f"  {status:<10} {set_cell_size(shown, 40)} {created}")
        return UserCommandResult(output="\n".join(lines))
