"""How long a conversation may get with a model, where somebody keeps it to a length.

Such a length is one number that stays through every change of the model; 0 is all that
the model can hold. The selector of the model then names no context of its own.
"""

from dataclasses import replace

from kohakuterrarium.llm.profiles.backend_registry import bound_backend
from kohakuterrarium.llm.profiles.context import (
    CONTEXT_SELECTION_KEY,
    context_size_or_none,
    format_context_size,
)
from kohakuterrarium.llm.profiles.resolve import (
    _get_preset_definition as get_preset_definition,
)
from kohakuterrarium.llm.profiles.resolve import (
    profile_to_identifier,
    resolve_controller_llm,
)

# The length where nobody chose one.
USUAL_LENGTH = 200_000


def room_for(length: int, own: int, window: int | None) -> int:
    """The context a model works with for ``length``.

    ``own`` is what its preset works with, ``window`` what the model can hold; only a
    length that somebody chose takes more than ``own``.
    """
    if length == USUAL_LENGTH or 0 < length <= own:
        return own
    most = max(own, window or 0)
    return min(length or most, most)


def length_held(length: int, own: int, window: int | None) -> int:
    """How long the conversation gets with such a model."""
    room = room_for(length, own, window)
    return min(length or room, room)


def split_length(selector: str) -> tuple[str, int]:
    """``selector`` without its context, and that context; 0 where it names none.

    A context stays in the selector when the model gets it by nothing else, such as one
    larger than KT knows the model to hold. Raises ValueError for options that the model
    does not have.
    """
    if "@" not in selector:
        return selector, 0
    profile = resolve_controller_llm({}, llm=selector)
    if profile is None or bound_backend(profile.backend_type) is not None:
        return selector, 0
    options = dict(profile.selected_variations)
    size = context_size_or_none(options.pop(CONTEXT_SELECTION_KEY, ""))
    preset = get_preset_definition(profile.name, profile.provider)
    groups = preset.variation_groups if preset is not None else None
    if not size or CONTEXT_SELECTION_KEY in (groups or {}):
        return selector, 0
    bare = profile_to_identifier(replace(profile, selected_variations=options))
    plain = resolve_controller_llm({}, llm=bare)
    held = length_held(size, plain.max_context, plain.context_window) if plain else 0
    return (bare if held == size else profile_to_identifier(profile)), size


def with_context(selector: str, context: int) -> str:
    """``selector``, which :func:`split_length` gave, with this context; 0 for none."""
    base, _, options = selector.partition("@")
    parts = [
        part
        for part in options.split(",")
        if part and part.partition("=")[0] != CONTEXT_SELECTION_KEY
    ]
    if context:
        parts.append(f"{CONTEXT_SELECTION_KEY}={format_context_size(context)}")
    return f"{base}@{','.join(parts)}" if parts else base


__all__ = [
    "USUAL_LENGTH",
    "length_held",
    "room_for",
    "split_length",
    "with_context",
]
