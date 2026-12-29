"""The skills every Gem has, whatever creature it is made of."""

from pathlib import Path

from kohakuterrarium.skills.discovery import load_skill_from_path
from kohakuterrarium.skills.registry import SkillRegistry

FOLDER = Path(__file__).resolve().parent.parent / "skills"


def learn(known: SkillRegistry) -> bool:
    """Add what is missing to the skills of its creature; whether anything was.

    A skill of the user or of the creature with the same name stays.
    """
    missing = [
        file for file in FOLDER.glob("*/SKILL.md") if file.parent.name not in known
    ]
    for file in missing:
        skill = load_skill_from_path(file, origin="app", default_name=file.parent.name)
        if skill is not None:
            known.add(skill)
    return bool(missing)


__all__ = ["learn"]
