"""Where the creatures of a server run: ``node.json`` in the config directory.

``process`` is ``separate`` for a process of their own beside the web server, or
``same``. A server reads it when it starts; ``KT_NODE_PROCESS`` goes before the file.
"""

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.config_dir import config_dir, config_path

SAME = "same"
SEPARATE = "separate"
CHOICES = (SAME, SEPARATE)
VARIABLE = "KT_NODE_PROCESS"


@dataclass(frozen=True)
class NodeSettings:
    process: str = SAME


def settings_path() -> Path:
    return config_path() / "node.json"


def _parse(raw: Any) -> NodeSettings:
    process = raw.get("process") if isinstance(raw, dict) else None
    if process is None:
        return NodeSettings()
    if process not in CHOICES:
        raise ConfigError(f"node.process is {' or '.join(CHOICES)}, not {process!r}")
    return NodeSettings(process)


def load_settings() -> NodeSettings:
    """The stored settings; a missing or bad file reads as the defaults."""
    try:
        return _parse(json.loads(settings_path().read_text("utf-8")))
    except (OSError, ValueError):
        return NodeSettings()


def save_settings(values: dict[str, Any]) -> NodeSettings:
    """Store ``values`` over the current settings; ``None`` brings a default back."""
    settings = _parse({**asdict(load_settings()), **values})
    (config_dir() / "node.json").write_text(
        json.dumps(asdict(settings), indent=2), "utf-8"
    )
    return settings


def can_separate() -> bool:
    """Whether this system lets a program start processes of its own."""
    return not hasattr(sys, "getandroidapilevel")


def process_from_environment() -> str | None:
    """What ``KT_NODE_PROCESS`` chooses; None when it says nothing."""
    return os.environ.get(VARIABLE) or None


def runs_separate() -> bool:
    """Whether nodes made now run their creatures in a process of their own."""
    chosen = process_from_environment() or load_settings().process
    return chosen == SEPARATE and can_separate()


__all__ = [
    "CHOICES",
    "SAME",
    "SEPARATE",
    "VARIABLE",
    "NodeSettings",
    "can_separate",
    "load_settings",
    "process_from_environment",
    "runs_separate",
    "save_settings",
]
