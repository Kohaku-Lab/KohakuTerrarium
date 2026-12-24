"""Persisted skill toggle state.

Skill manifests provide default enabled states. This module persists user
overrides in ``skill_state.json`` so Studio can manage them independently of any
running agent.
"""

import json
from pathlib import Path

from kohakuterrarium.skills import Skill
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import (
    read_json,
    read_json_to_change,
    write_atomic,
)


def _state_file() -> Path:
    """Return the current skill-state path.

    Resolving the config directory per call preserves test isolation and runtime
    changes to ``KT_CONFIG_DIR``.
    """
    return config_dir() / "skill_state.json"


def load_state() -> dict[str, bool]:
    """Return the persisted ``{skill_name: enabled}`` map (empty when missing)."""
    return _states(read_json(_state_file()))


def _states(data: object) -> dict[str, bool]:
    if not isinstance(data, dict):
        return {}
    return {str(k): bool(v) for k, v in data.items()}


def set_enabled(name: str, enabled: bool) -> None:
    """Store the choice for one skill beside those for the others."""
    save_state({**_states(read_json_to_change(_state_file())), name: enabled})


def save_state(state: dict[str, bool]) -> None:
    """Persist skill overrides, creating the parent directory as needed."""
    text = json.dumps(state, indent=2, sort_keys=True)
    write_atomic(_state_file(), text.encode("utf-8"), keep_access=True)


def serialize(skill: Skill, state: dict[str, bool]) -> dict:
    """Serialize one skill with any persisted enabled-state override."""
    enabled = state.get(skill.name, skill.enabled)
    return {
        "name": skill.name,
        "description": skill.description,
        "origin": skill.origin,
        "enabled": bool(enabled),
        "disable_model_invocation": skill.disable_model_invocation,
        "paths": list(skill.paths),
        "allowed_tools": list(skill.allowed_tools),
        "base_dir": str(skill.base_dir) if skill.base_dir else None,
    }
