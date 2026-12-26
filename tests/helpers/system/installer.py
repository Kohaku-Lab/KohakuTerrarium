"""The functions of ``installer.ps1``, which the installers of Windows run."""

import os
import subprocess
from pathlib import Path

from tests.helpers.scripts import ROOT

SCRIPT = ROOT / "packaging/desktop/src-tauri/installer.ps1"


def run_installer(code: str, folder: Path, **more: str) -> str:
    """What PowerShell writes when ``code`` runs among the functions of installer.ps1.

    The app is in ``folder``; ``more`` goes into its environment.
    """
    env = {
        **os.environ,
        "KT_INSTALLER": str(SCRIPT),
        "KT_REMOVAL": str(ROOT / "src/kohakuterrarium/launcher/removal.ps1"),
        "KT_APP_PYTHON": str(folder / "app" / "python") + "\\",
        **more,
    }
    load = ". ([scriptblock]::Create([IO.File]::ReadAllText($env:KT_INSTALLER)))\n"
    ran = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", load + code],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ran.returncode == 0 and not ran.stderr, ran.stderr
    return ran.stdout
