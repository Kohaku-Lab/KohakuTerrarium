"""Where a running emulator takes calls: it writes that into a file of the user's."""

import os
import sys
import tempfile
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path
from typing import NamedTuple


class Door(NamedTuple):
    port: int
    # what each call must carry; no other user of the computer can read it
    token: str


def find_door(
    console: int, phones: Path, environment: Mapping[str, str] = os.environ
) -> Door | None:
    """The door of the phone in the folder ``phones`` with this console port (blocking)."""
    for folder in _folders(environment):
        for path in folder.glob("pid_*.ini"):
            with suppress(OSError, ValueError, KeyError):
                said = _read(path)
                if said["port.serial"] != str(console):
                    continue
                if Path(said["avd.dir"]).parent.samefile(phones):
                    return Door(int(said["grpc.port"]), said["grpc.token"])
    return None


def _read(path: Path) -> dict[str, str]:
    lines = path.read_text("utf-8", "replace").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


def _folders(environment: Mapping[str, str]) -> list[Path]:
    """Every folder the emulator may use for it on this system."""
    home = Path(environment.get("HOME") or Path.home())
    if sys.platform == "win32":
        bases = [Path(environment.get("LOCALAPPDATA", "")) / "Temp"]
    elif sys.platform == "darwin":
        bases = [home / "Library" / "Caches" / "TemporaryItems"]
    else:
        bases = [home / ".android"]
        if runtime := environment.get("XDG_RUNTIME_DIR"):
            bases.append(Path(runtime))
        if user := environment.get("USER"):
            bases.append(Path(tempfile.gettempdir()) / f"android-{user}")
    return [base / "avd" / "running" for base in bases]
