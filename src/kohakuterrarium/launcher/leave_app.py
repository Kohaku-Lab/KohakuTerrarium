"""What the Windows installers run before they remove the app: ``pythonw -I leave_app.py``.

KT then ends its server and removes what it downloaded and what it added to this computer;
sessions and settings stay. While ``setup.exe`` puts another KT in the place of this one it
only ends the server. Words after the file are run as a ``kt`` command instead,
in the folder that ``KT_START_IN`` names.
"""

import ctypes
import os
import subprocess
import sys
from pathlib import Path

# What ``nsis-hooks.nsh`` holds while it replaces an installed KT.
REPLACING = r"Global\KohakuTerrarium-replacing"
_SYNCHRONIZE = 0x100000


def is_replaced() -> bool:
    """Whether a ``setup.exe`` that runs now takes the place of this KT."""
    if sys.platform != "win32":
        return False
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenMutexW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    held = kernel.OpenMutexW(_SYNCHRONIZE, False, REPLACING)
    return bool(held and kernel.CloseHandle(held))


def main() -> int:
    bootstrap = Path(__file__).resolve().parents[2]
    python = bootstrap.parent / "python" / "python.exe"
    home = Path(os.environ.get("KT_CONFIG_DIR") or Path.home() / ".kohakuterrarium")
    if not (home / "runtime" / "active").is_file():
        return 0  # no release of KT was ever started here
    app = {
        "PYTHONPATH": str(bootstrap),
        "PYTHONNOUSERSITE": "1",
        "KT_BOOTSTRAP_DIR": str(bootstrap),
        "KT_PYTHON": str(python),
        "KT_LAUNCHER_TERMINAL": "1",
    }
    leaving = ["serve", "stop"] if is_replaced() else ["self-uninstall", "--yes"]
    words = sys.argv[1:] or leaving
    return subprocess.call(
        [python, "-P", "-m", "kohakuterrarium.launcher", *words],
        env={**os.environ, **app},
        cwd=os.environ.get("KT_START_IN") or Path.home(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


if __name__ == "__main__":
    sys.exit(main())
