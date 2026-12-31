"""All Symbionts of one engine: found on disk, seated, sent away."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.symbionts.record import (
    Symbiont,
    SymbiontFolder,
    SymbiontState,
)
from kohakuterrarium.studio.symbionts.saved import saved_symbionts, symbionts_folder
from kohakuterrarium.studio.symbionts.symbiont import LivingSymbiont
from kohakuterrarium.terrarium.guest.seat import guest_name
from kohakuterrarium.utils.file.lock import FileLockBusy
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import Clock

logger = get_logger(__name__)

ELSEWHERE = "Another KT that is running now serves you. It must be closed first."


class SymbiontHost:
    """Those of one account, in the engine of that account."""

    kind = "symbionts"

    def __init__(self, service: Any, reach: Reach, clock: Clock | None = None) -> None:
        self.engine = as_engine(service)
        self.service = service
        self._reach = reach
        self._clock = clock or Clock()
        self._root = symbionts_folder(reach.session_dir)
        # Where saved ones are found; a new one goes to the first.
        self._roots = [symbionts_folder(folder) for folder in reach.session_dirs]
        self._seated: dict[str, LivingSymbiont] = {}
        # Gone for good; only what they did can be read.
        self._past: dict[str, tuple[SymbiontFolder, Symbiont]] = {}
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        letters.register(self.engine, self)
        await self.tend()

    async def tend(self) -> None:
        """Listen for every saved one that nobody listens for yet."""
        async with self._lock:
            for path in await asyncio.to_thread(self._saved):
                if path.name not in self._seated and path.name not in self._past:
                    self._open(path)

    async def stop(self) -> None:
        letters.unregister(self.engine, self)
        async with self._lock:
            seated, self._seated = list(self._seated.values()), {}
            for one in seated:
                try:
                    await one.stop()
                except Exception:  # noqa: BLE001 - another process goes on with it
                    logger.exception("A Symbiont did not stop well", symbiont=one.name)
                one.folder.lock.release()

    def _saved(self) -> list[Path]:
        return [path for root in self._roots for path in saved_symbionts(root)]

    def _open(self, path: Path) -> LivingSymbiont | None:
        folder = SymbiontFolder(path)
        symbiont = folder.load()
        if symbiont is None:
            logger.error("The file of a Symbiont cannot be read", path=str(path))
            return None
        if symbiont.state.left:
            self._past[symbiont.id] = (folder, symbiont)
            return None
        try:
            folder.lock.acquire()
        except FileLockBusy:
            return None
        one = LivingSymbiont(self.service, folder, symbiont, self._reach, self._clock)
        self._seated[symbiont.id] = one
        one.start()
        return one

    # Asking

    def seated(self) -> list[LivingSymbiont]:
        """Everyone with a key, here or away."""
        return list(self._seated.values())

    def living(self) -> list[LivingSymbiont]:
        """Those who are here and can be written to."""
        return [one for one in self._seated.values() if one.is_here]

    def everyone(self) -> list[LivingSymbiont]:
        """Those with a key; one that is away reads when it is back."""
        return self.seated()

    def asks(self) -> list[str]:
        seated = self._seated.values()
        return [entry["id"] for one in seated for entry in one.questions.open()]

    def past(self) -> list[tuple[SymbiontFolder, Symbiont]]:
        return list(self._past.values())

    def find(self, symbiont_id: str) -> tuple[SymbiontFolder, Symbiont]:
        """The record of one, also of one that has left."""
        one = self._seated.get(symbiont_id)
        if one is not None:
            return one.folder, one.symbiont
        if symbiont_id in self._past:
            return self._past[symbiont_id]
        raise NotFoundError(f"There is no Symbiont {symbiont_id!r}")

    def get(self, symbiont_id: str) -> LivingSymbiont:
        """One that has a key."""
        one = self._seated.get(symbiont_id)
        if one is None:
            self.find(symbiont_id)
            raise ConflictError("It has left KT")
        return one

    # Changing

    async def seat(self, symbiont_id: str, name: str) -> LivingSymbiont:
        """The place of the holder of a key, made when there is none yet."""
        async with self._lock:
            one = self._seated.get(symbiont_id)
            if one is not None:
                return one
            saved = await asyncio.to_thread(self._saved)
            path = next((p for p in saved if p.name == symbiont_id), None)
            if path is None:
                path = self._root / symbiont_id
                now = self._clock.now()
                state = SymbiontState(joined=now, last_seen=now)
                symbiont = Symbiont(symbiont_id, self._free_name(name), state)
                folder = SymbiontFolder(path)
                await asyncio.to_thread(folder.save, symbiont)
                folder.timeline.append({"at": now, "kind": "joined"})
            one = self._open(path)
            if one is None:
                raise ConflictError(ELSEWHERE)
            return one

    async def dismiss(self, symbiont_id: str) -> None:
        """End its stay; the sessions it started and its timeline are kept."""
        async with self._lock:
            one = self._seated.pop(symbiont_id, None)
            if one is None:
                return
            one.questions.cancel_all()
            one.symbiont.state.left = True
            one.folder.timeline.append({"at": self._clock.now(), "kind": "left"})
            await one.stop()
            one.folder.lock.release()
            self._past[symbiont_id] = (one.folder, one.symbiont)

    async def forget(self, symbiont_id: str) -> None:
        """Delete what is kept of one that has left."""
        async with self._lock:
            if symbiont_id in self._seated:
                raise ConflictError("It has not left yet")
            folder, _symbiont = self.find(symbiont_id)
            del self._past[symbiont_id]
            await asyncio.to_thread(folder.delete)

    def _free_name(self, wanted: str) -> str:
        taken = [one.name for one in self._seated.values()]
        return guest_name(self.engine, wanted, [*taken, *letters.names(self.engine)])


__all__ = ["SymbiontHost"]
