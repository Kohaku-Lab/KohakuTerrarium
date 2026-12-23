"""Get cua-driver (MIT) from the Python package index, in one fixed version."""

import asyncio
import platform
import shutil
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.shared.fetch import fetch_file, unpack

VERSION = "0.79.3"
_FILES = "https://files.pythonhosted.org/packages/"
_MB = 1_000_000


@dataclass(frozen=True)
class Wheel:
    url: str
    sha256: str
    size: int


WHEELS = {
    "amd64": Wheel(
        f"{_FILES}e5/16/bc62f930928692056ba914de714ad467ba31406892eac18c0805599f95d9/"
        f"cua_driver-{VERSION}-py3-none-win_amd64.whl",
        "2e04b6e2ae801570ddce48a1d87fa900cc3c8c6bf87e35b46891ace6529e1b6d",
        31_794_693,
    ),
    "arm64": Wheel(
        f"{_FILES}8a/43/4c3cccb361f8006fb363d16d41c634f7f7409c250e71c9a871019ef6a02a/"
        f"cua_driver-{VERSION}-py3-none-win_arm64.whl",
        "196701a19a8520fc331e0c92985c6c4257c9f09cf919f619335360f0ff447246",
        29_400_422,
    ),
}


def wheel_for_here() -> Wheel | None:
    return WHEELS.get(platform.machine().lower())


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
        archive = self._folder / "cua-driver.whl"

        def progress(done: int) -> None:
            whole = wheel.size // _MB
            report(f"downloading cua-driver, {done // _MB} of {whole} MB")

        fresh = self._folder / "fresh"
        try:
            await fetch_file(wheel.url, archive, wheel.sha256, progress)
            await asyncio.to_thread(shutil.rmtree, fresh, True)
            await asyncio.to_thread(unpack, archive, fresh)
            await asyncio.to_thread(shutil.rmtree, self.path, True)
            fresh.rename(self.path)
        finally:
            archive.unlink(missing_ok=True)

    def delete(self) -> None:
        """Remove it (blocking)."""
        shutil.rmtree(self._folder, ignore_errors=True)
