"""Ask a private side question without interrupting the main conversation."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.subagent.record import way_on
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)

_ACTIONS = ("--continue", "--more", "--open", "--stop")


@register_user_command("btw")
class BtwCommand(BaseUserCommand):
    name = "btw"
    description = (
        "Ask a context-aware side question; --continue/--more/--open/--stop JOB_ID"
    )
    layer = CommandLayer.AGENT
    safe_while_busy = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        if agent is None:
            return UserCommandResult(error=say("No creature selected"))
        manager = agent.subagent_manager
        manager._check_side_enabled()
        text = args.strip()
        if not text:
            return UserCommandResult(
                output=say.usage(
                    "/btw QUESTION | /btw --continue JOB_ID QUESTION | "
                    "/btw --more JOB_ID | /btw --open JOB_ID | /btw --stop JOB_ID"
                )
            )
        if text.startswith("--"):
            pieces = text.split(None, 2)
            if len(pieces) < 2 or pieces[0] not in _ACTIONS:
                return UserCommandResult(
                    error=say(
                        "Use --continue, --more, --open, or --stop with a side "
                        "conversation job ID"
                    )
                )
            action, job_id = pieces[:2]
            conversation, meta = manager.side_conversation(job_id)
            if action == "--stop":
                stopped = await manager.cancel(job_id)
                if stopped:
                    meta = {**meta, "status": "cancelled"}
                    meta["way_on"] = way_on(meta)
                return UserCommandResult(
                    output=(
                        say("Side conversation stopped")
                        if stopped
                        else say("Side conversation is not running")
                    ),
                    data={"type": "side_conversation", **meta},
                )
            if action == "--continue":
                if len(pieces) != 3 or not pieces[2].strip():
                    return UserCommandResult(
                        error=say("A follow-up question is required")
                    )
                await manager.continue_side(job_id, pieces[2])
                _, meta = manager.side_conversation(job_id)
                output = say("Continuing side conversation {id}", id=job_id)
            elif action == "--more":
                if not await manager.side_goes_on(job_id):
                    return UserCommandResult(
                        error=say(
                            "The money limit is not reached, so nothing was changed."
                        )
                    )
                _, meta = manager.side_conversation(job_id)
                output = say("Continuing side conversation {id}", id=job_id)
            else:
                messages = conversation.get_messages()[
                    meta.get("inherited_message_count", 0) :
                ]
                output = "\n\n".join(
                    f"{message.role}: {message.get_text_content()}"
                    for message in messages
                    if message.role in {"user", "assistant"}
                    and not message.get_text_content().startswith(
                        "[Private context fork instructions]"
                    )
                ) or say("Side conversation is starting")
        else:
            job_id = await manager.start_side(text)
            _, meta = manager.side_conversation(job_id)
            output = say(
                "Side conversation {id} started. /btw --open {id} to view it.",
                id=job_id,
            )
        return UserCommandResult(
            output=output, data={"type": "side_conversation", **meta}
        )
