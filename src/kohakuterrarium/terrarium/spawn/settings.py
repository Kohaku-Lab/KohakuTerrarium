"""The spawn limits of the whole KT: ``spawn.json`` in the config directory.

``first`` is how many creatures may live below one of the first generation, and
``ratio`` what each further generation keeps of that. They hold for every line
of creatures whose topmost one does not state its own.
"""

import json
import math
import weakref
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from kohakuterrarium.core.config.load import check_spawn_value
from kohakuterrarium.utils.config_dir import config_dir, config_path
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.file.look import once, stat_of
from kohakuterrarium.utils.file.parsed import parse_known, read_known_to_change

# Generations ``by_generation`` lists at most.
MOST_SHOWN = 12


@dataclass(frozen=True)
class SpawnSettings:
    first: int | str = 16
    ratio: float = 0.5

    @property
    def by_generation(self) -> list[int]:
        """The limits of the generations one after another, empty when unlimited."""
        if isinstance(self.first, str):
            return []
        found: list[int] = []
        while len(found) < MOST_SHOWN and (not found or found[-1]):
            found.append(limit_of(self.first, self.ratio, len(found) + 1))
            if self.ratio == 1:
                break
        return found

    @property
    def in_words(self) -> str:
        """``by_generation`` on one line."""
        if isinstance(self.first, str):
            return "no limit"
        listed = ", ".join(map(str, self.by_generation))
        return f"{listed} for each" if self.ratio == 1 else listed


def limit_of(first: int, ratio: float, generation: int) -> int:
    """How many creatures may live below one of ``generation``."""
    # The small addend keeps 10 * 0.1 and the like at the whole number.
    return math.floor(first * ratio ** (generation - 1) + 1e-9)


class Watcher(Protocol):
    def spawn_settings_changed(self) -> None:
        """Called after the settings were saved in this process."""


_watchers: "weakref.WeakSet[Watcher]" = weakref.WeakSet()
_read: tuple[tuple[str, int, int], SpawnSettings] | None = None


def settings_path() -> Path:
    return config_path() / "spawn.json"


def load_settings() -> SpawnSettings:
    """The stored settings; what is missing or bad has its default."""
    return once((__name__,), _load)


def _load() -> SpawnSettings:
    global _read
    path = settings_path()
    try:
        stat = stat_of(path)
        if stat is None:
            return SpawnSettings()
        stamp = (str(path), stat.st_mtime_ns, stat.st_size)
        if _read is None or _read[0] != stamp:
            found = json.loads(path.read_text("utf-8"))
            _read = (stamp, parse_known(path, found, parse_settings))
        return _read[1]
    except (OSError, ValueError):
        return SpawnSettings()


def save_settings(values: dict[str, Any]) -> SpawnSettings:
    """Store ``values`` over the current settings; ``None`` brings a default back.

    Raises :class:`~kohakuterrarium.errors.ConfigError` on a bad value, and ``OSError``
    when the file is there and cannot be opened.
    """
    global _read
    before = read_known_to_change(settings_path(), parse_settings)
    settings = parse_settings({**asdict(before), **values})
    write_json(config_dir() / "spawn.json", asdict(settings))
    _read = None
    for watcher in list(_watchers):
        watcher.spawn_settings_changed()
    return settings


def watch(watcher: Watcher) -> None:
    """Tell ``watcher`` about saved changes for as long as it lives."""
    _watchers.add(watcher)


def parse_settings(raw: Any) -> SpawnSettings:
    """Settings from plain data; what is missing has its default."""
    raw = raw if isinstance(raw, dict) else {}
    given = {key: check_spawn_value(key, raw.get(key)) for key in ("first", "ratio")}
    return SpawnSettings(**{k: v for k, v in given.items() if v is not None})
