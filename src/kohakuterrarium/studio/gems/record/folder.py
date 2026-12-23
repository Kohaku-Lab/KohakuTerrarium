"""The files of one Gem, and the lock of the process that lets it live."""

import shutil
from pathlib import Path

from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.results import Results
from kohakuterrarium.studio.gems.saved import GEM_FILE
from kohakuterrarium.studio.manage.record.work import WorkList
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.file.lock import FileLock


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


__all__ = ["GemFolder"]
