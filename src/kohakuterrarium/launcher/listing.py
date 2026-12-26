"""The terminal install in the list of apps of Windows, for one that came with the setup
program. winget reads there which version is installed.
"""

from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.paths import terminal_dir

try:
    import winreg
except ImportError:  # not Windows
    winreg = None

# Below HKEY_CURRENT_USER; the last part is the ProductCode in packaging/winget.
KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\KohakuTerrarium-terminal"
# In ``runtime/terminal/``, put there by packaging/terminal/setup.nsi.
UNINSTALLER = "uninstall.exe"


def list_version(version: str) -> None:
    """Say in the list which ``version`` is installed; nothing for other installs."""
    uninstaller = terminal_dir() / UNINSTALLER
    if winreg is None or not uninstaller.is_file():
        return
    values = {
        "DisplayName": "KohakuTerrarium for the terminal",
        "DisplayVersion": version,
        "DisplayIcon": str(uninstaller),
        "Publisher": "Kohaku-Lab",
        "URLInfoAbout": "https://terrarium.kohaku-lab.org",
        "InstallLocation": str(terminal_dir()),
        "UninstallString": f'"{uninstaller}"',
        "QuietUninstallString": f'"{uninstaller}" /S',
    }
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            for name, value in values.items():
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
            for name in ("NoModify", "NoRepair"):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 1)
    except OSError as e:
        get_logger().warning("listing: %s is not in the list of apps: %s", version, e)


def unlist() -> None:
    """Take the terminal install out of the list."""
    if winreg is None:
        return
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
    except FileNotFoundError:
        pass


__all__ = ["KEY", "UNINSTALLER", "list_version", "unlist"]
