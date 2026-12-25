"""``kt open`` — hand folders and session files to the desktop app.

The desktop shell records where it is installed; a second launch with paths
forwards them to the running app (or starts it) and exits.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher.paths import config_home

SHELL_RECORD = "desktop-shell.json"
SESSION_SUFFIX = ".kohakutr"
# A session that goes on in a newer format has that at the end of its name.
_SESSION_NAME = re.compile(rf"{re.escape(SESSION_SUFFIX)}(?:[.-]v[0-9]+)?\Z")


def shell_executable() -> Path | None:
    """The desktop app the shell recorded, if that file still exists."""
    try:
        record = json.loads((config_home() / SHELL_RECORD).read_text(encoding="utf-8"))
        exe = Path(str(record["exe"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return exe if exe.is_file() else None


def openable(path: Path) -> bool:
    """Whether the app opens ``path``: an existing folder or a session file."""
    return path.is_dir() or (
        path.is_file() and _SESSION_NAME.search(path.name) is not None
    )


def open_cli(paths: list[str]) -> int:
    """Open each path in the desktop app; the exit code for the terminal."""
    exe = shell_executable()
    if exe is None:
        print(
            say("The desktop app is not installed, or was never started."),
            file=sys.stderr,
        )
        return 1
    targets = [Path(raw).expanduser().resolve() for raw in paths]
    missing = [str(path) for path in targets if not openable(path)]
    if missing:
        print(
            say(
                "Neither a folder nor a session file (.kohakutr): {paths}",
                paths=", ".join(missing),
            ),
            file=sys.stderr,
        )
        return 2
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [str(exe), *(str(path) for path in targets)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        close_fds=True,
    )
    return 0
