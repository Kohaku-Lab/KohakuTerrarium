"""What creatures may work with: ``computer.json`` in the config folder.

``places`` holds the ids the user chose, for every creature; empty means that no
creature has a computer. ``network`` and ``project_folder`` say what a new
desktop reaches. ``browser`` opens the browser for every creature.
"""

import asyncio
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.file.parsed import (
    ParsedFile,
    parse_known,
    read_known_to_change,
)

_file = ParsedFile(json.loads)
# Both are on unless somebody writes something else.
_REFUSED = {"network": False, "project_folder": False}
# What each file said last, and those that are just being read again.
_last: dict[Path, "ComputerSettings"] = {}
_reading: set[Path] = set()


@dataclass(frozen=True)
class ComputerSettings:
    places: tuple[str, ...] = ()
    network: bool = True
    project_folder: bool = True
    browser: bool = False


def settings_path() -> Path:
    return config_path() / "computer.json"


def parse_settings(raw: Any) -> ComputerSettings:
    """Settings from plain values; raises ``InvalidRequestError`` on a wrong one."""
    raw = raw if isinstance(raw, dict) else {}
    places = raw.get("places", [])
    if not isinstance(places, (list, tuple)) or not all(
        isinstance(place, str) for place in places
    ):
        raise InvalidRequestError("places must be a list of place ids")
    settings = ComputerSettings(places=tuple(dict.fromkeys(places)))
    for name in ("network", "project_folder", "browser"):
        if name in raw:
            if not isinstance(raw[name], bool):
                raise InvalidRequestError(f"{name} must be true or false")
            settings = replace(settings, **{name: raw[name]})
    return settings


def load_settings() -> ComputerSettings:
    """The stored settings; a missing or unreadable file means nothing is opened, and a
    value that means nothing counts as not set; for ``network`` and ``project_folder``
    it means off.

    On an event loop they are what was read or saved last, so that it waits for no disk;
    the file is read again behind that, for whoever asks next.
    """
    return once((__name__,), _load)


def _load() -> ComputerSettings:
    path = settings_path()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return _read(path)
    if path not in _last:
        return _read(path)
    if path not in _reading:
        _reading.add(path)
        loop.run_in_executor(None, _read, path)
    return _last[path]


def _read(path: Path) -> ComputerSettings:
    before = _last.get(path)
    try:
        settings = parse_known(path, _file.read(path), parse_settings, _REFUSED)
    except (OSError, ValueError):
        settings = ComputerSettings()
    finally:
        _reading.discard(path)
    if _last.get(path) is before:  # else they were saved meanwhile
        _last[path] = settings
    return settings


def save_settings(values: dict[str, Any]) -> ComputerSettings:
    """Store ``values`` over the present settings and return the whole.

    Raises ``OSError`` when the file is there and cannot be opened.
    """
    path = settings_path()
    before = read_known_to_change(path, parse_settings, _REFUSED)
    settings = parse_settings({**asdict(before), **values})
    write_json(path, asdict(settings))
    _last[path] = settings
    return settings
