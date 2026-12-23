"""Everything Studio can ask of a node; importing this module makes it known."""

from types import ModuleType

from kohakuterrarium.studio.node import audit, memory, owners
from kohakuterrarium.studio.node.attach import chat, file_watch, terminal
from kohakuterrarium.studio.node.creature import runtime
from kohakuterrarium.studio.node.files import actions as file_actions
from kohakuterrarium.studio.node.sessions import (
    editing,
    facts,
    handles,
    members,
    searching,
    moving,
    reading,
    recipe,
    start,
    stopping,
)

_MODULES: tuple[ModuleType, ...] = (
    audit,
    chat,
    file_watch,
    terminal,
    file_actions,
    memory,
    owners,
    editing,
    facts,
    handles,
    members,
    searching,
    moving,
    reading,
    start,
    recipe,
    stopping,
    runtime,
)


def load() -> tuple[str, ...]:
    """The modules whose operations and streams this process offers."""
    return tuple(module.__name__ for module in _MODULES)


__all__ = ["load"]
