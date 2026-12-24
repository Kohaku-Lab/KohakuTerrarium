"""The pearls of a creature, for another one of its group that changes them."""

from typing import Any

from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.book import pearl_book
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.creature.saved_pearls import SavedBook
from kohakuterrarium.terrarium.tools.context import (
    GroupToolError,
    compute_group,
    resolve_group_context,
)
from kohakuterrarium.terrarium.tools.permission import change_pearl_refusal


def pearls_of(name: str, context: ToolContext) -> tuple[Any, Any | None]:
    """The book of ``name`` and its agent, None once it has left the group.

    A ``ValueError`` says why the caller may not change them.
    """
    try:
        group = resolve_group_context(context)
    except GroupToolError:
        raise ValueError(f"{name} made this pearl; make one of your own") from None
    maker = next(
        (one for one in compute_group(group).values() if record_key(one) == name), None
    )
    if refusal := change_pearl_refusal(group, maker, name):
        raise ValueError(refusal)
    if maker is None:
        return SavedBook(pearl_book(context.agent).store, name), None
    return pearl_book(maker.agent), maker.agent


__all__ = ["pearls_of"]
