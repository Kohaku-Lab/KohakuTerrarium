"""Notifications of one server for devices on which no page of KT is open."""

import asyncio
import hashlib
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import get_user_by_id
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.nodes.scopes import _user_session_dir
from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.api.deps import _session_dir, has_accounts, live_services
from kohakuterrarium.api.push.devices import PushDevice, PushDevices
from kohakuterrarium.api.push.in_app import SCHEME, hand_over
from kohakuterrarium.api.push.keys import PushKeys
from kohakuterrarium.api.push.pages import OpenPages
from kohakuterrarium.api.push.proofs import still_holds
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So often the file is looked at for devices that another server switched on.
DEVICES_SECONDS = 30.0
# Needed from the first device on.
PushSender = deferred("kohakuterrarium.api.push.sender:PushSender")
Sent = deferred("kohakuterrarium.api.push.sender:Sent")
Told = deferred("kohakuterrarium.api.push.told:Told")
AccountWatch = deferred("kohakuterrarium.api.push.watch:AccountWatch")


class Push:
    """The keys, the devices and what is told them; nothing runs without a device."""

    def __init__(
        self, app: Any, folder: Path, clock: Callable[[], float] = time.time
    ) -> None:
        self._state = app.state
        self._folder = folder
        self._clock = clock
        self.keys = PushKeys(folder / "key.json")
        self.devices = PushDevices(folder / "devices.json", clock)
        self.pages = OpenPages(self.wake)
        self._sender: PushSender | None = None
        self._watches: dict[int | None, AccountWatch] = {}
        self._runs = False
        self._finding: asyncio.Task | None = None

    async def start(self) -> None:
        self._runs = True
        self._state.scopes.on_made.append(self.wake)
        self._finding = asyncio.create_task(self._find(), name="push devices")

    async def stop(self) -> None:
        self._runs = False
        self._state.scopes.on_made.remove(self.wake)
        self._finding.cancel()
        await asyncio.gather(self._finding, return_exceptions=True)
        watches, self._watches = list(self._watches.values()), {}
        await asyncio.gather(*(watch.stop() for watch in watches))

    async def _find(self) -> None:
        """Look after every account that has a device, whichever server let it in."""
        while True:
            try:
                devices = await run_in_io_executor(self.devices.all)
                for user in {device.user for device in devices if not device.off}:
                    watch = self._watches.get(user)
                    if watch is not None and not watch.task.done():
                        continue
                    if await self.devices_of(user):
                        self.follow(user)
            except Exception:  # noqa: BLE001 - the next look may do better
                logger.exception("Devices for notifications were not found")
            await asyncio.sleep(DEVICES_SECONDS)

    def follow(self, user: int | None) -> None:
        """Look after the devices of an account, from now on or at once."""
        watch = self._watches.get(user)
        if watch is not None and not watch.task.done():
            watch.wake()
        elif self._runs:
            # Only servers with the same sessions have to agree on who tells what.
            sessions = file_key(self.folders_of(user).own)
            place = hashlib.sha256(sessions.encode()).hexdigest()[:12]
            name = f"{'all' if user is None else user}-{place}"
            told = Told(self._folder / "told" / name)
            self._watches[user] = AccountWatch(self, user, told, self._clock)

    def wake(self, user: int | None) -> None:
        """Look at once at what there is for an account that has a device."""
        if (watch := self._watches.get(user)) is not None:
            watch.wake()

    @staticmethod
    def is_of_another(device: PushDevice) -> bool:
        """Whether the pages of ``device`` are those of another server of this KT."""
        return device.server not in ("", run_state.SERVER_KEY or "")

    async def devices_of(self, user: int | None) -> list[PushDevice]:
        """The devices of an account whose pages would get in here; one that this server
        let in, and would no more, is forgotten."""
        return await run_in_io_executor(self._sort_out, user)

    def _sort_out(self, user: int | None) -> list[PushDevice]:
        known = self.devices.of(user)
        good = [device for device in known if still_holds(self._state, device)]
        self._forget([device for device in known if device not in good])
        return good

    def _forget(self, devices: list[PushDevice]) -> None:
        """Another server may have other settings: each forgets those it let in itself."""
        if mine := [one.id for one in devices if not self.is_of_another(one)]:
            self.devices.remove(*mine)

    def service_of(self, user: int | None) -> Any:
        """The service of an account; None when it has none now."""
        if has_accounts(self._state):
            node = self._state.scopes.peek(user)
            return None if node is None else node.service
        return next(iter(live_services(self._state)), None)

    def folders_of(self, user: int | None) -> SessionFolders:
        if has_accounts(self._state):
            return SessionFolders(_user_session_dir(user))
        return SessionFolders(Path(_session_dir()))

    async def managers_of(
        self, user: int | None, keeper: str
    ) -> list[dict[str, Any]] | None:
        """The rows of an account's Gems, or of its agents outside KT, by the name of
        their keeper; None until that has looked for them."""
        keeper = getattr(self._state, keeper)
        if keeper.may_come():
            return None
        if not keeper.has_any():
            return []
        account = await run_in_io_executor(_account, user)
        return [] if user and account is None else await keeper.ask(account, "list")

    async def send(
        self,
        device: PushDevice,
        text: bytes,
        *,
        accepted: Callable[[], None] = lambda: None,
        **how: Any,
    ) -> "Sent":
        """Send to a device that is still switched on and would still get in.

        ``accepted`` is called the moment the message was taken, before anything else.
        """
        known = await run_in_io_executor(self.devices.get, device.id)
        if known is None or known.user != device.user:
            return Sent(gone=True)
        if not await run_in_io_executor(still_holds, self._state, known):
            await run_in_io_executor(self._forget, [known])
            return Sent(gone=True)
        if known.endpoint.startswith(SCHEME):
            sent = Sent(ok=await run_in_io_executor(hand_over, text))
        else:
            self._sender = self._sender or PushSender(self.keys)
            sent = await self._sender.send(known, text, **how)
        if sent.ok:
            accepted()
        if sent.gone:
            await run_in_io_executor(self.devices.remove, known.id)
        else:
            await run_in_io_executor(self.devices.note, known.id, sent.trouble)
        return sent


def _account(user: int | None) -> User | None:
    if user is None:
        return None
    with connection() as db:
        return get_user_by_id(db, user)


__all__ = ["Push"]
