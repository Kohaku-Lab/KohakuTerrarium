"""One program in KT's app on a phone: fetched from its maker, tried, replaced, removed."""

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import time
from pathlib import Path
from typing import Any, BinaryIO

from kohakuterrarium.hosting.on_phone import place
from kohakuterrarium.hosting.on_phone.makers import MAKERS, Maker, Release, machine
from kohakuterrarium.hosting.on_phone.told import Told
from kohakuterrarium.launcher.outside.told import causes, way_of
from kohakuterrarium.skills.settings import APP_SKILLS
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.fetching.errors import FetchError, UnreachableError
from kohakuterrarium.utils.fetching.files import continue_file
from kohakuterrarium.utils.fetching.once import Report, SetUp
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.disk_room import tells_full

httpx = deferred_module("httpx")
zstandard = deferred_module("zstandard")

logger = get_logger(__name__)

SKILLS = Path(__file__).with_name("skills")
TRY_SECONDS = 90
LOOK_SECONDS = 24 * 3600
# Before each new try while the maker cannot be reached; the last one again and again.
AGAIN_SECONDS = (5, 15, 30, 60)
# Lies in the folder of a program from the press on "Install" until it is over.
WANTED = "wanted"
_CHUNK = 1 << 20
_MB = 1_000_000


class PhoneProgram:
    """The program of ``maker``: what is installed, and the work on it that goes on
    when nobody watches. A download that was broken off goes on where it was: by itself
    once the maker can be reached again, and after a restart of KT with :meth:`go_on`.
    """

    def __init__(self, maker: Maker) -> None:
        self.maker = maker
        self._work = SetUp()
        self._told = Told(maker.name)
        self._rests = False
        self._waiting: asyncio.Task | None = None
        self._looking: asyncio.Task | None = None
        self._looked = 0.0
        self._newest = ""
        self._done = self._total = 0

    @property
    def folder(self) -> Path:
        return place.programs_folder() / self.maker.command

    @property
    def version(self) -> str:
        """The version that is installed, or empty."""
        version = str(self._record().get("version", ""))
        there = version and (self.folder / version / self.maker.command).is_file()
        return version if there else ""

    @property
    def signed_in(self) -> bool:
        """Whether a sign-in through KT went well and nothing said otherwise since."""
        return bool(self._record().get("signed_in"))

    @property
    def busy(self) -> bool:
        """Whether the program is being installed or replaced now."""
        return self._waiting is not None and not self._waiting.done()

    def note_sign_in(self, signed_in: bool) -> None:
        """Remember how the login stands, for a program that does not tell it."""
        if (record := self._record()) and record.get("signed_in") != signed_in:
            self._write({**record, "signed_in": signed_in})

    def view(self) -> dict[str, Any]:
        """The state for a screen: ``stage`` is empty while nothing is being done."""
        size = int(self._record().get("size", 0))
        return {
            "version": self.version,
            "size": size,
            "newer": self._newest if self._newest != self.version else "",
            "stage": self._stage(),
            "done": self._done,
            "total": self._total,
            "begun": any(self.folder.glob("*.part")),
            "fault": self._work.fault,
            "expects": {
                "download": self.maker.download * _MB,
                "size": self.maker.size * _MB,
            },
        }

    def _stage(self) -> str:
        if not self.busy:
            return ""
        return "waiting" if self._rests else self._work.stage or "asking"

    def begin(self) -> None:
        """Install the newest version, or go on with it; needs a running loop."""
        if not self.busy:
            self._done = self._total = 0
            self._rests = False
            self._want(True)
            self._waiting = asyncio.create_task(self._begin())

    def go_on(self) -> None:
        """Begin again what the end of KT broke off; needs a running loop."""
        if (self.folder / WANTED).is_file():
            self.begin()

    async def _begin(self) -> None:
        try:
            await self._until_reached()
        except Exception as error:
            logger.warning(
                "a program was not installed",
                program=self.maker.command,
                error=str(error),
            )
        finally:
            self._told.rests()
        self._want(False)

    async def _until_reached(self) -> None:
        """Install it; while the maker cannot be reached, try again after a pause."""
        pauses, arrived = iter(AGAIN_SECONDS), 0
        while True:
            self._told.goes_on(self._done, self._total)
            try:
                return await self._work.run(self._install, lambda stage: None)
            except UnreachableError as error:
                if not _may_come_back(error):
                    raise
                logger.info("a program waits for its maker", error=str(error))
            if self._done > arrived:
                pauses, arrived = iter(AGAIN_SECONDS), self._done
            self._rests = True
            await asyncio.sleep(next(pauses, AGAIN_SECONDS[-1]))
            self._rests = False

    def _want(self, wanted: bool) -> None:
        """Remember over the end of KT whether the program is to be installed."""
        try:
            if wanted:
                self.folder.mkdir(parents=True, exist_ok=True)
                (self.folder / WANTED).touch()
            else:
                (self.folder / WANTED).unlink(missing_ok=True)
        except OSError as error:
            logger.warning("an installation is not remembered", error=str(error))

    def stop(self) -> None:
        """Break off what is being done; what has arrived stays."""
        self._want(False)
        self._work.stop()
        if self.busy:
            self._waiting.cancel()

    async def look_for_newer(self, seconds: float) -> None:
        """Ask the maker at most once a day whether there is a newer version, and wait
        at most ``seconds`` for the answer."""
        if self.version and time.time() - self._looked >= LOOK_SECONDS:
            self._looked = time.time()
            self._looking = asyncio.create_task(self._look())
        if self._looking is not None and not self._looking.done():
            await asyncio.wait({self._looking}, timeout=seconds)

    async def _look(self) -> None:
        try:
            self._newest = (await self.maker.newest(machine())).version
        except FetchError as error:
            logger.info("no news of a program", error=str(error))

    def remove(self) -> None:
        """Delete the program and what was downloaded of it, after :meth:`stop`; blocks.
        Its own settings and its login, which lie elsewhere, stay."""
        self._work.forget()
        place.unlink_program(self.maker.command)
        shutil.rmtree(self.folder, ignore_errors=True)

    def clear(self) -> None:
        """Delete the versions that were replaced; for a time when none of them runs."""
        for folder in self.folder.glob("*/"):
            if folder.name != self.version:
                shutil.rmtree(folder, ignore_errors=True)

    async def _install(self, note: Report) -> None:
        note("asking")
        release = await self.maker.newest(machine())
        self._newest, self._looked = release.version, time.time()
        if release.version == self.version:
            return
        self._total = release.size
        self.folder.mkdir(parents=True, exist_ok=True)
        archive = self.folder / f"{release.version}.{release.packing or 'program'}"
        for old in self.folder.glob("*.part"):
            if old.name != f"{archive.name}.part":
                old.unlink()
        program = self.folder / release.version / self.maker.command
        try:
            note("fetching")
            await continue_file(release.url, archive, release.checksum, self._arrived)
            note("unpacking")
            await asyncio.to_thread(_unpack, archive, program, release)
            note("trying")
            await asyncio.to_thread(self._try, program)
        except OSError as error:
            if not tells_full(error):
                raise
            free = shutil.disk_usage(self.folder).free // _MB
            raise FetchError(f"the phone has no room left ({free} MB free)") from error
        finally:
            archive.unlink(missing_ok=True)
        await asyncio.to_thread(self._take, program, release.version)

    def _arrived(self, done: int) -> None:
        self._done = done
        self._told.goes_on(done, self._total)

    def _try(self, program: Path) -> None:
        """Start ``program`` once under a name of its own; one that does not run goes."""
        name = f"{self.maker.command}-{program.parent.name}"
        place.link_program(name, program)
        try:
            done = subprocess.run(
                [str(place.bin_folder() / name), "--version"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=TRY_SECONDS,
                env=os.environ | self.maker.environment,
                check=False,
            )
            said = done.stdout.decode("utf-8", "replace").strip()
            fault = "" if done.returncode == 0 else f"{said} (exit {done.returncode})"
        except (OSError, subprocess.SubprocessError) as error:
            fault = str(error)
        finally:
            place.unlink_program(name)
        if fault:
            shutil.rmtree(program.parent, ignore_errors=True)
            raise FetchError(f"it does not start on this phone: {fault[:600]}")

    def _take(self, program: Path, version: str) -> None:
        place.link_program(self.maker.command, program)
        self._write(
            {
                "version": version,
                "size": program.stat().st_size,
                "signed_in": self.signed_in,
            }
        )

    def _record(self) -> dict[str, Any]:
        try:
            told = json.loads((self.folder / "installed.json").read_text("utf-8"))
        except (OSError, ValueError):
            return {}
        return told if isinstance(told, dict) else {}

    def _write(self, record: dict[str, Any]) -> None:
        fresh = self.folder / "installed.new"
        fresh.write_text(json.dumps(record), encoding="utf-8")
        fresh.replace(self.folder / "installed.json")


def _may_come_back(error: UnreachableError) -> bool:
    """Whether a later try can go better: not after a refusal of the maker, a proxy or a
    network that lets nobody through."""
    for cause in causes(error):
        if isinstance(cause, httpx.HTTPStatusError):
            return cause.response.status_code >= 500
    way = way_of(error)
    return way is None or not way.stays


def _unpack(archive: Path, program: Path, release: Release) -> None:
    """Write the program in ``archive`` to ``program``, checked and ready to be started."""
    program.parent.mkdir(parents=True, exist_ok=True)
    fresh = program.with_suffix(".new")
    try:
        with archive.open("rb") as packed:
            match release.packing:
                case "zst":
                    with zstandard.ZstdDecompressor().stream_reader(packed) as plain:
                        found = _copy(plain, fresh)
                case "tar.gz":
                    found = _copy_member(packed, release.member, fresh)
                case _:
                    found = _copy(packed, fresh)
        if release.program_checksum and found != release.program_checksum:
            raise FetchError("the program in the download is damaged")
        fresh.chmod(0o755)
        fresh.replace(program)
    except (tarfile.TarError, EOFError) as error:
        raise FetchError("the download cannot be unpacked") from error
    finally:
        fresh.unlink(missing_ok=True)


def _copy_member(packed: BinaryIO, name: str, target: Path) -> str:
    with tarfile.open(fileobj=packed, mode="r|gz") as tar:
        for member in tar:
            if member.isreg() and member.name.rpartition("/")[2] == name:
                return _copy(tar.extractfile(member), target)
    raise FetchError(f"the download has no {name}")


def _copy(source: BinaryIO, target: Path) -> str:
    """Copy ``source`` and return its SHA-256."""
    digest = hashlib.sha256()
    with target.open("wb") as stream:
        while block := source.read(_CHUNK):
            digest.update(block)
            stream.write(block)
    return digest.hexdigest()


_programs: dict[str, PhoneProgram] = {}


def phone_program(command: str) -> PhoneProgram | None:
    """The program ``command`` as this phone can have it; None on a computer, in an app
    without the loader, and for a program without a release for this processor."""
    maker = MAKERS.get(command)
    if maker is None or place.libraries() is None or machine() not in maker.machines:
        return None
    return _programs.setdefault(command, PhoneProgram(maker))


def go_on() -> None:
    """Go on with every installation that the end of KT broke off; needs a running loop."""
    if place.libraries() is None:
        return
    for command in MAKERS:
        if program := phone_program(command):
            program.go_on()


def start_up(certificates: str = "") -> None:
    """Make the programs and skills of this phone ready; for the start of the app, before
    any creature runs."""
    os.environ[APP_SKILLS] = str(SKILLS)
    if place.libraries() is None:
        return
    place.prepare(certificates)
    for command, maker in MAKERS.items():
        for name, value in maker.environment.items():
            os.environ.setdefault(name, value)
        if program := phone_program(command):
            program.clear()


__all__ = ["PhoneProgram", "go_on", "phone_program", "start_up"]
