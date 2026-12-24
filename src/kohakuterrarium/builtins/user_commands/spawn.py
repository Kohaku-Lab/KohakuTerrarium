"""Spawn a creature into the focused creature's graph when that one is privileged."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.terrarium.tools.inherit import inherited_settings


@register_user_command("spawn")
class SpawnCommand(BaseUserCommand):
    name = "spawn"
    aliases = []
    description = "Spawn a new creature from a recipe (privileged focus only)"
    layer = CommandLayer.AGENT
    closed_to_limited = True
    needs_engine = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        recipe = (args or "").strip()
        if not recipe:
            return UserCommandResult(error=say.usage("/spawn <recipe-path-or-name>"))
        engine = (context.extra or {}).get("engine")
        cid = (context.extra or {}).get("creature_id", "")
        if engine is None or not cid:
            return UserCommandResult(error=say("no creature context"))
        try:
            focus = engine.get_creature(cid)
        except Exception:
            return UserCommandResult(error=say("unknown creature: {name}", name=cid))
        if not getattr(focus, "is_privileged", False):
            return UserCommandResult(
                error=say("/spawn requires a privileged focused creature")
            )
        try:
            spawned = await engine.add_creature(
                recipe,
                graph=focus.graph_id,
                io="hosted",
                settings=lambda built: inherited_settings(
                    focus.agent, built.agent, "", only=("permgate",)
                ),
            )
        except Exception as e:  # pragma: no cover
            return UserCommandResult(error=say("spawn failed: {error}", error=e))
        name = getattr(spawned, "name", recipe)
        return UserCommandResult(output=say("Spawned {name}", name=name))
