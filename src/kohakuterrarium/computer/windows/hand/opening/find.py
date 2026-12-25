"""Find what the creature wants to open, as the Start menu and Explorer would."""

import ctypes
import os
import re
import shutil
import subprocess
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

try:
    import winreg
except ImportError:
    winreg = None

LOOK_S = 15.0
ADDRESS = re.compile(r"^[a-z][a-z0-9+.-]+:(?!\\)", re.IGNORECASE)
QUOTED = re.compile(r'^"[^"]+"$')
WEBSITE = re.compile(r"^https?:", re.IGNORECASE)
# Chrome and those made from it, which keep their entrance shut on the user's profile.
BROWSERS = frozenset(
    {
        "chrome.exe",
        "msedge.exe",
        "brave.exe",
        "vivaldi.exe",
        "opera.exe",
        "chromium.exe",
    }
)
_PROGRAMS = (".exe", ".com")
_SCRIPTS = (".cmd", ".bat")
_APP_PATHS = r"Software\Microsoft\Windows\CurrentVersion\App Paths"
_MENU = r"Microsoft\Windows\Start Menu\Programs"
_ITS_PROGRAM, _LONGEST = 2, 2048
_UTF8 = "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
_TARGET = (
    "(New-Object -ComObject WScript.Shell).CreateShortcut($env:KT_SOUGHT).TargetPath"
)
# Programs of the Store are in the Start menu without a shortcut.
_APP = (
    "Get-StartApps | ? { $_.Name -like ('*' + $env:KT_SOUGHT + '*') } | "
    "Sort-Object { $_.Name.Length } | Select-Object -First 1 -ExpandProperty AppID"
)
APPS = "shell:AppsFolder\\"


@dataclass(frozen=True)
class Found:
    """``program`` with its ``arguments``; without a program Windows itself opens
    ``thing``: an address, a shortcut, or a file no program is known for."""

    thing: str
    program: Path | None = None
    arguments: str = ""

    # what the creature called it
    name: str = ""


def find(text: str, arguments: str, folder: Path) -> Found | None:
    """What ``text`` names: an address, a path, or a program by its name."""
    text = text.strip().strip('"')
    if ADDRESS.match(text):
        return Found(text, name=text)
    path = folder / os.path.expandvars(text)
    if path.exists():
        return _of_path(path, arguments, text)
    if program := _registered(text) or _on_path(text):
        return Found(text, program, arguments, program.stem)
    if link := _in_menu(text):
        target = _target(link)
        if target and target.suffix.lower() in _PROGRAMS:
            return Found(text, target, arguments, link.stem)
        return Found(str(link), name=link.stem)
    app = _asked(_APP, text)
    return Found(APPS + app, name=text) if app else None


def address_of(found: Found, folder: Path) -> str | None:
    """The website or file that a browser shall show, empty for none; ``None`` when no
    browser is meant, or one with switches of its own."""
    if found.program is None:
        return found.thing if WEBSITE.match(found.thing) else None
    if found.program.name.lower() not in BROWSERS:
        return None
    text = found.arguments.strip()
    if not text:
        return ""
    if QUOTED.match(text):
        text = text.strip('"')
    elif text.startswith(("-", "/")) or " -" in text:
        return None
    if ADDRESS.match(text):
        return text
    path = folder / os.path.expandvars(text)
    if path.exists():
        return path.resolve().as_uri()
    return None if " " in text else f"https://{text}"


def has_entrance(program: Path) -> bool:
    """Whether it is a browser underneath (Electron) that opens its entrance."""
    if program.name.lower() in BROWSERS:
        return False
    folder = program.parent
    try:
        near = [folder, *(one for one in folder.iterdir() if one.is_dir())]
    except OSError:
        return False
    return any(
        (one / "resources" / "app").is_dir() or (one / "resources/app.asar").is_file()
        for one in near
    ) and any((one / "chrome_100_percent.pak").is_file() for one in near)


def _of_path(path: Path, arguments: str, text: str) -> Found:
    if path.suffix.lower() in _PROGRAMS:
        return Found(str(path), path, arguments, path.stem)
    program = None if path.is_dir() else _program_for(path.suffix)
    # others may want more than the file to open it
    is_browser = program and program.name.lower() in BROWSERS
    if is_browser or program and has_entrance(program):
        arguments = f'"{path}" {arguments}'.strip()
        return Found(str(path), program, arguments, program.stem)
    return Found(str(path), name=text)


def _registered(name: str) -> Path | None:
    """A program that told Windows its name, as most installers do."""
    if winreg is None or "\\" in name:
        return None
    key = f"{_APP_PATHS}\\{name if name.lower().endswith('.exe') else name + '.exe'}"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            said = os.path.expandvars(winreg.QueryValue(root, key)).strip('"')
        except OSError:
            continue
        if Path(said).is_file():
            return Path(said)
    return None


def _on_path(name: str) -> Path | None:
    said = shutil.which(name)
    if not said:
        return None
    path = Path(said)
    if path.suffix.lower() not in _SCRIPTS:
        return path
    # such as ``bin\\code.cmd`` below the folder with ``Code.exe``
    beside = path.parent.parent / f"{path.stem}.exe"
    return beside if beside.is_file() else None


def _in_menu(name: str) -> Path | None:
    """The shortcut in the Start menu with this name, else the shortest that has it."""
    folders = [os.environ.get(each) for each in ("APPDATA", "PROGRAMDATA")]
    links = [
        link
        for folder in folders
        if folder
        for link in (Path(folder) / _MENU).rglob("*.lnk")
        if name.lower() in link.stem.lower()
    ]
    return min(links, key=lambda link: len(link.stem), default=None)


def _target(link: Path) -> Path | None:
    """The program behind a shortcut."""
    said = _asked(_TARGET, str(link))
    return Path(said) if said and Path(said).is_file() else None


def _asked(script: str, sought: str) -> str:
    """What a script answers about ``sought``; empty when it fails."""
    try:
        return (
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive"]
                + ["-Command", _UTF8 + script],
                env={**os.environ, "KT_SOUGHT": sought},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=LOOK_S,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            .stdout.decode("utf-8", "replace")
            .strip()
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _program_for(ending: str) -> Path | None:
    """The program the user opens such files with."""
    if not ending:
        return None
    ask = ctypes.WinDLL("shlwapi").AssocQueryStringW
    ask.argtypes = [
        *(wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR),
        *(wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)),
    ]
    said, size = ctypes.create_unicode_buffer(_LONGEST), wintypes.DWORD(_LONGEST)
    if ask(0, _ITS_PROGRAM, ending, None, said, ctypes.byref(size)):
        return None
    return Path(said.value) if Path(said.value).is_file() else None
