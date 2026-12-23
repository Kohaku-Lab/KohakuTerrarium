"""The spawn limits of the whole KT: ``spawn.json`` in the config directory.

``first`` is how many creatures may live below one of the first generation, and
``ratio`` what each further generation keeps of that. They hold for every line
of creatures whose topmost one does not state its own.
"""

import json
import weakref
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from kohakuterrarium.core.config.load import check_spawn_value
from kohakuterrarium.utils.config_dir import config_dir


@dataclass(frozen=True)
class SpawnSettings:
    first: int | str = 16
    ratio: float = 0.5


class Watcher(Protocol):
    def spawn_settings_changed(self) -> None:
        """Called after the settings were saved in this process."""


_watchers: "weakref.WeakSet[Watcher]" = weakref.WeakSet()
_read: tuple[tuple[str, int, int], SpawnSettings] | None = None


def settings_path() -> Path:
    return config_dir() / "spawn.json"


def load_settings() -> SpawnSettings:
    """The stored settings; a missing or bad file reads as the defaults."""
    global _read
    path = settings_path()
    try:
        stat = path.stat()
        stamp = (str(path), stat.st_mtime_ns, stat.st_size)
        if _read is None or _read[0] != stamp:
            _read = (stamp, _parse(json.loads(path.read_text("utf-8"))))
        return _read[1]
    except (OSError, ValueError):
        return SpawnSettings()


def save_settings(values: dict[str, Any]) -> SpawnSettings:
    """Store ``values`` over the current settings; ``None`` brings a default back.

    Raises :class:`~kohakuterrarium.errors.ConfigError` on a bad value.
    """
    global _read
    settings = _parse({**asdict(load_settings()), **values})
    settings_path().write_text(json.dumps(asdict(settings), indent=2), "utf-8")
    _read = None
    for watcher in list(_watchers):
        watcher.spawn_settings_changed()
    return settings


def watch(watcher: Watcher) -> None:
    """Tell ``watcher`` about saved changes for as long as it lives."""
    _watchers.add(watcher)


def _parse(raw: Any) -> SpawnSettings:
    raw = raw if isinstance(raw, dict) else {}
    given = {key: check_spawn_value(key, raw.get(key)) for key in ("first", "ratio")}
    return SpawnSettings(**{k: v for k, v in given.items() if v is not None})
