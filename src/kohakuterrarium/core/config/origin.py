"""Where an entry of an inherited config was written."""

from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import _find_config_file, _load_config_file
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.packages.installed.at_fault import package_at
from kohakuterrarium.packages.resolve import resolve_package_path


def package_of_entry(config: AgentConfig, key: str, name: str) -> str:
    """The package whose config lists ``name`` under ``key``, ``""`` for a file of the user.

    The creature's own config counts first, then what it builds on (blocking).
    """
    if config.agent_path and _lists(Path(config.agent_path), key, name):
        return package_at(Path(config.agent_path))
    for ref in config.package_config_refs:
        try:
            folder = resolve_package_path(ref)
        except (FileNotFoundError, ValueError):
            continue
        if _lists(folder, key, name):
            return package_at(folder)
    return ""


def _lists(folder: Path, key: str, name: str) -> bool:
    file = folder if folder.is_file() else _find_config_file(folder)
    try:
        entries: Any = _load_config_file(file).get(key) if file else None
    except (ConfigError, OSError):
        return False
    if not isinstance(entries, list):
        return False
    return any((e.get("name") if isinstance(e, dict) else e) == name for e in entries)


__all__ = ["package_of_entry"]
