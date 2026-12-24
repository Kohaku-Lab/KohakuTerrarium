"""Print which processes share the console of the process whose number is given.

It runs as a program of its own, as a process can be at one console only.
"""

import ctypes
import subprocess
import sys

MOST = 4096
LIMIT_S = 10.0


def at_console_of(process: int) -> set[int]:
    """The processes at the console of ``process``: it, and what runs in it."""
    asked = subprocess.run(
        [sys.executable, "-I", __file__, str(process)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=LIMIT_S,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return {int(number) for number in asked.stdout.split()}


def main() -> None:
    kernel = ctypes.WinDLL("kernel32")
    kernel.FreeConsole()
    if kernel.AttachConsole(int(sys.argv[1])):
        found = (ctypes.c_ulong * MOST)()
        count = kernel.GetConsoleProcessList(found, MOST)
        own = kernel.GetCurrentProcessId()
        print(*(number for number in found[: min(count, MOST)] if number != own))


if __name__ == "__main__":
    main()
