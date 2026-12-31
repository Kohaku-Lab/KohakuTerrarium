"""Give an agent outside KT a place in a graph, and take it back."""

import asyncio
import weakref
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.external.types import ExternalInput, is_guest
from kohakuterrarium.modules.output.questions.model import (
    ANSWER_PREFIX,
    split_version_id,
)
from kohakuterrarium.modules.trigger.channel_text import without_earlier
from kohakuterrarium.session.creature_ids import next_free
from kohakuterrarium.session.resume.async_flow import inject_saved_state_async
from kohakuterrarium.session.store.records.guests import places_of
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.creature.ops import wire_creature_on_engine
from kohakuterrarium.terrarium.graph.identity import creature_name_aliases
from kohakuterrarium.terrarium.guest.given import with_files
from kohakuterrarium.terrarium.guest.record import GuestRecord, MemoryRows, now
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.limits import current_limits, under
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

asking = deferred_module("kohakuterrarium.builtins.tools.ask.outside")
GuestCreature = deferred("kohakuterrarium.external.guest:GuestCreature")

logger = get_logger(__name__)

#: A guest that sent nothing for this long has gone, unless it asks the user something
#: or has not read what the user wrote.
LEAVES_AFTER = 1800.0
_LOOKS_EVERY = 60.0
_RESERVED_NAMES = frozenset({"user", "root"})
_DESCRIPTION = "An agent outside KT, connected through kt-link."

_locks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def guest_name(engine: "Terrarium", wanted: str, avoid: list[str]) -> str:
    """``wanted`` as a name no creature of the engine and nobody in ``avoid`` has."""
    name = "".join("-" if ch.isspace() or ch in "#@:/" else ch for ch in wanted.strip())
    taken = {
        alias for c in engine.list_creatures() for alias in creature_name_aliases(c)
    }
    return next_free(name[:40] or "guest", taken | _RESERVED_NAMES | set(avoid))


def record_of(creature: Creature) -> GuestRecord:
    """The messages the guest in this seat can read."""
    return creature.agent.record


async def take_seat(
    engine: "Terrarium",
    graph_id: str,
    *,
    guest_id: str,
    name: str,
    privileged: bool = False,
    avoid: list[str] | None = None,
) -> Creature:
    """Seat the guest ``guest_id`` in a graph; the seat it already has is kept."""
    async with _locks.setdefault(engine, asyncio.Lock()):
        seated = engine._creatures.get(guest_id)
        if seated is not None:
            return seated
        graph = engine.get_graph(graph_id)
        neighbour = engine.get_creature(graph.resident_ids[0])
        free = guest_name(engine, name, avoid or [])
        with under(engine.limits_for_new(neighbour.creature_id)):
            creature = _build(guest_id, free, neighbour.build_pwd)
        await engine.add_creature(
            creature, graph=graph_id, session=False, is_privileged=privileged
        )
        await _join_session(engine, creature)
        hear_channels(engine, creature)
        creature.agent.watcher = asyncio.create_task(
            _leave_after_silence(engine, creature), name=f"guest-watch-{guest_id}"
        )
        return creature


def _build(guest_id: str, name: str, pwd: str) -> Creature:
    config = AgentConfig(
        name=name,
        system_prompt=_DESCRIPTION,
        include_tools_in_prompt=False,
        include_hints_in_prompt=False,
        fork_enabled=False,
        project_subagents=False,
    )
    agent = GuestCreature(
        config, input_module=NoneInput(), output_module=NoneOutput(), pwd=pwd or None
    )
    creature = Creature(
        creature_id=guest_id,
        name=name,
        agent=agent,
        config=config,
        config_name=name,
        build_pwd=pwd,
    )
    questions = agent.output_router.widgets.questions
    questions.outside, questions.closes_with = True, asking.CLOSES_WITH
    agent.record = GuestRecord(creature, MemoryRows())
    agent.on_direct = lambda item: _record_arrival(creature, item)
    return creature


def _record_arrival(creature: Creature, item: ExternalInput) -> None:
    """Keep what reached the seat, unless the session already has it."""
    record = record_of(creature)
    sender = item.sender or item.source
    if item.channel:
        if note := without_earlier(item.metadata.get("note") or ""):
            creature.agent.note_under(item.metadata["message_id"], note)
        if record.in_memory:
            known = ("message_id", "sender_id", "reply_to", "quote")
            message = {key: item.metadata.get(key) for key in known}
            message["content"] = item.metadata.get("raw_content", item.text)
            message["ts"] = item.metadata.get("sent_at") or now()
            record.save_heard(item.channel, {"sender": sender, **message})
        return
    if item.kind == "user_input":
        sender = "user"
    record.save_direct(
        sender,
        creature.name,
        with_files(item.text, item.files),
        reply_to=str(item.metadata.get("reply_to") or _answered_question(item)),
    )


