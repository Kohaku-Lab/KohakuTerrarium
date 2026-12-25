"""The process between KT and a tunnel program, so that no tunnel outlives KT.

It ends the program when the pipe from KT closes, which also happens when KT crashes.
On Windows the program also ends with this process, whatever ends it.
"""

import json
import os
import sys

from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.process.owned_child import run_owned

program_environment = deferred(
    "kohakuterrarium.launcher.outside.programs:program_environment"
)

OWNER = "kohakuterrarium.hosting.tunnel.owner"
# First argument for a program whose own children, such as a browser, stay.
ALONE = "--alone"
# Holds, as JSON, the variables KT sets for the program.
GIVEN = "KT_TUNNEL_GIVEN"

# What a tunnel program may know of KT's environment, which can hold keys.
_PASSED = frozenset(
    {
        "ALL_PROXY",
        "APPDATA",
        "COMSPEC",
        "DBUS_SESSION_BUS_ADDRESS",
        "DISPLAY",
        "HOME",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "LANG",
        "LOCALAPPDATA",
        "NO_PROXY",
        "PATH",
        "PATHEXT",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "SSL_CERT_DIR",
        "SSL_CERT_FILE",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "TMPDIR",
        "USERPROFILE",
        "WAYLAND_DISPLAY",
        "WINDIR",
        "XAUTHORITY",
        "XDG_CURRENT_DESKTOP",
        "XDG_DATA_DIRS",
        "XDG_RUNTIME_DIR",
    }
)


def passed_environment(env: dict[str, str]) -> dict[str, str]:
    """The part of KT's environment a tunnel program gets, and what KT set for it."""
    known = program_environment(env=env)
    passed = {key: value for key, value in known.items() if key.upper() in _PASSED}
    return {**passed, **json.loads(env.get(GIVEN) or "{}")}


def main() -> int:
    """Run the command in ``argv`` until it ends or KT does."""
    command = sys.argv[1:]
    alone = command[:1] == [ALONE]
    command = command[1:] if alone else command
    if not command:
        return 2
    try:
        env = passed_environment(dict(os.environ))
        return run_owned(command, sys.stdin.buffer, env=env, alone=alone)
    except OSError as exc:
        sys.stderr.write(f"tunnel program not started: {exc.strerror or exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
