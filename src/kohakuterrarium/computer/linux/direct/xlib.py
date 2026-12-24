"""Get python-xlib (LGPL 2.1), with which the hand moves the mouse and types."""

import asyncio
import shutil
from pathlib import Path

from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.shared.wheels import FILES, Wheel, fetched

VERSION = "0.33"
XLIB = Wheel(
    f"{FILES}fc/b8/ff33610932e0ee81ae7f1269c890f697d56ff74b9f5b2ee5d9b7fa2c5355/"
    f"python_xlib-{VERSION}-py2.py3-none-any.whl",
    "c3534038d42e0df2f1392a1b30a15a4ff5fdc2b86cfa94f072bf11b10a164398",
    182_185,
)
# python-xlib imports it (MIT).
SIX = Wheel(
    f"{FILES}b7/ce/149a00dd41f10bc29e5921b496af8b574d8413afcd5e30dfa0ed46c2cc5e/"
    "six-1.17.0-py2.py3-none-any.whl",
    "4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
    11_050,
)


class XlibPackage:
    """python-xlib and what it imports, unpacked in ``folder``."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    @property
    def path(self) -> Path:
        """What a Python has to search to import Xlib."""
        return self._folder / f"xlib-{VERSION}"

    @property
    def there(self) -> bool:
        return (self.path / "Xlib" / "__init__.py").is_file()

    async def get(self, report: Report) -> None:
        report("installing programs")
        fresh = [
            await fetched(wheel, self._folder, lambda said: None, "")
            for wheel in (XLIB, SIX)
        ]
        await asyncio.to_thread(self._join, *fresh)

    def _join(self, fresh: Path, more: Path) -> None:
        for path in list(more.iterdir()):
            path.rename(fresh / path.name)
        more.rmdir()
        shutil.rmtree(self.path, ignore_errors=True)
        fresh.rename(self.path)
