"""What kept notes said before they were changed or deleted (every call is blocking)."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.memory.kept.form import hashed_file
from kohakuterrarium.core.memory.model import KEPT, NoteChange
from kohakuterrarium.utils.file.atomic import read_all, write_atomic
from kohakuterrarium.utils.file.look import state_of
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.secrets import find_secret

logger = get_logger(__name__)

FOLDER_NAME = ".earlier"
SUFFIX = ".jsonl"
MAX_TEXTS = 20
MAX_NOTES = 200
MAX_BYTES = 2_000_000  # of the texts of one note; the last one stays in any case


@dataclass(frozen=True, slots=True)
class Past:
    """The former texts of one note, the oldest first, and what ended the last one."""

    texts: tuple[NoteChange, ...]
    ended_by: str
    ended: float


class EarlierTexts:
    """The last texts of each note, one file per note in a hidden folder.

    A text that may hold a key is not kept here once its note no longer says it.
    """

    def __init__(self, folder: Path) -> None:
        self._path = folder / FOLDER_NAME
        # Path -> (time, size, name, past) as last read.
        self._read: dict[Path, tuple[tuple, str, Past]] = {}

    def add(self, note: NoteChange, change: NoteChange) -> None:
        """Keep what ``note`` said before ``change`` took its place."""
        if note.text == change.text or find_secret(note.text or ""):
            return
        path = self._path / Path(hashed_file(note.name)).with_suffix(SUFFIX)
        row = {
            "name": note.name, "text": note.text, "by": note.by, "at": note.at,
            "id": note.id, "ended_by": change.by, "ended": change.at,
        }  # fmt: skip
        try:
            self._path.mkdir(exist_ok=True)
            lines = read_all(path).splitlines() if path.exists() else []
            new = json.dumps(row, ensure_ascii=False).encode("utf-8", "replace")
            lines = [*lines[1 - MAX_TEXTS :], new]
            while len(lines) > 1 and sum(map(len, lines)) > MAX_BYTES:
                del lines[0]
            write_atomic(path, b"\n".join([*lines, b""]))
            self._drop_oldest()
        except OSError as e:  # the change itself must not fail for it
            logger.warning("Earlier text not kept", note=note.name, error=str(e))

    def _drop_oldest(self) -> None:
        paths = list(self._path.glob(f"*{SUFFIX}"))
        if len(paths) > MAX_NOTES:
            paths.sort(key=lambda path: path.stat().st_mtime)
            for path in paths[:-MAX_NOTES]:
                path.unlink(missing_ok=True)

    def all(self) -> dict[str, Past]:
        """The former texts by the name of the note."""
        found: dict[Path, tuple[tuple, str, Past]] = {}
        for path in self._path.glob(f"*{SUFFIX}"):
            try:
                stat = path.stat()
                known = self._read.get(path)
                if known is None or known[0] != state_of(stat):
                    known = (state_of(stat), *_parsed(path))
                found[path] = known
            except (OSError, ValueError, KeyError, TypeError) as e:
                logger.debug("Earlier texts not read", path=str(path), error=str(e))
        self._read = found
        return {name: past for _, name, past in found.values()}


def _parsed(path: Path) -> tuple[str, Past]:
    lines = read_all(path, encoding="utf-8").splitlines()
    rows: list[dict[str, Any]] = [json.loads(line) for line in lines]
    if not rows:
        raise ValueError("empty")
    texts = tuple(
        NoteChange(
            name=str(row["name"]), text=str(row["text"]), by=str(row["by"]),
            where=KEPT, at=float(row["at"]), id=str(row["id"]),
        )
        for row in rows
    )  # fmt: skip
    last = rows[-1]
    return texts[-1].name, Past(texts, str(last["ended_by"]), float(last["ended"]))
