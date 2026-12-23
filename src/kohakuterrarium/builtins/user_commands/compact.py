"""Trigger manual conversation compaction and report why it may be skipped."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_notify,
)


@register_user_command("compact")
class CompactCommand(BaseUserCommand):
    name = "compact"
    aliases = []
    description = "Compact conversation context now"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if not context.agent:
            return UserCommandResult(error=say("No agent context."))
        mgr = context.agent.compact_manager
        if not mgr:
            return UserCommandResult(error=say("Compaction not configured."))
        if mgr.is_compacting:
            return UserCommandResult(
                output=say("Compaction already in progress."),
                data=ui_notify(say("Compaction already in progress"), level="warning"),
            )
        if not mgr.trigger_compact():
            # The manager records a skip reason so each rejected trigger can
            # produce a specific user-facing explanation.
            reason = getattr(mgr, "_last_skip_reason", "") or ""
            messages = {
                "no_controller": (
                    "Compaction unavailable — no controller is bound to this creature.",
                    "Compaction unavailable",
                ),
                "too_short": (
                    "Nothing to compact yet — the conversation is too short.",
                    "Nothing to compact",
                ),
                "busy": (
                    "Compaction ignored because another compact job is running.",
                    "Compaction already running",
                ),
            }
            output, notify = messages.get(
                reason,
                (
                    "Compaction was not triggered.",
                    "Compaction not triggered",
                ),
            )
            return UserCommandResult(
                output=say(output),
                data=ui_notify(say(notify), level="warning"),
            )
        return UserCommandResult(
            output=say("Compaction triggered."),
            data=ui_notify(say("Context compaction started"), level="info"),
        )
