"""The recent output of a creature, kept in memory (``output_log`` of a recipe)."""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from kohakuterrarium.modules.output.base import BaseOutputModule

_TEXT_TYPES = ("text", "stream_flush")


@dataclass
class LogEntry:
    """A single entry in the output log."""

    timestamp: datetime
    content: str
    entry_type: str = "text"  # "text", "stream_flush", "activity"
    metadata: dict[str, Any] = field(default_factory=dict)

    def preview(self, max_len: int = 100) -> str:
        """Return a truncated preview of the content."""
        if len(self.content) <= max_len:
            return self.content
        return self.content[:max_len] + "..."


class OutputLogCapture(BaseOutputModule):
    """Keep the newest ``max_entries`` texts and activities of a creature.

    It listens beside the other outputs of an output router. Streamed text
    becomes one entry when it is flushed; whole texts and activities are kept
    at once.
    """

    def __init__(self, max_entries: int = 100):
        super().__init__()
        self.max_entries = max(0, max_entries)
        self._entries: deque[LogEntry] = deque(maxlen=self.max_entries)
        self._streamed: list[str] = []

    def _keep(self, content: str, entry_type: str, **metadata: Any) -> None:
        self._entries.append(LogEntry(datetime.now(), content, entry_type, metadata))

    async def write(self, content: str) -> None:
        """Keep a whole text."""
        if content:
            self._keep(content, "text")

    async def write_stream(self, chunk: str) -> None:
        """Collect a part of a text until the next flush."""
        if chunk:
            self._streamed.append(chunk)

    async def flush(self) -> None:
        """Keep the text streamed since the last flush."""
        if self._streamed:
            content = "".join(self._streamed)
            self._streamed.clear()
            self._keep(content, "stream_flush")

    async def on_processing_end(self) -> None:
        """Keep what the turn said last."""
        await self.flush()

    def on_activity(self, activity_type: str, detail: str) -> None:
        """Keep an activity, such as a tool call."""
        self._keep(detail, "activity", activity_type=activity_type)

    def get_entries(
        self,
        last_n: int = 20,
        entry_type: str | None = None,
    ) -> list[LogEntry]:
        """The newest ``last_n`` entries, oldest first, of one type or of all."""
        return _newest(
            [e for e in self._entries if entry_type in (None, e.entry_type)], last_n
        )

    def get_text(self, last_n: int = 10) -> str:
        """The newest ``last_n`` texts, one below the other, without activities."""
        texts = [e.content for e in self._entries if e.entry_type in _TEXT_TYPES]
        return "\n".join(_newest(texts, last_n))

    def clear(self) -> None:
        """Clear the log buffer."""
        self._entries.clear()
        self._streamed.clear()

    @property
    def entry_count(self) -> int:
        """Number of entries currently in the log."""
        return len(self._entries)


def _newest(items: list, count: int) -> list:
    return items[-count:] if count > 0 else []
