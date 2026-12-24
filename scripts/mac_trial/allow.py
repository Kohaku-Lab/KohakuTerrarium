"""Switch on, for whatever these scripts run under, what macOS asks a user about.

Writes into the list of macOS itself, which is only open where the protection of the system
is off, as on GitHub's Macs.
"""

import argparse
import os
import sqlite3
import subprocess
import sys

from report import only_on_a_runner

LIST = "/Library/Application Support/com.apple.TCC/TCC.db"
SERVICES = ("kTCCServiceAccessibility", "kTCCServiceScreenCapture")
ALLOWED, BY_THE_SYSTEM, IS_A_PATH = 2, 4, 1


def main() -> None:
    only_on_a_runner()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", nargs="+", help="path of a program to allow")
    programs = parser.parse_args().program
    if os.getuid():
        sys.exit("The list belongs to root: start this with sudo.")
    with sqlite3.connect(LIST) as table:
        columns = [row[1] for row in table.execute("PRAGMA table_info(access)")]
        print("columns:", columns)
        for service in SERVICES:
            for program in programs:
                table.execute(
                    "INSERT OR REPLACE INTO access (service, client, client_type, "
                    "auth_value, auth_reason, auth_version, "
                    "indirect_object_identifier, flags) VALUES (?,?,?,?,?,1,'UNUSED',0)",
                    (service, program, IS_A_PATH, ALLOWED, BY_THE_SYSTEM),
                )
        rows = table.execute("SELECT service, client, auth_value FROM access")
        print("\n".join(map(str, rows)))
    subprocess.run(["/usr/bin/killall", "tccd"], check=False)


if __name__ == "__main__":
    main()
