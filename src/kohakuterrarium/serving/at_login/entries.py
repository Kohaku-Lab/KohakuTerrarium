"""What the system starts at the login of this user, seen as named commands.

Windows keeps them as values of the user's ``Run`` key, macOS as files in
``~/Library/LaunchAgents``. Neither needs administrator rights.
"""

import plistlib
import re
import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # not Windows
    winreg = None

PREFIX = "com.kohaku.terrarium.worker."
# Below HKEY_CURRENT_USER.
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_SWITCHED_OFF = (
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
)
# Windows ignores a longer command in the Run key.
LONGEST_COMMAND = 260


class RunKey:
    """The ``Run`` key of the user in the registry of Windows."""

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

    def names(self) -> list[str]:
        """The entries of all workers of this user."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN) as key:
                count = winreg.QueryInfoKey(key)[1]
                found = [winreg.EnumValue(key, index)[0] for index in range(count)]
        except FileNotFoundError:
            return []
        return [name for name in found if name.startswith(PREFIX)]

    def switched_off(self, name: str) -> bool:
        """Whether the user switched the entry off among the startup apps of Windows."""
        state = self._value(_SWITCHED_OFF, name)
        return bool(state) and state[0] % 2 == 1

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

    def names(self) -> list[str]:
        """The entries of all workers of this user."""
        return [path.stem for path in self._file("x").parent.glob(f"{PREFIX}*.plist")]

    def switched_off(self, name: str) -> bool:
        return False


def login_entries() -> RunKey | LaunchAgents | None:
    """The entries of this system; None where a worker does not start at a login."""
    match sys.platform:
        case "win32":
            return RunKey()
        case "darwin":
            return LaunchAgents()
        case _:
            return None


__all__ = ["LONGEST_COMMAND", "PREFIX", "LaunchAgents", "RunKey", "login_entries"]
