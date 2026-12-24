"""Expose builtin user slash commands to catalog clients."""

from kohakuterrarium.api.routing import Router
from kohakuterrarium.utils.deferred import deferred

get_builtin_user_command = deferred(
    "kohakuterrarium.builtins.user_commands:get_builtin_user_command"
)
list_builtin_user_commands = deferred(
    "kohakuterrarium.builtins.user_commands:list_builtin_user_commands"
)


router = Router()


@router.get("")
async def list_commands():
    """List builtin slash commands with aliases and access layers."""
    result = []
    for name in list_builtin_user_commands():
        cmd = get_builtin_user_command(name)
        if cmd:
            result.append(
                {
                    "name": cmd.name,
                    "aliases": cmd.aliases,
                    "description": cmd.description,
                    "layer": cmd.layer.value,
                }
            )
    return result
