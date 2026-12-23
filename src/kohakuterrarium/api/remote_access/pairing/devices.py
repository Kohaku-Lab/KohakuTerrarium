"""The devices that were allowed, kept in the config folder.

A device proves itself with a long secret, in a cookie or, as a page of another website,
in a header; the file holds the secret's SHA-256 only. It is good for the address it was
paired at, until somebody removes it. Methods read and write a small file and block.
"""

import asyncio
import hashlib
import json
import secrets
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.mcp_server.records import write_json
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# After this long without use the pages point at a device; it still gets in.
UNUSED_DAYS = 90
_UNUSED_SECONDS = UNUSED_DAYS * 24 * 3600
# How stale the stored time of last use may be.
TOUCH_SECONDS = 3600
_LOCK_SECONDS = 5


@dataclass(frozen=True)
class Device:
    """One allowed device or page. ``place`` is the address it was paired at."""

    id: str
    name: str
    place: str
    secret_hash: str
    added_at: float
    used_at: float


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8", "replace")).hexdigest()


class DeviceStore:
    """Every allowed device of one config folder, shared by its servers."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self._path = path
        self._clock = clock
        self._stamp: tuple[int, int, int] | None = None
        self._devices: dict[str, Device] = {}

    def all(self) -> list[Device]:
        """The allowed devices, oldest first."""
        self._load()
        return list(self._devices.values())

    def is_unused(self, device: Device) -> bool:
        """Whether nobody used the device for :data:`UNUSED_DAYS`."""
        return self._clock() - device.used_at >= _UNUSED_SECONDS

    def add(self, name: str, place: str) -> tuple[Device, str]:
        """Allow a device; returns it with the cookie value that proves it."""
        secret = secrets.token_urlsafe(32)
        now = self._clock()
        device = Device(secrets.token_hex(8), name, place, _hash(secret), now, now)
        self._change(lambda devices: devices.update({device.id: device}))
        return device, f"{device.id}.{secret}"

    def find(self, cookie: str, place: str) -> Device | None:
        """The device a cookie value belongs to, when it is good at ``place``."""
        device_id, _, secret = cookie.partition(".")
        device = next((d for d in self.all() if d.id == device_id), None)
        if device is None or device.place != place:
            return None
        same = secrets.compare_digest(_hash(secret), device.secret_hash)
        return device if same else None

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
        if any(d.place == place for d in self.all()):
            self._change(
                lambda devices: [
                    devices.pop(d.id)
                    for d in list(devices.values())
                    if d.place == place
                ]
            )

    def _load(self) -> None:
        try:
            stat = self._path.stat()
        except FileNotFoundError:
            self._stamp, self._devices = None, {}
            return
        # Every write makes a new file; two within one clock tick differ in its number.
        stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        if stamp == self._stamp:
            return
        try:
            rows = json.loads(self._path.read_text(encoding="utf-8"))["devices"]
            self._devices = {row["id"]: Device(**row) for row in rows}
        except (ValueError, KeyError, TypeError) as exc:
            # Nobody gets in with a list that makes no sense.
            logger.warning("The list of paired devices is damaged", error=str(exc))
            self._devices = {}
        self._stamp = stamp

    def _change(self, edit: Callable[[dict[str, Device]], object]) -> None:
        lock = FileLock(self._path.with_suffix(".lock"))
        deadline = time.monotonic() + _LOCK_SECONDS
        while not lock.held:
            with suppress(FileLockBusy):
                lock.acquire()
                break
            if time.monotonic() > deadline:
                raise TimeoutError("the list of paired devices is locked")
            time.sleep(0.02)
        with lock:
            self._load()
            devices = {device.id: device for device in self.all()}
            edit(devices)
            rows = [asdict(device) for device in devices.values()]
            write_json(self._path, {"version": 1, "devices": rows})
            self._stamp = None
            self._load()


def note_use(devices: DeviceStore, device: Device) -> None:
    """Store in the background that a device was used just now."""
    task = asyncio.ensure_future(run_in_io_executor(devices.touch, device.id))
    task.add_done_callback(_log_failure)


def _log_failure(task: asyncio.Future) -> None:
    if not task.cancelled() and task.exception() is not None:
        logger.warning("Time of last use not stored", error=str(task.exception()))


__all__ = ["Device", "DeviceStore", "UNUSED_DAYS", "note_use"]
