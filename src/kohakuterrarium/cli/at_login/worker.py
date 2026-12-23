"""Switches the start at login on and off for the worker of one folder."""

import hashlib
import json
import os
import shutil
import sys
import unicodedata
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.cli._config_layers import env_names
from kohakuterrarium.cli.at_login import keeper
from kohakuterrarium.cli.at_login.entries import PREFIX, login_entries
from kohakuterrarium.cli.shims import bundled_runtime, drop_verbatim_prefix
from kohakuterrarium.launcher.terminal import TERMINAL_ENV
from kohakuterrarium.utils.file.private import write_private_text
from kohakuterrarium.utils.interpreter import python_command
from kohakuterrarium.utils.process_identity import Match, match

LINUX = (
    "Starting at login is for Windows and macOS. On Linux a systemd unit starts the "
    "worker with the computer: sudo kt service install --client"
)
OFFER = (
    "To start this worker by itself whenever you log in, run the same command once "
    "more with: --at-login on"
)
# What the worker needs from the shell that switches this on.
_KEPT = ("KT_CONFIG_DIR", "PYTHONPATH")


class LoginStart:
    """The start at login of the worker whose config folder is ``home``."""

    def __init__(self, home: Path) -> None:
        self.home = Path(os.path.realpath(home))
        self.files = self.home / "at-login"
        text = unicodedata.normalize("NFC", os.path.normcase(self.home))
        self.name = PREFIX + hashlib.sha256(text.encode()).hexdigest()[:12]
        self.entries = login_entries()

    def on(self, settings: Mapping[str, Any], environment: Mapping[str, str]) -> None:
        """Keep the settings in the folder and add the entry of this folder."""
        self._keep_settings(settings)
        self.files.mkdir(parents=True, exist_ok=True)
        script = self.files / "keeper.py"
        shutil.copyfile(keeper.__file__, script)
        order = _order(self.home, environment)
        (self.files / keeper.ORDER).write_text(
            json.dumps(order, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        self.entries.write(self.name, [*_windowless(_python()), str(script)])

    def off(self) -> bool:
        """Remove the entry of this folder; False when there was none."""
        (self.files / keeper.ORDER).unlink(missing_ok=True)
        if self.entries.read(self.name) is None:
            return False
        self.entries.remove(self.name)
        return True

    def is_on(self) -> bool:
        return self.entries.read(self.name) is not None

    def missing(self) -> str:
        """The first file that the entry needs and that is gone; empty when none is."""
        needed = [*(self.entries.read(self.name) or []), str(self.files / keeper.ORDER)]
        paths = [part for part in needed if os.path.isabs(part)]
        return next((path for path in paths if not os.path.exists(path)), "")

    def running(self) -> int:
        """The process that keeps the worker running since a login, or 0."""
        path = self.files / keeper.PID
        try:
            pid = int(path.read_text(encoding="utf-8"))
            written = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        except (OSError, ValueError):
            return 0
        return pid if match(pid, None, written) is Match.SAME else 0

    def describe(self) -> str:
        """Whether the worker starts at login, and what stands in its way."""
        if not self.is_on():
            text = f"off: the worker of {self.home} does not start at login"
        elif gone := self.missing():
            text = _points_to_nothing(gone)
        elif self.entries.switched_off(self.name):
            text = "off: it is switched off among the startup apps in Windows' settings"
        else:
            text = f"on: the worker of {self.home} starts when you log in"
        if pid := self.running():
            text += f"\nrunning since a login. To end it: {self._how_to_end(pid)}"
        return text

    def note_for_terminal(self) -> str:
        """One line for a worker started by hand: a broken entry, or the offer, once."""
        if self.entries is None:
            return ""
        if self.is_on():
            gone = self.missing()
            return _points_to_nothing(gone) if gone else ""
        offered = self.files / "offered"
        if offered.exists():
            return ""
        self.files.mkdir(parents=True, exist_ok=True)
        offered.touch()
        return OFFER

    def _keep_settings(self, settings: Mapping[str, Any]) -> None:
        path = self.home / "client.yaml"
        present = {}
        if path.is_file():
            present = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        merged = {**present, **settings}
        if merged != present:
            text = yaml.safe_dump(merged, allow_unicode=True, sort_keys=False)
            write_private_text(path, text)

    def _how_to_end(self, pid: int) -> str:
        if sys.platform == "win32":
            return f"taskkill /PID {pid} /T /F"
        return f"launchctl bootout gui/{os.getuid()}/{self.name}"


def _points_to_nothing(gone: str) -> str:
    return (
        f"The start at login points to nothing: {gone} is not there any more. "
        "Set it again with: --at-login on"
    )


def _python() -> list[str]:
    program, *rest = python_command()
    return [drop_verbatim_prefix(program), *rest]


def _windowless(command: list[str]) -> list[str]:
    """The same interpreter without a window, where the system has one."""
    program = Path(command[0])
    if program.name.lower() == "python.exe":
        quiet = program.with_name("pythonw.exe")
        if quiet.exists():
            return [str(quiet), *command[1:]]
    return command


def _order(home: Path, environment: Mapping[str, str]) -> dict[str, Any]:
    """How the keeper starts the worker: its command and what changes around it."""
    env = {name: environment[name] for name in _KEPT if environment.get(name)}
    if sys.platform == "darwin":
        # A login gives programs a much shorter PATH than a terminal has.
        env["PATH"] = environment.get("PATH", "")
    module = "kohakuterrarium"
    if runtime := bundled_runtime():
        python, bootstrap = map(drop_verbatim_prefix, runtime)
        module = "kohakuterrarium.launcher"
        env |= {
            "PYTHONPATH": bootstrap,
            "PYTHONNOUSERSITE": "1",
            "KT_PYTHON": python,
            "KT_BOOTSTRAP_DIR": bootstrap,
            TERMINAL_ENV: "1",
        }
    command = [*_python(), "-m", module, "lab-client", "--home-dir", str(home)]
    without = sorted(env_names("client") - {"KT_CONFIG_DIR"})
    return {"command": command, "env": env, "without": without}


def remove_entries_of(folders: list[Path]) -> int:
    """Remove the entries whose program lies in one of ``folders``; returns how many."""
    entries, removed = login_entries(), 0
    if entries is None:
        return 0
    inside = [os.path.normcase(os.path.realpath(folder)) for folder in folders]
    for name in entries.names():
        program = Path(os.path.normcase((entries.read(name) or [""])[0]))
        if any(Path(folder) in program.parents for folder in inside):
            entries.remove(name)
            removed += 1
    return removed


__all__ = ["LINUX", "OFFER", "LoginStart", "remove_entries_of"]
