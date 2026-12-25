"""What creatures may work with: ``computer.json`` in the config folder.

``places`` holds the ids the user chose, for every creature; empty means that no
creature has a computer. ``network`` and ``project_folder`` say what a new
desktop reaches. ``browser`` opens the browser for every creature.
"""

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import read_json_to_change, write_json
from kohakuterrarium.utils.file.parsed import ParsedFile

_file = ParsedFile(json.loads)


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
    """The stored settings; a missing or unreadable file means nothing is opened."""
    try:
        return parse_settings(_file.read(settings_path()))
    except (OSError, ValueError):
        return ComputerSettings()


def save_settings(values: dict[str, Any]) -> ComputerSettings:
    """Store ``values`` over the present settings and return the whole.

    Raises ``OSError`` when the file is there and cannot be opened.
    """
    path = settings_path()
    try:
        before = parse_settings(read_json_to_change(path))
    except InvalidRequestError:
        before = ComputerSettings()
    settings = parse_settings({**asdict(before), **values})
    write_json(path, asdict(settings))
    return settings
