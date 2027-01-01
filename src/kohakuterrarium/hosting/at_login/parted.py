"""That the user disconnected the worker of a folder at its host, kept in that folder."""

import json
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.atomic import read_all, write_atomic

FILE = "disconnected.json"


class Parted:
    """The note in ``home``: there while the worker stays off, until it joins again."""

    def __init__(self, home: Path) -> None:
        self.path = Path(home) / FILE

    def read(self) -> dict[str, Any]:
        """``name``, ``host``, ``at`` and ``again``; empty while the worker is not disconnected."""
        try:
            said = json.loads(read_all(self.path, encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return said if isinstance(said, dict) else {}

    def note(self, name: str, host: str) -> None:
        """The host ``host`` said that its user disconnected this worker ``name``."""
        said = {"name": name, "host": host, "at": time.time(), "again": False}
        self._write(said)

    def ask_back(self) -> bool:
        """Have the worker join again, also one that runs now; False when it is not
        disconnected."""
        if not (said := self.read()):
            return False
        self._write({**said, "again": True})
        return True

    def wants_back(self) -> bool:
        """Whether the user of this computer wants the worker to join again."""
        return self.read().get("again") is True

    def forget(self) -> None:
        """The worker is connected."""
        self.path.unlink(missing_ok=True)

    def _write(self, said: dict[str, Any]) -> None:
        # root may write it for a worker that runs as another user, who has to read it
        data = json.dumps(said, ensure_ascii=False).encode("utf-8")
        write_atomic(self.path, data, keep_access=True)


__all__ = ["Parted"]
