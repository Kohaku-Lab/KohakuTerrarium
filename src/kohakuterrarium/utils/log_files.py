"""How long KT keeps its log files: ``logs.json`` in the config directory.

``keep_days`` counts from the last line of a file; 0 keeps all of them. Programs of KT
that run for a while remove what is older, see :func:`keep_log_folder_small`.
"""

import json
import os
import stat
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.config_dir import config_dir, config_path
from kohakuterrarium.utils.file.atomic import read_all, write_json
from kohakuterrarium.utils.logging import LOG_NAME, get_logger, log_dir
from kohakuterrarium.utils.process.identity import is_running

logger = get_logger(__name__)

KEEP_ALL = 0
_EMPTY_DAYS = 1
_DAY_SECONDS = 24 * 60 * 60
_AFTER_START_SECONDS = 30


@dataclass(frozen=True)
class LogSettings:
    keep_days: int = 30


class Removed(NamedTuple):
    files: int = 0
    size: int = 0


def settings_path() -> Path:
    return config_path() / "logs.json"


def _parse(raw: Any) -> LogSettings:
    days = raw.get("keep_days") if isinstance(raw, dict) else raw
    if isinstance(raw, dict) and days is None:
        return LogSettings()
    if not isinstance(days, int) or isinstance(days, bool) or days < 0:
        raise ConfigError(
            f"logs.keep_days must be a whole number of days, or 0 to keep all, not {days!r}"
        )
    return LogSettings(days)


def load_settings() -> LogSettings:
    """The stored settings; a file that cannot be read keeps all log files."""
    try:
        return _parse(json.loads(read_all(settings_path(), encoding="utf-8")))
    except FileNotFoundError:
        return LogSettings()
    except (OSError, ValueError):
        return LogSettings(KEEP_ALL)


def save_settings(values: dict[str, Any]) -> LogSettings:
    """Store ``values`` over the current settings; ``None`` brings a default back."""
    settings = _parse({**asdict(load_settings()), **values})
    write_json(config_dir() / "logs.json", asdict(settings))
    return settings


def remove_old_log_files() -> Removed:
    """Delete the log files that are older than the settings say, and empty ones after a day.

    Only plain files that KT named itself, directly in the log folder, and whose process
    has ended. One that cannot be deleted stays.
    """
    keep_days = load_settings().keep_days
    folder = log_dir()
    if keep_days == KEEP_ALL or _is_link(folder):
        return Removed()
    try:
        names = os.listdir(folder)
    except OSError:
        return Removed()
    files = size = 0
    now = time.time()
    for name in names:
        named = LOG_NAME.fullmatch(name)
        if named is None:
            continue
        path = folder / name
        try:
            found = os.lstat(path)
            days = keep_days if found.st_size else min(keep_days, _EMPTY_DAYS)
            if (
                not stat.S_ISREG(found.st_mode)
                or now - found.st_mtime <= days * _DAY_SECONDS
                or is_running(int(named["pid"]))
            ):
                continue
            os.unlink(path)
        except OSError:
            continue
        files += 1
        size += found.st_size
    if files:
        logger.info("Old log files deleted", files=files, size_mb=round(size / 1e6, 1))
    return Removed(files, size)


def _is_link(folder: Path) -> bool:
    """Whether the folder is a link (or a Windows junction) to another place."""
    direct = os.path.join(os.path.realpath(folder.parent), folder.name)
    return os.path.normcase(os.path.realpath(folder)) != os.path.normcase(direct)


_started = threading.Event()


def keep_log_folder_small() -> None:
    """Remove old log files in the background, shortly after the start and then every day."""
    if _started.is_set():
        return
    _started.set()
    threading.Thread(target=_every_day, name="kt-log-files", daemon=True).start()


def _every_day() -> None:
    time.sleep(_AFTER_START_SECONDS)
    while True:
        try:
            remove_old_log_files()
        except Exception:
            logger.exception("Old log files were not looked through")
        time.sleep(_DAY_SECONDS)


__all__ = [
    "KEEP_ALL",
    "LogSettings",
    "Removed",
    "keep_log_folder_small",
    "load_settings",
    "remove_old_log_files",
    "save_settings",
    "settings_path",
]
