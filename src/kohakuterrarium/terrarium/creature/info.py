"""Describe the creature that an agent runs."""

from pathlib import Path
from typing import Any

from kohakuterrarium.modules.plugin.creature import CreatureInfo
from kohakuterrarium.terrarium.creature.host_resources import engine_of
from kohakuterrarium.terrarium.creature.naming import first_name
from kohakuterrarium.utils.project_key import project_key


def creature_info(agent: Any, working_dir: Path) -> CreatureInfo:
    """The creature that ``agent`` runs, or ``agent`` by itself (blocking)."""
    engine = engine_of(agent)
    creatures = engine.list_creatures() if engine is not None else ()
    creature = next((c for c in creatures if c.agent is agent), None)
    name = ref = called = agent.config.name
    if creature is not None:
        name, called = first_name(creature), creature.name
        ref = creature.config_ref or creature.source_ref or creature.config_name or name
    return CreatureInfo(name, ref, project_key(working_dir), working_dir, called)


__all__ = ["creature_info"]
