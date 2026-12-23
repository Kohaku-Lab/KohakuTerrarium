"""The folder with Google's programs: the user's own, or one KohakuTerrarium fills."""

import asyncio
import os
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path

from kohakuterrarium.computer.android.sdk.fetch import fetch_file, fetch_text, unpack
from kohakuterrarium.computer.android.sdk.packages import (
    IMAGES_LIST,
    PROGRAMS_LIST,
    Host,
    Needed,
    SdkFile,
    needed,
    this_host,
)
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places.protocol import Licence, Report

_EXE = ".exe" if sys.platform == "win32" else ""
_USUAL = {
    "win32": "~/AppData/Local/Android/Sdk",
    "darwin": "~/Library/Android/sdk",
}
_MB = 1_000_000


class Sdk:
    """Finds or gets the emulator, ``adb`` and one Android system.

    An SDK of the user is used when it holds all three, and never written to.
    """

    def __init__(self, own: Path, host: Host | None = None) -> None:
        self.own = own
        self.host = host or this_host()
        self._needed: Needed | None = None

    @property
    def folder(self) -> Path | None:
        """The SDK to use, ``None`` while there is none."""
        for folder in (self.own, *_users_folders(os.environ)):
            if self._whole(folder):
                return folder
        return None

    @property
    def emulator(self) -> Path:
        return self._found() / "emulator" / f"emulator{_EXE}"

    @property
    def adb(self) -> Path:
        return self._found() / "platform-tools" / f"adb{_EXE}"

    async def open_licences(self) -> list[Licence]:
        """The terms that still have to be accepted before anything is fetched."""
        if self.folder is not None:
            return []
        terms = (await self._list()).licences
        return [licence for licence in terms if not self._accepted(licence)]

    async def accept(self, fingerprints: list[str]) -> None:
        """Write down that the user accepted these terms, as Google's tools do."""
        for licence in (await self._list()).licences:
            if licence.fingerprint in fingerprints and not self._accepted(licence):
                path = self._note(licence)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8", newline="\n") as stream:
                    stream.write(f"\n{licence.fingerprint}")

    async def get(self, report: Report) -> None:
        """Fetch what is missing in the own folder."""
        if self.folder is not None:
            return
        if await self.open_licences():
            raise PlaceUnavailableError("Google's licence has not been accepted yet")
        for file in (await self._list()).files:
            if not self._parts(self.own)[file.name].exists():
                await self._get(file, report)

    def delete(self) -> None:
        """Remove the own folder (blocking); an SDK of the user stays."""
        shutil.rmtree(self.own, ignore_errors=True)

    async def _get(self, file: SdkFile, report: Report) -> None:
        archive = self.own / ".fetched" / file.url.rpartition("/")[2]
        whole = file.size // _MB

        def progress(done: int) -> None:
            report(f"downloading {file.name}, {done // _MB} of {whole} MB")

        try:
            await fetch_file(file.url, archive, file.sha1, progress)
            report(f"unpacking {file.name}")
            fresh = self.own / ".fetched" / file.name
            await asyncio.to_thread(shutil.rmtree, fresh, True)
            await asyncio.to_thread(unpack, archive, fresh)
            await asyncio.to_thread(_move_in, fresh, self.own / file.folder)
        finally:
            archive.unlink(missing_ok=True)

    async def _list(self) -> Needed:
        if self._needed is None:
            if not self.host.supported:
                raise PlaceUnavailableError("there is no emulator for this computer")
            programs, images = await asyncio.gather(
                fetch_text(PROGRAMS_LIST), fetch_text(IMAGES_LIST)
            )
            self._needed = needed(programs, images, self.host)
        return self._needed

    def _note(self, licence: Licence) -> Path:
        return self.own / "licenses" / licence.id

    def _accepted(self, licence: Licence) -> bool:
        try:
            known = self._note(licence).read_text("utf-8").split()
        except OSError:
            return False
        return licence.fingerprint in known

    def _parts(self, folder: Path) -> dict[str, Path]:
        """What must be there, by the name of the package it comes from."""
        return {
            "emulator": folder / "emulator" / f"emulator{_EXE}",
            "platform-tools": folder / "platform-tools" / f"adb{_EXE}",
            "system-images": folder / self.host.image_folder / "system.img",
        }

    def _whole(self, folder: Path) -> bool:
        return all(part.is_file() for part in self._parts(folder).values())

    def _found(self) -> Path:
        folder = self.folder
        if folder is None:
            raise PlaceUnavailableError("Google's emulator is not there")
        return folder


def _users_folders(environment: Mapping[str, str]) -> list[Path]:
    """Where an SDK of the user may lie."""
    named = [environment.get(name) for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT")]
    usual = _USUAL.get(sys.platform, "~/Android/Sdk")
    return [Path(folder) for folder in (*named, os.path.expanduser(usual)) if folder]


def _move_in(source: Path, target: Path) -> None:
    """Move every folder of ``source`` to ``target``, in place of an older one."""
    target.mkdir(parents=True, exist_ok=True)
    for entry in source.iterdir():
        there = target / entry.name
        if there.exists():
            shutil.rmtree(there)
        os.replace(entry, there)
    source.rmdir()
