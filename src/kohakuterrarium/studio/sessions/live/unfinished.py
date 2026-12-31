"""The session file of a start whose process ended before the start was over (blocking)."""

import os
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.run_state import RUN_PREFIX
from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.session.vault.read import open_read_table_or_absent
from kohakuterrarium.studio.persistence.store import delete_when
from kohakuterrarium.terrarium.drive.snapshot.saved import count_drives
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What a start writes by itself: kinds of events, and settings by the end of their key.
_OWN_EVENTS = {"plugin_hook_timing", "session_info"}
_OWN_SETTINGS = (
    ":native_tool_options",
    ":plugin_options",
    ":plugin_selection",
    ":plugins_by_default",
    ":plugins_default_on",
    ":plugins_known",
    ":plugins_off_by_hand",
    ":tool_options",
)
_COUNTERS = "counters:"


def remove_unfinished(path: str | Path, *, even_recorded: bool = False) -> bool:
    """Delete the file of a cut start when nobody would miss it; says whether it did.

    It stays when the start had recorded its creatures, unless ``even_recorded``, when
    anything was said or made in it, and when it cannot be read or is in use.
    """
    path = Path(path)
    if not path.is_file():
        return False

    def unneeded() -> bool:
        return (even_recorded or not _is_recorded(path)) and _is_empty(path)

    try:
        gone = not count_drives(path) and delete_when(path, unneeded)
    except Exception as exc:  # noqa: BLE001 - when in doubt it stays
        logger.warning("file of a cut start stays", path=str(path), error=str(exc))
        return False
    if gone:
        logger.info("file of a cut start removed", path=str(path))
    return gone


def _table(path: Path, name: str) -> Any:
    return open_read_table_or_absent(path, name, snapshot=True)


def _is_recorded(path: Path) -> bool:
    """Whether the file says which creatures the session has, and how they are set up."""
    meta = _table(path, "meta")
    try:
        return bool(meta.get(MANIFEST_KEY))
    finally:
        meta.close()


def _is_empty(path: Path) -> bool:
    """Whether the file has nothing but what a start writes by itself."""
    if any(files for _root, _folders, files in os.walk(artifacts_folder(path))):
        return False
    checks = {"meta": None, "event_paths": None, "state": _is_own, "events": _is_own}
    for name in TABLE_NAMES:
        check = checks.get(name, _never)
        if check is None:
            continue
        table = _table(path, name)
        try:
            if not all(check(key_text(key), table[key]) for key in scan_keys(table)):
                return False
        finally:
            table.close()
    return True


def _never(_key: str, _value: Any) -> bool:
    return False


def _is_own(key: str, value: Any) -> bool:
    if isinstance(value, dict) and value.get("type") in _OWN_EVENTS:
        return True
    is_setting = key.startswith((_COUNTERS, RUN_PREFIX)) or key.endswith(_OWN_SETTINGS)
    return is_setting or not value


__all__ = ["remove_unfinished"]
