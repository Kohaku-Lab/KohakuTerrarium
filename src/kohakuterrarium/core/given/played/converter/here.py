"""The converter of this machine: which one there is, and how to get one."""

import asyncio
import importlib
import importlib.metadata
import importlib.util
import shutil
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from kohakuterrarium.core.given.played.converter.library import LibraryConverter
from kohakuterrarium.core.given.played.converter.program import ProgramConverter
from kohakuterrarium.core.given.played.converter.protocol import Converter
from kohakuterrarium.core.given.played.converter.wheels import PYAV, VERSION
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.fetching.once import Report, SetUp
from kohakuterrarium.utils.fetching.wheels import PYTHON, Wheel, fetched, system
from kohakuterrarium.utils.file.atomic import move_to
from kohakuterrarium.utils.file.look import Kept, once

READY, SETTING_UP = "ready", "setting_up"
CAN_SET_UP, NOT_HERE = "can_set_up", "not_here"
FETCHED, INSTALLED, PROGRAM = "fetched", "installed", "program"
SAID = "downloading what opens sounds and videos"
# In a version that was deleted while this or another process had it loaded.
_GONE = "deleted"
_MB = 1_000_000
_version = deferred("packaging.version:Version")
# As the extra "media" asks for.
_OLDEST = "14.2.0"
# It writes no MP3 of 128 kbit/s or more.
_FAULTY = frozenset({"19.2.0"})


def _python() -> str:
    """The Python as the files name it: one file fits every version from 3.11 on."""
    usual = PYTHON.endswith("t") or sys.version_info < (3, 11)
    return PYTHON if usual else "cp311"


@dataclass(frozen=True)
class ConverterState:
    """What a settings page shows of the converter of one machine.

    ``uses`` is ``fetched`` for what KohakuTerrarium brought, ``installed`` for a PyAV in
    its Python, ``program`` for the ``ffmpeg`` at ``program``, or empty. ``has_fetched``
    tells that a fetched one is there, used or not, ``newer`` that a newer one is known.
    """

    status: str
    uses: str = ""
    program: str = ""
    has_fetched: bool = False
    newer: bool = False
    size_mb: int = 0
    stage: str = ""
    fault: str = ""


