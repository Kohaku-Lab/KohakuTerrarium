"""For how many days a deleted conversation can be brought back: one setting of this KT.

``saved-sessions.json`` in the config folder; 0 deletes at once and for good.
"""

from pathlib import Path

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.utils.config_dir import config_dir, config_path
from kohakuterrarium.utils.file.atomic import (
    read_json,
    read_json_to_change,
    write_json,
)

DEFAULT_DAYS = 30
MOST_DAYS = 3650
_KEY = "keep_deleted_days"


def _file() -> Path:
    return config_path() / "saved-sessions.json"


def _is_days(value: object) -> bool:
    return type(value) is int and 0 <= value <= MOST_DAYS


def days_kept() -> int:
    """The days that are set (blocking)."""
    said = read_json(_file())
    days = said.get(_KEY) if isinstance(said, dict) else None
    return days if _is_days(days) else DEFAULT_DAYS


def keep_for(days: int) -> int:
    """Set the days, also for what is deleted already (blocking)."""
    if not _is_days(days):
        raise InvalidRequestError(f"A number of days from 0 to {MOST_DAYS}: {days!r}")
    config_dir()
    said = read_json_to_change(_file())
    write_json(_file(), {**(said if isinstance(said, dict) else {}), _KEY: days})
    return days


__all__ = ["DEFAULT_DAYS", "days_kept", "keep_for"]
