"""What the worker of one folder keeps of the host it was paired with."""

import json
import os
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.atomic import read_all, remove_file, write_json
from kohakuterrarium.utils.file.private import write_private_text
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.identity import Match, identity, match

FILE = "joined.json"
STATE_FILE = "joined-state.json"
# The pairings before, whose keys show their hosts who comes back.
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
            return self._present()
        except OSError as exc:
            logger.warning("the pairing cannot be read", error=type(exc).__name__)
            return None

    def _present(self) -> Joined | None:
        """:meth:`read`, but raises ``OSError`` when it cannot be read."""
        try:
            return _joined(json.loads(read_all(self._path, encoding="utf-8")))
        except FileNotFoundError:
            return None
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning("the pairing makes no sense", error=type(exc).__name__)
            return None

    def write(self, joined: Joined) -> None:
        """Keep a pairing in place of the one before, which is one of :meth:`left` then:
        a host that did not know who came back gives the name back at the next time.

        Raises ``OSError`` when those that are kept cannot be read or written."""
        self.home.mkdir(parents=True, exist_ok=True)
        self._end_present(joined.id)
        write_private_text(self._path, json.dumps(asdict(joined), indent=2))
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
            return self._former()
        except OSError as exc:
            logger.warning("former pairings cannot be read", error=type(exc).__name__)
            return []

    def _former(self) -> list[Joined]:
        """:meth:`left`, but raises ``OSError`` when they cannot be read."""
        try:
            kept = json.loads(read_all(self._left, encoding="utf-8"))
            return [_joined(one) for one in kept]
        except FileNotFoundError:
            return []
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning("former pairings make no sense", error=type(exc).__name__)
            return []

    def forget(self) -> None:
        """No worker comes in with this pairing any more; it is one of those that
        :meth:`left` tells."""
        self._end_present()
        remove_file(self._path)
        remove_file(self._state)

    def _end_present(self, next_id: str = "") -> None:
        now = self._present()
        if now is None or now.id == next_id:
            return
        ended = [now, *(one for one in self._former() if one.id != now.id)]
        kept = [asdict(one) for one in ended[:_MOST_LEFT]]
        write_private_text(self._left, json.dumps(kept, indent=2))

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
            said = json.loads(read_all(self._state, encoding="utf-8"))
            process = match(int(said["pid"]), str(said["process"] or ""), None)
        except (OSError, ValueError, KeyError, TypeError):
            return {"state": "", "why": "", "at": 0.0, "runs": False}
        shown = {name: said.get(name) for name in ("state", "why", "at")}
        return {**shown, "runs": process is Match.SAME}


def _joined(kept: dict[str, Any]) -> Joined:
    return Joined(**{name: str(kept[name]) for name in Joined.__annotations__})


__all__ = ["Joined", "JoinedFile"]
