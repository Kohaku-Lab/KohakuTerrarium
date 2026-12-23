"""Stop the focused creature or resolve and stop a named creature."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


def _resolve_target(name: str, context: UserCommandContext):
    """Resolve the focused or named creature, returning ``None`` if unavailable."""
    engine = (context.extra or {}).get("engine")
    if engine is None:
        return None
    target_name = (name or "").strip()
    if not target_name:
        cid = (context.extra or {}).get("creature_id", "")
        if not cid:
            return None
        try:
            return engine.get_creature(cid)
        except Exception:
            return None
    try:
        return engine.get_creature(target_name)
    except Exception:
        pass
    for c in engine.list_creatures():
        if c.name == target_name or c.creature_id == target_name:
            return c
    return None


@register_user_command("stop")
class StopCommand(BaseUserCommand):
    name = "stop"
    aliases = []
    description = "Stop the focused (or named) creature"
    layer = CommandLayer.AGENT
    needs_engine = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        target = _resolve_target(args, context)
        if target is None:
            return UserCommandResult(
                error=say("unknown creature: {name}", name=args.strip() or "focus")
            )
        if not target.is_running:
            return UserCommandResult(
                output=say("{name} is already stopped", name=target.name)
            )
        try:
            await target.stop()
        except Exception as e:  # pragma: no cover
            return UserCommandResult(error=say("stop failed: {error}", error=e))
        return UserCommandResult(output=say("Stopped {name}", name=target.name))
