"""The Java part of the app on a phone, played on this computer.

Its processes are real and run the same Python as in the app; only Android, which starts
them and tells why one ended, is played. Needs a POSIX system.
"""

import subprocess
import sys
import types

_INSIDE = "import sys; from {0} import main; main(int(sys.argv[1]))".format(
    "kohakuterrarium.utils.process.in_app.inside"
)


class PhoneApp(types.ModuleType):
    """Stands in ``sys.modules`` as ``java``. With ``refuses`` Android starts nothing."""

    def __init__(self, places: int = 3, refuses: bool = False) -> None:
        super().__init__("java")
        self.places, self.refuses = places, refuses
        self.started: list[subprocess.Popen] = []

    def jclass(self, name: str) -> "PhoneApp":
        assert name == "org.kohaku.terrarium.CodeHost"
        return self

    def count(self) -> int:
        return self.places

    def start(self, place: int, link: int) -> "_Hold | None":
        if self.refuses:
            return None
        command = [sys.executable, "-c", _INSIDE, str(link)]
        self.started.append(subprocess.Popen(command, pass_fds=(link,)))
        return _Hold(self.started[-1])

    def whyEnded(self, pid: int) -> str:
        process = next(one for one in self.started if one.pid == pid)
        code = process.wait(10)
        return f"2 {-code}" if code < 0 else f"1 {code}"

    def running(self) -> list[int]:
        """The processes that are there."""
        return [one.pid for one in self.started if one.poll() is None]

    def end(self) -> None:
        for process in self.started:
            process.kill()
            process.wait(10)


class _Hold:
    def __init__(self, process: subprocess.Popen) -> None:
        self._process = process

    def end(self) -> None:
        self._process.kill()
        self._process.wait(10)


__all__ = ["PhoneApp"]
