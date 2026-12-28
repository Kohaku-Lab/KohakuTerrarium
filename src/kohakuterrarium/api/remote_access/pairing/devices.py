"""The devices that were allowed, kept in the config folder.

A device proves itself with a long secret, in a cookie or, as a page of another website,
in a header; the file holds the secret's SHA-256 only. It is good for the address it was
paired at, until somebody removes it. Methods read and write a small file and block.
"""

import asyncio
import hashlib
import secrets
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.shared_file import SharedFile
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# After this long without use the pages point at a device; it still gets in.
UNUSED_DAYS = 90
_UNUSED_SECONDS = UNUSED_DAYS * 24 * 3600
# How stale the stored time of last use may be.
TOUCH_SECONDS = 3600


@dataclass(frozen=True)
class Device:
    """One allowed device or page. ``place`` is the address it was paired at.

    ``owner`` is the account that let its own phone in, by its name.
    """

    id: str
    name: str
    place: str
    secret_hash: str
    added_at: float
    used_at: float
    owner: str = ""


def _row(device: Device) -> dict[str, object]:
    row = asdict(device)
    if not device.owner:
        # What a KT without own phones can read, too.
        del row["owner"]
    return row


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8", "replace")).hexdigest()


class DeviceStore:
    """Every allowed device of one config folder, shared by its servers."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self._path = path
        self._file = SharedFile(path)
        self._clock = clock
        self._devices: dict[str, Device] = {}

    def all(self) -> list[Device]:
        """The allowed devices, oldest first."""
        self._load()
        return list(self._devices.values())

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
        device = Device(device_id, name, place, _hash(secret), now, now, owner)
        self._change(lambda devices: devices.update({device.id: device}))
        return device, f"{device.id}.{secret}"

    def find(self, cookie: str, place: str) -> Device | None:
        """The device a cookie value belongs to, when it is good at ``place``."""
        device_id, _, secret = cookie.partition(".")
        device = self.known(device_id, place)
        if device is None:
            return None
        same = secrets.compare_digest(_hash(secret), device.secret_hash)
        return device if same else None

    def known(self, device_id: str, place: str) -> Device | None:
        """The allowed device of that id at ``place``, whoever asks."""
        found = (d for d in self.all() if (d.id, d.place) == (device_id, place))
        return next(found, None)

    def needs_touch(self, device: Device) -> bool:
        return self._clock() - device.used_at >= TOUCH_SECONDS

    def touch(self, device_id: str) -> None:
        """Note that a device was used just now."""

        def note(devices: dict[str, Device]) -> None:
            if device_id in devices:
                devices[device_id] = replace(devices[device_id], used_at=self._clock())

        self._change(note)

    def remove(self, device_id: str) -> bool:
        """Forget a device; False when it is not known."""
        known = any(d.id == device_id for d in self.all())
        self._change(lambda devices: devices.pop(device_id, None))
        return known

    def remove_place(self, place: str) -> None:
        """Forget every device of an address that will not come back."""
        self._remove_all(lambda device: device.place == place)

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

    def _load(self) -> None:
        try:
            content = self._file.news()
            if content is not None:
                rows = content["devices"] if content else []
                self._devices = {row["id"]: Device(**row) for row in rows}
        except (ValueError, KeyError, TypeError) as exc:
            # Nobody gets in with a list that makes no sense.
            logger.warning("The list of paired devices is damaged", error=str(exc))
            self._devices = {}

    def _change(self, edit: Callable[[dict[str, Device]], object]) -> None:
        with self._file.changing():
            devices = {device.id: device for device in self.all()}
            edit(devices)
            self._file.write({"devices": [_row(d) for d in devices.values()]})
            self._load()


def note_use(devices: DeviceStore, device: Device) -> None:
    """Store in the background that a device was used just now."""
    task = asyncio.ensure_future(run_in_io_executor(devices.touch, device.id))
    task.add_done_callback(_log_failure)


def _log_failure(task: asyncio.Future) -> None:
    if not task.cancelled() and task.exception() is not None:
        logger.warning("Time of last use not stored", error=str(task.exception()))


__all__ = ["Device", "DeviceStore", "UNUSED_DAYS", "note_use"]
