"""Switch on, for whatever these scripts run under, what macOS asks a user about.

Writes into the list of macOS itself, which is only open where the protection of the system
is off, as on GitHub's Macs.
"""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from report import only_on_a_runner

from kohakuterrarium.computer.macos.hand.system import processes

LIST = "Library/Application Support/com.apple.TCC/TCC.db"
SERVICES = (
    *("kTCCServiceAccessibility", "kTCCServiceScreenCapture"),
    "kTCCServiceAudioCapture",
)
ALLOWED, BY_THE_SYSTEM, IS_A_PATH = 2, 4, 1


def programs() -> list[str]:
    """The one that answers for this job, and the Python in it under each of its names."""
    app = Path(
        sys.base_prefix, "Resources", "Python.app", "Contents", "MacOS", "Python"
    )
    python = (sys.executable, os.path.realpath(sys.executable), str(app))
    return list(dict.fromkeys([processes.answering(), *python, "/bin/bash"]))


def main() -> None:
    only_on_a_runner()
    if os.getuid():
        sys.exit("The list belongs to root: start this with sudo.")
    # the list of the system, and that of the user who started this with sudo
    home = Path(f"~{os.environ.get('SUDO_USER', '')}").expanduser()
    for folder in (Path("/"), home):
        if (folder / LIST).exists():
            write(folder / LIST)
    subprocess.run(["/usr/bin/killall", "tccd"], check=False)


def write(file: Path) -> None:
    with sqlite3.connect(file) as table:
        columns = [row[1] for row in table.execute("PRAGMA table_info(access)")]
        print("columns:", columns)
        for service in SERVICES:
            for program in programs():
                table.execute(
                    "INSERT OR REPLACE INTO access (service, client, client_type, "
                    "auth_value, auth_reason, auth_version, "
                    "indirect_object_identifier, flags) VALUES (?,?,?,?,?,1,'UNUSED',0)",
                    (service, program, IS_A_PATH, ALLOWED, BY_THE_SYSTEM),
                )
        rows = table.execute("SELECT service, client, auth_value FROM access")
        print("\n".join(map(str, rows)))


if __name__ == "__main__":
    main()
