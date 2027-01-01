"""Where the kept logins of an account lie, whose they are, and who has them open."""

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from kohakuterrarium.utils.file.atomic import read_all, write_atomic
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.process.identity import (
    Match,
    created_at,
    identity,
    is_running,
    match,
)

# A browser makes its lock after it was started; the two clocks may differ by this.
CLOCK_SLACK_S = 5.0


@dataclass(frozen=True)
class Holder:
    """The browser that was started last on the kept logins.

    ``window`` tells the plain window of the user from a browser that is driven.
    """

    pid: int
    identity: str | None
    program: str
    window: bool

    def running(self) -> bool:
        """Whether it certainly still runs."""
        return match(self.pid, self.identity, None) is Match.SAME


class KeptFolder:
    """The profiles below ``root``: one per program, since none reads another's logins."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.lock = root / ".lock"
        self._chosen = root / "program"
        self._holder = root / "running.json"

    def program(self, usable: list[str]) -> str:
        """The program whose logins count: the chosen one, else the first usable."""
        chosen = self.chosen()
        return chosen if chosen in usable else next(iter(usable), "")

    def chosen(self) -> str:
        """The program that was used last or picked by the user; empty before."""
        try:
            return read_all(self._chosen, encoding="utf-8").strip()
        except OSError:
            return ""

    def choose(self, program: str) -> None:
        if program != self.chosen():
            self.root.mkdir(parents=True, exist_ok=True)
            write_atomic(self._chosen, program.encode())

    def profile(self, program: str) -> Path:
        return self.root / program

    def with_logins(self) -> list[str]:
        """The programs that ever ran on a profile here."""
        return sorted(mark.parent.name for mark in self.root.glob("*/Local State"))

    def empty(self) -> None:
        """Delete every profile; blocks."""
        for profile in self.root.glob("*"):
            if profile.is_dir():
                shutil.rmtree(profile)

    def note_holder(self, pid: int, program: str, window: bool = False) -> None:
        """Note who has the logins open, for a KohakuTerrarium that starts after this one."""
        holder = Holder(pid, identity(pid), program, window)
        write_atomic(self._holder, json.dumps(asdict(holder)).encode())

    def holder(self) -> Holder | None:
        """Who was noted last and still runs."""
        try:
            found = Holder(**json.loads(read_all(self._holder, encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return None
        return found if found.running() else None


def folder_of(account_dir: str | Path | None) -> Path:
    """The folder of an account's kept logins; ``None`` is the account of the machine."""
    base = config_path() if account_dir is None else Path(account_dir)
    return base / "browser" / "kept"


def is_open(profile: Path) -> bool:
    """Whether a running program has ``profile`` open; removes the lock of an ended one.

    A browser does not start on a lock from a computer of another name, as a container
    has that was made anew.
    """
    if sys.platform == "win32":
        try:
            (profile / "lockfile").unlink()
        except FileNotFoundError:
            return False
        except OSError:
            return True
        return False
    lock = profile / "SingletonLock"
    try:
        pid = int(os.readlink(lock).rpartition("-")[2])
        made = lock.lstat().st_mtime
    except (OSError, ValueError):
        return False
    started = created_at(pid)
    if started is None and is_running(pid):
        return True
    if started is not None and started.timestamp() <= made + CLOCK_SLACK_S:
        return True
    lock.unlink(missing_ok=True)
    return False
