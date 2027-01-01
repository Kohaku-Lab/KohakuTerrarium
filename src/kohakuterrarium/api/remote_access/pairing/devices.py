"""The devices that were allowed, kept in the config folder.

A device proves itself with a long secret, in a cookie or, as a page of another website,
in a header; the file holds the secret's SHA-256 only. A secret is good for one address; a
device that uses several has one for each, until somebody removes it. One that gets a new
secret may use the one before until it has used the new one. Methods read and write a small
file and block.
"""

import asyncio
import hashlib
import secrets
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.shared_file import SharedList, known_part
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# After this long without use the pages point at a device; it still gets in.
UNUSED_DAYS = 90
_UNUSED_SECONDS = UNUSED_DAYS * 24 * 3600
# How stale the stored time of last use may be.
TOUCH_SECONDS = 3600
# Temporary addresses of a KT that was ended at once are never closed.
_MOST_ELSEWHERE = 8
# New secrets for one address that the device has not used: their answers were lost, or are
# still on their way.
_MOST_UNUSED = 3


@dataclass(frozen=True)
class Device:
    """One allowed device or page. ``place`` is the address it was paired at.

    ``owner`` is the account that let its own phone in, by its name. ``elsewhere`` has
    the hashes of its secrets for other addresses, of which those in ``temporary`` never
    come back once they are closed. ``earlier`` has by address those that are good until
    a later one is used, the oldest first.
    """

    id: str
    name: str
    place: str
    secret_hash: str
    added_at: float
    used_at: float
    owner: str = ""
    elsewhere: dict[str, str] = field(default_factory=dict)
    temporary: frozenset[str] = frozenset()
    earlier: dict[str, list[str]] = field(default_factory=dict)

    @property
    def places(self) -> list[str]:
        """Every address it can use."""
        return [self.place, *self.elsewhere]

    def hashes_at(self, place: str) -> list[str]:
        """The hashes of its secrets that are good at ``place``, the newest last."""
        if place not in self.places:
            return []
        newest = self.secret_hash if place == self.place else self.elsewhere[place]
        return [*self.earlier.get(place, ()), newest]

    def has_replaced(self, place: str, cookie: str) -> bool:
        """Whether the secret in ``cookie``, which is good at ``place``, ends earlier ones."""
        return cookie_hash(cookie) in self.hashes_at(place)[1:]

    def with_earlier(self, place: str, hashes: list[str]) -> "Device":
        """The device with these secrets beside its newest one for ``place``."""
        others = {p: kept for p, kept in self.earlier.items() if p != place}
        return replace(self, earlier={**others, place: hashes} if hashes else others)

    def without(self, place: str) -> "Device | None":
        """The device once an address is gone; None when it has no other."""
        left = {p: h for p, h in self.elsewhere.items() if p != place}
        kept = self.with_earlier(place, [])
        if place != self.place:
            return replace(kept, elsewhere=left)
        if not left:
            return None
        first = next(iter(left))
        return replace(kept, place=first, secret_hash=left.pop(first), elsewhere=left)


def _row(device: Device) -> dict[str, object]:
    row = asdict(device)
    # A KT that knows one address of a device only reads the rows without it.
    del row["elsewhere"], row["temporary"], row["earlier"]
    if not device.owner:
        # What a KT without own phones can read, too.
        del row["owner"]
    return row


def _devices_in(content: dict[str, Any]) -> dict[str, Device]:
    """The devices of a file, which is empty when there is none."""
    rows = content["devices"] if content else []
    more, temporary = content.get("elsewhere", {}), content.get("temporary", [])
    earlier = content.get("earlier", {})
    found = {}
    for row in rows:
        elsewhere = dict(more.get(row["id"], {}))
        passing = frozenset(temporary).intersection(elsewhere)
        device = Device(
            **known_part(Device, row), elsewhere=elsewhere, temporary=passing
        )
        found[device.id] = replace(device, earlier=dict(earlier.get(device.id, {})))
    return found


