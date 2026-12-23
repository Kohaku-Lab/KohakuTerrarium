"""Everything Studio can ask of a node; importing this module makes it known."""

from types import ModuleType

from kohakuterrarium.studio.node import audit, memory, owners
from kohakuterrarium.studio.node.attach import chat, file_watch, terminal
from kohakuterrarium.studio.node.files import actions as file_actions

_MODULES: tuple[ModuleType, ...] = (
    audit,
    chat,
    file_watch,
    terminal,
    file_actions,
    memory,
    owners,
)


def load() -> tuple[str, ...]:
    """The modules whose operations and streams this process offers."""
    return tuple(module.__name__ for module in _MODULES)


__all__ = ["load"]
