"""Where other machines joined before this computer had another address."""

import time
from pathlib import Path
from typing import Any

from kohakuterrarium.mcp_server.records import read_json, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How many are told of; a machine away for more changes than that is not told why.
_KEPT = 20


class FormerAddress:
    """The address of now and those before it, kept for the next start.

    A machine knows only the address it joined at, so one that left when that changed
    does not come back by itself. Methods block for a moment.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._now = ""
        self._before: list[dict[str, Any]] = []

    def read(self) -> None:
        """What the last run of the server knew; nothing without a readable file."""
        try:
            kept = read_json(self._path)
            before = [
                {"address": str(one["address"]), "until": float(one["until"])}
                for one in kept["before"]
            ]
            self._now, self._before = str(kept["now"]), before
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("The former addresses are unreadable", error=str(exc))

    def note(self, address: str | None) -> bool:
        """Take note of where machines join now; whether that is another place."""
        if not address or address == self._now:
            return False
        if self._now:
            left = {"address": self._now, "until": time.time()}
            self._before = [*self._before, left][-_KEPT:]
        self._now = address
        try:
            write_json(self._path, {"now": self._now, "before": self._before})
        except OSError as exc:
            logger.warning("The address was not noted", error=str(exc))
        return True

    def told(self) -> list[dict[str, Any]]:
        """``address`` and ``until`` when it held, in seconds since 1970, oldest first."""
        return [dict(one) for one in self._before]


__all__ = ["FormerAddress"]
