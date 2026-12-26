"""Starting the background server anew, asked for on its page."""

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.deferred import deferred_module

server_start = deferred_module("kohakuterrarium.hosting.at_login.server")
worker = deferred_module("kohakuterrarium.hosting.at_login.worker")

# What ``kt __serve-at-login`` ends with when its server is to start anew.
STARTS_ANEW = 75


class StartAnew:
    """Ends the server of this process and starts the KT that is installed now.

    What it needs is loaded by :meth:`get_ready`: later the files may be gone.
    """

    def __init__(self, log: Path, end_kept: Callable[[], None]) -> None:
        """``end_kept`` ends the server so that what runs since the login starts it."""
        self._log = log
        self._end_kept = end_kept
        self._order: dict = {}

    def get_ready(self) -> None:
        self._order = worker.start_order(["serve", "restart"], os.environ)
        self._is_kept()

    def is_possible(self) -> bool:
        """Whether the program to start is there."""
        return bool(self._order) and Path(self._order["command"][0]).is_file()

    def __call__(self) -> None:
        if self._is_kept():
            self._end_kept()
            return
        # which version is the present one may have changed since
        order = worker.start_order(["serve", "restart"], os.environ)
        with self._log.open("ab") as log:
            options = {
                "env": {**os.environ, **order["env"]},
                "cwd": Path.home(),
                "stdin": subprocess.DEVNULL,
                "stdout": log,
                "stderr": log,
            }
            if sys.platform != "win32":
                subprocess.Popen(order["command"], start_new_session=True, **options)
                return
            alone = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_BREAKAWAY_FROM_JOB
            try:
                subprocess.Popen(order["command"], creationflags=alone, **options)
            except PermissionError:
                flags = subprocess.CREATE_NO_WINDOW
                subprocess.Popen(order["command"], creationflags=flags, **options)

    @staticmethod
    def _is_kept() -> bool:
        """Whether something that a login started waits for the end of this server."""
        start = server_start.ServerStart(config_path())
        return start.entries is not None and bool(start.running())


__all__ = ["STARTS_ANEW", "StartAnew"]
