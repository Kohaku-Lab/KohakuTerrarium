"""Conversation snapshots, per-agent runtime state and turn rollups."""

import json
import math
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from typing import Any

from kohakuterrarium.core.conversation.slips import loaded_messages
from kohakuterrarium.session.store.records.conversation.snapshot import (
    SavedCheckpoint,
    branch_path,
    clear_checkpoints,
    load_branch_snapshot,
    save_branch_snapshot,
)
from kohakuterrarium.session.store.records.rollup import (
    get_turn_rollup,
    list_turn_rollups,
    save_turn_rollup,
)
from kohakuterrarium.session.vault.held import HeldWrites


def _parsed(value: str | bytes) -> list[dict] | None:
    """The messages of a conversation saved as JSON text."""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    data = json.loads(value)
    if isinstance(data, dict) and "messages" in data:
        return data["messages"]
    return data if isinstance(data, list) else None


class ConversationRecordsMixin:
    """Persist what a resumed agent needs besides its event log."""

    # Tables opened by the handle part.
    state: Any
    conversation: Any
    turn_rollup: Any
    _writes: HeldWrites

    def _init_conversation(self) -> None:
        # Held over a whole save, so a record names what the file holds.
        self._checkpoint_lock = threading.Lock()
        self._saved_checkpoints: dict[str, SavedCheckpoint] = {}

    def checkpoints_replaced(self) -> None:
        """Say that checkpoint rows were written other than by a save here."""
        with self._checkpoint_lock:
            self._saved_checkpoints.clear()
            if (segments := self.conversation.segments) is not None:
                segments.forget()

    @contextmanager
    def checkpoints_at_rest(self) -> Iterator[None]:
        """No checkpoint is saved by another thread inside."""
        with self._checkpoint_lock:
            yield

    def save_conversation(self, agent: str, messages: list[dict] | str) -> None:
        """Save a conversation snapshot (overwritten each time).

        Accepts either a list of message dicts (preferred) or a JSON string.
        """
        with self._checkpoint_lock:
            self._resume_candidate = None
            self._resume_point = None
            self._saved_checkpoints.pop(agent, None)
            if (segments := self.conversation.segments) is None:
                clear_checkpoints(self, agent)
                self.conversation[agent] = messages
                return
            if isinstance(messages, str):
                messages = _parsed(messages) or []
            segments.save(agent, messages)

    def save_branch_snapshot(
        self,
        agent: str,
        messages: list[dict],
        *,
        branch: dict | None,
        watermark: int,
        compact_state: dict | None = None,
        preserve_other_paths: bool = False,
        sequence: int | None = None,
    ) -> None:
        """Save a branch-local checkpoint alongside the latest conversation.

        ``sequence`` is ``content_sequence(agent)`` from when ``messages`` were
        taken; a state already saved at that sequence is not written again.
        """
        with self._checkpoint_lock, self._writes.as_one():
            saved = self._saved_checkpoints.pop(agent, None)
            if (
                saved is not None
                and sequence is not None
                and saved.holds(messages, branch, compact_state, sequence)
            ):
                saved.renew(self, agent, watermark)
                self._saved_checkpoints[agent] = saved
                return
            written = save_branch_snapshot(
                self,
                agent,
                messages,
                branch=branch,
                watermark=watermark,
                compact_state=compact_state,
                preserve_other_paths=preserve_other_paths,
            )
            self.persist_digest(agent)
            if (
                sequence is not None
                and compact_state is not None
                and not preserve_other_paths
                and branch_path(branch)
            ):
                self._saved_checkpoints[agent] = SavedCheckpoint(
                    written, deepcopy(branch), dict(compact_state), sequence
                )

    def load_branch_snapshot(
        self, agent: str, branch_view: dict[int, int]
    ) -> dict | None:
        """Load a detached checkpoint on a resolved historical lineage."""
        return load_branch_snapshot(self, agent, branch_view)

    def load_conversation(self, agent: str) -> list[dict] | None:
        """Load the latest conversation snapshot for an agent.

        Returns a list of message dicts (OpenAI format), or None if not found.
        """
        try:
            val = self.conversation[agent]
            if isinstance(val, list):
                return loaded_messages(val)
            # Older sessions may contain JSON rather than auto-packed lists.
            if isinstance(val, (str, bytes)):
                val = _parsed(val)
                return None if val is None else loaded_messages(val)
            return None
        except KeyError:
            return None

    def save_state(
        self,
        agent: str,
        *,
        scratchpad: dict[str, str] | None = None,
        notes: dict | None = None,
        turn_count: int | None = None,
        token_usage: dict[str, int] | None = None,
        triggers: list[dict] | None = None,
        compact_count: int | None = None,
        timer_ends: dict[str, float] | None = None,
    ) -> None:
        """Save per-agent runtime state."""
        values = {
            "scratchpad": scratchpad,
            "notes": notes,
            "turn_count": turn_count,
            "token_usage": token_usage,
            "triggers": triggers,
            "compact_count": compact_count,
            "timer_ends": timer_ends,
        }
        self.state.update(
            {f"{agent}:{k}": v for k, v in values.items() if v is not None}
        )

    def load_note_entries(self, agent: str) -> dict | None:
        """What was saved beside the note events, or None before notes existed."""
        try:
            value = self.state[f"{agent}:notes"]
        except KeyError:
            return None
        return value if isinstance(value, dict) else None

    def load_scratchpad(self, agent: str) -> dict[str, str]:
        """Load scratchpad for an agent."""
        try:
            val = self.state[f"{agent}:scratchpad"]
            return val if isinstance(val, dict) else {}
        except KeyError:
            return {}

    def load_turn_count(self, agent: str) -> int:
        """Load turn count for an agent."""
        try:
            return int(self.state[f"{agent}:turn_count"])
        except (KeyError, TypeError, ValueError):
            return 0

    def load_token_usage(self, agent: str) -> dict[str, int]:
        """Load cumulative token usage for an agent."""
        try:
            val = self.state[f"{agent}:token_usage"]
            return val if isinstance(val, dict) else {}
        except KeyError:
            return {}

    def load_triggers(self, agent: str) -> list[dict]:
        """Load saved resumable triggers for an agent."""
        try:
            val = self.state[f"{agent}:triggers"]
            return val if isinstance(val, list) else []
        except KeyError:
            return []

    def load_timer_ends(self, agent: str) -> dict[str, float]:
        """When the intervals of its timers end, as times of day, by trigger."""
        value = self.state.get(f"{agent}:timer_ends")
        saved = value if isinstance(value, dict) else {}
        return {
            trigger: float(at)
            for trigger, at in saved.items()
            if isinstance(at, (int, float)) and math.isfinite(at)
        }

    def save_turn_rollup(
        self, agent: str, turn_index: int, data: dict[str, Any]
    ) -> None:
        """Write a per-turn rollup row. See :mod:`session.rollup`."""
        save_turn_rollup(self.turn_rollup, agent, turn_index, data)

    def get_turn_rollup(self, agent: str, turn_index: int) -> dict | None:
        """Load a per-turn rollup row. Returns ``None`` when missing."""
        return get_turn_rollup(self.turn_rollup, agent, turn_index)

    def list_turn_rollups(self, agent: str) -> list[dict]:
        """List rollup rows for an agent, ordered by ``turn_index``."""
        return list_turn_rollups(self.turn_rollup, agent)
