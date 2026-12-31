"""Where an entry of an inherited config was written."""

from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import (
    find_config_file,
    load_config_file,
    resolve_base_config,
)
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


def base_with_entry(folder: Path, key: str, name: str) -> Path | None:
    """The nearest creature below the one in ``folder`` whose config lists ``name``.

    None when the creature lists it itself, or when no base does (blocking).
    """
    seen: list[Path] = []
    here: Path | None = folder
    while here is not None and here not in seen:
        if _lists(here, key, name):
            return here if seen else None
        seen.append(here)
        ref = _entries_of(here, "base_config")
        here = resolve_base_config(ref, here) if isinstance(ref, str) and ref else None
    return None


def _lists(folder: Path, key: str, name: str) -> bool:
    entries = _entries_of(folder, key)
    if not isinstance(entries, list):
        return False
    return any((e.get("name") if isinstance(e, dict) else e) == name for e in entries)


def _entries_of(folder: Path, key: str) -> Any:
    """What the config in ``folder`` says under ``key``; None when it cannot be read."""
    file = folder if folder.is_file() else find_config_file(folder)
    try:
        return load_config_file(file).get(key) if file else None
    except (ConfigError, OSError):
        return None


__all__ = ["base_with_entry", "package_of_entry"]
