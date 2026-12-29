"""What the worker of one folder keeps of the host it was paired with."""

import json
import os
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.atomic import remove_file, write_json
from kohakuterrarium.utils.file.private import write_private_text
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.identity import Match, identity, match

FILE = "joined.json"
STATE_FILE = "joined-state.json"
# The pairings that ended here, whose keys show their hosts who comes back.
LEFT_FILE = "joined-before.json"
_MOST_LEFT = 4
# The states in which the worker looks for its host and does not reach it.
_AWAY = ("lost", "not_yet")

logger = get_logger(__name__)


@dataclass(frozen=True)
class Joined:
    """One pairing: ``id`` at the host, whose public key is ``host_key``; ``key`` is the
    private one of this machine, ``address`` where the host was reached last."""

    id: str
    address: str
    host: str
    host_key: str
    key: str = field(repr=False)


class JoinedFile:
    """The pairing in ``home``, and how its worker stands. Methods block for a moment."""

    def __init__(self, home: Path) -> None:
        self.home = Path(home)
        self._path = self.home / FILE
        self._state = self.home / STATE_FILE
        self._left = self.home / LEFT_FILE

    def read(self) -> Joined | None:
        """The pairing; None without one that makes sense."""
        try:
            return _joined(json.loads(self._path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("the pairing cannot be read", error=type(exc).__name__)
            return None

    def write(self, joined: Joined) -> None:
        """Keep a pairing in place of the one before."""
        self.home.mkdir(parents=True, exist_ok=True)
        write_private_text(self._path, json.dumps(asdict(joined), indent=2))
        self._keep_left(self._left_of_others(joined.host_key))
        if not self.state()["runs"]:
            remove_file(self._state)

    def move(self, address: str) -> None:
        """The same host is at another address now; the worker that runs goes there."""
        if (now := self.read()) is not None:
            write_private_text(
                self._path, json.dumps(asdict(replace(now, address=address)), indent=2)
            )

    def left(self) -> list[Joined]:
        """The pairings that ended here, the last one first."""
        try:
            kept = json.loads(self._left.read_text(encoding="utf-8"))
            return [_joined(one) for one in kept]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("former pairings cannot be read", error=type(exc).__name__)
            return []

    def forget(self) -> None:
        """No worker comes in with this pairing any more; it is one of those that
        :meth:`left` tells."""
        if (now := self.read()) is not None:
            self._keep_left([now, *self._left_of_others(now.host_key)][:_MOST_LEFT])
        remove_file(self._path)
        remove_file(self._state)

    def _left_of_others(self, host_key: str) -> list[Joined]:
        return [one for one in self.left() if one.host_key != host_key]

    def _keep_left(self, pairings: list[Joined]) -> None:
        if pairings:
            kept = json.dumps([asdict(one) for one in pairings], indent=2)
            write_private_text(self._left, kept)
        else:
            remove_file(self._left)

    def tell(self, state: str, why: str = "") -> None:
        """Note how the connection of the worker stands that this process runs."""
        pid, before, at = os.getpid(), self.state(), time.time()
        if state in _AWAY and before["state"] in _AWAY:
            at = before["at"]
        said = {"state": state, "why": why, "at": at}
        try:
            write_json(self._state, {**said, "pid": pid, "process": identity(pid)})
        except OSError as exc:
            logger.warning("the state of the worker is not noted", error=str(exc))

    def state(self) -> dict[str, Any]:
        """``state``, ``why`` and since when (``at``), as noted last, and whether that
        worker ``runs``."""
        try:
            said = json.loads(self._state.read_text(encoding="utf-8"))
            process = match(int(said["pid"]), str(said["process"] or ""), None)
        except (OSError, ValueError, KeyError, TypeError):
            return {"state": "", "why": "", "at": 0.0, "runs": False}
        shown = {name: said.get(name) for name in ("state", "why", "at")}
        return {**shown, "runs": process is Match.SAME}


def _joined(kept: dict[str, Any]) -> Joined:
    return Joined(**{name: str(kept[name]) for name in Joined.__annotations__})


__all__ = ["Joined", "JoinedFile"]
