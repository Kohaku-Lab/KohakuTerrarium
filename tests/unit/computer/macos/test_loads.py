"""Every module of the Mac hand loads, also where no macOS is there to say it does not."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
EACH = """
import ctypes, importlib, pkgutil
from unittest.mock import MagicMock
there = {"in_dll": classmethod(lambda cls, _library, _name: cls())}
for name in ("c_void_p", "c_char"):
    setattr(ctypes, name, type(name, (getattr(ctypes, name),), there))
ctypes.CDLL = lambda *_args, **_how: MagicMock()
from kohakuterrarium.computer import macos
for module in pkgutil.walk_packages(macos.__path__, macos.__name__ + "."):
    if not module.name.endswith("__main__"):
        importlib.import_module(module.name)
"""


def test_every_module_of_the_mac_hand_loads():
    said = subprocess.run(
        [sys.executable, "-c", EACH],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
    )
    assert said.returncode == 0, said.stderr
