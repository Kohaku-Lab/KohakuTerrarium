"""What the system starts at the login of this user, seen as named commands.

Windows keeps them as values of the user's ``Run`` key, macOS as files in
``~/Library/LaunchAgents``, Linux as systemd units of the user. None of them needs
administrator rights.
"""

import os
import plistlib
import re
import subprocess
import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # not Windows
    winreg = None

try:
    import pwd
except ImportError:  # Windows
    pwd = None

PREFIX = "com.kohaku.terrarium.worker."
SERVER_PREFIX = "com.kohaku.terrarium.server."
# Below HKEY_CURRENT_USER.
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_SWITCHED_OFF = (
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
)
# Windows ignores a longer command in the Run key.
LONGEST_COMMAND = 260


class RunKey:
    """The ``Run`` key of the user in the registry of Windows."""

    SWITCHED_OFF = "switched off in Windows' settings"

    def read(self, name: str) -> list[str] | None:
        """The command of one entry, or None when there is no such entry."""
        line = self._value(_RUN, name)
        return None if line is None else re.findall(r'"([^"]+)"', line)

    def write(self, name: str, command: list[str]) -> None:
        """Add or replace one entry, also when the user had switched it off."""
        line = " ".join(f'"{part}"' for part in command)
        if len(line) > LONGEST_COMMAND:
            raise OSError(
                f"Windows starts no command longer than {LONGEST_COMMAND} characters "
                f"at login; this one has {len(line)}. Use a folder with a shorter path."
            )
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, _RUN, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, line)
        self._delete(_SWITCHED_OFF, name)

    def remove(self, name: str) -> None:
        self._delete(_RUN, name)
        self._delete(_SWITCHED_OFF, name)

    def names(self, prefix: str = PREFIX) -> list[str]:
        """The entries of this user whose name starts with ``prefix``."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN) as key:
                count = winreg.QueryInfoKey(key)[1]
                found = [winreg.EnumValue(key, index)[0] for index in range(count)]
        except FileNotFoundError:
            return []
        return [name for name in found if name.startswith(prefix)]

    def switched_off(self, name: str) -> bool:
        """Whether the user switched the entry off among the startup apps of Windows."""
        state = self._value(_SWITCHED_OFF, name)
        return bool(state) and state[0] % 2 == 1

    def start(self, name: str) -> bool:
        """Start the entry now through the system; False where that is not done."""
        return False

    def to_outlive_logout(self) -> str:
        """The command after which it also runs without a login; empty when none helps."""
        return ""

    @staticmethod
    def _delete(path: str, name: str) -> None:
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.DeleteValue(key, name)
        except FileNotFoundError:
            pass

    @staticmethod
    def _value(path: str, name: str):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return winreg.QueryValueEx(key, name)[0]
        except FileNotFoundError:
            return None


class LaunchAgents:
    """The launch agents of the user on macOS."""

    SWITCHED_OFF = "switched off"

    @staticmethod
    def _file(name: str) -> Path:
        return Path.home() / "Library" / "LaunchAgents" / f"{name}.plist"

    def read(self, name: str) -> list[str] | None:
        """The command of one entry, or None when there is no such entry."""
        try:
            return plistlib.loads(self._file(name).read_bytes())["ProgramArguments"]
        except FileNotFoundError:
            return None

    def write(self, name: str, command: list[str]) -> None:
        agent = {
            "Label": name,
            "ProgramArguments": command,
            "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False},
        }
        path = self._file(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps(agent))

    def remove(self, name: str) -> None:
        self._file(name).unlink(missing_ok=True)

    def names(self, prefix: str = PREFIX) -> list[str]:
        """The entries of this user whose name starts with ``prefix``."""
        return [path.stem for path in self._file("x").parent.glob(f"{prefix}*.plist")]

    def switched_off(self, name: str) -> bool:
        return False

    def start(self, name: str) -> bool:
        return False

    def to_outlive_logout(self) -> str:
        return ""


class UserUnits:
    """The systemd units of the user on Linux."""

    SWITCHED_OFF = "switched off in systemd"

    _FOLDER = Path(".config") / "systemd" / "user"
    _LINGER = Path("/var/lib/systemd/linger")

    @classmethod
    def _file(cls, name: str) -> Path:
        return Path.home() / cls._FOLDER / f"{name}.service"

    @classmethod
    def _link(cls, name: str) -> Path:
        return Path.home() / cls._FOLDER / "default.target.wants" / f"{name}.service"

    @staticmethod
    def runtime_dir() -> Path:
        """Where the systemd of this user listens while the user is logged in."""
        return Path(f"/run/user/{os.getuid()}")

    @classmethod
    def usable(cls) -> bool:
        """Whether this process belongs to a user whose systemd runs."""
        return os.getuid() != 0 and (cls.runtime_dir() / "systemd").is_dir()

    def read(self, name: str) -> list[str] | None:
        """The command of one entry, or None when there is no such entry."""
        try:
            unit = self._file(name).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        line = re.search(r"^ExecStart=(.*)$", unit, re.MULTILINE)
        parts = re.findall(r'"((?:[^"\\]|\\.)*)"', line[1] if line else "")
        return [
            re.sub(r"\\(.)", r"\1", part).replace("%%", "%").replace("$$", "$")
            for part in parts
        ]

    def write(self, name: str, command: list[str]) -> None:
        """Add or replace one entry, also when the user had switched it off."""
        line = " ".join(f'"{_for_unit(part)}"' for part in command)
        what = "server" if name.startswith(SERVER_PREFIX) else "worker"
        path, link = self._file(name), self._link(name)
        link.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"[Unit]\nDescription=KohakuTerrarium {what}\n"
            # without KT there is nothing to start, and nothing to try again
            f"ConditionPathExists={command[0].replace('%', '%%')}\n\n"
            f"[Service]\nExecStart={line}\nRestart=on-failure\nRestartSec=5\n\n"
            "[Install]\nWantedBy=default.target\n",
            encoding="utf-8",
        )
        link.unlink(missing_ok=True)
        link.symlink_to(path)
        self._systemctl("daemon-reload")

    def remove(self, name: str) -> None:
        if self._file(name).exists() or self._link(name).is_symlink():
            self._link(name).unlink(missing_ok=True)
            self._file(name).unlink(missing_ok=True)
            self._systemctl("daemon-reload")

    def names(self, prefix: str = PREFIX) -> list[str]:
        """The entries of this user whose name starts with ``prefix``."""
        return [path.stem for path in self._file("x").parent.glob(f"{prefix}*.service")]

    def switched_off(self, name: str) -> bool:
        """Whether ``systemctl --user disable`` took it out of the login."""
        return self._file(name).exists() and not self._link(name).is_symlink()

    def start(self, name: str) -> bool:
        return self._systemctl("restart", f"{name}.service")

    def to_outlive_logout(self) -> str:
        user = pwd.getpwuid(os.getuid()).pw_name
        lingers = (self._LINGER / user).exists()
        return "" if lingers else f"sudo loginctl enable-linger {user}"

    def _systemctl(self, *words: str) -> bool:
        env = {"XDG_RUNTIME_DIR": str(self.runtime_dir()), **os.environ}
        try:
            done = subprocess.run(
                ["systemctl", "--user", *words], env=env, capture_output=True
            )
        except OSError:
            return False
        return done.returncode == 0


def _for_unit(part: str) -> str:
    """``part`` as it stands between quotes in a unit file."""
    for special, written in (("\\", "\\\\"), ('"', '\\"'), ("%", "%%"), ("$", "$$")):
        part = part.replace(special, written)
    return part


def login_entries() -> RunKey | LaunchAgents | UserUnits | None:
    """The entries of this system; None where a worker does not start at a login."""
    match sys.platform:
        case "win32":
            return RunKey()
        case "darwin":
            return LaunchAgents()
        case "linux" if UserUnits.usable():
            return UserUnits()
        case _:
            return None


__all__ = [
    "LONGEST_COMMAND",
    "PREFIX",
    "SERVER_PREFIX",
    "LaunchAgents",
    "RunKey",
    "UserUnits",
    "login_entries",
]
