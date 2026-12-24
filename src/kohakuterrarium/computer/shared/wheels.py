"""Get packages of the Python index in fixed versions."""

import asyncio
import shutil
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.shared.fetch import fetch_file, unpack

FILES = "https://files.pythonhosted.org/packages/"
_MB = 1_000_000


@dataclass(frozen=True)
class Wheel:
    url: str
    sha256: str
    size: int


async def fetched(
    wheel: Wheel,
    folder: Path,
    report: Report,
    said: str,
    before: int = 0,
    whole: int | None = None,
) -> Path:
    """A new folder inside ``folder`` with what the wheel holds.

    ``report`` hears ``said`` with the megabytes; ``before`` of ``whole`` were there.
    """
    archive, fresh = folder / f"{wheel.sha256}.whl", folder / f"new-{wheel.sha256}"
    megabytes = (whole or wheel.size) // _MB

    def progress(done: int) -> None:
        report(f"{said}, {(before + done) // _MB} of {megabytes} MB")

    try:
        await fetch_file(wheel.url, archive, wheel.sha256, progress)
        await asyncio.to_thread(shutil.rmtree, fresh, True)
        await asyncio.to_thread(unpack, archive, fresh)
    finally:
        archive.unlink(missing_ok=True)
    return fresh
