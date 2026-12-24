"""Find what the creature wants to open, as Finder and Spotlight would."""

import os
import re
import shlex
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

ADDRESS = re.compile(r"^[a-z][a-z0-9+.-]+:", re.IGNORECASE)
WEBSITE = re.compile(r"^https?:", re.IGNORECASE)
# Their name in small letters; KohakuTerrarium's own is used instead where it may be.
BROWSERS = frozenset(
    {"safari", "google chrome", "chromium", "microsoft edge", "brave browser"}
    | {"firefox", "arc", "vivaldi", "opera"}
)
FOLDERS = (
    *("/Applications", "/Applications/Utilities", "~/Applications"),
    *("/System/Applications", "/System/Applications/Utilities"),
    "/System/Library/CoreServices",
)
# What people call them, where macOS has another name for the app.
KNOWN_AS = {
    **{"chrome": "google chrome", "edge": "microsoft edge", "brave": "brave browser"},
    **{"vscode": "visual studio code", "vs code": "visual studio code"},
    **{"code": "visual studio code", "word": "microsoft word"},
    **{"excel": "microsoft excel", "powerpoint": "microsoft powerpoint"},
    **{"settings": "system settings", "activity monitor": "activity monitor"},
}


@dataclass(frozen=True)
class Found:
    """An ``app`` with ``things`` to open in it; ``app`` is empty where none is known,
    and then only the ``name`` is there."""

    name: str
    app: str = ""
    things: tuple[str, ...] = ()
    arguments: tuple[str, ...] = ()


def find(
    text: str,
    arguments: str,
    folder: Path,
    default_app: Callable[[str], str],
    folders: Sequence[str] = FOLDERS,
) -> Found | None:
    """What ``text`` names: an address, a path, or an app by its name.

    ``default_app`` gives the app the user opens an address or a path with.
    """
    text = text.strip().strip('"')
    if not text:
        return None
    path = folder / Path(text).expanduser()
    if path.exists() and ("/" in text or path.is_file()):
        return _of_path(path.resolve(), arguments, default_app)
    if app := _app(text, folders):
        things, switches = _parted(arguments, folder)
        return Found(app.stem, str(app), things, switches)
    if ADDRESS.match(text):
        return Found(text, default_app(text), (text,), _split(arguments))
    if path.is_dir():
        return _of_path(path.resolve(), arguments, default_app)
    return Found(text, arguments=_split(arguments)) if "/" not in text else None


def address_of(found: Found) -> str | None:
    """The website or page that a browser shall show, empty for none; ``None`` when no
    browser is meant, or one with switches of its own."""
    things = found.things
    if len(things) == 1 and WEBSITE.match(things[0]):
        return things[0] if not found.arguments else None
    if Path(found.app).stem.lower() not in BROWSERS or len(things) > 1:
        return None
    if not things and len(found.arguments) == 1 and "." in found.arguments[0]:
        site = found.arguments[0]
        return None if site.startswith("-") else f"https://{site}"
    if found.arguments:
        return None
    if not things:
        return ""
    return things[0] if ADDRESS.match(things[0]) else Path(things[0]).as_uri()


def _of_path(path: Path, arguments: str, default_app: Callable[[str], str]) -> Found:
    if path.suffix.lower() == ".app":
        things, switches = _parted(arguments, path.parent)
        return Found(path.stem, str(path), things, switches)
    there = f"{path}/" if path.is_dir() else str(path)
    return Found(path.name, default_app(there), (str(path),), _split(arguments))


def _app(name: str, folders: Sequence[str]) -> Path | None:
    """The app with this name, else the one with the shortest name that begins so."""
    wanted = name.lower().removesuffix(".app")
    wanted = KNOWN_AS.get(wanted, wanted)
    there = [
        app for one in folders for app in sorted(Path(one).expanduser().glob("*.app"))
    ]
    for app in there:
        if app.stem.lower() == wanted:
            return app
    near = [app for app in there if app.stem.lower().startswith(wanted)]
    return min(near, key=lambda app: len(app.stem), default=None)


def _parted(arguments: str, folder: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The files and addresses among the arguments of an app, and its switches."""
    things, switches = [], []
    for part in _split(arguments):
        path = folder / Path(part).expanduser()
        if not part.startswith("-") and not switches and path.exists():
            things.append(str(path.resolve()))
        elif not switches and WEBSITE.match(part):
            things.append(part)
        else:
            switches.append(part)
    return tuple(things), tuple(switches)


def _split(arguments: str) -> tuple[str, ...]:
    try:
        return tuple(shlex.split(arguments))
    except ValueError:
        return tuple(arguments.split())


def is_apples(app: str) -> bool:
    return app.startswith(f"{os.sep}System{os.sep}")
