"""Everything Studio can ask of a node; importing this module makes it known."""

from types import ModuleType

from kohakuterrarium.studio.node import audit, computer, memory, owners
from kohakuterrarium.studio.node.attach import chat, file_watch, screen, terminal
from kohakuterrarium.studio.node.creature import runtime
from kohakuterrarium.studio.node.files import actions as file_actions
from kohakuterrarium.studio.node.sessions import (
    deleting,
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
from kohakuterrarium.terrarium.multi_node.group import node as group_parts

_MODULES: tuple[ModuleType, ...] = (
    audit,
    computer,
    chat,
    file_watch,
    screen,
    terminal,
    file_actions,
    memory,
    owners,
    deleting,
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
    group_parts,
)


def load() -> tuple[str, ...]:
    """The modules whose operations and streams this process offers."""
    return tuple(module.__name__ for module in _MODULES)


__all__ = ["load"]
