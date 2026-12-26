"""The preferences of a user as names and values, and which were set for every device.

What belongs to a device stands here only when it was set for all of them, or from the
time when they had one look in common.
"""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_json_to_change, write_atomic
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.parsed import ParsedFile
from kohakuterrarium.utils.wording.language import system_language

# Retain the legacy display constants; live reads and writes resolve through
# :func:`ui_prefs_path` so configuration-directory changes remain visible.

# When each value was last set for every device, by key. A browser that has not taken
# such a value yet takes it over its own.
EVERYWHERE = "kt.everywhere"

_WAITS_S = 0.5
_file = ParsedFile(json.loads)

DEFAULTS: dict[str, Any] = {
    "theme": "system",
    # These values must match the frontend ``DEFAULT_*_ZOOM`` constants because
    # backend preferences take precedence during first-launch initialization.
    "kt-desktop-zoom": 1.0,
    "kt-mobile-zoom": 1.0,
    "nav-expanded": True,
    "kt-force-desktop": False,
    "kt.splitPane": {},
    "kt.attention.dynamicTitle": True,
    "kt.attention.completionBadge": True,
    "kt.attention.inputRequiredBadge": True,
    "kt.attention.systemNotifications": False,
    "kt.attention.notifyWaiting": True,
    "kt.attention.notifyCompletion": False,
    "kt.attention.attentionSound": False,
    "kt.attention.soundWaiting": True,
    "kt.attention.soundCompletion": False,
    "kt.attention.faviconBadge": True,
    "kt.attention.desktopAttention": True,
}


def ui_prefs_path(user_id: int | None = None) -> Path:
    """Return the current shared or per-user UI preferences path.

    ``user_id`` selects ``users/<id>/ui_prefs.json``; ``None`` selects the
    legacy shared file. Resolving the config directory per call preserves test
    isolation and runtime changes to ``KT_CONFIG_DIR``.
    """
    if user_id is None:
        return config_dir() / "ui_prefs.json"
    return config_dir() / "users" / str(int(user_id)) / "ui_prefs.json"


def load_prefs(user_id: int | None = None) -> dict[str, Any]:
    """Load shared or per-user UI preferences merged over defaults.

    Missing, malformed, and non-object files degrade to a fresh copy of the
    defaults. While another program holds the file they are what was read last.
    """
    try:
        return _over_defaults(_file.read_to_show(ui_prefs_path(user_id)))
    except (OSError, ValueError):
        return dict(DEFAULTS)


def _over_defaults(data: Any) -> dict[str, Any]:
    return {**DEFAULTS, **data} if isinstance(data, dict) else dict(DEFAULTS)


def _to_change(path: Path) -> dict[str, Any]:
    """The preferences in ``path``; raises ``OSError`` when it cannot be opened."""
    return _over_defaults(read_json_to_change(path))


def language_of(user_id: int | None = None) -> str:
    """The language of the user's pages, by its tag; the computer's when none is chosen."""
    return load_prefs(user_id).get("kt-locale") or system_language()


def save_prefs(
    values: dict[str, Any], *, user_id: int | None = None, everywhere: bool = False
) -> dict[str, Any]:
    """Merge and persist shared or per-user UI preferences.

    ``None`` removes a key, allowing defaults to reappear without storing null
    placeholders. ``everywhere`` makes every browser and ktui of the user take the
    values, also those that chose their own. The returned mapping is the persisted
    merged view.
    """
    path = ui_prefs_path(user_id)
    with alone(path):
        return _change(path, values or {}, everywhere)


def keep_first(key: str, value: Any, *, user_id: int | None = None) -> bool:
    """Keep ``value`` for ``key`` unless there is one; whether it is the one kept now."""
    path = ui_prefs_path(user_id)
    with alone(path):
        if key in _to_change(path):
            return False
        _change(path, {key: value})
        return True


def _change(
    path: Path, values: dict[str, Any], everywhere: bool = False
) -> dict[str, Any]:
    """Write ``values`` into ``path``; the caller holds its lock."""
    merged = {**_to_change(path), **values}
    if everywhere:
        stamps = set_everywhere(merged)
        now = max([time.time_ns() // 1_000_000, *(s + 1 for s in stamps.values())])
        merged[EVERYWHERE] = {**stamps, **dict.fromkeys(values, now)}
    merged = {k: v for k, v in merged.items() if v is not None}
    text = json.dumps(merged, ensure_ascii=False, indent=2, sort_keys=True)
    write_atomic(path, text.encode("utf-8"), keep_access=True)
    _file.wrote(path, text)
    return merged


@contextmanager
def alone(path: Path) -> Iterator[None]:
    """Let no other thread or process write ``path`` meanwhile; blocks for a moment."""
    lock = FileLock(path.with_suffix(".lock"))
    until = time.monotonic() + _WAITS_S
    while not lock.held:
        try:
            lock.acquire()
        except FileLockBusy:
            if time.monotonic() > until:
                break
            time.sleep(0.01)
    try:
        yield
    finally:
        lock.release()


def set_everywhere(prefs: dict[str, Any]) -> dict[str, int]:
    """The values in ``prefs`` that every browser takes, each with when it was set."""
    stamps = prefs.get(EVERYWHERE)
    if not isinstance(stamps, dict):
        return {}
    return {key: at for key, at in stamps.items() if isinstance(at, int)}
