"""An input on disk while it waits for its turn, so that a crash does not lose it."""

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

import kohakuterrarium.session.typed_inputs as typed_inputs
from kohakuterrarium.core.pending_input import pending_id_of
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Input that still runs; it belongs to the engine and outlives its client.
_running: set[asyncio.Task] = set()


def run_detached(work: Coroutine[Any, Any, Any]) -> asyncio.Task:
    """Run ``work`` in a task that no client owns."""
    task = asyncio.create_task(work)
    _running.add(task)
    task.add_done_callback(_running.discard)
    return task


class NoClient:
    """Stands in for the client of an input that arrives without one."""

    def put_nowait(self, frame: dict[str, Any]) -> None:
        if frame.get("type") == "error":
            logger.warning("input refused", reason=str(frame.get("content")))


class KeptInput:
    """One input in the session file of its creature.

    Nothing is kept without a session file, and one that cannot be written never
    holds up the input.
    """

    def __init__(self, creature: Any, input_id: str, *, sent_as: str = "") -> None:
        self.input_id = input_id
        self.sent_as = sent_as
        # What to put back after a crash; ``None`` for what must not run again.
        self.entry: dict[str, Any] | None = None
        self._creature = creature

    async def take(self) -> bool:
        """Write it down; False when the input sent under this id was here before."""
        entry = None if self.entry is None else {"id": self.input_id, **self.entry}
        inbox = getattr(self._creature.agent, "_event_inbox", None)
        waiting = inbox.envelopes() if inbox is not None else ()
        queued = {pending_id_of(one.event) for one in waiting}
        taken = await self._on_disk(
            typed_inputs.take, entry, sent_as=self.sent_as, queued=queued
        )
        return taken is not False

    async def settle(self) -> None:
        await self._on_disk(typed_inputs.settle, self.input_id)

    async def change(self, content: Any) -> None:
        await self._on_disk(typed_inputs.change, self.input_id, content)

    async def leave_unsent(self) -> None:
        """Keep ``entry`` for the user to send or take back."""
        entry = {"id": self.input_id, "boot_id": "", "ts": 0.0, **(self.entry or {})}
        await self._on_disk(typed_inputs.leave_unsent, entry)

    async def _on_disk(
        self, act: Callable[..., Any], *args: Any, **options: Any
    ) -> Any:
        store = getattr(self._creature.agent, "session_store", None)
        if store is None:
            return None
        key = record_key(self._creature)
        try:
            return await store.run(act, store, key, *args, **options)
        except Exception as exc:
            logger.warning("a typed input is not on disk", error=str(exc))
            return None


__all__ = ["KeptInput", "NoClient", "run_detached"]
