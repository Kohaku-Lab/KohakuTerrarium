"""The files of one Gem, and the lock of the process that lets it live."""

import shutil
from pathlib import Path

from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.results import Results
from kohakuterrarium.studio.manage.record.log import EntryLog
from kohakuterrarium.studio.manage.record.work import WorkList
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.file.lock import FileLock

GEM_FILE = "gem.json"


def gems_folder(session_dir: Path) -> Path:
    """Where the Gems of the account are kept whose sessions are in ``session_dir``."""
    return Path(session_dir).parent / "gems"


def saved_gems(root: Path) -> list[Path]:
    """The folder of every Gem below ``root``, oldest name first."""
    if not root.is_dir():
        return []
    return sorted(path.parent for path in root.glob(f"*/{GEM_FILE}"))


class GemFolder:
    """Everything stored of one Gem (requires blocking)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = FileLock(path / "lock")
        self.work = WorkList(path / "work.json")
        self.results = Results(path / "results.json")
        self.diary = EntryLog(path / "diary.jsonl")
        self.news = EntryLog(path / "news.jsonl", keep=2000)

    def load(self) -> Gem | None:
        """The stored Gem; ``None`` when its file cannot be read."""
        saved = read_json(self.path / GEM_FILE)
        if not isinstance(saved, dict) or not saved.get("id"):
            return None
        return Gem.from_dict(saved)

    def save(self, gem: Gem) -> None:
        write_json(self.path / GEM_FILE, gem.to_dict())

    def delete(self) -> None:
        """Remove every file; the lock must have been released."""
        shutil.rmtree(self.path, ignore_errors=True)


__all__ = ["GemFolder", "gems_folder", "saved_gems"]
