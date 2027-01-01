"""A small list on disk of which file belongs to which session."""

import json
from pathlib import Path

from kohakuterrarium.utils.file.atomic import read_all, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class PathList:
    """Session ids and their files, written to ``target`` at every change.

    Files that no longer exist are left out when the list is read, but for those whose
    whole folder is away. Without a ``target`` it lives in memory only.
    """

    def __init__(self, target: Path | None) -> None:
        self._target = target
        # A list that could not be read is not written over.
        self._unread = False
        self._paths = self._load()

    def __contains__(self, session_id: str) -> bool:
        return session_id in self._paths

    def get(self, session_id: str) -> Path | None:
        """The file of ``session_id``, if it is listed."""
        return self._paths.get(session_id)

    def items(self) -> list[tuple[str, Path]]:
        """Every session id with its file."""
        return list(self._paths.items())

    def add(self, session_id: str, path: str | Path) -> None:
        """List ``path`` as the file of ``session_id``."""
        path = Path(path).absolute()
        if self._paths.get(session_id) != path:
            self._paths[session_id] = path
            self._write()

    def remove(self, session_id: str) -> None:
        """Take ``session_id`` off the list, if it is there."""
        if self._paths.pop(session_id, None) is not None:
            self._write()

    def _load(self) -> dict[str, Path]:
        self._unread = False
        if self._target is None:
            return {}
        try:
            raw = json.loads(read_all(self._target, encoding="utf-8"))
            paths = {str(sid): Path(path) for sid, path in raw.items()}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            self._unread = isinstance(exc, OSError)
            logger.warning("session list %s unread", self._target, exc_info=True)
            return {}
        return {
            sid: path
            for sid, path in paths.items()
            if path.exists() or not path.parent.exists()
        }

    def _write(self) -> None:
        if self._target is None:
            return
        if self._unread:
            self._paths = {**self._load(), **self._paths}
            if self._unread:
                return
        try:
            write_json(
                self._target, {sid: str(path) for sid, path in self._paths.items()}
            )
        except OSError:
            logger.warning("session list %s unwritten", self._target, exc_info=True)


__all__ = ["PathList"]
