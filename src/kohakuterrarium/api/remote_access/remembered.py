"""The fixed address that was open, so that a restart opens it again."""

from pathlib import Path

from kohakuterrarium.mcp_server.records import read_json, write_json
from kohakuterrarium.utils.file.atomic import remove_file


class RememberedWay:
    """The id of one way, in a small file. Methods block for a moment."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def get(self) -> str | None:
        """The way that was open, or None."""
        try:
            way = read_json(self._path)["way"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return way if isinstance(way, str) else None

    def keep(self, way_id: str) -> None:
        """Remember an open way until somebody closes it."""
        if self.get() != way_id:
            write_json(self._path, {"way": way_id})

    def forget(self) -> None:
        """Nothing opens by itself any more."""
        remove_file(self._path)


__all__ = ["RememberedWay"]
