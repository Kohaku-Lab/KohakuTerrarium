"""Clear live conversation context while preserving recorded session history."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.core.token_ledger import reset_context_tokens
from kohakuterrarium.session.store.records.conversation.snapshot import (
    save_agent_snapshot,
)
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_confirm,
    ui_notify,
)
from kohakuterrarium.utils.wording.counted import counted


async def _do_clear(context: UserCommandContext, say: Say) -> str:
    """Clear context, emit its activity, persist the empty snapshot, and summarize."""
    agent = context.agent
    msgs = len(agent.controller.conversation.get_messages())
    agent.controller.flush()
    reset_context_tokens(agent)

    # Activity notification keeps frontends and the session event log synchronized.
    agent.output_router.notify_activity(
        "context_cleared",
        f"Cleared {counted(msgs, 'message')}",
        metadata={"messages_cleared": msgs, "context_tokens": 0},
    )

    # Persisting after mutation ensures resume restores the cleared state.
    if agent.session_store:
        session_output = getattr(agent, "_session_output", None)
        if session_output is not None:
            await session_output.drain()
        save_agent_snapshot(
            agent.session_store,
            agent.config.name,
            agent,
            agent.controller.conversation.snapshot_messages(),
        )

    return say(
        "Conversation cleared ({messages} removed from context).",
        messages=say.messages(msgs),
    )


@register_user_command("clear")
class ClearCommand(BaseUserCommand):
    name = "clear"
    aliases = []
    description = "Clear conversation context (history preserved in session)"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if not context.agent:
            return UserCommandResult(error=say("There is no creature here."))

        # Confirming frontends resubmit with ``--force`` to avoid a second prompt.
        if args.strip() == "--force":
            msg = await _do_clear(context, say)
            return UserCommandResult(
                output=msg,
                data=ui_notify(say("Context cleared"), level="success"),
            )

        msgs = len(context.agent.controller.conversation.get_messages())

        # Interactive terminal input provides an immediate command path.
        if context.input_module:
            msg = await _do_clear(context, say)
            return UserCommandResult(output=msg)

        # Frontends without an input module must confirm before destructive clearing.
        return UserCommandResult(
            output=say("Clear {messages}?", messages=say.messages(msgs)),
            data=ui_confirm(
                say(
                    "Clear {messages} from conversation context?\n"
                    "Chat history will be preserved in the session log.",
                    messages=say.messages(msgs),
                ),
                action="clear",
                action_args="--force",
            ),
        )
