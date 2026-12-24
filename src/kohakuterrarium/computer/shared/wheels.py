"""Packages for a place: as ``utils.fetching.wheels``, failing as a place does."""

from pathlib import Path

from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.shared.fetch import fetch_file, for_a_place
from kohakuterrarium.utils.fetching import wheels
from kohakuterrarium.utils.fetching.wheels import FILES, Wheel


async def fetched(
    wheel: Wheel,
    folder: Path,
    report: Report,
    said: str,
    before: int = 0,
    whole: int | None = None,
) -> Path:
    """A new folder inside ``folder`` with what the wheel holds."""
    with for_a_place():
        return await wheels.fetched(
            wheel, folder, report, said, before, whole, get=fetch_file
        )


__all__ = ["FILES", "Wheel", "fetched"]
