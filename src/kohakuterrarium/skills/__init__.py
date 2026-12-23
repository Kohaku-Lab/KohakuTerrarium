"""Discover and invoke model-readable procedural skill bundles.

Skills provide Markdown instructions through path hints, the ``skill`` tool,
or user slash commands. They are distinct from built-in tool references and do
not execute bundled scripts automatically.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "SkillCommand": "kohakuterrarium.skills.command",
    "PROJECT_SKILL_ROOTS": "kohakuterrarium.skills.discovery",
    "USER_SKILL_ROOTS": "kohakuterrarium.skills.discovery",
    "discover_skills": "kohakuterrarium.skills.discovery",
    "load_skill_from_path": "kohakuterrarium.skills.discovery",
    "DEFAULT_SKILL_INDEX_BUDGET_BYTES": "kohakuterrarium.skills.index",
    "build_skill_index": "kohakuterrarium.skills.index",
    "SkillPathScanner": "kohakuterrarium.skills.paths",
    "SCRATCHPAD_ENABLED_KEY": "kohakuterrarium.skills.registry",
    "Skill": "kohakuterrarium.skills.registry",
    "SkillRegistry": "kohakuterrarium.skills.registry",
    "build_user_skill_turn": "kohakuterrarium.skills.user_slash",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
