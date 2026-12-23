"""Notes on a user message that only the model reads.

A message keeps its notes in metadata as ``[position, text]`` pairs, and they are
inserted into its content when a model request is built. A position is a character
offset in string content and a part index in list content.
"""

import re
from typing import Any

MODEL_NOTES_KEY = "model_notes"

WORKING_NOTE = (
    "[The user sent the following while you were working. Your current tasks still "
    "stand unless the user says otherwise or stops you.]"
)
_WORKING_NOTE_RE = re.compile(
    r"\[The user sent the following while you were working\..*?stops you\.\]",
    re.DOTALL,
)


def notes_metadata(notes: list[list[Any]]) -> dict[str, Any]:
    """Message metadata that carries ``notes``; empty when there are none."""
    return {MODEL_NOTES_KEY: notes} if notes else {}


def render_model_notes(content: Any, notes: list[list[Any]] | None) -> Any:
    """Return ``content`` as the model reads it, leaving the original untouched."""
    if not notes or not isinstance(content, (str, list)):
        return content
    pieces: list[Any] = []
    start = 0
    for position, text in notes:
        end = min(max(position, start), len(content))
        pieces.append(content[start:end])
        pieces.append(
            text if isinstance(content, str) else [{"type": "text", "text": text}]
        )
        start = end
    pieces.append(content[start:])
    if isinstance(content, str):
        return "".join(pieces)
    return [part for piece in pieces for part in piece]


def notes_after_drop(notes: list[list[Any]], kept: list[bool]) -> list[list[Any]]:
    """Return ``notes`` at their positions once the parts not ``kept`` are gone."""
    return [[sum(kept[:position]), text] for position, text in notes]


def without_note_text(text: str) -> str:
    """Return ``text`` without the notes it quotes."""
    return _WORKING_NOTE_RE.sub("", text)


def without_model_notes(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return stored messages without the notes, for readers other than the model."""
    cleaned = []
    for message in messages:
        metadata = message.get("metadata")
        if isinstance(metadata, dict) and MODEL_NOTES_KEY in metadata:
            metadata = {k: v for k, v in metadata.items() if k != MODEL_NOTES_KEY}
            message = {k: v for k, v in message.items() if k != "metadata"}
            if metadata:
                message["metadata"] = metadata
        cleaned.append(message)
    return cleaned
