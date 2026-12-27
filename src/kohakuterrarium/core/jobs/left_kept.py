"""On disk: what ended commands left running, for a KT that starts after this one."""

import json
import os
import platform
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.atomic import read_json
from kohakuterrarium.utils.file.private import write_private_text
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.identity import identity, match
from kohakuterrarium.utils.process.left import LeftEarlier, Traces

logger = get_logger(__name__)

_FOLDER = ".kt-still-running"


@dataclass(frozen=True)
class Kept:
    """One record of a KT that has ended; ``about`` is what it told of the command."""

    about: dict[str, Any]
    programs: LeftEarlier


class LeftOnDisk:
    """The records in the session folder ``sessions``; every call is blocking."""

    def __init__(self, sessions: str | Path) -> None:
        self._folder = Path(sessions) / _FOLDER

    def keep(self, about: dict[str, Any], traces: Traces) -> None:
        """Write down what a command left while this process runs."""
        record = {
            "about": about,
            "computer": platform.node(),
            "kt": [os.getpid(), identity(os.getpid())],
            "processes": list(traces.processes.items()),
            "mark": traces.mark,
        }
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            write_private_text(self._path(about["id"]), json.dumps(record, indent=2))
        except OSError as exc:
            logger.warning("left programs not written down", error=str(exc))

    def forget(self, left_id: str) -> None:
        with suppress(OSError):
            self._path(left_id).unlink(missing_ok=True)

    def earlier(self) -> list[Kept]:
        """What a KT that has ended left on this computer and still runs.

        A record of which nothing runs any more is removed by the computer that wrote
        it. This KT itself, started by such a command, is not among them.
        """
        found = []
        for path in sorted(self._folder.glob("*.json")):
            record = read_json(path)
            try:
                pid, who = record["kt"]
                if not match(pid, who, None).ended:
                    continue
                about = dict(record["about"])
                traces = Traces(dict(record["processes"]), str(record["mark"]))
                programs = LeftEarlier(traces)
            except (KeyError, TypeError, ValueError):
                logger.debug("a record of left programs is unread", path=str(path))
                continue
            if programs.runs():
                found.append(Kept(about, programs))
            elif record.get("computer") == platform.node():
                self.forget(path.stem)
        return found

    def _path(self, left_id: str) -> Path:
        return self._folder / f"{left_id}.json"


__all__ = ["Kept", "LeftOnDisk"]
