"""Microsoft's Visual C++ runtime, which reading words needs and a new Windows lacks.

It is not fetched; the user gets it from Microsoft.
"""

import os
import platform
import sys
from pathlib import Path

# Python itself brings the rest of it.
_FILES = ("msvcp140.dll", "msvcp140_1.dll")
_INSTALLERS = "https://aka.ms/vc14/vc_redist."


def runtime_link() -> str:
    """Microsoft's installer for this processor."""
    arm = platform.machine().lower() in ("arm64", "aarch64")
    return f"{_INSTALLERS}{'arm64' if arm else 'x64'}.exe"


def runtime_there(python: str) -> bool:
    """Whether a program run by this ``python`` finds the runtime."""
    system = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32"
    folders = (system, Path(python).parent)
    return sys.platform == "win32" and all(
        any((folder / name).is_file() for folder in folders) for name in _FILES
    )
