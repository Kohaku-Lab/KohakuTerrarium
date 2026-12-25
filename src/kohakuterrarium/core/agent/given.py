"""Checks of the tools and plugins that a program hands to an agent."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.tool.base import not_a_tool


def check_tools(tools: Iterable[Any]) -> None:
    """Raise :class:`ConfigError` for the first one that is no tool."""
    for tool in tools:
        if why := not_a_tool(tool):
            raise ConfigError(why)


def check_plugins(plugins: Iterable[Any]) -> None:
    """Raise :class:`ConfigError` for the first one that is a class."""
    for plugin in plugins:
        if isinstance(plugin, type):
            name = plugin.__name__
            raise ConfigError(
                f"{name} is a class, and a plugin is an instance of it: {name}()"
            )
