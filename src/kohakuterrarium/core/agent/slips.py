"""Slips of a running agent: kept until the next model request, then placed."""

from typing import Any

from kohakuterrarium.core.agent.turn.startup_output import output_turn
from kohakuterrarium.core.conversation.locator import turn_opening_index
from kohakuterrarium.core.conversation.slips import placed_slips, put_slip
from kohakuterrarium.core.memory.slips import (
    block_slip,
    mark_slip,
    note_slips,
)
from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.slips.model import SLIP_EVENT, Pair, Slip


class AgentSlipsMixin:
    """Add slips from code and plugins, and put them beside the newest message."""

    def _init_slips_state(self) -> None:
        self._waiting_slips: list[Slip] = []

    def add_slip(
        self,
        text: str,
        *,
        source: str,
        key: str | None = None,
        in_summary: bool = False,
        meta: dict[str, Any] | None = None,
    ) -> str:
        """Give the model ``text`` with its next request; return the slip's id.

        It stands before a user message that is not answered yet, else behind the
        newest tool results. It starts no turn: without a request it waits for the
        next message. A waiting slip of the same ``source`` and ``key`` is
        replaced, and one written on a branch that is left is dropped.
        """
        slip = Slip(
            text=text.strip("\n"),
            source=source,
            key=key,
            in_summary=in_summary,
            meta=dict(meta or {}),
            pair=self._slip_pair(),
        )
        self._waiting_slips = [
            other
            for other in self._waiting_slips
            if key is None or (other.source, other.key) != (source, key)
        ]
        self._waiting_slips.append(slip)
        return slip.id

    def withdraw_slip(self, slip_id: str) -> bool:
        """Take back a slip that still waits; false once it is placed or dropped."""
        kept = [slip for slip in self._waiting_slips if slip.id != slip_id]
        found = len(kept) < len(self._waiting_slips)
        self._waiting_slips = kept
        return found

    def repeat_notes(self) -> None:
        """Give the notes again with the next message; the context lost them."""
        if block := block_slip(self):
            self.add_slip(
                block.text, source=block.source, key=block.key, meta=block.meta
            )

    def _slip_pair(self) -> Pair | None:
        turn, branch, _ = output_turn(self, SLIP_EVENT)
        return (turn, branch) if turn and branch else None

    def _live_pairs(self) -> set[Pair]:
        """The turns and branches the current history consists of."""
        live = {tuple(pair) for pair in self._parent_branch_path}
        return live | {(self._turn_index, self._branch_id)}

    async def before_model_request(self) -> None:
        """Bring the system prompt up to date and place what waits for the model."""
        self.apply_pending_prompt_refresh()
        await self.refresh_kept_notes()
        self.place_slips()

    async def refresh_kept_notes(self) -> None:
        """Read what other sessions, or people, changed in the kept notes."""
        if (kept := kept_of(self)) is not None:
            await kept.refresh()

    def place_slips(self) -> list[Slip]:
        """Put the waiting slips and those of the notes beside the newest message."""
        messages = self.controller.conversation.get_messages()
        if not messages:
            return []
        live = self._live_pairs()
        waiting = [s for s in self._waiting_slips if s.pair is None or s.pair in live]
        self._waiting_slips = []
        # The notes need to know a waiting block of theirs before they add changes.
        placed = [*waiting, *note_slips(self, waiting)]
        for slip in placed:
            put_slip(messages[-1].role, messages[-1].metadata, slip)
            self._record_slip(slip)
        return placed

    def _carry_opening_slips(self, messages: list[Any]) -> int:
        """Record the slips of the message that opened the turn again for its new branch.

        Those of the user's messages go with the records of these messages. Messages
        of others may follow it in the same turn. Returns its index.
        """
        opening = max(turn_opening_index(messages, self._turn_index), 0)
        for slip in placed_slips(messages[opening].metadata):
            if slip.back is None:
                self._record_slip(slip)
        return opening

    def _keep_slips(self, messages: list[Any]) -> set[str]:
        """Note the slips of messages the new branch keeps, and return their ids."""
        slips = [slip for m in messages for slip in placed_slips(m.metadata)]
        for slip in slips:
            mark_slip(self, slip, self._slip_pair())
        return {slip.id for slip in slips}

    def _record_slip(self, slip: Slip) -> None:
        output = getattr(self, "_session_output", None)
        if output is not None:
            output.record_slip(slip, *output_turn(self, SLIP_EVENT))
        mark_slip(self, slip, self._slip_pair())
