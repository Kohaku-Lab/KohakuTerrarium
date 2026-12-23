"""Slips on a user message that only the model reads.

A message keeps its slips in metadata as ``[position, text]`` pairs, and they are
inserted into its content when a model request is built. A position is a character
offset in string content and a part index in list content.
"""

import re
from typing import Any

SLIPS_KEY = "slips"
_OLD_SLIPS_KEY = "model_notes"

WORKING_SLIP = (
    "[The user sent the following while you were working. Your current tasks still "
    "stand unless the user says otherwise or stops you.]"
)
_WORKING_SLIP_RE = re.compile(
    r"\[The user sent the following while you were working\..*?stops you\.\]",
    re.DOTALL,
)


def slips_metadata(slips: list[list[Any]]) -> dict[str, Any]:
    """Message metadata that carries ``slips``; empty when there are none."""
    return {SLIPS_KEY: slips} if slips else {}


def loaded_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Return saved message metadata with its slips under ``SLIPS_KEY``."""
    if not metadata or _OLD_SLIPS_KEY not in metadata:
        return metadata or {}
    slips = metadata[_OLD_SLIPS_KEY]
    kept = {k: v for k, v in metadata.items() if k != _OLD_SLIPS_KEY}
    return {SLIPS_KEY: slips, **kept}


def loaded_messages(messages: list[Any]) -> list[Any]:
    """Return a saved conversation with its slips under ``SLIPS_KEY``."""
    return [
        (
            {**message, "metadata": loaded_metadata(message["metadata"])}
            if isinstance(message, dict) and isinstance(message.get("metadata"), dict)
            else message
        )
        for message in messages
    ]


def render_slips(content: Any, slips: list[list[Any]] | None) -> Any:
    """Return ``content`` as the model reads it, leaving the original untouched."""
    if not slips or not isinstance(content, (str, list)):
        return content
    pieces: list[Any] = []
    start = 0
    for position, text in slips:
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


def slips_after_drop(slips: list[list[Any]], kept: list[bool]) -> list[list[Any]]:
    """Return ``slips`` at their positions once the parts not ``kept`` are gone."""
    return [[sum(kept[:position]), text] for position, text in slips]


def without_slip_text(text: str) -> str:
    """Return ``text`` without the slips it quotes."""
    return _WORKING_SLIP_RE.sub("", text)


def without_slips(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return stored messages without the slips, for readers other than the model."""
    cleaned = []
    for message in messages:
        metadata = message.get("metadata")
        if isinstance(metadata, dict) and SLIPS_KEY in metadata:
            metadata = {k: v for k, v in metadata.items() if k != SLIPS_KEY}
            message = {k: v for k, v in message.items() if k != "metadata"}
            if metadata:
                message["metadata"] = metadata
        cleaned.append(message)
    return cleaned
