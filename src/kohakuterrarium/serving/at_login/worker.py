"""The start at login of the worker of one folder."""

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import unicodedata
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.launcher.terminal import TERMINAL_ENV
from kohakuterrarium.serving.at_login import keeper
from kohakuterrarium.serving.at_login.entries import PREFIX, login_entries
from kohakuterrarium.utils.file.private import write_private_text
from kohakuterrarium.utils.interpreter import (
    bundled_runtime,
    drop_verbatim_prefix,
    is_briefcase_runtime,
    python_command,
)
from kohakuterrarium.utils.process_identity import Match, match

SETTINGS = "client.yaml"
# Interpreters of Windows without a window; the runtimes of KT bring the first, so that
# the list of startup apps names it.
WINDOWLESS = ("KohakuTerrarium worker.exe", "pythonw.exe")
# What names a worker and its host in an environment: its folder decides instead.
SETTING_NAMES = (
    "KT_CLIENT_NAME",
    "KT_CONFIG_FILE",
    "KT_HEARTBEAT_INTERVAL",
    "KT_HOST_TOKEN",
    "KT_HOST_URL",
    "KT_LOG_LEVEL",
    "KT_SESSION_DIR",
)


class LoginStart:
    """Switches the start at login on and off for the worker of ``home``."""

    # Below ``home``, for what the system runs at the login.
    FOLDER = "at-login"
    PREFIX = PREFIX

    def __init__(self, home: Path) -> None:
        self.home = Path(os.path.realpath(home))
        self.files = self.home / self.FOLDER
        text = unicodedata.normalize("NFC", os.path.normcase(self.home))
        self.name = self.PREFIX + hashlib.sha256(text.encode()).hexdigest()[:12]
        self.entries = login_entries()

    @property
    def worker(self) -> str:
        """The name of the worker, else that of its folder."""
        try:
            return self.settings().get("client_name") or self.home.name
        except (OSError, ValueError, yaml.YAMLError):
            return self.home.name

    @property
    def title(self) -> str:
        return f"worker {self.worker}"

    @property
    def order_file(self) -> Path:
        return self.files / keeper.ORDER

    @property
    def log(self) -> Path:
        return self.files / keeper.LOG

    def settings(self) -> dict[str, Any]:
        """What the worker's settings file holds; empty when there is none."""
        path = self.home / SETTINGS
        if not path.is_file():
            return {}
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    def keep_settings(self, settings: Mapping[str, Any]) -> None:
        """Put ``settings`` into the settings file and leave the rest of it as it is."""
        present = self.settings()
        merged = {**present, **settings}
        if merged != present:
            text = yaml.safe_dump(merged, allow_unicode=True, sort_keys=False)
            fresh = self.home / f"{SETTINGS}.new"
            write_private_text(fresh, text)
            fresh.replace(self.home / SETTINGS)

    def on(self, settings: Mapping[str, Any], environment: Mapping[str, str]) -> None:
        """Keep the settings in the folder and add the entry of this folder."""
        self.keep_settings(settings)
        self.add(start_order(["lab-client", "--home-dir", str(self.home)], environment))

    def add(self, order: Mapping[str, Any]) -> None:
        """Add the entry of this folder; ``order`` says what the keeper starts."""
        self.files.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(keeper.__file__, self._script)
        # What a server needs can be a secret.
        fresh = self.files / f"{keeper.ORDER}.new"
        write_private_text(fresh, json.dumps(order, ensure_ascii=False, indent=2))
        fresh.replace(self.order_file)
        self.entries.write(self.name, self._command())

    def off(self) -> None:
        """Remove the entry of this folder; a running worker runs on."""
        self.order_file.unlink(missing_ok=True)
        self.entries.remove(self.name)

    def is_on(self) -> bool:
        return self.entries.read(self.name) is not None and not (
            self.entries.switched_off(self.name)
        )

    def missing(self) -> str:
        """The first file that the entry needs and that is gone; empty when none is."""
        needed = [*(self.entries.read(self.name) or []), str(self.order_file)]
        paths = [part for part in needed if os.path.isabs(part)]
        return next((path for path in paths if not os.path.exists(path)), "")

    def running(self) -> int:
        """The process that keeps the worker running, or 0."""
        path = self.files / keeper.PID
        try:
            pid = int(path.read_text(encoding="utf-8"))
            written = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        except (OSError, ValueError):
            return 0
        return pid if match(pid, None, written) is Match.SAME else 0

    def start(self) -> None:
        """Start the worker now, as a login does; it outlives this process."""
        if self.entries.start(self.name):
            return
        subprocess.Popen(
            self._command(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=Path.home(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            start_new_session=os.name == "posix",
        )

    def stop(self) -> bool:
        """End the running worker and what keeps it running; False when none runs."""
        pid = self.running()
        if not pid:
            return False
        if sys.platform == "win32":
            kill = ["taskkill", "/PID", str(pid), "/T", "/F"]
            subprocess.run(kill, capture_output=True, check=False)
        else:
            os.killpg(pid, signal.SIGTERM)
        (self.files / keeper.PID).unlink(missing_ok=True)
        return True

    @property
    def _script(self) -> Path:
        return self.files / "keeper.py"

    def _command(self) -> list[str]:
        return [*_windowless(_python()), str(self._script)]


def installed(kind: type[LoginStart] = LoginStart) -> list[LoginStart]:
    """The workers of this user that have an entry; ``kind``: what else starts so."""
    entries = login_entries()
    if entries is None:
        return []
    names = entries.names(kind.PREFIX)
    scripts = [Path((entries.read(name) or [""])[-1]) for name in names]
    return [kind(script.parent.parent) for script in scripts]


def installed_from(
    folders: list[Path], kind: type[LoginStart] = LoginStart
) -> list[LoginStart]:
    """Those of ``kind`` whose entry runs a program inside one of ``folders``."""
    inside = [Path(os.path.normcase(os.path.realpath(one))) for one in folders]
    found = []
    for start in installed(kind):
        program = Path(os.path.normcase((start.entries.read(start.name) or [""])[0]))
        if any(folder in program.parents for folder in inside):
            found.append(start)
    return found


def _python() -> list[str]:
    program, *rest = python_command()
    return [drop_verbatim_prefix(program), *rest]


def _windowless(command: list[str]) -> list[str]:
    """The same interpreter without a window, where the system has one."""
    program = Path(command[0])
    if program.name.lower() == "python.exe":
        for quiet in map(program.with_name, WINDOWLESS):
            if quiet.exists():
                return [str(quiet), *command[1:]]
    return command


def start_order(words: list[str], environment: Mapping[str, str]) -> dict[str, Any]:
    """How the keeper starts ``kt`` with ``words``: the command and what changes around it."""
    # A launcher puts the release it chose on PYTHONPATH; the next start chooses anew.
    kept = (
        ["KT_CONFIG_DIR"] if is_briefcase_runtime() else ["KT_CONFIG_DIR", "PYTHONPATH"]
    )
    env = {name: environment[name] for name in kept if environment.get(name)}
    if sys.platform != "win32":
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
    command = [*_python(), "-m", module, *words]
    return {"command": command, "env": env, "without": list(SETTING_NAMES)}


__all__ = [
    "SETTINGS",
    "SETTING_NAMES",
    "LoginStart",
    "installed",
    "installed_from",
    "start_order",
]
