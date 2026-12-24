"""Describe the creature that an agent of an engine runs."""

from pathlib import Path
from typing import Any

from kohakuterrarium.modules.plugin.creature import CreatureInfo
from kohakuterrarium.terrarium.creature.naming import first_name
from kohakuterrarium.utils.project_key import project_key


def creature_info(engine: Any, agent: Any, working_dir: Path) -> CreatureInfo | None:
    """The creature of ``engine`` that ``agent`` runs, if it is one (blocking)."""
    creatures = engine.list_creatures()
    creature = next((c for c in creatures if c.agent is agent), None)
    if creature is None:
        return None
    name, called = first_name(creature), creature.name
    ref = creature.config_ref or creature.source_ref or creature.config_name or name
    return CreatureInfo(name, ref, project_key(working_dir), working_dir, called)


__all__ = ["creature_info"]
