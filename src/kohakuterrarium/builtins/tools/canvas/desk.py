"""Where a pearl is changed: always with its maker, whichever creature changes it."""

from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.builtins.tools.canvas.page import NO_PICTURE
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.book import KeptVersion, pearl_book
from kohakuterrarium.session.pearls.told import tell_change
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.creature.saved_pearls import SavedBook
from kohakuterrarium.terrarium.tools.context import (
    GroupToolError,
    compute_group,
    resolve_group_context,
)
from kohakuterrarium.terrarium.tools.permission import change_pearl_refusal


@dataclass(frozen=True)
class Desk:
    """The maker's pearls, and the context of a call with the maker's outputs.

    ``by`` names the creature that changes the pearl when that is not its maker, and
    ``is_there`` tells whether the maker is still in the session's team.
    """

    book: Any
    context: ToolContext
    by: str = ""
    is_there: bool = True

    def pictures(self) -> tuple[str, ToolContext | None]:
        """Where a page looks for its pictures, and what to say of one it cannot show."""
        maker = self.book.creature
        if not self.is_there:
            return f"{maker} has left, so its page shows no pictures by path", None
        if not self.by:
            return NO_PICTURE, self.context
        folder = self.context.agent.executor.working_folder
        there = replace(self.context, working_dir=folder, path_guard=None)
        return f"no such picture in {folder}, the working folder of {maker}", there

    async def tell(self, before: KeptVersion) -> None:
        """Have the maker read with its next message of what followed ``before``."""
        now = await self.book.version(before.pearl_id) if self.by else None
        if now is None or (now.ids, now.title) == (before.ids, before.title):
            return
        if self.is_there:
            await tell_change(self.context.agent, self.book, before, now, self.by)
        else:
            await self.book.leave_change(before, now, self.by)


async def desk_of(pearl_id: str, context: ToolContext) -> Desk:
    """Where the caller changes ``pearl_id``; a ``ValueError`` says why it may not."""
    own = pearl_book(context.agent)
    newest = await own.version(pearl_id)
    if newest is None or newest.creature == own.creature:
        return Desk(own, context)
    name = newest.creature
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
        return Desk(SavedBook(own.store, name), context, own.creature, False)
    theirs = replace(context, agent=maker.agent)
    return Desk(pearl_book(maker.agent), theirs, own.creature)


__all__ = ["Desk", "desk_of"]
