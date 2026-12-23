"""Everything Studio can ask of a node; importing this module makes it known."""

from types import ModuleType

from kohakuterrarium.studio.gems import ops as gems
from kohakuterrarium.studio.node import (
    at_login,
    audit,
    computer,
    memory,
    owners,
    package_code,
    process,
    rights,
    staying,
)
from kohakuterrarium.studio.node.attach import (
    chat,
    events,
    file_watch,
    screen,
    terminal,
)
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
from kohakuterrarium.studio.persistence import resume
from kohakuterrarium.studio.sessions.live import after_start
from kohakuterrarium.studio.symbionts import ops as symbionts
from kohakuterrarium.studio.setup.tutorial import ops as tutorial
from kohakuterrarium.terrarium.multi_node.group import node as group_parts

_MODULES: tuple[ModuleType, ...] = (
    at_login,
    audit,
    computer,
    chat,
    events,
    file_watch,
    screen,
    terminal,
    file_actions,
    memory,
    owners,
    package_code,
    process,
    rights,
    staying,
    gems,
    symbionts,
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
    after_start,
    resume,
    tutorial,
)


def load() -> tuple[str, ...]:
    """The modules whose operations and streams this process offers."""
    return tuple(module.__name__ for module in _MODULES)


__all__ = ["load"]
