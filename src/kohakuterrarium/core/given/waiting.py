"""The note about recordings that a model did without, as nothing here opens them."""

from typing import Any

from kohakuterrarium.core.conversation.file_note import NEEDS_CONVERTER
from kohakuterrarium.utils.deferred import deferred_module

converter = deferred_module("kohakuterrarium.core.given.played.converter.here")


def converter_note(controller: Any) -> dict[str, Any] | None:
    """What to tell the user since the last request of ``controller``, or None."""
    given = getattr(controller, "given", None)
    names = given.take_waiting() if given is not None else []
    if not names:
        return None
    return {
        "kind": NEEDS_CONVERTER,
        "names": names,
        "size_mb": converter.CONVERTER.fetchable_mb,
    }


__all__ = ["converter_note"]
