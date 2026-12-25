"""What a compaction says to the user."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.core.compact.aim import IDLE
from kohakuterrarium.core.memory.compaction import NOTES_CHARS, without_block

# Events that end a compaction; both carry the tokens its summary took.
COMPACTION_ENDS = frozenset({"compact_complete", "compact_skipped"})

MEMORY_LINE = "The creature's memory follows this summary word for word."

WHILE_IDLE = "while you were away, before the model's cache of it ran out"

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


def writer_words(data: Mapping[str, Any]) -> str:
    """Which model wrote the summary and which one could not; empty when unknown."""
    name = str(data.get("llm_name") or data.get("model") or "")
    failed = data.get("failed_model")
    if not isinstance(failed, Mapping):
        return f"by {name}" if name else ""
    why = str(failed.get("error") or "").rstrip(".")
    told = f"{failed.get('model')} failed ({why})"
    return f"{told}, so {name} wrote it" if name else told


def because_words(data: Mapping[str, Any]) -> str:
    """Why the compaction began; empty when its size or a person asked for it."""
    return WHILE_IDLE if data.get("because") == IDLE else ""


def signed_summary(data: Mapping[str, Any]) -> str:
    """The summary, and below it why it was made and which model wrote it."""
    told = [f"Summary: {by}"] if (by := writer_words(data)) else []
    if why := because_words(data):
        told.insert(0, f"{why[0].upper()}{why[1:]}")
    return shown_summary(data) + (f"\n\n*{'. '.join(told)}*" if told else "")


def shown_summary(data: Mapping[str, Any]) -> str:
    """The summary of a ``compact_complete``, with a line in place of the notes."""
    text = str(data.get("summary") or "")
    summary = without_block(text, data.get(NOTES_CHARS))
    return text if summary == text else f"{summary}\n\n*{MEMORY_LINE}*"
