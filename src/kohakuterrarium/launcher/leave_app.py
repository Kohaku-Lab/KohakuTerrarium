"""What the Windows installers run before they remove the app: ``pythonw -I leave_app.py``.

KT then ends its server and removes what it downloaded and what it added to this computer;
sessions and settings stay. Words after the file are run as a ``kt`` command instead.
"""

import os
import subprocess
import sys
from pathlib import Path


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
    words = sys.argv[1:] or ["self-uninstall", "--yes"]
    return subprocess.call(
        [python, "-m", "kohakuterrarium.launcher", *words],
        env={**os.environ, **app},
        cwd=Path.home(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


if __name__ == "__main__":
    sys.exit(main())
