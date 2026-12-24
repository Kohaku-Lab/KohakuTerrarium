"""Where the kept logins of an account lie, and whether a program has them open."""

import os
import shutil
import sys
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_path


class KeptFolder:
    """The profiles below ``root``: one per program, since none reads another's logins."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.lock = root / ".lock"

    def program(self, usable: list[str]) -> str:
        """The program whose logins count: the one used last, else the first usable."""
        used = [name for name in usable if (self.root / name).is_dir()]
        newest = max(used, key=lambda name: self._time(name), default="")
        return newest or next(iter(usable), "")

    def _time(self, name: str) -> float:
        """When the program last wrote its settings there."""
        marks = self.root / name / "Local State", self.root / name
        return next((m.stat().st_mtime for m in marks if m.exists()), 0.0)

    def profile(self, program: str) -> Path:
        return self.root / program

    def used(self) -> bool:
        """Whether a browser ever ran on it."""
        return any(self.root.glob("*/Local State"))

    def empty(self) -> None:
        """Delete every profile; blocks."""
        for profile in self.root.glob("*"):
            if profile.is_dir():
                shutil.rmtree(profile)


def folder_of(account_dir: str | Path | None) -> Path:
    """The folder of an account's kept logins; ``None`` is the account of the machine."""
    base = config_path() if account_dir is None else Path(account_dir)
    return base / "browser" / "kept"


def is_open(profile: Path) -> bool:
    """Whether a running program has ``profile`` open."""
    if sys.platform == "win32":
        try:
            (profile / "lockfile").unlink()
        except FileNotFoundError:
            return False
        except OSError:
            return True
        return False
    try:
        pid = int(os.readlink(profile / "SingletonLock").rpartition("-")[2])
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False
    return True
