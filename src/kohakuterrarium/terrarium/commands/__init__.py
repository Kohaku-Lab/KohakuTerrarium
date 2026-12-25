"""Slash commands that act on a graph."""

from kohakuterrarium.modules.user_command.offered import offer_commands

offer_commands(
    "kohakuterrarium.builtins.user_commands.bud",
    "kohakuterrarium.builtins.user_commands.drives",
    "kohakuterrarium.builtins.user_commands.spawn",
    "kohakuterrarium.builtins.user_commands.unsent",
)
