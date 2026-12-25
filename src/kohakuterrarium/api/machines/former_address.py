"""Where other machines joined before this computer had another address."""

import time
from pathlib import Path
from typing import Any

from kohakuterrarium.mcp_server.records import read_json, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class FormerAddress:
    """The address of now and the one before it, kept for the next start.

    A machine knows only the address it joined at, so one that left by the time of the
    change does not come back by itself. Methods block for a moment.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._now = ""
        self._before: dict[str, Any] = {}

    def read(self) -> None:
        """What the last run of the server knew; nothing without a readable file."""
        try:
            kept = read_json(self._path)
            before = kept["before"] and {
                "address": str(kept["before"]["address"]),
                "until": float(kept["before"]["until"]),
            }
            self._now, self._before = str(kept["now"]), before or {}
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("The former address is unreadable", error=str(exc))

    def note(self, address: str | None) -> bool:
        """Take note of where machines join now; whether that is another place."""
        if not address or address == self._now:
            return False
        was, self._now = self._now, address
        back = address == self._before.get("address")
        self._before = (
            {"address": was, "until": time.time()} if was and not back else {}
        )
        try:
            write_json(self._path, {"now": self._now, "before": self._before})
        except OSError as exc:
            logger.warning("The address was not noted", error=str(exc))
        return True

    def told(self) -> dict[str, Any] | None:
        """``address`` and ``until`` when it held, in seconds since 1970."""
        return dict(self._before) or None


__all__ = ["FormerAddress"]
