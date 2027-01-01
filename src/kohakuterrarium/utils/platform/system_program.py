"""Programs that come with Windows, by their whole path."""

import os
from pathlib import Path

_FOLDERS = {"powershell": r"System32\WindowsPowerShell\v1.0"}


def system_program(name: str) -> str:
    """The program ``name`` of Windows itself. A bare name would be looked for in the
    folder where KT was started first."""
    system = Path(os.environ.get("SYSTEMROOT") or r"C:\Windows")
    return str(system / _FOLDERS.get(name, "System32") / f"{name}.exe")


__all__ = ["system_program"]
