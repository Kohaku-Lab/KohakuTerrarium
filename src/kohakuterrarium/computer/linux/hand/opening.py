"""The step ``open``: a program by name, a file or an address, and its window."""

import configparser
import mimetypes
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.linux.hand.hands import HandError

WINDOW_S = 20.0
ASK_EVERY_S = 0.1
# A program that ends without a window has mostly told one that runs already.
TAKEN_OVER_S = 5.0
SAID_BYTES = 2000
ASKED_S = 5.0
SHOWN_NAMES = 12
# Where Debian keeps games, and where programs of one user are.
MORE_FOLDERS = ("/usr/local/games", "/usr/games", "~/.local/bin")
ADDRESS = re.compile(r"(?:[a-z][a-z0-9+.-]*://|mailto:|www\.)", re.I)
ENTRY = "Desktop Entry"
# The places in a command where a launcher puts files, an icon or a name.
_CODE = re.compile(r"%[a-zA-Z]")
_STARTS = (b"\x7fELF", b"#!")
NOT_FOUND = (
    "there is no program, file or address {text!r} here; what is not installed yet can "
    "be installed with a `run` step"
)
NO_WINDOW = "it runs, but no new window came within {seconds:g} s"
NO_NEW_WINDOW = "it ended without a window of its own; one that is open may have it now"


@dataclass(frozen=True)
class Entry:
    """One program of the menu: its names and how it is started."""

    names: tuple[str, ...]
    command: tuple[str, ...]
    file: str = ""
    kinds: frozenset[str] = frozenset()


def look_in_more_folders() -> None:
    """Find programs also where a service does not look."""
    known = os.environ.get("PATH", os.defpath).split(os.pathsep)
    more = (os.path.expanduser(folder) for folder in MORE_FOLDERS)
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys([*known, *more]))


def open_thing(
    step: dict[str, Any],
    titled: Callable[[], dict[str, str]],
    stop: threading.Event,
) -> dict[str, Any]:
    """Open what ``step`` names and wait for a window; ``text`` says what came of it.

    ``titled`` tells the windows that have a title. What was opened stays open.
    """
    command = command_of(step["text"], step.get("arguments", ""))
    seconds = step.get("timeout", WINDOW_S)
    known = titled()
    # a file, as the program goes on when nobody reads from a pipe any more
    with tempfile.TemporaryFile() as out:
        try:
            child = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                cwd=Path.home(),
                start_new_session=True,
            )
        except OSError as exc:
            raise HandError(f"{step['text']!r} did not start: {exc}") from None
        until, ended = time.monotonic() + seconds, False
        while time.monotonic() < until and not stop.is_set():
            now = titled()
            if now.keys() - known.keys():
                return {"text": f"{step['text']} is open"}
            others = [title for window, title in now.items() if known[window] != title]
            if ended and others:
                return {"text": f"{step['text']} is open in the window {others[0]}"}
            if not ended and (code := child.poll()) is not None:
                if code:
                    raise HandError(
                        f"{step['text']!r} ended with code {code}\n{_said(out)}".strip()
                    )
                ended, until = True, min(until, time.monotonic() + TAKEN_OVER_S)
            time.sleep(ASK_EVERY_S)
        note = NO_NEW_WINDOW if ended else NO_WINDOW.format(seconds=seconds)
        return {"text": f"{note}\n{_said(out)}".strip()}


def command_of(text: str, arguments: str = "") -> list[str]:
    """What starts ``text``; raises ``HandError`` where nothing is called so."""
    more = shlex.split(arguments)
    if ADDRESS.match(text):
        return ["xdg-open", text, *more]
    path = Path.home() / Path(text).expanduser()
    if path.is_file() and _is_program(path):
        return [str(path), *more]
    if path.exists():
        opener = _opener_of(path)
        return (
            [*opener.command, str(path), *more] if opener else ["xdg-open", str(path)]
        )
    if program := shutil.which(text):
        return [program, *more]
    entries = menu()
    if found := _called(entries, text):
        return [*found.command, *more]
    names = ", ".join(sorted({entry.names[0] for entry in entries})[:SHOWN_NAMES])
    raise HandError(
        NOT_FOUND.format(text=text) + (f". The menu has {names}" if names else "")
    )


def menu() -> list[Entry]:
    """The programs a menu of this desktop would show."""
    share = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    home = os.environ.get("XDG_DATA_HOME") or "~/.local/share"
    found: dict[str, Entry | None] = {}
    for folder in [home, *share.split(":")]:
        folder = Path(folder).expanduser() / "applications"
        for file in sorted(folder.rglob("*.desktop")):
            if file.name not in found:
                found[file.name] = _entry(file)
    return [entry for entry in found.values() if entry is not None]


def _opener_of(path: Path) -> Entry | None:
    """The program for a file or folder: the one that is set for its kind, or else
    any that says it can."""
    kind = "inode/directory" if path.is_dir() else mimetypes.guess_type(path.name)[0]
    able = [entry for entry in menu() if kind in entry.kinds]
    if not able:
        return None
    try:
        asked = ["xdg-mime", "query", "default", str(kind)]
        said = subprocess.run(asked, capture_output=True, text=True, timeout=ASKED_S)
        chosen = said.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        chosen = ""
    return next((entry for entry in able if entry.file == chosen), able[0])


def _entry(file: Path) -> Entry | None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        parser.read_string(file.read_text("utf-8", "replace"))
        said = parser[ENTRY]
        command = shlex.split(said["Exec"])
    except (OSError, KeyError, ValueError, configparser.Error):
        return None
    if said.get("NoDisplay", "").lower() == "true":
        return None
    command = [
        _CODE.sub("", word).replace("%%", "%")
        for word in command
        if not _CODE.fullmatch(word)
    ]
    if said.get("Terminal", "").lower() == "true":
        command = ["xterm", "-e", *command]
    if not (name := said.get("Name")) or not command:
        return None
    names = [value for key, value in said.items() if key.startswith("Name[")]
    kinds = frozenset(filter(None, said.get("MimeType", "").split(";")))
    return Entry((name, *names, file.stem), tuple(command), file.name, kinds)


def _called(entries: list[Entry], text: str) -> Entry | None:
    """The entry called ``text``, or the only one whose name has it as a part."""
    wanted = text.strip().lower()
    for entry in entries:
        if wanted in (name.lower() for name in entry.names):
            return entry
    parts = [e for e in entries if any(wanted in name.lower() for name in e.names)]
    return parts[0] if len(parts) == 1 else None


def _is_program(path: Path) -> bool:
    """Whether it can be run; in a folder of Windows every file is marked so."""
    if not os.access(path, os.X_OK):
        return False
    try:
        with path.open("rb") as file:
            return file.read(4).startswith(_STARTS)
    except OSError:
        return False


def _said(out) -> str:
    """The end of what the program wrote."""
    size = out.seek(0, os.SEEK_END)
    out.seek(max(0, size - SAID_BYTES))
    return out.read().decode("utf-8", "replace").strip()
