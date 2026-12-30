"""The note of a worker that waits for its host at a socket file of its own folder."""

import json
from contextlib import suppress
from pathlib import Path
from typing import Any

NOTE = "meeting.json"
# In the folder of the worker: somebody wants the one on another computer to end.
END = "meeting-end"
# How often the worker renews its note while it is alive.
ALIVE_SECONDS = 20.0


def read_note(home: Path) -> dict[str, Any]:
    """``socket``, ``host``, ``pid``, ``process``, ``since`` and the version of its
    ``laboratory``, of the worker in ``home``; empty without one (blocking)."""
    with suppress(OSError, ValueError):
        found = json.loads((Path(home) / NOTE).read_text(encoding="utf-8"))
        if isinstance(found, dict):
            return found
    return {}


__all__ = ["ALIVE_SECONDS", "END", "NOTE", "read_note"]
