"""Edit a prior conversation message and regenerate from that point."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


def _parse_args(args: str) -> tuple[int | None, str]:
    """Parse a message index and replacement content, or return an empty result."""
    s = (args or "").strip()
    if not s:
        return None, ""
    parts = s.split(None, 1)
    try:
        idx = int(parts[0])
    except ValueError:
        return None, ""
    content = parts[1] if len(parts) > 1 else ""
    return idx, content


@register_user_command("edit")
class EditCommand(BaseUserCommand):
    name = "edit"
    aliases = []
    description = "Edit a past user message and re-run from it"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if not context.agent:
            return UserCommandResult(error=say("There is no creature here."))
        idx, content = _parse_args(args)
        if idx is None or not content:
            return UserCommandResult(
                error=say.usage("/edit <message_index> <new content>")
            )
        # Negative indices follow Python sequence semantics for recent messages.
        msgs = context.agent.controller.conversation.get_messages()
        n = len(msgs)
        if idx < 0:
            idx += n
        if idx < 0 or idx >= n:
            return UserCommandResult(
                error=say(
                    "Index {index} out of range (conversation has {messages})",
                    index=idx,
                    messages=say.messages(n),
                )
            )
        await context.wake_for_rerun()
        await context.agent.edit_and_rerun(idx, content)
        return UserCommandResult(
            output=say("Edited message {index} and re-running...", index=idx)
        )
