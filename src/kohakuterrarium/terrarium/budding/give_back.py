"""Take a bud back: what it learned goes to its original as one message, and it leaves."""

import asyncio
from typing import TYPE_CHECKING

from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.terrarium.budding.descent import graph_original
from kohakuterrarium.terrarium.budding.folder import OwnFolder, tidy
from kohakuterrarium.terrarium.budding.words import give_back as asks, given_back
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.creature.kept_inputs import run_detached
from kohakuterrarium.terrarium.tools.deliver import deliver_direct
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

GIVE_BACK_KIND = "give_back"


async def give_back(engine: "Terrarium", creature: Creature) -> Creature:
    """Have a bud write down what its original should know; returns the original.

    That is a turn of the bud. When it is over the original has the text and the bud is
    removed, but for a turn without a text, after which it stays.
    """
    if creature.descent is None:
        raise InvalidRequestError(f"{creature.name} is no bud.")
    original = graph_original(creature)
    if original is None:
        raise InvalidRequestError(
            f"{creature.descent.name}, which {creature.name} is a bud of, is not here "
            "any more."
        )
    if creature.giving_back:
        raise ConflictError(f"{creature.name} is on its way back already.")
    creature.giving_back = True
    try:
        await engine.wake(creature)
        reply = ReplyCapture()
        deliver_direct(
            original, creature, asks(original.name), GIVE_BACK_KIND, reply=reply
        )
    except BaseException:
        creature.giving_back = False
        raise
    run_detached(_hand_over(engine, creature, reply))
    return original


async def _hand_over(
    engine: "Terrarium", creature: Creature, reply: ReplyCapture
) -> None:
    try:
        text = await _written(reply)
        original = graph_original(creature)
        if not text or original is None or creature.creature_id not in engine:
            logger.warning("A bud gave nothing back and stays", bud=creature.name)
            return
        await engine.stop(creature)
        told = given_back(text, await _leave_folder(creature))
        deliver_direct(creature, original, told, "group_send")
        await until_kept(original.agent)
        await engine.wake(original)
        await engine.remove_creature(creature)
    finally:
        creature.giving_back = False


async def _leave_folder(creature: Creature) -> OwnFolder | None:
    """Remove the copy that the bud worked in, or return it when work is left in it."""
    descent, store = creature.descent, creature.agent.session_store
    if descent.own is None:
        return None
    is_its_own = descent.session == str(store.meta.get("session_id") or "")
    if is_its_own and await asyncio.to_thread(tidy, descent.own):
        return None
    return descent.own


async def _written(reply: ReplyCapture) -> str:
    if not reply.joined:
        reply.close()
    parts = []
    while (chunk := await reply.chunks.get()) is not None:
        parts.append(chunk)
    return "".join(parts).strip()


__all__ = ["GIVE_BACK_KIND", "give_back"]