def _answered_question(item: ExternalInput) -> str:
    """The id of the question that a message answers, "" for any other message."""
    sent_as = str(item.metadata.get("pending_id") or "")
    answered = split_version_id(sent_as.removeprefix(ANSWER_PREFIX))
    return answered[0] if answered else ""


async def _join_session(engine: "Terrarium", creature: Creature) -> None:
    """Record into the graph's session, continuing what an earlier visit recorded."""
    store = engine._session_stores.get(creature.graph_id)
    if store is None or getattr(store, "_closed", False):
        return
    key = record_key(creature)
    if store.event_sequence(key) > 0:
        await inject_saved_state_async(creature.agent, store, key)
    creature.agent.attach_session_store(store)
    await store.run(store.note_guests, places_of([creature]))


def hear_channels(engine: "Terrarium", creature: Creature) -> None:
    """Wire the guest to the open channels it has not met; it may drop any later."""
    graph = engine._topology.graphs.get(creature.graph_id)
    if graph is None:
        return
    known = creature.agent.known_channels
    new = [
        n for n, info in graph.channels.items() if n not in known and not info.closed
    ]
    for channel in new:
        known.add(channel)
        for direction in ("listen", "send"):
            wire_creature_on_engine(
                engine, graph.graph_id, creature.creature_id, channel, direction
            )
        # The trigger subscribes only once its task runs; nothing said before is missed.
        live = engine._environments[graph.graph_id].shared_channels.get(channel)
        live.subscribe(f"{record_key(creature)}_{channel}")


async def leave(engine: "Terrarium", creature: Creature) -> None:
    """Give the seat back; the guest may come again."""
    if engine._creatures.get(creature.creature_id) is creature:
        creature.agent.left = True
        await engine.remove_creature(creature)


async def give_up(engine: "Terrarium", creature: Creature) -> None:
    """Leave for good: the session does not know the guest any more."""
    store = engine._session_stores.get(creature.graph_id)
    if store is not None and not getattr(store, "_closed", False):
        await store.run(store.forget_guest, creature.creature_id)
    await leave(engine, creature)


async def seat_who_asks(engine: "Terrarium", graph_id: str) -> None:
    """Seat the guests again that ask the user something in a session just resumed.

    The user can answer before they come back, and they read it then.
    """
    store = engine._session_stores.get(graph_id)
    if store is None:
        return
    asks = store.open_questions_noted()
    for guest_id, place in store.guests_noted().items():
        rows = asks.get(place["name"])
        if not rows or guest_id in engine._creatures:
            continue
        try:
            guest = await take_seat(engine, graph_id, guest_id=guest_id, **place)
        except Exception:  # noqa: BLE001 - the session runs without it
            logger.exception("A guest has no seat", guest=place["name"])
            continue
        guest.agent.was_here(max(row["asked_at"] for row in rows))


async def _leave_after_silence(engine: "Terrarium", creature: Creature) -> None:
    while engine._creatures.get(creature.creature_id) is creature:
        graph = engine._topology.graphs.get(creature.graph_id)
        alone = graph is not None and not graph.resident_ids
        agent = creature.agent
        # What it asks and what the user wrote to it stand in its chat.
        open_still = (
            agent.output_router.widgets.questions.own() or agent.presence()["unheard"]
        )
        if alone or (not open_still and agent.idle_for > LEAVES_AFTER):
            logger.info("Guest left", guest=creature.name, alone=alone)
            await leave(engine, creature)
            return
        await asyncio.sleep(_LOOKS_EVERY)


def seat_of(engine: "Terrarium", guest_id: str) -> Creature | None:
    """The seated guest ``guest_id``, or None while it is away."""
    creature = engine._creatures.get(guest_id)
    return creature if creature is not None and is_guest(creature) else None


def follow_limits(engine: "Terrarium", creature: Creature) -> None:
    """Hold a seated guest to limits that its account got since it came."""
    limits = engine.limits or current_limits()
    if limits is not None:
        creature.agent.limits = creature.agent.executor.limits = limits


def seats(engine: "Terrarium") -> list[dict[str, Any]]:
    """Every seated guest of the engine and what is known about it."""
    return [
        {
            "guest_id": c.creature_id,
            "name": c.name,
            "graph_id": c.graph_id,
            "is_privileged": c.is_privileged,
            **c.agent.presence(),
        }
        for c in engine.list_creatures()
        if is_guest(c)
    ]
