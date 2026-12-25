"""Inspect and explicitly replace missing historical local image references."""

from kohakuterrarium.session.conversation.media import repair_history_images
from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_confirm,
)


@register_user_command("repair-images")
class RepairImagesCommand(BaseUserCommand):
    name = "repair-images"
    description = "Inspect missing historical images and confirm their replacement"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if context.agent is None:
            return UserCommandResult(error=say("There is no creature here."))
        tokens = args.split()
        if tokens and (len(tokens) != 2 or tokens[0] != "--apply"):
            return UserCommandResult(
                error=say.usage("/repair-images [--apply <confirmation>]")
            )
        confirmation = tokens[1] if tokens else None
        found, token = await repair_history_images(context.agent, confirmation)
        if confirmation is not None:
            return UserCommandResult(
                output=say.many(
                    len(found),
                    "Replaced {n} missing historical image with a text note. Retry your message.",
                    "Replaced {n} missing historical images with text notes. Retry your message.",
                )
            )
        if not found:
            return UserCommandResult(
                output=say(
                    "No repairable missing historical images. Current, unfinished, "
                    "and unidentified turns remain protected."
                )
            )
        listing = "\n".join(
            "- "
            + say(
                "turn {turn}, message {message}, part {part}: {url}",
                turn=item.turn_index,
                message=item.message_index,
                part=item.part_index,
                url=item.url,
            )
            for item in found
        )
        question = say.many(
            len(found),
            "Replace {n} missing historical image with a text note?",
            "Replace {n} missing historical images with text notes?",
        )
        kept = say(
            "Only this branch's context will change; recorded events are preserved."
        )
        prompt = f"{question}\n{listing}\n{kept}"
        command = f"/repair-images --apply {token}"
        return UserCommandResult(
            output=f"{prompt}\n" + say("Confirm with {command}", command=command),
            data=ui_confirm(prompt, action=self.name, action_args=f"--apply {token}"),
        )
