"""Where a pearl is changed: always with its maker, whichever creature changes it."""

from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.builtins.tools.canvas.page import NO_PICTURE
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.book import KeptVersion, pearl_book
from kohakuterrarium.session.pearls.told import tell_change
from kohakuterrarium.terrarium.creature.host_resources import engine_of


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
    engine = engine_of(context)
    if engine is None:
        raise ValueError(f"{name} made this pearl; make one of your own")
    book, maker = engine.pearls_of(name, context)
    if maker is None:
        return Desk(book, context, own.creature, False)
    return Desk(book, replace(context, agent=maker), own.creature)


__all__ = ["Desk", "desk_of"]
