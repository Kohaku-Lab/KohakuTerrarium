"""What is stored of one Symbiont: who it is, its list and its timeline."""

import shutil
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from kohakuterrarium.studio.manage.record.work import WorkList
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.file.lock import FileLock

FILE = "symbiont.json"


@dataclass
class SymbiontState:
    """What a restart must know."""

    joined: float = 0.0
    last_seen: float = 0.0
    # It gave its key back or was sent away; only its timeline is left.
    left: bool = False
    # The last entry of the timeline the user has looked at.
    read: int = 0
    # It lives in no session of KT.
    session_path: str = ""
    follows: dict[str, str] = field(default_factory=dict)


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


def symbionts_folder(session_dir: Path) -> Path:
    """Where those of the account are kept whose sessions are in ``session_dir``."""
    return Path(session_dir).parent / "symbionts"


def saved_symbionts(root: Path) -> list[Path]:
    """The folder of every Symbiont below ``root``."""
    if not root.is_dir():
        return []
    return sorted(path.parent for path in root.glob(f"*/{FILE}"))


def present_symbionts(root: Path) -> list[Path]:
    """Those of :func:`saved_symbionts` that have a key, or whose file is unreadable."""
    return [
        path
        for path in saved_symbionts(root)
        if (one := SymbiontFolder(path).load()) is None or not one.state.left
    ]


class SymbiontFolder:
    """Everything stored of one Symbiont (requires blocking)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = FileLock(path / "lock")
        self.work = WorkList(path / "work.json")
        self.timeline = EntryLog(path / "timeline.jsonl")

    def load(self) -> Symbiont | None:
        """The stored one; ``None`` when its file cannot be read."""
        saved = read_json(self.path / FILE)
        if not isinstance(saved, dict) or not saved.get("id"):
            return None
        state = saved.get("state") if isinstance(saved.get("state"), dict) else {}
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
        write_json(self.path / FILE, about)

    def delete(self) -> None:
        """Remove every file; the lock must have been released."""
        shutil.rmtree(self.path, ignore_errors=True)


__all__ = [
    "Symbiont",
    "SymbiontFolder",
    "saved_symbionts",
    "symbionts_folder",
]
