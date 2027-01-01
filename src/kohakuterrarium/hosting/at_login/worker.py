"""The start at login of the worker of one folder."""

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.hosting.at_login import keeper
from kohakuterrarium.hosting.at_login.entries import PREFIX, login_entries
from kohakuterrarium.hosting.ending import END_SECONDS
from kohakuterrarium.launcher.runtimes import is_replaced
from kohakuterrarium.launcher.terminal import TERMINAL_ENV
from kohakuterrarium.utils.file.atomic import read_all, read_json, remove_file
from kohakuterrarium.utils.file.private import read_private_text, write_private_text
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.system_program import system_program
from kohakuterrarium.utils.process.identity import Match, match
from kohakuterrarium.utils.process.interpreter import (
    bundled_runtime,
    drop_verbatim_prefix,
    is_briefcase_runtime,
    own_module,
    python_command,
)

if sys.platform == "win32":
    from kohakuterrarium.utils.process.stop_event import ask_to_stop

logger = get_logger(__name__)

SETTINGS = "client.yaml"
# The interpreter of Windows without a window.
WINDOWLESS = "pythonw.exe"
# Beside the keeper: the event by which the worker is asked to end; installer.ps1 reads it.
STOP = "stop-event"
_LOOK_SECONDS = 0.1
# What names a worker and its host in an environment: its folder decides instead.
SETTING_NAMES = (
    "KT_CLIENT_NAME",
    "KT_CONFIG_FILE",
    "KT_ENDS_WITHOUT_HOST_HOURS",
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
    # Windows lists a startup app by the name of its file.
    PROGRAM = "KohakuTerrarium worker.exe"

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
        return yaml.safe_load(read_private_text(self.home / SETTINGS)) or {}

    def keep_settings(self, settings: Mapping[str, Any]) -> None:
        """Put ``settings`` into the settings file and leave the rest of it as it is."""
        present = self.settings()
        merged = {**present, **settings}
        if merged != present:
            text = yaml.safe_dump(merged, allow_unicode=True, sort_keys=False)
            write_private_text(self.home / SETTINGS, text)

    def on(self, settings: Mapping[str, Any], environment: Mapping[str, str]) -> None:
        """Keep the settings in the folder and add the entry of this folder."""
        self.keep_settings(settings)
        self.add(self._order(environment))

    def make_ready(self, environment: Mapping[str, str]) -> None:
        """Have :meth:`start` run the worker now; no entry is added."""
        self._make_keeper(self._order(environment))

    def _order(self, environment: Mapping[str, str]) -> dict[str, Any]:
        return start_order(["lab-client", "--home-dir", str(self.home)], environment)

    def add(self, order: Mapping[str, Any]) -> None:
        """Add the entry of this folder; ``order`` says what the keeper starts."""
        self._make_keeper(order)
        self.entries.write(self.name, self._command())

    def _make_keeper(self, order: Mapping[str, Any]) -> None:
        self.files.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(keeper.__file__, self._script)
        # What a server needs can be a secret.
        text = json.dumps(order, ensure_ascii=False, indent=2)
        write_private_text(self.order_file, text)
        self._name_program()

    def off(self) -> None:
        """Remove the entry of this folder; a running worker runs on."""
        remove_file(self.order_file)
        if self.entries is not None:
            self.entries.remove(self.name)

    def is_on(self) -> bool:
        return self.entries.read(self.name) is not None and not (
            self.entries.switched_off(self.name)
        )

    def state(self) -> dict[str, Any]:
        """Whether this system has such starts, whether this one is ``on``, and the file
        that is ``gone``."""
        if self.entries is None:
            return {"supported": False, "on": False, "gone": ""}
        on = self.is_on()
        return {"supported": True, "on": on, "gone": self.missing() if on else ""}

    def order(self) -> dict[str, Any]:
        """What the keeper starts; empty when that cannot be read."""
        return read_json(self.order_file) or {}

    def programs(self) -> list[str]:
        """The program of the entry and the one that the keeper starts."""
        entry = self.entries.read(self.name) if self.entries is not None else None
        return [*(entry or [])[:1], *self.order().get("command", [])[:1]]

    def follow(self) -> bool:
        """Have the entry start the KT that runs now, when the one it named is gone or
        this one took its place; False when nothing had to change."""
        order = self.order()
        command = order.get("command", [])
        at = keeper.module_at(command)
        if not self.is_on() or not at:
            return False
        environment = order.get("env", {})
        fresh = start_order(command[at + 1 :], environment)
        stays = all(os.path.exists(p) and not is_replaced(p) for p in self.programs())
        if stays and not _is_older_way(command, fresh["command"]):
            return False
        self.add({**order, **fresh, "env": {**environment, **fresh["env"]}})
        return True

    def missing(self) -> str:
        """The first file that the entry needs and that is gone; empty when none is."""
        entry = self.entries.read(self.name) or []
        needed = [*entry, str(self.order_file), *self.programs()]
        if entry and Path(entry[0]).parent == self.files:
            needed.append(_base_of(self.files / "pyvenv.cfg"))
        paths = [part for part in needed if os.path.isabs(part)]
        return next((path for path in paths if not os.path.exists(path)), "")

    def running(self) -> int:
        """The process that keeps the worker running, or 0."""
        path = self.files / keeper.PID
        try:
            pid = int(read_all(path, encoding="utf-8"))
            written = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        except (OSError, ValueError):
            return 0
        return pid if match(pid, None, written) is Match.SAME else 0

    def start(self) -> None:
        """Start the worker now, as a login does; it outlives this process."""
        entry = self.entries is not None and self.entries.read(self.name) is not None
        if entry and self.entries.start(self.name):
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

    def note_stop(self, event: str) -> None:
        """Write down the event by which the worker that runs now is asked to end."""
        (self.files / STOP).write_text(event, encoding="utf-8")

    def stop(self) -> bool:
        """End the running worker, which saves its sessions, and what keeps it running;
        False when none runs. Requires blocking."""
        pid = self.running()
        if not pid:
            return False
        if sys.platform == "win32":
            if not self._ended_when_asked():
                kill = [system_program("taskkill"), "/PID", str(pid), "/T", "/F"]
                subprocess.run(kill, capture_output=True, check=False)
        else:
            os.killpg(pid, signal.SIGTERM)
        remove_file(self.files / keeper.PID)
        return True

    def _ended_when_asked(self) -> bool:
        """Whether the worker ended by itself, and its keeper with it."""
        try:
            asked = ask_to_stop(read_all(self.files / STOP, encoding="utf-8"))
        except OSError:
            return False
        until = time.monotonic() + END_SECONDS
        while asked and self.running():
            if time.monotonic() > until:
                return False
            time.sleep(_LOOK_SECONDS)
        return asked

    @property
    def _script(self) -> Path:
        return self.files / "keeper.py"

    def _command(self) -> list[str]:
        program, *rest = _python()
        named = [Path(program).with_name(self.PROGRAM)]
        if _venv_of(program):
            named.append(self.files / self.PROGRAM)
        return [_windowless(program, named), *rest, str(self._script)]

    def _name_program(self) -> None:
        """Copy the interpreter of a venv into this folder, under the name to be listed.

        The one of a runtime has its copy beside it. Any other interpreter needs the
        libraries of its folder and keeps its name.
        """
        program = _python()[0]
        quiet, settings = Path(_windowless(program)), _venv_of(program)
        if settings is None or quiet.name != WINDOWLESS:
            return
        try:
            shutil.copyfile(settings, self.files / settings.name)
            shutil.copy2(quiet, self.files / self.PROGRAM)
        except OSError as exc:
            # It runs, or this folder takes no files.
            logger.debug("The start at login keeps its program", error=str(exc))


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
    """Those of ``kind`` that run a program inside one of ``folders``."""
    return started_from(folders, installed(kind))


def started_from(folders: list[Path], starts: Iterable[LoginStart]) -> list[LoginStart]:
    """Those of ``starts`` that run a program inside one of ``folders``."""
    inside = [_real(one) for one in folders]
    found = []
    for start in starts:
        # the program may be a link to an interpreter elsewhere
        named = [Path(program) for program in start.programs()]
        programs = [_real(one.parent) / os.path.normcase(one.name) for one in named]
        if any(folder in one.parents for folder in inside for one in programs):
            found.append(start)
    return found


def _is_older_way(command: list[str], fresh: list[str]) -> bool:
    """Whether ``command`` runs the same module of the same Python as ``fresh``, but with
    other options."""
    at, now = keeper.module_at(command), keeper.module_at(fresh)
    return (command[0], command[at]) == (fresh[0], fresh[now]) and command != fresh


def _real(folder: Path) -> Path:
    return Path(os.path.normcase(os.path.realpath(folder)))


def _python() -> list[str]:
    runtime = bundled_runtime()
    program, *rest = [runtime[0]] if runtime else python_command()
    return [drop_verbatim_prefix(program), *rest]


def _windowless(program: str, named: Sequence[Path] = ()) -> str:
    """The same interpreter without a window, where the system has one: the first of
    ``named`` that exists, else the usual one."""
    path = Path(program)
    if path.name.lower() == "python.exe":
        for quiet in (*named, path.with_name(WINDOWLESS)):
            if quiet.exists():
                return str(quiet)
    return program


def _venv_of(program: str) -> Path | None:
    """The settings of the venv that ``program`` is the interpreter of."""
    settings = Path(program).parent.parent / "pyvenv.cfg"
    return settings if settings.is_file() else None


def _base_of(settings: Path) -> str:
    """The folder of the Python that a venv with these ``settings`` runs."""
    try:
        lines = read_all(settings, encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return str(settings)
    pairs = (line.partition("=") for line in lines)
    return next((value.strip() for key, _, value in pairs if key.strip() == "home"), "")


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
    command = [*_python(), *own_module(module, *words)]
    return {"command": command, "env": env, "without": list(SETTING_NAMES)}


def plain_program() -> str:
    """The interpreter without a window under its own name."""
    return _windowless(_python()[0])


__all__ = [
    "SETTINGS",
    "SETTING_NAMES",
    "WINDOWLESS",
    "LoginStart",
    "installed",
    "installed_from",
    "plain_program",
    "start_order",
    "started_from",
]
