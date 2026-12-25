"""Where a conversation was last whole, while its creature works on."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.session.store.events.seq_index import event_seq
from kohakuterrarium.session.store.records.conversation.snapshot import (
    compact_state,
    snapshot_tag,
)

# A turn that breaks off before its first request says nothing here.
_LOOK_AGAIN_S = 0.5


@dataclass(frozen=True)
class Boundary:
    """A conversation as the model was given it, and its place in the event log.

    ``place`` returns the sequence number behind its last event. ``is_open`` says that
    the turn it stands in goes on.
    """

    conversation: Conversation
    branch: dict[str, Any]
    compact: dict[str, Any]
    is_open: bool
    place: Callable[[], int]


class BoundaryMixin:
    """Remember the last request of the running turn, or its end."""

    _agent: Any
    _store: Any
    _event_key_prefix: str
    _submit_store_write: Callable[..., Future]

    def _init_boundary(self) -> None:
        self._boundary: Boundary | None = None
        self._boundary_moved = asyncio.Event()

    def _set_boundary(self, row: Future, *, is_open: bool) -> None:
        """Note that the conversation is whole at the event that ``row`` is written as.

        In an open turn that event is behind the boundary, else it is the last before it.
        """
        if getattr(self._agent, "controller", None) is None:
            return
        prefix, after = self._event_key_prefix, 0 if is_open else 1

        def place() -> int:
            key, _event_id = row.result()
            return event_seq(key, prefix) + after

        self._boundary = self._now(place, is_open=is_open)
        moved, self._boundary_moved = self._boundary_moved, asyncio.Event()
        moved.set()

    def _now(self, place: Callable[[], int], *, is_open: bool) -> Boundary:
        agent = self._agent
        return Boundary(
            conversation=agent.controller.conversation.copy(),
            branch=snapshot_tag(agent),
            compact=compact_state(getattr(agent, "compact_manager", None)),
            is_open=is_open,
            place=place,
        )

    async def last_boundary(self) -> Boundary:
        """The conversation as it is, or in a turn as its last request had it.

        A turn that has sent no request yet is waited for until it does or ends.
        """
        while self._agent._processing_lock.locked():
            if self._boundary is not None:
                return self._boundary
            with suppress(TimeoutError):
                await asyncio.wait_for(self._boundary_moved.wait(), _LOOK_AGAIN_S)
        row = self._submit_store_write(
            self._store.event_sequence, self._event_key_prefix
        )
        return self._now(row.result, is_open=False)


__all__ = ["Boundary", "BoundaryMixin"]
