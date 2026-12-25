"""How a script on Windows ends; nothing here opens a window."""

import os
import sys
import threading
import time

import psutil
import pytest

from kohakuterrarium.computer.windows.hand.api import WindowsApi
from kohakuterrarium.computer.windows.hand.programs import scripts
from kohakuterrarium.computer.windows.hand.programs.scripts import run_script

# A program at the console of the script, one apart from it, and a helper. Each says itself
# who it is: in a venv it runs below a launcher, which would take it along.
OPENS = """
import subprocess, sys, time
from pathlib import Path
OWN_HIDDEN_CONSOLE = 0x08000000
for name, flags in (("program", 0), ("apart", OWN_HIDDEN_CONSOLE), ("helper", 0)):
    code = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid()))"
    code += "; time.sleep(60)"
    subprocess.Popen([sys.executable, "-c", code, name], creationflags=flags)
time.sleep(60)
"""


class OneWindow(WindowsApi):
    """Says that ``program`` has the only window there is."""

    def __init__(self, folder) -> None:
        super().__init__()
        self._folder = folder

    def windows(self):
        return iter([1] if (self._folder / "program").exists() else [])

    def process_of(self, window):
        return int((self._folder / "program").read_text())


@pytest.mark.skipif(sys.platform != "win32", reason="uses the consoles of Windows")
def test_a_script_without_an_end_is_ended_and_its_programs_stay(tmp_path):
    api, stop = OneWindow(tmp_path), threading.Event()
    ended = run_script(api, "python", OPENS, 3, tmp_path, stop)
    names = ("program", "apart", "helper")
    numbers = [int((tmp_path / name).read_text()) for name in names]
    try:
        assert ended["exit"] is None
        psutil.wait_procs([p for p in psutil.process_iter() if p.pid == numbers[2]], 5)
        assert [psutil.pid_exists(number) for number in numbers] == [True, True, False]
    finally:
        for number in filter(psutil.pid_exists, numbers):
            for process in psutil.Process(number).children(recursive=True):
                process.kill()
            api.end(number)


OPENS_ONE = """
import os, pathlib, time
print(os.getpid(), flush=True)
pathlib.Path("opened").touch()
time.sleep({seconds})
print("end")
"""


class Opens(WindowsApi):
    """The script opens a window; the processor works for it all the time, or never."""

    def __init__(self, folder, works: bool) -> None:
        super().__init__()
        self._opened, self._works = folder / "opened", works

    def windows(self):
        return iter([1] if self._opened.exists() else [])

    def process_of(self, window):
        return 4

    def title(self, window):
        return "Paint"

    def is_furniture(self, window):
        return False

    def worked(self, process):
        return time.monotonic() if self._works else 0.0


@pytest.mark.skipif(sys.platform != "win32", reason="uses the processes of Windows")
def test_a_script_that_waits_for_its_window_goes_on_and_one_at_work_ends(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(scripts, "WAITS_S", 0.5)
    (at_work := tmp_path / "work").mkdir()
    code, stop = OPENS_ONE.format(seconds=1.2), threading.Event()
    done = run_script(Opens(at_work, True), "python", code, 60, at_work, stop)
    assert (done["exit"], done["waits"]) == (0, False)
    assert done["text"].endswith("end")
    code = OPENS_ONE.format(seconds=60)
    waiting = run_script(Opens(tmp_path, False), "python", code, 50, tmp_path, stop)
    number = int(waiting["text"])
    try:
        assert waiting["waits"] and psutil.pid_exists(number)
    finally:
        WindowsApi().end(number)


@pytest.mark.skipif(sys.platform != "win32", reason="asks Windows")
def test_the_work_of_a_process_is_measured():
    api, me = WindowsApi(), os.getpid()
    before, until = api.worked(me), time.process_time() + 2 * scripts.IDLE_S
    while time.process_time() < until:
        pass
    assert api.worked(me) - before >= scripts.IDLE_S
