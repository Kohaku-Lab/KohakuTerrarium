"""When channel messages are read in the whole KT: ``attention.json`` in the config directory.

A channel, a creature and a member of a channel each may say otherwise.
"""

import json
import weakref
from dataclasses import asdict
from pathlib import Path
from typing import Any, Protocol

from kohakuterrarium.core.config.attention import AttentionRule, rule_block
from kohakuterrarium.utils.config_dir import config_dir, config_path
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.file.look import stat_of
from kohakuterrarium.utils.file.parsed import parse_known, read_known_to_change


class Watcher(Protocol):
    def attention_settings_changed(self) -> None:
        """Called after the settings were saved in this process."""


_watchers: "weakref.WeakSet[Watcher]" = weakref.WeakSet()
_read: tuple[tuple[str, int, int], AttentionRule] | None = None


def settings_path() -> Path:
    return config_path() / "attention.json"


def load_settings() -> AttentionRule:
    """The stored settings; what is missing or bad has its default."""
    global _read
    path = settings_path()
    try:
        stat = stat_of(path)
        if stat is None:
            return AttentionRule()
        stamp = (str(path), stat.st_mtime_ns, stat.st_size)
        if _read is None or _read[0] != stamp:
            found = json.loads(path.read_text("utf-8"))
            _read = (stamp, parse_known(path, found, parse_settings))
        return _read[1]
    except (OSError, ValueError):
        return AttentionRule()


def save_settings(values: dict[str, Any]) -> AttentionRule:
    """Store ``values`` over the current settings; ``None`` brings a default back.

    Raises :class:`~kohakuterrarium.errors.ConfigError` on a bad value, and ``OSError``
    when the file is there and cannot be opened.
    """
    global _read
    before = read_known_to_change(settings_path(), parse_settings)
    settings = parse_settings({**asdict(before), **values})
    write_json(config_dir() / "attention.json", asdict(settings))
    _read = None
    for watcher in list(_watchers):
        watcher.attention_settings_changed()
    return settings


def watch_attention_settings(watcher: Watcher) -> None:
    """Tell ``watcher`` about saved changes for as long as it lives."""
    _watchers.add(watcher)


def parse_settings(raw: Any) -> AttentionRule:
    """Settings from plain data; what is missing has its default."""
    return AttentionRule().with_block(rule_block(raw))


__all__ = [
    "load_settings",
    "parse_settings",
    "save_settings",
    "settings_path",
    "watch_attention_settings",
]
