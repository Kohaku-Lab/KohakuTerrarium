"""What a session keeps of its conversations, the state of each agent and the totals of
turns."""

import math
import threading
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from kohakuterrarium.session.store.records.conversation.lines import (
    LineLostError,
    LineRow,
    Lines,
)
from kohakuterrarium.session.store.records.conversation.snapshot import saved_as_a_whole
from kohakuterrarium.session.store.records.rollup import (
    get_turn_rollup,
    list_turn_rollups,
    save_turn_rollup,
)


class ConversationRecordsMixin:
    """Persist what a resumed agent needs besides its event log."""

    # Tables opened by the handle part.
    state: Any
    conversation: Any
    lines: Lines
    # Owned by the event digest part.
    event_digest: Callable[[str], Any]
    digest_lock: threading.RLock
    turn_rollup: Any

    def save_conversation(self, agent: str, messages: list[dict]) -> None:
        """Have ``agent`` go on with ``messages`` from here on, whatever its log says."""
        if self.conversation.segments is None:
            self.conversation[agent] = messages
            return
        digest = self.event_digest(agent)
        with self.digest_lock:
            newest = sorted(digest.select(None).items())
        path = [[turn, branch] for turn, branch in newest if turn > 0 and branch > 0]
        compact = {"compact_count": 0, "last_compact_time": 0.0}
        after = self.agent_max_event_id(agent)
        self.lines.add(agent, LineRow(0, messages, path, after, compact))

    def load_conversation(self, agent: str) -> list[dict] | None:
        """The messages ``agent`` had last, as they were saved; None without any."""
        with suppress(LineLostError):
            if (line := self.lines.read(agent)) is not None:
                return line.messages
        return saved_as_a_whole(self, agent)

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