def hash_of(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8", "replace")).hexdigest()


def cookie_hash(cookie: str) -> str:
    """The hash of the secret in a cookie value."""
    return hash_of(cookie.partition(".")[2])


class DeviceStore:
    """Every allowed device of one config folder, shared by its servers."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self._list = SharedList(path, _devices_in)
        self._clock = clock

    def all(self) -> list[Device]:
        """The allowed devices, oldest first."""
        return list(self._list.value().values())

    def ids(self) -> list[str]:
        return [device.id for device in self.all()]

    def is_unused(self, device: Device) -> bool:
        """Whether nobody used the device for :data:`UNUSED_DAYS`."""
        return self._clock() - device.used_at >= _UNUSED_SECONDS

    def add(self, name: str, place: str, owner: str = "") -> tuple[Device, str]:
        """Allow a device; returns it with the cookie value that proves it."""
        secret = secrets.token_urlsafe(32)
        now = self._clock()
        device_id = secrets.token_hex(8)
        device = Device(device_id, name, place, hash_of(secret), now, now, owner)
        self._change(lambda devices: devices.update({device.id: device}))
        return device, f"{device.id}.{secret}"

    def find(self, cookie: str, place: str) -> Device | None:
        """The device a cookie value belongs to, when it is good at ``place``."""
        device = self.known(cookie.partition(".")[0], place)
        if device is None:
            return None
        brought = cookie_hash(cookie)
        good = device.hashes_at(place)
        return device if any(secrets.compare_digest(brought, h) for h in good) else None

    def known(self, device_id: str, place: str) -> Device | None:
        """The allowed device of that id at ``place``, whoever asks."""
        found = (d for d in self.all() if d.id == device_id and place in d.places)
        return next(found, None)

    def take_along(
        self, device_id: str, place: str, temporary: bool = False
    ) -> str | None:
        """Let an allowed device use another address too; returns the cookie value for
        it, or None when the device was removed. The secret it has there stays good until
        the new one is used, whose answer may be lost or overtaken. Of too many addresses,
        the oldest temporary one is forgotten first."""
        secret, known = secrets.token_urlsafe(32), False

        def edit(devices: dict[str, Device]) -> None:
            nonlocal known
            device = devices.get(device_id)
            if device is None:
                return
            known = True
            good = device.hashes_at(place)
            # The first one is in use, the others were never used.
            device = device.with_earlier(place, good[:1] + good[1:][1 - _MOST_UNUSED :])
            if place == device.place:
                device = replace(device, secret_hash=hash_of(secret))
            else:
                others = {p: h for p, h in device.elsewhere.items() if p != place}
                while len(others) >= _MOST_ELSEWHERE:
                    passing = (p for p in others if p in device.temporary)
                    gone = next(passing, next(iter(others)))
                    del others[gone]
                    device = device.with_earlier(gone, [])
                others[place] = hash_of(secret)
                marked = device.temporary | ({place} if temporary else set())
                device = replace(device, elsewhere=others, temporary=marked)
            devices[device_id] = device

        self._change(edit)
        return f"{device_id}.{secret}" if known else None

    def needs_touch(self, device: Device) -> bool:
        return self._clock() - device.used_at >= TOUCH_SECONDS

    def touch(self, device_id: str, place: str = "", cookie: str = "") -> None:
        """Note that a device was used just now, with ``cookie`` at ``place``: the secrets
        from before that one are over."""

        def note(devices: dict[str, Device]) -> None:
            device = devices.get(device_id)
            if device is None:
                return
            if device.has_replaced(place, cookie):
                good = device.hashes_at(place)
                later = good[good.index(cookie_hash(cookie)) : -1]
                device = device.with_earlier(place, later)
            elif not self.needs_touch(device):
                return
            devices[device_id] = replace(device, used_at=self._clock())

        self._change(note)

    def remove(self, device_id: str) -> bool:
        """Forget a device; False when it is not known."""
        known = any(d.id == device_id for d in self.all())
        self._change(lambda devices: devices.pop(device_id, None))
        return known

    def remove_place(self, place: str) -> None:
        """An address will not come back: forget the devices that have no other."""

        def edit(devices: dict[str, Device]) -> None:
            for device in list(devices.values()):
                left = device.without(place)
                if left is None:
                    del devices[device.id]
                else:
                    devices[device.id] = left

        if any(place in device.places for device in self.all()):
            self._change(edit)

    def remove_owner(self, owner: str) -> None:
        """Forget every phone of an account that is gone."""
        self._remove_all(lambda device: device.owner == owner)

    def _remove_all(self, gone: Callable[[Device], bool]) -> None:
        if any(gone(device) for device in self.all()):
            self._change(
                lambda devices: [
                    devices.pop(d.id) for d in list(devices.values()) if gone(d)
                ]
            )

    def _change(self, edit: Callable[[dict[str, Device]], object]) -> None:
        with self._list.changing() as before:
            devices = dict(before)
            edit(devices)
            if devices == before:
                return
            rows = [_row(device) for device in devices.values()]
            more = {d.id: d.elsewhere for d in devices.values() if d.elsewhere}
            passing = {
                p for d in devices.values() for p in d.temporary if p in d.places
            }
            earlier = {d.id: d.earlier for d in devices.values() if d.earlier}
            self._list.write(
                {
                    "devices": rows,
                    "elsewhere": more,
                    "temporary": sorted(passing),
                    "earlier": earlier,
                }
            )


def note_use(
    devices: DeviceStore, device: Device, place: str = "", cookie: str = ""
) -> None:
    """Store in the background that a device was used just now, with what it brought."""
    noted = run_in_io_executor(devices.touch, device.id, place, cookie)
    task = asyncio.ensure_future(noted)
    task.add_done_callback(_log_failure)


def _log_failure(task: asyncio.Future) -> None:
    if not task.cancelled() and task.exception() is not None:
        logger.warning("Time of last use not stored", error=str(task.exception()))


__all__ = ["Device", "DeviceStore", "UNUSED_DAYS", "hash_of", "note_use"]
