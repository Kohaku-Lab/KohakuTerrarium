"""What a guest says: to a creature, to a channel or to the person in the session."""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.tools.ask.shown import shelf_of
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.events import create_creature_output_event
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.model import in_full
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.terrarium.creature.naming import graph_members
from kohakuterrarium.terrarium.creature.ops import wire_creature_on_engine
from kohakuterrarium.terrarium.graph.identity import (
    GraphIdentityError,
    resolve_local_graph_target,
)
from kohakuterrarium.terrarium.guest.seat import record_of
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.deliver import deliver_direct
from kohakuterrarium.terrarium.tools.permission import join_refusal
from kohakuterrarium.terrarium.wiring.output import inbound_notice
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

ask_from_outside = deferred(
    "kohakuterrarium.builtins.tools.ask.outside:ask_from_outside"
)
guests = deferred_module("kohakuterrarium.external.guest")

logger = get_logger(__name__)

NO_TEXT = "(finished without a written answer)"

# Answers still on their way, kept referenced until they arrive.
_awaited: set[asyncio.Task] = set()


async def send(
    engine: "Terrarium",
    guest: "Creature",
    to: str,
    text: str,
    *,
    ask: bool = False,
    reply_to: str = "",
) -> dict[str, Any]:
    """Send ``text`` to ``@name``, ``#channel`` or ``@user``.

    With ``ask`` the text the creature answers with comes back to the guest as a
    message whose ``reply_to`` is the returned id. ``reply_to`` is the id, whole or
    short, of the channel message this one answers.
    """
    if not text.strip():
        raise InvalidRequestError("The message is empty.")
    if to.startswith("#"):
        if ask:
            raise InvalidRequestError("Ask one creature by name, not a channel.")
        return await _to_channel(engine, guest, to[1:], text, reply_to)
    if reply_to:
        raise InvalidRequestError("Only a message of a channel is answered by its id.")
    name = to.removeprefix("@")
    if name == guests.TO_USER:
        message_id = _record(guest, guests.TO_USER, text)
        await guest.agent._process_event(guests.guest_says(text))
        return {"id": message_id, "to": "user"}
    return await _to_creature(engine, guest, name, text, ask=ask)


async def ask_user(guest: "Creature", body: dict[str, Any]) -> dict[str, Any]:
    """Put a question or finished work to the user, in the guest's own chat."""
    agent = guest.agent

    async def put(question: OutputEvent) -> None:
        spec = question.payload
        asks = f"asks {spec['question_id']}: {in_full(spec, every_call=True)}"
        _record(guest, guests.TO_USER, asks)
        await agent.put_question(question)

    desk = agent.output_router.widgets.questions
    return await ask_from_outside(body, desk, shelf_of(agent), put)


def _record(guest: "Creature", to: str, text: str) -> str:
    return record_of(guest).save_direct(
        guest.name, to, text, sender_id=guest.creature_id
    )


async def _show(guest: "Creature", to: str, text: str) -> None:
    """Show in the guest's own chat what it sent elsewhere."""
    await guest.agent._process_event(guests.guest_says(f"{to} {text}", to=to))


def find_channel(engine: "Terrarium", guest: "Creature", channel: str) -> None:
    """Raise when the guest's graph has no such channel, naming those it has."""
    channels = engine.get_graph(guest.graph_id).channels
    if channel not in channels:
        names = ", ".join(f"#{name}" for name in sorted(channels)) or "none"
        raise NotFoundError(f"There is no channel #{channel}. Channels: {names}")


def may_join(engine: "Terrarium", guest: "Creature", channel: str) -> None:
    """Raise when a creature of the guest's kind could not join ``channel``."""
    context = GroupContext(engine, guest, engine.get_graph(guest.graph_id))
    refusal = join_refusal(context, (guest,), channel)
    if refusal:
        raise InvalidRequestError(refusal)


async def _to_channel(
    engine: "Terrarium", guest: "Creature", channel: str, text: str, reply_to: str
) -> dict[str, Any]:
    graph = engine.get_graph(guest.graph_id)
    find_channel(engine, guest, channel)
    if channel not in guest.send_channels:
        may_join(engine, guest, channel)
        wire_creature_on_engine(
            engine, graph.graph_id, guest.creature_id, channel, "send"
        )
    live = engine._environments[graph.graph_id].shared_channels.get(channel)
    if live is None:
        raise NotFoundError(f"The channel #{channel} is not open.")
    message = ChannelMessage(
        sender=guest.name,
        sender_id=guest.creature_id,
        content=text,
        reply_to=reply_to.removeprefix("#") or None,
    )
    await live.send(message)
    record = record_of(guest)
    if record.in_memory:
        record.save_heard(
            channel, {**message.fields(), "ts": message.timestamp.timestamp()}
        )
    await _show(guest, f"#{channel}", text)
    return {
        "id": message.message_id,
        "to": f"#{channel}",
        "quoted": message.quote is not None,
    }


async def _to_creature(
    engine: "Terrarium", guest: "Creature", name: str, text: str, *, ask: bool
) -> dict[str, Any]:
    target = find_creature(engine, guest, name)
    if not target.is_running:
        raise InvalidRequestError(f"{target.name} is stopped.")
    message_id = _record(guest, target.name, text)
    reply = ReplyCapture() if ask else None
    deliver_direct(guest, target, text, "group_send", reply=reply)
    if reply is not None:
        answer = asyncio.create_task(
            _return_answer(guest, target, reply, message_id),
            name=f"guest-answer-{message_id}",
        )
        _awaited.add(answer)
        answer.add_done_callback(_awaited.discard)
    await until_kept(target.agent)
    await _show(guest, f"@{target.name}", text)
    return {"id": message_id, "to": target.name}


def find_creature(engine: "Terrarium", guest: "Creature", name: str) -> "Creature":
    """By its name or id, or by that of its config when only one here has it."""
    try:
        found = resolve_local_graph_target(
            engine._topology,
            engine._creatures,
            caller_id=guest.creature_id,
            target=name,
        )
    except GraphIdentityError as exc:
        others = [c for c in graph_members(engine, guest.graph_id) if c is not guest]
        made_of = [c for c in others if c.config_name == name]
        if len(made_of) == 1:
            return made_of[0]
        names = ", ".join(c.name for c in others)
        raise NotFoundError(f"There is no creature {name}. Here: {names}") from exc
    if found.target_id == guest.creature_id:
        raise InvalidRequestError("This is your own name.")
    return engine._creatures[found.target_id]


async def answer_text(reply: ReplyCapture) -> str:
    """What was written in the turn a question caused, once that turn is over."""
    if not reply.joined:
        reply.close()
    parts = []
    while (chunk := await reply.chunks.get()) is not None:
        parts.append(chunk)
    return "".join(parts).strip() or NO_TEXT


async def _return_answer(
    guest: "Creature",
    target: "Creature",
    reply: ReplyCapture,
    asked: str,
) -> None:
    """Hand the guest the text of the turn its question caused."""
    text = await answer_text(reply)
    event = create_creature_output_event(
        source=target.name,
        target=guest.name,
        content=text,
        source_event_type="answer",
    )
    event.context["reply_to"] = asked
    event.notice = inbound_notice(
        source=target.name,
        to=guest.name,
        content=text,
        with_content=True,
        source_event_type="answer",
        turn_index=0,
    )
    guest.agent.post_event(event)
