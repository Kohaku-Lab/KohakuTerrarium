"""Get packages of the Python index in fixed versions."""

import asyncio
import platform
import shutil
import sys
import sysconfig
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote

from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.launcher.outside.told import causes
from kohakuterrarium.utils.fetching.errors import UnreachableError
from kohakuterrarium.utils.fetching.files import continue_file, unpack
from kohakuterrarium.utils.fetching.once import Report

pip_is_set = deferred("kohakuterrarium.utils.outside.running:pip_is_set")
run_pip = deferred("kohakuterrarium.utils.outside.running:run_pip")

FILES = "https://files.pythonhosted.org/packages/"
_MB = 1_000_000
_ONE_WHEEL = ("--no-deps", "--only-binary", ":all:", "--require-hashes")
_SYSTEMS = {"win32": "win", "darwin": "mac", "linux": "linux"}
_MACHINES = {"amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64"}
# A Python without its global lock takes wheels of its own.
_FREE = "t" if sysconfig.get_config_var("Py_GIL_DISABLED") else ""
PYTHON = f"cp{sys.version_info[0]}{sys.version_info[1]}{_FREE}"


def system() -> str:
    """This system as the tables of files name it, empty where there are no files for it."""
    if hasattr(sys, "getandroidapilevel"):
        return ""
    if sys.platform == "linux" and platform.libc_ver()[0] != "glibc":
        return ""
    kind = _SYSTEMS.get(sys.platform)
    machine = _MACHINES.get(platform.machine().lower())
    return f"{kind}-{machine}" if kind and machine else ""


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
    get: Callable[..., Awaitable[None]] = continue_file,
) -> Path:
    """A new folder inside ``folder`` with what the wheel holds.

    ``report`` hears ``said`` with the megabytes; ``before`` of ``whole`` were there.
    ``get`` fetches one file; without an answer the index of the user is asked.
    """
    archive, fresh = folder / f"{wheel.sha256}.whl", folder / f"new-{wheel.sha256}"
    megabytes = (whole or wheel.size) // _MB

    def progress(done: int) -> None:
        report(f"{said}, {(before + done) // _MB} of {megabytes} MB")

    try:
        try:
            await get(wheel.url, archive, wheel.sha256, progress)
        except Exception as error:
            if not any(isinstance(one, UnreachableError) for one in causes(error)):
                raise
            if not await asyncio.to_thread(_from_own_index, wheel, archive):
                raise
        await asyncio.to_thread(shutil.rmtree, fresh, True)
        await asyncio.to_thread(unpack, archive, fresh)
    finally:
        archive.unlink(missing_ok=True)
    return fresh


def _from_own_index(wheel: Wheel, archive: Path) -> bool:
    """Put the wheel to ``archive`` from the index that the user set for pip; blocks.

    False when none is set, or it has no such file.
    """
    if not pip_is_set("index-url", "find-links"):
        return False
    name, version = unquote(wheel.url.rpartition("/")[2]).split("-")[:2]
    with TemporaryDirectory(dir=archive.parent) as folder:
        wanted = Path(folder) / "wanted.txt"
        wanted.write_text(f"{name}=={version} --hash=sha256:{wheel.sha256}\n", "utf-8")
        run_pip("download", *_ONE_WHEEL, "-r", str(wanted), "-d", folder)
        found = next(Path(folder).glob("*.whl"), None)
        if found is not None:
            found.replace(archive)
    return found is not None
