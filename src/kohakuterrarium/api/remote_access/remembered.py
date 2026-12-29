"""The ways that were opened, so that a restart opens them again."""

from pathlib import Path

from kohakuterrarium.hosting.records import read_json, write_json
from kohakuterrarium.utils.file.atomic import remove_file


class RememberedWays:
    """Ids of ways in a small file, the one opened last at the end.

    ``way`` in the file is that last one, for a KT that opens one way only. Methods
    block for a moment.
    """

    def __init__(self, path: Path) -> None:
        self._path = path

    def all(self) -> list[str]:
        """The ways that were opened and not closed."""
        try:
            content = read_json(self._path)
            last, ways = content["way"], content.get("ways")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return []
        if not isinstance(last, str):
            return []
        # A KT that knows one way only wrote its own beside those of before.
        if not isinstance(ways, list) or last not in ways:
            return [last]
        return [way for way in dict.fromkeys(ways) if isinstance(way, str)]

    def keep(self, way_id: str) -> None:
        """Remember an open way until somebody closes it."""
        ways = self.all()
        if way_id not in ways:
            self._write([*ways, way_id])

    def forget(self, way_id: str | None = None) -> None:
        """A way, or every one, does not open by itself any more."""
        ways = self.all()
        left = [way for way in ways if way_id is not None and way != way_id]
        if left != ways or not ways:
            self._write(left)

    def _write(self, ways: list[str]) -> None:
        if ways:
            write_json(self._path, {"way": ways[-1], "ways": ways})
        else:
            remove_file(self._path)


__all__ = ["RememberedWays"]
