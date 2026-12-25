"""The skills a creature has, read from its files (requires blocking)."""

from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.skills import discover_skills
from kohakuterrarium.skills.settings import resolve_skill_roots
from kohakuterrarium.studio.editors.skills_state import load_state, serialize


def skills_of(creature: Path, works_in: Path) -> list[dict[str, Any]]:
    """Each as in the list of skills, with its text as ``body``.

    They are those of a session that works in ``works_in``; of the same name the last
    one counts. ``origin`` says where one is from: package, creature, user or project.
    """
    config = load_agent_config(creature)
    found = discover_skills(
        cwd=works_in,
        agent_path=creature,
        roots=resolve_skill_roots(config.package_config_refs),
        declared_package_skills=list(config.skills or []),
    )
    state, by_name = load_state(), {}
    for skill in found:
        by_name[skill.name] = {**serialize(skill, state), "body": skill.body}
    return list(by_name.values())


__all__ = ["skills_of"]
