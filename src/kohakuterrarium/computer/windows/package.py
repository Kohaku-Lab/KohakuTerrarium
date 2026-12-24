"""Get packages of the Python index in fixed versions; one is cua-driver (MIT)."""

import asyncio
import platform
import shutil
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.shared.fetch import fetch_file, unpack

VERSION = "0.79.3"
FILES = "https://files.pythonhosted.org/packages/"
_MB = 1_000_000


@dataclass(frozen=True)
class Wheel:
    url: str
    sha256: str
    size: int


WHEELS = {
    "amd64": Wheel(
        f"{FILES}e5/16/bc62f930928692056ba914de714ad467ba31406892eac18c0805599f95d9/"
        f"cua_driver-{VERSION}-py3-none-win_amd64.whl",
        "2e04b6e2ae801570ddce48a1d87fa900cc3c8c6bf87e35b46891ace6529e1b6d",
        31_794_693,
    ),
    "arm64": Wheel(
        f"{FILES}8a/43/4c3cccb361f8006fb363d16d41c634f7f7409c250e71c9a871019ef6a02a/"
        f"cua_driver-{VERSION}-py3-none-win_arm64.whl",
        "196701a19a8520fc331e0c92985c6c4257c9f09cf919f619335360f0ff447246",
        29_400_422,
    ),
}


def wheel_for_here() -> Wheel | None:
    return WHEELS.get(platform.machine().lower())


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


class DriverPackage:
    """The unpacked package in ``folder``."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    @property
    def path(self) -> Path:
        """What a Python has to search to import the driver."""
        return self._folder / f"cua-driver-{VERSION}"

    @property
    def there(self) -> bool:
        return (self.path / "cua_driver" / "__init__.py").is_file()

    async def get(self, wheel: Wheel, report: Report) -> None:
        fresh = await fetched(wheel, self._folder, report, "downloading cua-driver")
        await asyncio.to_thread(shutil.rmtree, self.path, True)
        fresh.rename(self.path)

    def delete(self) -> None:
        """Remove it (blocking)."""
        shutil.rmtree(self._folder, ignore_errors=True)