class MediaConverter:
    """Finds and fetches the converter; one for the process."""

    def __init__(self) -> None:
        self._set_up = SetUp()
        self._library = LibraryConverter()
        self._program = ProgramConverter()
        self._kept = Kept()

    @property
    def folder(self) -> Path:
        return config_path() / "media" / "converter"

    @property
    def _path(self) -> Path:
        return self.folder / f"av-{VERSION}-{_python()}"

    @property
    def _wheel(self) -> Wheel | None:
        return PYAV.get(f"{_python()}-{system()}")

    def uses(self) -> str:
        """Which converter is taken now, empty without one."""
        if not self._library.broken:
            if _installed():
                return INSTALLED
            if self._unpacked() is not None:
                return FETCHED
        return PROGRAM if self._program.programs else ""

    def last_used(self) -> str:
        """:meth:`uses`, for which no event loop waits a second time."""
        return self._kept.get((str(self.folder), self._library.broken), self.uses)

    def find(self) -> Converter | None:
        """The converter to use now, or None."""
        match self.uses():
            case "":
                return None
            case kind if kind == PROGRAM:
                return self._program
            case kind if kind == FETCHED:
                self._make_importable()
        return self._library

    @property
    def fetchable_mb(self) -> int:
        """The megabytes to fetch where there is none, 0 where there is none to fetch."""
        wheel = self._wheel
        return max(1, wheel.size // _MB) if wheel is not None else 0

    def state(self) -> ConverterState:
        """What there is now; blocks."""
        self._sweep()
        uses, there = self.uses(), self._unpacked()
        programs = self._program.programs
        if self._set_up.running:
            status = SETTING_UP
        elif uses:
            status = READY
        else:
            status = CAN_SET_UP if self._wheel else NOT_HERE
        return ConverterState(
            status,
            uses=uses,
            program=programs[0] if uses == PROGRAM else "",
            has_fetched=there is not None,
            newer=there not in (None, self._path) and self._wheel is not None,
            size_mb=self.fetchable_mb,
            stage=self._set_up.stage,
            fault=self._set_up.fault,
        )

    async def set_up(self, report: Report = lambda stage: None) -> None:
        """Fetch the version this KohakuTerrarium knows."""

        async def work(note: Report) -> None:
            if (wheel := self._wheel) is None:
                raise FetchError("there is none for this kind of computer")
            if not await asyncio.to_thread(self._take_back):
                fresh = await fetched(wheel, self.folder, note, SAID)
                await asyncio.to_thread(self._put, fresh)
            await asyncio.to_thread(self._try)

        try:
            await self._set_up.run(work, report)
        finally:
            self._kept.forget()

    async def remove(self) -> None:
        """Delete what was fetched; an installed one stays."""
        self._set_up.forget()
        await asyncio.to_thread(self._delete, None)
        self._kept.forget()

    # -- the fetched files ------------------------------------------------

    def _versions(self) -> list[Path]:
        return sorted(self.folder.glob(f"av-*-{_python()}"), reverse=True)

    def _unpacked(self) -> Path | None:
        """The version that is there; an older one until it is replaced."""
        return next((p for p in (self._path, *self._versions()) if _whole(p)), None)

    def _make_importable(self) -> None:
        found = str(self._unpacked())
        if found not in sys.path:
            sys.path.insert(0, found)
            importlib.invalidate_caches()

    def _take_back(self) -> bool:
        """Whether the version is there, also one that was only marked as deleted."""
        (self._path / _GONE).unlink(missing_ok=True)
        return _whole(self._path)

    def _put(self, fresh: Path) -> None:
        shutil.rmtree(self._path, ignore_errors=True)
        try:
            move_to(fresh, self._path)
        except OSError as error:
            raise FetchError(f"it could not be put in its place: {error}") from error

    def _try(self) -> None:
        """Load it once; one that this system cannot load is deleted again."""
        self._library.broken = False
        if not _installed():
            self._make_importable()
        try:
            importlib.import_module("av")
        except (ImportError, OSError) as error:
            sys.path[:] = [one for one in sys.path if one != str(self._path)]
            self._delete(None)
            raise FetchError(f"it does not run on this computer: {error}") from error
        self._delete(self._path)

    def _delete(self, keep: Path | None) -> None:
        """Delete every version but ``keep``, and what was begun."""
        for path in self.folder.glob("*"):
            if path == keep:
                continue
            if path.is_file():
                path.unlink(missing_ok=True)
            elif not _away(path):
                (path / _GONE).touch()

    def _sweep(self) -> None:
        """Delete what was in use when it was deleted."""
        if self._set_up.running:
            return
        for path in self.folder.glob("*"):
            if path.name.startswith("old-") or (path / _GONE).exists():
                _away(path)


def _away(folder: Path) -> bool:
    """Delete ``folder`` whole, or leave it whole while a program has it open."""
    going = folder
    if not folder.name.startswith("old-"):
        going = folder.with_name(f"old-{folder.name}")
        try:
            folder.rename(going)
        except OSError:
            return False
    shutil.rmtree(going, ignore_errors=True)
    return True


def _whole(path: Path) -> bool:
    return (path / "av").is_dir() and not (path / _GONE).exists()


def _installed() -> bool:
    """Whether a PyAV that KT can use is there, other than a fetched one."""
    try:
        found = importlib.util.find_spec("av")
    except (ImportError, ValueError):
        return False
    if found is None or not found.origin:
        return False
    if Path(found.origin).parents[1].name.startswith("av-"):
        return False
    return _is_usable(found.origin)


@lru_cache(maxsize=4)
def _is_usable(origin: str) -> bool:
    """Whether the PyAV at ``origin`` can what KT asks of it; read once."""
    try:
        found = importlib.metadata.version("av")
    except importlib.metadata.PackageNotFoundError:
        return True
    return found not in _FAULTY and _version(found) >= _version(_OLDEST)


CONVERTER = MediaConverter()


def converts() -> bool:
    """Whether this machine opens every kind of recording, cuts it and converts it."""
    return bool(once(("converter",), CONVERTER.last_used))


__all__ = ["CONVERTER", "ConverterState", "converts"]
