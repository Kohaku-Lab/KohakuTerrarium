"""Whether Java of the Android app can be tried on this computer."""

import shutil
import subprocess


def has_jdk() -> bool:
    return _runs("javac") and _runs("java")


def _runs(program: str) -> bool:
    """Whether the program is there; macOS without Java has one that only says so."""
    if (found := shutil.which(program)) is None:
        return False
    asked = subprocess.run([found, "-version"], capture_output=True, timeout=120)
    return asked.returncode == 0
