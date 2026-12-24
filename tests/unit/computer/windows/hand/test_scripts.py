"""How a script on Windows ends; nothing here opens a window."""

import sys
import threading

import psutil
import pytest

from kohakuterrarium.computer.windows.hand.api import WindowsApi
from kohakuterrarium.computer.windows.hand.scripts import run_script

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
        return iter([1])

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
