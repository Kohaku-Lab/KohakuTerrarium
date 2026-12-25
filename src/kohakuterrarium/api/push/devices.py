"""The devices that get notifications while no page of KT is open on them."""

import hashlib
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.api.remote_access.shared_file import SharedFile
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Of one account; the one that was renewed longest ago makes room.
MOST_DEVICES = 50


@dataclass(frozen=True)
class PushDevice:
    """One browser: where its push service takes messages, and for whom it reads them.

    ``key`` is the public key of KT it subscribed with, ``proof`` what let it in, ``words``
    the texts of notifications in its language. ``since`` is when it was switched on.
    """

    id: str
    name: str
    endpoint: str
    p256dh: str
    auth: str
    key: str
    user: int | None
    proof: dict[str, str]
    words: dict[str, str]
    wants: dict[str, bool]
    since: float
    renewed: float
    # Why the last message did not arrive; empty when it did.
    trouble: str = ""
    # The server that let it in, by its ``SERVER_KEY``.
    server: str = ""
    # Switched off by its user: kept so that its page does not switch it on again by itself.
    off: bool = False


def device_id(endpoint: str) -> str:
    """The same for a browser as long as it keeps its subscription."""
    return hashlib.sha256(endpoint.encode()).hexdigest()[:16]


class PushDevices:
    """The file with all of them. Methods read and write it and block."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self._file = SharedFile(path)
        self._clock = clock
        self._devices: dict[str, PushDevice] = {}

    def all(self) -> list[PushDevice]:
        self._load()
        return list(self._devices.values())

    def of(self, user: int | None) -> list[PushDevice]:
        """Those of an account, or of a KT without accounts, the first one first."""
        mine = [one for one in self.all() if one.user == user and not one.off]
        return sorted(mine, key=lambda device: device.since)

    def off(self, user: int | None) -> list[str]:
        """The ids of those of an account that were switched off."""
        return [one.id for one in self.all() if one.user == user and one.off]

    def get(self, id: str) -> PushDevice | None:
        """One that is switched on."""
        self._load()
        known = self._devices.get(id)
        return None if known is None or known.off else known

    def put(self, was: str = "", **given: Any) -> PushDevice | None:
        """Switch a browser on, or renew it; another account it had is off with that.

        ``was``: its id before it got another subscription, which ends. None when it was
        switched off under that.
        """
        id, now = device_id(given["endpoint"]), self._clock()

        def put(devices: dict[str, PushDevice]) -> PushDevice | None:
            known = devices.get(id)
            old = devices.get(was) if was != id else None
            if old is not None and old.user == given["user"]:
                if old.off:
                    return None
                known = devices.pop(was)
            same = known and known.user == given["user"] and not known.off
            since = known.since if same else now
            made = PushDevice(id=id, since=since, renewed=now, **given)
            devices[id] = made
            mine = [one for one in devices.values() if one.user == made.user]
            mine.sort(key=lambda one: one.renewed)
            for old in mine[:-MOST_DEVICES]:
                del devices[old.id]
            return made

        return self._change(put)

    def switch_off(self, id: str) -> None:
        def switch(devices: dict[str, PushDevice]) -> None:
            if id in devices:
                bare = {"endpoint": "", "p256dh": "", "auth": "", "proof": {}}
                devices[id] = replace(devices[id], off=True, words={}, **bare)

        self._change(switch)

    def remove(self, *ids: str) -> None:
        """Forget devices that are gone; their pages may switch them on again."""
        if any(self.get(id) for id in ids):
            self._change(lambda devices: [devices.pop(id, None) for id in ids])

    def note(self, id: str, trouble: str) -> None:
        """Remember why a message did not arrive, or that it did."""
        known = self.get(id)
        if known is None or known.trouble == trouble:
            return

        def note(devices: dict[str, PushDevice]) -> None:
            if id in devices:
                devices[id] = replace(devices[id], trouble=trouble)

        self._change(note)

    def _load(self) -> None:
        try:
            content = self._file.news()
            if content is not None:
                rows = content["devices"] if content else []
                self._devices = {row["id"]: PushDevice(**row) for row in rows}
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning("The list of push devices is damaged", error=str(exc))
            self._devices = {}

    def _change(self, edit: Callable[[dict[str, PushDevice]], Any]) -> Any:
        with self._file.changing():
            devices = {device.id: device for device in self.all()}
            answer = edit(devices)
            self._file.write({"devices": [asdict(one) for one in devices.values()]})
            self._load()
        return answer


__all__ = ["PushDevice", "PushDevices", "device_id"]
