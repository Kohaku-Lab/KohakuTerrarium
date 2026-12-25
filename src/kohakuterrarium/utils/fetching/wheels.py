"""Get packages of the Python index in fixed versions."""

import asyncio
import platform
import shutil
import sys
import sysconfig
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.utils.fetching.files import continue_file, unpack
from kohakuterrarium.utils.fetching.once import Report

FILES = "https://files.pythonhosted.org/packages/"
_MB = 1_000_000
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
    ``get`` fetches one file.
    """
    archive, fresh = folder / f"{wheel.sha256}.whl", folder / f"new-{wheel.sha256}"
    megabytes = (whole or wheel.size) // _MB

    def progress(done: int) -> None:
        report(f"{said}, {(before + done) // _MB} of {megabytes} MB")

    try:
        await get(wheel.url, archive, wheel.sha256, progress)
        await asyncio.to_thread(shutil.rmtree, fresh, True)
        await asyncio.to_thread(unpack, archive, fresh)
    finally:
        archive.unlink(missing_ok=True)
    return fresh
