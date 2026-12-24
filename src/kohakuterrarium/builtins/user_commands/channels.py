"""List the channels available to the focused creature."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


@register_user_command("channels")
class ChannelsCommand(BaseUserCommand):
    name = "channels"
    aliases = []
    description = "List channels the focused creature participates in"
    layer = CommandLayer.AGENT
    needs_engine = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        engine = (context.extra or {}).get("engine")
        cid = (context.extra or {}).get("creature_id", "")
        if engine is None or not cid:
            return UserCommandResult(error=say("no creature context"))
        try:
            creature = engine.get_creature(cid)
        except Exception:
            return UserCommandResult(error=say("unknown creature: {name}", name=cid))
        known = engine.get_graph(creature.graph_id).channels
        listen, send = (
            [name for name in names or () if not (name in known and known[name].direct)]
            for names in (creature.listen_channels, creature.send_channels)
        )
        if not listen and not send:
            return UserCommandResult(
                output=say(
                    "{name}: no channels (single-creature setup?)", name=creature.name
                )
            )
        lines = [say("Channels for {name}:", name=creature.name)]
        if listen:
            lines.append("  " + say("listen: {channels}", channels=", ".join(listen)))
        if send:
            lines.append("  " + say("send:   {channels}", channels=", ".join(send)))
        return UserCommandResult(output="\n".join(lines))
