"""What is stored of one Symbiont: who it is, its list and its timeline."""

import shutil
from dataclasses import asdict, dataclass, field, fields
from functools import cached_property
from pathlib import Path
from typing import Any
from urllib.parse import quote

from kohakuterrarium.studio.manage.record.paths import with_kept_paths
from kohakuterrarium.studio.manage.record.work import WorkList
from kohakuterrarium.studio.symbionts.saved import SYMBIONT_FILE, saved_symbionts
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.file.lock import FileLock


@dataclass
class SymbiontState:
    """What a restart must know."""

    joined: float = 0.0
    last_seen: float = 0.0
    # It gave its key back or was sent away; only its timeline is left.
    left: bool = False
    # The last entry of the timeline the user has looked at.
    read: int = 0
    # The last entry the Symbiont was given.
    heard: int = 0
    # In which rooms the user called it: :mod:`kohakuterrarium.studio.manage.record.calls`.
    called_into: list[dict[str, Any]] = field(default_factory=list)
    # It lives in no session of KT.
    session_path: str = ""
    follows: dict[str, str] = field(default_factory=dict)
    # What it was told of sessions on other machines; see ``ListenerState``.
    told_elsewhere: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass(frozen=True)
class SymbiontHearing:
    """How news is made for it: soon, every time, and no question is closed."""

    collect_seconds: float = 2
    calm_wakes_per_hour: int = 1_000_000
    longest_collect_seconds: float = 2
    quote_chars: int = 1500
    unanswered_minutes: float = 0


@dataclass
class Symbiont:
    """One outside agent; ``id`` is the id of its key."""

    id: str
    name: str
    state: SymbiontState = field(default_factory=SymbiontState)
    settings: SymbiontHearing = SymbiontHearing()


class SymbiontFolder:
    """Everything stored of one Symbiont (requires blocking)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = FileLock(path / "lock")
        self.timeline = EntryLog(path / "timeline.jsonl")

    @property
    def files(self) -> Path:
        """Where the copies of files lie: those it showed and those it was given."""
        return self.path / "shown"

    def address(self, relative: str) -> str:
        """Under what the page of the user gets the file ``relative`` of ``files``."""
        name = quote(self.path.name, safe="")
        return f"/api/symbionts/{name}/files/{quote(relative)}"

    @cached_property
    def work(self) -> WorkList:
        return WorkList(self.path / "work.json")

    def load(self) -> Symbiont | None:
        """The stored one; ``None`` when its file cannot be read."""
        saved = read_json(self.path / SYMBIONT_FILE)
        if not isinstance(saved, dict) or not saved.get("id"):
            return None
        state = with_kept_paths(saved.get("state"))
        known = {f.name for f in fields(SymbiontState)}
        return Symbiont(
            id=str(saved["id"]),
            name=str(saved.get("name") or saved["id"]),
            state=SymbiontState(**{k: v for k, v in state.items() if k in known}),
        )

    def save(self, symbiont: Symbiont) -> None:
        about = {
            "id": symbiont.id,
            "name": symbiont.name,
            "state": asdict(symbiont.state),
        }
        write_json(self.path / SYMBIONT_FILE, about)

    def delete(self) -> None:
        """Remove every file; the lock must have been released."""
        shutil.rmtree(self.path, ignore_errors=True)


def present_symbionts(root: Path) -> list[Path]:
    """Those of ``saved_symbionts`` that have a key, or whose file is unreadable."""
    return [
        path
        for path in saved_symbionts(root)
        if (one := SymbiontFolder(path).load()) is None or not one.state.left
    ]


__all__ = [
    "Symbiont",
    "SymbiontFolder",
    "present_symbionts",
]
