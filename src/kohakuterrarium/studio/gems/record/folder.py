"""The files of one Gem, and the lock of the process that lets it live."""

import shutil
from functools import cached_property
from pathlib import Path

from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.results import Results
from kohakuterrarium.studio.gems.saved import GEM_FILE
from kohakuterrarium.studio.manage.record.paths import with_kept_paths
from kohakuterrarium.studio.manage.record.work import WorkList
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.file.entry_log import EntryLog
from kohakuterrarium.utils.file.lock import FileLock


def load_gem(folder: Path) -> Gem | None:
    """The Gem stored in ``folder``, without its diary and news; ``None`` when unreadable."""
    saved = read_json(folder / GEM_FILE)
    if not isinstance(saved, dict) or not saved.get("id"):
        return None
    return Gem.from_dict({**saved, "state": with_kept_paths(saved.get("state"))})


class GemFolder:
    """Everything stored of one Gem (requires blocking)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = FileLock(path / "lock")
        self.diary = EntryLog(path / "diary.jsonl")
        self.news = EntryLog(path / "news.jsonl", keep=2000)

    @cached_property
    def work(self) -> WorkList:
        return WorkList(self.path / "work.json")

    @cached_property
    def results(self) -> Results:
        return Results(self.path / "results.json")

    def load(self) -> Gem | None:
        """The stored Gem; ``None`` when its file cannot be read."""
        return load_gem(self.path)

    def save(self, gem: Gem) -> None:
        write_json(self.path / GEM_FILE, gem.to_dict())

    @property
    def home(self) -> Path:
        """The working folder of a Gem whose user named no other."""
        return self.path / "home"

    @property
    def changes(self) -> Path:
        """Where it works on ideas of its own, away from the files of the user."""
        return self.path / "changes"

    def delete(self) -> None:
        """Remove every file but its ``changes``; the lock must have been released."""
        if not (self.changes.is_dir() and any(self.changes.iterdir())):
            shutil.rmtree(self.path, ignore_errors=True)
            return
        for one in self.path.iterdir():
            if one == self.changes:
                continue
            if one.is_dir():
                shutil.rmtree(one, ignore_errors=True)
            else:
                one.unlink(missing_ok=True)


__all__ = ["GemFolder", "load_gem"]
