"""List each active trigger's identity, type, state, and creation time."""

from kohakuterrarium.builtins.command_words import Say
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
            return UserCommandResult(error=say("No agent context."))
        tm = getattr(agent, "trigger_manager", None)
        if tm is None:
            return UserCommandResult(output=say("No trigger manager on this creature."))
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
            lines.append(
                f"  {status:<10} {info.trigger_id:<24} "
                f"{info.trigger_type:<20} {created}"
            )
        return UserCommandResult(output="\n".join(lines))
