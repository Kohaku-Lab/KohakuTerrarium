"""Tells what of a saved team could not be brought back."""

import warnings
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.config.foreign.left_out import parts_left_out
from kohakuterrarium.session.own.resuming import CONFIG
from kohakuterrarium.terrarium.graph.manifest import ManifestCreature
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.scope import share_of

part_line = deferred("kohakuterrarium.builtins.command_words.standing:part_line")

_MISSING = {
    "llm_provider": (
        "was given its model as a Python object and uses its configured model now"
        " (pass llm= to give one again)"
    ),
    "tools": (
        "was given tools as Python objects and is without them now"
        " (agent.add_tool gives them again)"
    ),
    "plugins": (
        "was given plugins as Python objects and is without them now"
        " (agent.add_plugin gives them again)"
    ),
    CONFIG: (
        "was saved without its settings: it keeps its last system prompt and"
        " conversation, and has the default model and tools"
    ),
}


class NotRestoredWarning(UserWarning):
    """A session was opened without something its creatures had."""


class LeftOutWarning(NotRestoredWarning):
    """What only the file of a session names was left out."""


def tell_not_restored(creatures: Iterable[ManifestCreature], llm: Any) -> None:
    """Warn of the objects the ``creatures`` had; ``llm`` is the model given again."""
    lines = [
        f"{item.display_name or item.name} {_MISSING[label]}"
        for item in creatures
        for label in item.injected_runtime
        if label in _MISSING and not (label == "llm_provider" and llm is not None)
        # That its file waits to be read is told with what was left out.
        and not (label == CONFIG and share_of(item.source_ref or ""))
    ]
    if lines:
        text = "Not everything could be restored. " + "; ".join(lines) + "."
        warnings.warn(NotRestoredWarning(text), stacklevel=2)


def tell_left_out(creatures: Iterable[Any]) -> None:
    """Warn of what the ``creatures`` of a session from elsewhere go without."""
    parts = {
        part_line(part.row(), str.format)
        for creature in creatures
        for part in parts_left_out(creature.agent)
    }
    if parts:
        text = (
            "This session comes from elsewhere, and what only its file names was left"
            f" out (use_all_parts=True uses it). {'; '.join(sorted(parts))}."
        )
        warnings.warn(LeftOutWarning(text), stacklevel=2)


__all__ = [
    "LeftOutWarning",
    "NotRestoredWarning",
    "tell_left_out",
    "tell_not_restored",
]
