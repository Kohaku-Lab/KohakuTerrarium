"""Pictures and files that a record carries itself, as files of its session."""

from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.files import as_session_files
from kohakuterrarium.llm.media.stored import was_deleted


class _Shelf:
    """The files of a session, where one that is there is not written again."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.path = store.path
        self.artifacts_dir = store.artifacts_dir

    def write_artifact(self, filename: str, data: bytes) -> Path:
        path = self.artifacts_dir / filename
        if (
            path.is_file()
            and path.stat().st_size == len(data)
            and not was_deleted(self.artifacts_dir, filename)
        ):
            return path
        return self._store.write_artifact(filename, data)


def bytes_as_files(record: dict, store: Any) -> dict:
    """``record`` with addresses for the bytes in its content (requires blocking).

    One of a session that is only read stays as it is.
    """
    if store.read_only:
        return record
    content = as_session_files(record.get("content"), _Shelf(store))
    return {**record, "content": content}


__all__ = ["bytes_as_files"]
