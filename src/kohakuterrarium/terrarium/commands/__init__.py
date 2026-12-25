"""Slash commands that act on a graph."""

from kohakuterrarium.modules.user_command.offered import offer_commands

offer_commands(
    "kohakuterrarium.terrarium.commands.drives",
    "kohakuterrarium.terrarium.commands.spawn",
    "kohakuterrarium.terrarium.commands.unsent",
)
