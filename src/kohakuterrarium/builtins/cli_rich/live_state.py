"""Per-creature live-region state.

The visible :class:`LiveRegion` widget renders from one
:class:`LiveRegionState` at a time — the one for the focused
creature. Swapping focus is just swapping which state the render
path reads from.

The state holds:

- ``text_buffer`` — accumulated streamed text since the last
  scrollback commit (the rolling preview the user sees).
- ``active_blocks`` — currently-in-flight tool / sub-agent blocks
  keyed by block id; the live region renders these as an accordion.
- ``footer`` — model/token-usage info shown in the bottom strip.
- ``recent_events`` — bounded ring buffer of ``(timestamp, event)``
  pairs the peek panel reads from (Phase G).
- ``unread_since_focus`` — count of answers of THIS creature with a
  text since the user last focused it; cleared on focus.
"""

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

_PEEK_BUFFER_MAX = 128
_TEXT_BUFFER_MAX_CHARS = 8000


@dataclass
class FooterState:
    """Footer metadata cached per creature (model / token usage)."""

    model_identifier: str = ""
    max_context: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass
class LiveRegionState:
    """Store loop-owned live output state for one creature."""

    creature_id: str
    text_buffer: str = ""
    active_blocks: dict[str, Any] = field(default_factory=dict)
    footer: FooterState = field(default_factory=FooterState)
    recent_events: deque = field(default_factory=lambda: deque(maxlen=_PEEK_BUFFER_MAX))
    unread_since_focus: int = 0
    last_event_at: float = 0.0
    # Whether the text that arrives now belongs to an answer counted already.
    answer_counted: bool = False

    def append_text(self, text: str) -> None:
        if not text:
            return
        self.text_buffer = (self.text_buffer + text)[-_TEXT_BUFFER_MAX_CHARS:]

    def clear_text(self) -> None:
        self.text_buffer = ""
        self.active_blocks.clear()

    def record_event(self, event: Any, now: float | None = None) -> None:
        """Keep an event for the peek panel."""
        ts = now if now is not None else time.time()
        self.recent_events.append((ts, event))
        self.last_event_at = ts

    def note_answer(self, text: str) -> None:
        """Count the answer that ``text`` is a piece of as unread, once."""
        if text.strip() and not self.answer_counted:
            self.answer_counted = True
            self.unread_since_focus += 1

    def end_answer(self) -> None:
        """What is said after this is another answer."""
        self.answer_counted = False

    def reset_unread(self) -> None:
        self.unread_since_focus = 0

    def recent_event_payloads(self, *, seconds: float = 30.0) -> list[Any]:
        """Events from the last ``seconds`` seconds, oldest first."""
        if not self.recent_events:
            return []
        cutoff = time.time() - seconds
        return [evt for ts, evt in self.recent_events if ts >= cutoff]


__all__ = ["FooterState", "LiveRegionState"]
