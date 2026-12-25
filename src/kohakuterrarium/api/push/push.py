"""Notifications of one server for devices on which no page of KT is open."""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.scopes import _user_session_dir
from kohakuterrarium.api.auth.users import get_user_by_id
from kohakuterrarium.api.deps import _session_dir, has_accounts, live_services
from kohakuterrarium.api.push.devices import PushDevice, PushDevices
from kohakuterrarium.api.push.keys import PushKeys
from kohakuterrarium.api.push.pages import OpenPages
from kohakuterrarium.api.push.proofs import still_holds
from kohakuterrarium.api.session_folders import SessionFolders
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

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
        self.pages = OpenPages(self._wake)
        self._sender: PushSender | None = None
        self._watches: dict[int | None, AccountWatch] = {}
        self._runs = False

    async def start(self) -> None:
        self._runs = True
        self._state.scopes.on_made.append(self._wake)
        for device in await run_in_io_executor(self.devices.all):
            self.follow(device.user)

    async def stop(self) -> None:
        self._runs = False
        self._state.scopes.on_made.remove(self._wake)
        watches, self._watches = list(self._watches.values()), {}
        await asyncio.gather(*(watch.stop() for watch in watches))

    def follow(self, user: int | None) -> None:
        """Look after the devices of an account, from now on or at once."""
        watch = self._watches.get(user)
        if watch is not None and not watch.task.done():
            watch.wake()
        elif self._runs:
            told = Told(
                self._folder / "told" / f"{'all' if user is None else user}.json"
            )
            self._watches[user] = AccountWatch(self, user, told, self._clock)

    def _wake(self, user: int | None) -> None:
        if (watch := self._watches.get(user)) is not None:
            watch.wake()

    async def devices_of(self, user: int | None) -> list[PushDevice]:
        """The devices of an account; one whose page would not get in is forgotten."""
        return await run_in_io_executor(self._sort_out, user)

    def _sort_out(self, user: int | None) -> list[PushDevice]:
        known = self.devices.of(user)
        good = [device for device in known if still_holds(self._state, device)]
        if len(good) < len(known):
            self.devices.remove(*({one.id for one in known} - {one.id for one in good}))
        return good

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

    async def send(self, device: PushDevice, text: bytes, **how: Any) -> "Sent":
        """Send to a device that is still switched on and would still get in."""
        known = await run_in_io_executor(self.devices.get, device.id)
        if known is None or known.user != device.user:
            return Sent(gone=True)
        if not await run_in_io_executor(still_holds, self._state, known):
            await run_in_io_executor(self.devices.remove, known.id)
            return Sent(gone=True)
        if self._sender is None:
            self._sender = PushSender(self.keys)
        sent = await self._sender.send(known, text, **how)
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
