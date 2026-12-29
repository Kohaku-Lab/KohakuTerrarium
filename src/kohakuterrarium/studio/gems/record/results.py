"""What a Gem told the user, when it may ring, and whether it was opened."""

from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.gems.rhythm.plan import slot_times
from kohakuterrarium.studio.gems.rhythm.times import (
    in_window,
    next_clock_time,
    zone_of,
)
from kohakuterrarium.utils.file.atomic import read_json_to_change, write_json

KEPT = 500
RINGING = 5


class Results:
    """The results of one Gem, oldest first; every change is saved at once.

    Raises ``OSError`` when the file cannot be opened.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        saved = read_json_to_change(path)
        self._results: list[dict[str, Any]] = saved if isinstance(saved, list) else []

    def __iter__(self):
        return iter(self._results)

    def add(
        self,
        text: str,
        *,
        now: float,
        settings: GemSettings,
        files: list[str] | None = None,
        awaited: bool = False,
        question: str = "",
    ) -> dict[str, Any]:
        """Store one result with the time from which it may ring.

        ``awaited``: the user asked for it, so unopened ones do not hold it back.
        ``question`` is the id of the card it tells of.
        """
        last = self._results[-1]["id"] if self._results else "r0"
        result = {
            "id": f"r{int(last[1:]) + 1}",
            "at": now,
            "text": text,
            "files": files or [],
            "ring_at": self._ring_at(now, settings, awaited),
            "opened": None,
            **({"question": question} if question else {}),
        }
        self._results = [*self._results, result][-KEPT:]
        self._save()
        return result

    def renew(self, question: str, by: str, text: str) -> bool:
        """The card ``by`` takes the place of ``question``; false when none told of it."""
        for result in reversed(self._results):
            if result.get("question") == question:
                result |= {"question": by, "text": text}
                self._save()
                return True
        return False

    def as_deeds(self, since: float) -> list[dict[str, Any]]:
        """What the user was told and asked from then on, as the diary notes it."""
        return [
            {
                "do": "asked" if one.get("question") else "told",
                "result": one["id"],
                "text": one["text"],
                "at": one["at"],
                **({"files": one["files"]} if one["files"] else {}),
            }
            for one in self._results
            if one["at"] >= since
        ]

    def opened(self, result_id: str, *, now: float) -> dict[str, Any]:
        """The user has seen this result."""
        for result in self._results:
            if result["id"] == result_id:
                result["opened"] = result["opened"] or now
                self._save()
                return result
        raise NotFoundError(f"There is no result {result_id!r}")

    def seen(self, now: float) -> None:
        """The user writes to it, so what has rung until now is known."""
        fresh = [r for r in self._results if not r["opened"] and r["ring_at"] <= now]
        for result in fresh:
            result["opened"] = now
        if fresh:
            self._save()

    def unopened(self) -> list[str]:
        """What the user has been told and has not opened, newest first."""
        return [r["text"] for r in reversed(self._results) if not r["opened"]]

    def newest(self, limit: int) -> list[dict[str, Any]]:
        return self._results[::-1][: max(0, limit)]

    def ringing(self, now: float) -> list[dict[str, Any]]:
        """The newest unopened results whose time to ring has come, newest first."""
        due = [r for r in self._results if not r["opened"] and r["ring_at"] <= now]
        return due[::-1][:RINGING]

    def _ring_at(self, now: float, settings: GemSettings, awaited: bool) -> float:
        """At once; in quiet hours after them; if nobody opens results, in the evening."""
        zone = zone_of(settings.timezone)
        at = now
        recent = self._results[-settings.unopened_results :]
        unread = len(recent) == settings.unopened_results and not any(
            result["opened"] for result in recent
        )
        if unread and not awaited:
            at = next_clock_time(slot_times(settings)[-1], now, zone)
        if in_window(at, settings.quiet_from, settings.quiet_to, zone):
            at = next_clock_time(settings.quiet_to, at, zone)
        return at

    def _save(self) -> None:
        write_json(self._path, self._results)


__all__ = ["Results"]
