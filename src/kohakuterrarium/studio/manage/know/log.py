"""``kt_look`` at 'log': what KT itself wrote down, first of all what went wrong."""

import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from kohakuterrarium.studio.attach.log import end_of_log
from kohakuterrarium.studio.manage.know.guide import subjects
from kohakuterrarium.studio.manage.know.settings.entry import Here
from kohakuterrarium.utils.logging import LOG_NAME, log_dir
from kohakuterrarium.utils.secrets import hide_logins, mask_secrets

DAYS = 7
SHOWN, MOST = 15, 60
LINE = 300
# Of each file, and of how many: the newest ones.
_BYTES, _FILES = 1_000_000, 20
_DAY = 86400
_TROUBLE = frozenset({"warning", "error", "critical"})
_NOT_YOURS = "Only whoever runs this KT reads its log."
_ELSEWHERE = (
    "What a session did, and why it waits or failed, stands in the session and not here: "
    "kt_look at=SESSION."
)
_NUMBER = re.compile(r"\d+")


@dataclass
class _Note:
    """One line with those that belong to it, and how often it was written."""

    at: float
    level: str
    module: str
    text: str
    # The last line below it, which of an error in Python is the error itself.
    end: str = ""
    count: int = 1

    @property
    def kind(self) -> tuple[str, str, str]:
        """What notes that differ only in their numbers have in common."""
        return self.level, self.module, _NUMBER.sub("0", self.text)

    def line(self) -> str:
        when = datetime.fromtimestamp(self.at).strftime("%Y-%m-%d %H:%M")
        more = f" … {self.end}" if self.end else ""
        text = mask_secrets(hide_logins(" ".join((self.text + more).split())))[0]
        text = text if len(text) <= LINE else text[: LINE - 1] + "…"
        often = f" ({self.count} times)" if self.count > 1 else ""
        return f"[{when}] {self.level.upper()} {self.module}: {text}{often}"


def log(here: Here, search: str = "", last: int = 0) -> str:
    """The last warnings and errors, or the last lines that fit ``search``; blocks."""
    if not here.runs_host:
        return _NOT_YOURS
    words = subjects(search) if search else []
    notes = [
        note
        for path in _files()
        for note in _notes(path)
        if (_fits(note, words) if words else note.level in _TROUBLE)
    ]
    shown = _together(notes)[-min(last or SHOWN, MOST) :]
    what = f"Lines with {search!r}" if words else "Warnings and errors"
    if not shown:
        return f"{what}: none in the last {DAYS} days in {log_dir()}. {_ELSEWHERE}"
    head = f"{what} in the log of KT, the newest last, from {log_dir()}:"
    more = "" if words else "search=WORDS finds other lines. "
    return "\n".join([head, *(note.line() for note in shown), "", more + _ELSEWHERE])


def _files() -> list[Path]:
    """The log files that were written to lately, the newest first."""
    since, found = time.time() - DAYS * _DAY, []
    folder = log_dir()
    for path in folder.iterdir() if folder.is_dir() else ():
        if LOG_NAME.fullmatch(path.name) and (at := path.stat().st_mtime) >= since:
            found.append((at, path))
    return [path for _, path in sorted(found, reverse=True)[:_FILES]]


def _notes(path: Path) -> list[_Note]:
    notes: list[_Note] = []
    for at, line in end_of_log(path, _BYTES):
        if line["ts"]:
            notes.append(_Note(at, line["level"], line["module"], line["text"]))
        elif notes:
            notes[-1].end = line["text"].strip()
    return notes


def _fits(note: _Note, words: Iterable[str]) -> bool:
    said = f"{note.level} {note.module} {note.text} {note.end}".lower()
    return all(word in said for word in words)


def _together(notes: list[_Note]) -> list[_Note]:
    """In order of time; a note that came again stands once, where it came last."""
    kinds: dict[tuple[str, str, str], _Note] = {}
    for note in sorted(notes, key=lambda one: one.at):
        if before := kinds.pop(note.kind, None):
            note.count = before.count + 1
        kinds[note.kind] = note
    return list(kinds.values())


__all__ = ["log"]
