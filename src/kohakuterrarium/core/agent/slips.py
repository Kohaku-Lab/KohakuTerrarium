"""Slips of a running agent: kept until the next model request, then placed."""

import time
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.core.conversation.locator import turn_opening_index
from kohakuterrarium.core.conversation.slips import (
    mentioned,
    placed_slips,
    put_slip,
)
from kohakuterrarium.core.memory.slips import (
    block_slip,
    mark_slip,
    note_slips,
)
from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.slips.model import (
    SLIP_EVENT,
    Pair,
    Slip,
    slip_from_info,
)
from kohakuterrarium.core.slips.saved import save_rows, slip_row, unread_rows
from kohakuterrarium.core.incoming.viewing import VIEWING, WINDOW
from kohakuterrarium.core.incoming.ways import WAY
from kohakuterrarium.modules.plugin.repeats import Repeats


class AgentSlipsMixin:
    """Add slips from code and plugins, and put them beside the newest message."""

    def _init_slips_state(self) -> None:
        self._waiting_slips: list[Slip] = []
        # What the session holds of the waiting slips.
        self._saved_slips: list[dict[str, Any]] = []
        self._slip_repeats = Repeats()
        # Sources of slips that the model no longer holds while the conversation
        # here still does.
        self.context_lost: set[str] = set()

    def add_slip(
        self,
        text: str,
        *,
        source: str,
        key: str | None = None,
        in_summary: bool = False,
        meta: dict[str, Any] | None = None,
        lasting: bool = False,
        any_branch: bool = False,
    ) -> str:
        """Give the model ``text`` with its next request; return the slip's id.

        It stands before a user message that is not answered yet, else behind the
        newest tool results. It starts no turn: without a request it waits for the
        next message. A waiting slip of the same ``source`` and ``key`` is
        replaced, and one written on a branch that is left is dropped, unless it
        counts on ``any_branch``. A ``lasting`` one waits in the session also while the agent is not running.
        """
        slip = Slip(
            text=text.strip("\n"),
            source=source,
            key=key,
            in_summary=in_summary,
            meta=dict(meta or {}),
            pair=None if any_branch else self._slip_pair(),
            lasting=lasting,
        )
        self._waiting_slips = [
            other
            for other in self._waiting_slips
            if key is None or (other.source, other.key) != (source, key)
        ]
        self._waiting_slips.append(slip)
        self._save_waiting_slips()
        return slip.id

    def waiting_slip(self, source: str, key: str) -> Slip | None:
        """The slip of ``source`` and ``key`` that still waits."""
        return next(
            (s for s in self._waiting_slips if (s.source, s.key) == (source, key)),
            None,
        )

    def withdraw_slip(self, slip_id: str) -> bool:
        """Take back a slip that still waits; false once it is placed or dropped."""
        kept = [slip for slip in self._waiting_slips if slip.id != slip_id]
        found = len(kept) < len(self._waiting_slips)
        self._waiting_slips = kept
        self._save_waiting_slips()
        return found

    def _save_waiting_slips(self) -> None:
        """Keep the lasting slips that wait in the session."""
        store = getattr(self, "session_store", None)
        rows = [slip_row(slip) for slip in self._waiting_slips if slip.lasting]
        if store is None or rows == self._saved_slips:
            return
        self._saved_slips = rows
        store.submit(save_rows, store, self.config.name, rows)

    def load_waiting_slips(self) -> None:
        """Let the slips wait again that ``session_store`` holds."""
        self._saved_slips = unread_rows(self.session_store, self.config.name)
        known = {slip.id for slip in self._waiting_slips}
        for row in self._saved_slips:
            slip = replace(
                slip_from_info(str(row.get("slip_text") or ""), row),
                pair=tuple(row["pair"]) if row.get("pair") else None,
                lasting=True,
                # The log as it is now does not hold it.
                made=row.get("made") or time.time(),
            )
            if slip.id not in known and (
                slip.key is None or self.waiting_slip(slip.source, slip.key) is None
            ):
                self._waiting_slips.append(slip)
        self._save_waiting_slips()

    def repeat_notes(self) -> None:
        """Give everything again with the next message; the context lost it."""
        self.renew_system_prompt()
        self.context_lost = {VIEWING, WINDOW, WAY}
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
        await self.follow_project_subagents()
        self.follow_visible_tools()
        self.follow_plugin_prompts()
        await self.refresh_kept_notes()
        self.settle_system_prompt()
        self.place_slips()

    async def refresh_kept_notes(self) -> None:
        """Read what other sessions, or people, changed in the kept notes."""
        if (kept := kept_of(self)) is not None:
            await kept.refresh()

    def place_slips(self) -> list[Slip]:
        """Put a change of the prompt, the waiting slips and those of the notes there.

        They stand beside the newest message.
        """
        messages = self.controller.conversation.get_messages()
        if not messages:
            return []
        live = self._live_pairs()
        waiting = [s for s in self._waiting_slips if s.pair is None or s.pair in live]
        self._waiting_slips = []
        change, self._prompt_addition = self._prompt_addition, None
        # The notes need to know a waiting block of theirs before they add changes.
        placed = [*([change] if change else ()), *waiting, *note_slips(self, waiting)]
        known = f"{[slip.text for slip in placed]}"
        placed += self.output_router.widgets.questions.reminders(
            lambda one: one in known or mentioned(messages, one)
        )
        for source in self._slip_repeats.seen([(s.source, s.text) for s in waiting]):
            plugin = self.plugins and self.plugins.get_plugin(source)
            if plugin:
                self.plugins.repeats_itself(plugin)
        newest = messages[-1]
        metadata = dict(newest.metadata)
        for slip in placed:
            put_slip(newest.role, metadata, slip)
            self._record_slip(slip)
        if placed:
            newest = newest.with_metadata(**metadata)
            self.controller.conversation.replace({len(messages) - 1: newest})
        self._save_waiting_slips()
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
