"""Describe the creature that an agent of an engine runs."""

import os
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.plugin.creature import CreatureInfo
from kohakuterrarium.terrarium.creature.naming import first_name
from kohakuterrarium.utils.moved import first_at
from kohakuterrarium.utils.project_key import project_key


def creature_info(engine: Any, agent: Any, working_dir: Path) -> CreatureInfo | None:
    """The creature of ``engine`` that ``agent`` runs, if it is one (blocking)."""
    creatures = engine.list_creatures()
    creature = next((c for c in creatures if c.agent is agent), None)
    if creature is None:
        return None
    name, called = first_name(creature), creature.name
    built_from = creature.config_ref or creature.source_ref
    ref = _whole(built_from) if built_from else creature.config_name or name
    return CreatureInfo(name, ref, project_key(working_dir), working_dir, called)


def _whole(ref: str) -> str:
    """``ref``, a path in it as the same one from every folder and after a move."""
    if ref.startswith("@") or not os.path.exists(ref):
        return ref
    return str(first_at(os.path.abspath(ref)))


__all__ = ["creature_info"]
