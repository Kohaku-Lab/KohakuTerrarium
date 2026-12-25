"""Slash commands that a part above the built-in ones brings along, and who is shown which."""

from typing import Any

_modules: list[str] = []


def offer_commands(*modules: str) -> None:
    """Name modules that register commands; they are imported once one is asked for."""
    _modules.extend(name for name in modules if name not in _modules)


def offered_modules() -> tuple[str, ...]:
    return tuple(_modules)


def offered_to(agent: Any, commands: dict[str, Any]) -> dict[str, Any]:
    """Those of ``commands`` that make sense for ``agent``, for a list of them."""
    return {
        name: command
        for name, command in commands.items()
        if not hasattr(command, "is_offered") or command.is_offered(agent)
    }


__all__ = ["offer_commands", "offered_modules", "offered_to"]
