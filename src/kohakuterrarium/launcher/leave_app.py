"""What the Windows installers run before they remove the app: ``pythonw -I leave_app.py``.

KT then ends its server and removes what it downloaded and what it added to this computer;
sessions and settings stay. The ``.msi`` adds its level of windows; when it shows any, a
person who still has KT open in a terminal is told first.
"""

import ctypes
import os
import subprocess
import sys
from pathlib import Path

_BOOTSTRAP = Path(__file__).resolve().parents[2]
_PYTHON = _BOOTSTRAP.parent / "python"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# The first level of the Windows Installer that shows windows (INSTALLUILEVEL_BASIC).
_SHOWS_WINDOWS = 3
_STILL_OPEN = """KohakuTerrarium is still open:

{names}

Close it, then choose OK.

What is still open after that can stop working, and the files it uses are deleted when \
an administrator next signs in to Windows."""


def _still_open() -> str:
    """The open programs, a line each."""
    system = os.environ.get("SYSTEMROOT", r"C:\Windows")
    script = Path(__file__).with_name("removal.ps1").read_text(encoding="utf-8")
    folder = f"{_PYTHON}\\".replace("'", "''")
    output = "[Console]::OutputEncoding = [Text.Encoding]::UTF8"
    done = subprocess.run(
        [
            rf"{system}\System32\WindowsPowerShell\v1.0\powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            f"{script}\n{output}; Get-Open '{folder}'",
        ],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        creationflags=_NO_WINDOW,
        check=False,
    )
    return done.stdout.decode("utf-8", errors="replace").strip()


def _tell_what_is_open() -> None:
    if names := _still_open():
        warning, in_front = 0x30, 0x10000 | 0x40000
        text = _STILL_OPEN.format(names=names)
        ctypes.windll.user32.MessageBoxW(
            None, text, "KohakuTerrarium", warning | in_front
        )


def main() -> int:
    if len(sys.argv) > 1 and int(sys.argv[1]) >= _SHOWS_WINDOWS:
        _tell_what_is_open()
    home = Path(os.environ.get("KT_CONFIG_DIR") or Path.home() / ".kohakuterrarium")
    if not (home / "runtime" / "active").is_file():
        return 0  # no release of KT was ever started here
    python = _PYTHON / "python.exe"
    app = {
        "PYTHONPATH": str(_BOOTSTRAP),
        "PYTHONNOUSERSITE": "1",
        "KT_BOOTSTRAP_DIR": str(_BOOTSTRAP),
        "KT_PYTHON": str(python),
        "KT_LAUNCHER_TERMINAL": "1",
    }
    return subprocess.call(
        [python, "-m", "kohakuterrarium.launcher", "self-uninstall", "--yes"],
        env={**os.environ, **app},
        cwd=Path.home(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=_NO_WINDOW,
    )


if __name__ == "__main__":
    sys.exit(main())
