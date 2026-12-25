"""Where the creatures of a server run: ``node.json`` in the config directory.

``process`` is ``separate`` for a process of their own beside the web server, the default,
or ``same``. A server reads it when it starts; ``KT_NODE_PROCESS`` goes before the file.
With accounts, a process that has had nothing to do for ``idle_minutes`` ends until its
account needs it again; 0 lets it run.
"""

import math
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.config_dir import config_dir, config_path
from kohakuterrarium.utils.file.atomic import (
    read_json,
    read_json_to_change,
    write_json,
)
from kohakuterrarium.utils.switches import NODE_PROCESS

CHOICES = (SAME, SEPARATE) = NODE_PROCESS.choices
VARIABLE = NODE_PROCESS.name
IDLE_MINUTES = 15


@dataclass(frozen=True)
class NodeSettings:
    process: str = SEPARATE
    idle_minutes: float = IDLE_MINUTES


def settings_path() -> Path:
    return config_path() / "node.json"


def _parse(raw: Any) -> NodeSettings:
    given = raw if isinstance(raw, dict) else {}
    process = given.get("process")
    process = SEPARATE if process is None else process
    if process not in CHOICES:
        raise ConfigError(
            f"node.process is one of {', '.join(CHOICES)}, not {process!r}"
        )
    minutes = given.get("idle_minutes")
    minutes = IDLE_MINUTES if minutes is None else minutes
    if type(minutes) not in (int, float) or not 0 <= minutes < math.inf:
        raise ConfigError(f"node.idle_minutes is 0 or more, not {minutes!r}")
    return NodeSettings(process, minutes)


def _chosen(read: Callable[[Path], Any] = read_json) -> dict[str, Any]:
    """What the file says, without what is left to the defaults; empty when it is bad."""
    raw = read(settings_path())
    try:
        _parse(raw)
    except ValueError:
        return {}
    known = asdict(NodeSettings())
    given = raw if isinstance(raw, dict) else {}
    return {k: v for k, v in given.items() if k in known and v is not None}


def load_settings() -> NodeSettings:
    """The stored settings; a missing or bad file reads as the defaults."""
    return _parse(_chosen())


def save_settings(values: dict[str, Any]) -> NodeSettings:
    """Store ``values`` over the current settings; ``None`` brings a default back.

    Raises ``OSError`` when the file is there and cannot be opened.
    """
    merged = {**_chosen(read_json_to_change), **values}
    settings = _parse(merged)
    stored = {key: value for key, value in merged.items() if value is not None}
    write_json(config_dir() / "node.json", stored)
    return settings


def can_separate() -> bool:
    """Whether this system lets a program start processes of its own."""
    return not hasattr(sys, "getandroidapilevel")


def process_from_environment() -> str | None:
    """What ``KT_NODE_PROCESS`` chooses; None when it says nothing."""
    return NODE_PROCESS.read()


def runs_separate() -> bool:
    """Whether nodes made now run their creatures in a process of their own."""
    chosen = process_from_environment() or load_settings().process
    return chosen == SEPARATE and can_separate()


__all__ = [
    "CHOICES",
    "IDLE_MINUTES",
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
