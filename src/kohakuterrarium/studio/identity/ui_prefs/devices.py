"""The preferences that belong to a device, kept for each one.

A browser keeps them itself and asks here only for what it lost: its storage was cleared,
or the address of the page changed. A value that was set for every device stands with the
user's own preferences and counts until something newer is chosen on the device.

A device has one name or several: the first is its own, and the next ones say where to look
for what was not chosen under it. What it chooses is kept under all of them; what it only
tells of itself, because nothing is known of it yet, is no choice of the computer it is on.
"""

import json
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.studio.identity.ui_prefs.belongs import is_of_the_device
from kohakuterrarium.studio.identity.ui_prefs.shared import (
    DEFAULTS,
    alone,
    load_prefs,
    save_prefs,
    set_everywhere,
    ui_prefs_path,
)
from kohakuterrarium.utils.file.atomic import read_json_to_change, write_atomic
from kohakuterrarium.utils.file.parsed import ParsedFile

# What was chosen last on the computer that KT runs on, in whichever browser. A phone or
# tablet can have an address of this computer too (a cable, a tunnel, an app with its own
# KT), and has a look of its own.
THIS_COMPUTER = "computer"
_AT_THIS_COMPUTER = {
    "desktop": THIS_COMPUTER,
    "tablet": f"{THIS_COMPUTER}:tablet",
    "phone": f"{THIS_COMPUTER}:phone",
}
# Those that changed something last stay.
MOST_DEVICES = 200

_file = ParsedFile(json.loads)
# Key -> [value, when it was chosen in ms]; None is a choice of the default.
_Choices = dict[str, list[Any]]


class Look(NamedTuple):
    """All preferences as a device has them; ``is_new``: nothing is kept for it yet."""

    values: dict[str, Any]
    is_new: bool


def devices_path(user_id: int | None = None) -> Path:
    return ui_prefs_path(user_id).with_name("ui_prefs_devices.json")


def at_this_computer(screen: str) -> str:
    """The name of what has an address of this computer, by its kind of screen."""
    return _AT_THIS_COMPUTER[screen]


def load_for(
    names: Sequence[str], user_id: int | None = None, *, is_known: bool = False
) -> Look:
    """The preferences of a device, over the defaults (blocking).

    ``is_known`` says that its browser showed KT when all devices had one look in common:
    it begins with that one, and so does this computer.
    """
    prefs, devices = load_prefs(user_id), _read(devices_path(user_id))
    begins = is_known or (THIS_COMPUTER in names and THIS_COMPUTER not in devices)
    choices = _in_common(prefs) if begins else {}
    for name in reversed(names):
        choices.update(devices.get(name, {}))
    is_new = bool(names) and names[0] not in devices
    return Look(_seen(prefs, choices), is_new)


def here(user_id: int | None = None) -> dict[str, Any]:
    """The preferences as the computer that KT runs on has them (blocking)."""
    kept = _read(devices_path(user_id))
    names = (name for name in _AT_THIS_COMPUTER.values() if name in kept)
    return load_for((next(names, THIS_COMPUTER),), user_id).values


def save_for(
    names: Sequence[str],
    values: dict[str, Any],
    user_id: int | None = None,
    *,
    told: bool = False,
) -> dict[str, Any]:
    """Keep ``values``, each where it belongs; returns all preferences of the device.

    None drops a choice. What belongs to a device without a name is only given back.
    ``told``: the browser has these and nobody chose them now, so they only fill what is
    missing under its own name.
    """
    now = time.time_ns() // 1_000_000
    own = {k: [v, now] for k, v in values.items() if is_of_the_device(k)}
    if rest := {k: v for k, v in values.items() if k not in own}:
        save_prefs(rest, user_id=user_id)
    if not names:
        return _seen(load_prefs(user_id), own)
    shared = _AT_THIS_COMPUTER.values() if told else ()
    keep = [name for name in names if name not in shared]
    if own and keep:
        _change(user_id, dict.fromkeys(keep, own), only_missing=told)
    return load_for(names, user_id).values


def merge_devices(source: int | None, target: int | None) -> None:
    """Give ``target`` what the devices of ``source`` chose, the newer of two choices."""
    theirs = _read(devices_path(source))
    if theirs:
        _change(target, theirs)


def _change(
    user_id: int | None, news: dict[str, _Choices], *, only_missing: bool = False
) -> None:
    """Add ``news``; of two choices the newer one stays, or the one that is there."""
    path = devices_path(user_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with alone(path):
        devices = _checked(read_json_to_change(path))
        for device, choices in news.items():
            if device == THIS_COMPUTER and device not in devices:
                devices[device] = _in_common(load_prefs(user_id))
            kept = devices.setdefault(device, {})
            for key, choice in choices.items():
                is_newer = key in kept and choice[1] >= kept[key][1]
                if key not in kept or (is_newer and not only_missing):
                    kept[key] = choice
        text = json.dumps(_last_ones(devices), ensure_ascii=False, sort_keys=True)
        write_atomic(path, text.encode("utf-8"), keep_access=True)
        _file.wrote(path, text)


def _last_ones(devices: dict[str, _Choices]) -> dict[str, _Choices]:
    def changed_at(device: str) -> float:
        if device in _AT_THIS_COMPUTER.values():
            return float("inf")
        return max((at for _, at in devices[device].values()), default=0)

    return {
        device: devices[device]
        for device in sorted(devices, key=changed_at, reverse=True)[:MOST_DEVICES]
    }


def _seen(prefs: dict[str, Any], choices: _Choices) -> dict[str, Any]:
    """``prefs`` with what the device chose since they were set for every device."""
    stamps = set_everywhere(prefs)
    shown = {k: v for k, v in prefs.items() if k in stamps or not is_of_the_device(k)}
    for key, (value, at) in choices.items():
        if at >= stamps.get(key, 0):
            shown[key] = value
    return {**DEFAULTS, **{k: v for k, v in shown.items() if v is not None}}


def _in_common(prefs: dict[str, Any]) -> _Choices:
    """The one look that all devices had before each had its own."""
    return {
        key: [value, 0]
        for key, value in prefs.items()
        if is_of_the_device(key) and value != DEFAULTS.get(key)
    }


def _read(path: Path) -> dict[str, _Choices]:
    try:
        return _checked(_file.read_to_show(path))
    except (OSError, ValueError):
        return {}


def _checked(data: Any) -> dict[str, _Choices]:
    """``data`` without what is no choice of a device."""
    devices = data if isinstance(data, dict) else {}
    return {
        device: {
            key: choice
            for key, choice in choices.items()
            if isinstance(choice, list)
            and len(choice) == 2
            and isinstance(choice[1], int)
        }
        for device, choices in devices.items()
        if isinstance(choices, dict)
    }


__all__ = [
    "Look",
    "MOST_DEVICES",
    "THIS_COMPUTER",
    "at_this_computer",
    "devices_path",
    "here",
    "load_for",
    "merge_devices",
    "save_for",
]
