"""A folder of kept notes on disk (every call here is blocking)."""

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.core.memory.kept.earlier import EarlierTexts, Past
from kohakuterrarium.core.memory.kept.form import (
    SUFFIX,
    from_file,
    hashed_file,
    plain_file,
    to_file,
)
from kohakuterrarium.core.memory.model import NoteChange
from kohakuterrarium.core.memory.shared import Make
from kohakuterrarium.utils.file.atomic import read_all, remove_file, write_atomic
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.look import state_of
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

LOCK_NAME = ".lock"
ABOUT_NAME = "folder.txt"
# Seconds a change waits for the change of another session.
PATIENCE = 10.0
MAX_FILES = 1000
MAX_BYTES = 1_000_000


class KeptFolder:
    """The notes in one folder; a file that is no readable note is left alone.

    ``about`` is written beside the first note, for people who open the folder.
    """

    def __init__(self, path: Path, about: str = "") -> None:
        self.path = path
        self._about = about
        # Path -> (state of the file, note or None) as last read.
        self._read: dict[Path, tuple[tuple, NoteChange | None]] = {}
        self._earlier = EarlierTexts(path)

    def earlier(self) -> dict[str, Past]:
        """What the notes said before, by name; deleted ones are there too."""
        return self._earlier.all()

    def notes(self) -> dict[str, NoteChange]:
        """The notes by name, the oldest first."""
        return {n.name: n for n in sorted(self._files().values(), key=lambda n: n.at)}

    def unread(self) -> list[str]:
        """The files that were no readable note when the folder was read last."""
        bad = [path for path, (_, note) in self._read.items() if note is None]
        return [path.relative_to(self.path).as_posix() for path in bad]

    def change(self, name: str, make: Make) -> NoteChange | None:
        """Replace the note ``name`` by what ``make`` gives for it as it is now.

        No other session changes the folder in between. ``make`` may raise to
        leave everything as it is; None for nothing to do, a note without text
        for a deletion. Returns the note ``make`` gave.
        """
        with self._locked():
            path, now = self._find(name)
            new = make(now)
            if new is None:
                return None
            if new.text is None:
                if path is not None and now is not None:
                    self._earlier.add(now, new)
                    remove_file(path)
                return new
            path = path or self._free_path(name)
            data = to_file(new, path)
            if len(data) > MAX_BYTES:
                raise ValueError(
                    f"Not saved: a kept note has at most {MAX_BYTES:,} bytes. Keep the "
                    "text in a file and note where it is"
                )
            if now is not None:
                self._earlier.add(now, new)
            write_atomic(path, data)
            return new

    def _find(self, name: str) -> tuple[Path | None, NoteChange | None]:
        self._read.clear()
        same = [found for found in self._files().items() if found[1].name == name]
        return max(same, key=lambda found: found[1].at, default=(None, None))

    def _free_path(self, name: str) -> Path:
        """Where a new note goes; never the file of something else."""
        plain = plain_file(name)
        if plain and not os.path.lexists(self.path / plain):
            return self.path / plain
        path = self.path / hashed_file(name)
        if os.path.lexists(path):
            raise ValueError(f"The file of note '{name}' cannot be read: {path}")
        return path

    @contextmanager
    def _locked(self) -> Iterator[None]:
        self.path.mkdir(parents=True, exist_ok=True)
        about = self.path / ABOUT_NAME
        if self._about and not about.exists():
            about.write_text(self._about + "\n", encoding="utf-8")
        lock = FileLock(self.path / LOCK_NAME)
        end = time.monotonic() + PATIENCE
        while True:
            try:
                lock.acquire()
                break
            except FileLockBusy:
                if time.monotonic() > end:
                    raise ValueError(
                        "Not saved: another session has been writing for "
                        f"{PATIENCE:.0f} seconds. Try again"
                    ) from None
                time.sleep(0.02)
        try:
            yield
        finally:
            lock.release()

    def _files(self) -> dict[Path, NoteChange]:
        """Every file that is a note, read again only when it changed."""
        found: dict[Path, tuple[tuple, NoteChange | None]] = {}
        for path in self._paths():
            try:
                stat = path.stat()
                known = self._read.get(path)
                if known is None or known[0] != state_of(stat):
                    known = (state_of(stat), self._note(path, stat))
                found[path] = known
            except OSError:  # deleted since it was listed
                continue
        self._read = found
        return {path: note for path, (_, note) in found.items() if note is not None}

    def _note(self, path: Path, stat: os.stat_result) -> NoteChange | None:
        label = path.relative_to(self.path).as_posix().removesuffix(SUFFIX)
        try:
            if stat.st_size > MAX_BYTES:
                raise ValueError(f"larger than {MAX_BYTES} bytes")
            return from_file(read_all(path), path, label, stat.st_mtime)
        except ValueError as e:
            logger.warning("Kept note not read", path=str(path), error=str(e))
            return None

    def _paths(self) -> list[Path]:
        """The files of notes, without hidden ones and without following links."""
        paths: list[Path] = []
        for folder, folders, files in os.walk(self.path):
            folders[:] = sorted(
                name
                for name in folders
                if not name.startswith(".") and not _is_link(Path(folder, name))
            )
            for name in sorted(files):
                path = Path(folder, name)
                if name.startswith(".") or path.suffix != SUFFIX or path.is_symlink():
                    continue
                if len(paths) == MAX_FILES:
                    logger.warning("More kept notes than are read", path=str(self.path))
                    return paths
                paths.append(path)
        return paths


def _is_link(path: Path) -> bool:
    return path.is_symlink() or real_path(path) != real_path(path.parent) / path.name
