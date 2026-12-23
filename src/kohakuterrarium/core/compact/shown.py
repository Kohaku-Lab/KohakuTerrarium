"""What a compaction says to the user."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.core.memory.compaction import NOTES_CHARS, without_block

MEMORY_LINE = "The creature's memory follows this summary word for word."

_CHANGED = "the conversation changed meanwhile"
_NOTHING = "nothing to summarize yet"
SKIPPED = {
    "too_short": _NOTHING,
    "nothing_to_compact": _NOTHING,
    "plugin_veto": "stopped by a plugin",
    "summary_failed": "the summary could not be written; nothing was changed",
    "conversation_replaced": _CHANGED,
    "conversation_changed": _CHANGED,
    "sealed": "KT was shutting down",
    "cancelled": "cancelled",
    "aborted": "cancelled",
    "error": "an error occurred",
}


def skipped_words(reason: str) -> str:
    """Why a compaction did not happen; an unknown reason as it is."""
    return SKIPPED.get(reason, reason) or "skipped"


def shown_summary(data: Mapping[str, Any]) -> str:
    """The summary of a ``compact_complete``, with a line in place of the notes."""
    text = str(data.get("summary") or "")
    summary = without_block(text, data.get(NOTES_CHARS))
    return text if summary == text else f"{summary}\n\n*{MEMORY_LINE}*"
