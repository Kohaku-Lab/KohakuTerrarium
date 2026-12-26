"""Serve a session that is spread over several nodes through one client websocket.

One stream is opened per member graph. Their frames are merged, with copies of a
channel message shown once, and input goes to the node that owns its creature. The
stream of a node that answers late joins when it opens, and is opened again for as
long as the node is connected; what is typed for a creature there until then waits.
Creatures of other sessions on the same nodes take no part.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any

from fastapi import WebSocket

from kohakuterrarium.laboratory._internal.app.heard import NodeSilentError
from kohakuterrarium.studio.attach.bridge import (
    FRAMES_PER_GROUP,
    NODE_LOST,
    NODE_LOST_CLOSE_CODE,
    next_frame,
    send_together,
)
from kohakuterrarium.studio.attach.held_inputs import ChatPlace
from kohakuterrarium.studio.attach.inputs import TypedInputs
from kohakuterrarium.studio.attach.parts import SessionParts
from kohakuterrarium.studio.attach.session_creature import earlier_names, pick_creature
from kohakuterrarium.studio.node.attach.widget_frames import WIDGET_CLIENT_FRAMES
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.channels.reading import cluster_members_for
from kohakuterrarium.terrarium.multi_node.clocks import clock_ahead, goes_on_here
from kohakuterrarium.terrarium.multi_node.late import NotYetError
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import creatures_in, unheard_in
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Between the first two tries to open the stream of a member; longer each time.
OPEN_AGAIN_SECONDS = 5.0
OPEN_AGAIN_MOST_SECONDS = 60.0

_INPUTS = ("input", "input_edit", "input_cancel", "input_send")

# Awaited once a client is attached to a creature, before its first frame.
Attached = Callable[[], Awaitable[None]]


async def nobody_waits() -> None:
    """For a client whose connection is open from the start."""


@dataclass(frozen=True)
class _Member:
    """The open stream of one member graph."""

    node_id: str
    place: ChatPlace
    stream: NodeStream

    @property
    def graph_id(self) -> str:
        return self.place.session_id


@dataclass(eq=False)
class _Coming:
    """A member graph whose stream is still to open, and the frames for it."""

    node_id: str
    place: ChatPlace
    opening: "asyncio.Future[NodeStream]"
    frames: list[dict[str, Any]] = field(default_factory=list)

    @property
    def graph_id(self) -> str:
        return self.place.session_id


class _ChannelCopies:
    """Recognises channel messages that another member has already delivered."""

    def __init__(self) -> None:
        self._seen: set[str] = set()

    def is_copy(self, frame: dict[str, Any]) -> bool:
        if frame.get("type") != "channel_message":
            return False
        key = frame.get("message_id")
        if not isinstance(key, str) or not key:
            parts = (
                frame.get(k) for k in ("channel", "sender", "content", "timestamp")
            )
            key = "|".join(map(str, parts))
        if key in self._seen:
            return True
        self._seen.add(key)
        return False


async def _forward_queue(queue: asyncio.Queue, ws: WebSocket, groups: bool) -> None:
    """Send queued frames until ``None`` arrives, which closes the websocket."""
    most = FRAMES_PER_GROUP if groups else 1
    try:
        while (frame := await queue.get()) is not None:
            frames = [frame]
            while frame is not None and len(frames) < most and not queue.empty():
                if (frame := queue.get_nowait()) is not None:
                    frames.append(frame)
            await send_together(ws, frames)
            if frame is None:
                break
        await ws.close(NODE_LOST_CLOSE_CODE, NODE_LOST)
    except Exception as e:
        logger.warning("cluster mux: forward queue error", error=str(e), exc_info=True)


async def _close_members(members: list[_Member]) -> None:
    for member in members:
        try:
            await member.stream.aclose()
        except Exception:
            logger.warning("cluster mux: aclose failed", exc_info=True)


def _open(
    service: "TerrariumService",
    node_id: str,
    place: ChatPlace,
    authority: CommandAuthority,
) -> Awaitable[NodeStream]:
    return service.node_stream(
        "attach.chat",
        place.to_args(authority),
        creature=place.creature_id,
        node=node_id,
    )


async def _roster(
    service: Any, graph_ids: set[str], is_there: Callable[[Any], Any] = bool
) -> list[Any]:
    """The creatures of a team; those of a silent machine as it listed them last."""
    found = await creatures_in(service, graph_ids, is_there)
    listed = {info.creature_id for info in found}
    return [
        *found,
        *(
            info
            for info in unheard_in(service, graph_ids)
            if info.creature_id not in listed
        ),
    ]


async def _open_at_last(
    service: Any, one: _Coming, authority: CommandAuthority
) -> _Member | None:
    """The stream of a late member, however often it is tried; None once its machine or
    its graph is gone from the team."""
    pause = OPEN_AGAIN_SECONDS
    while True:
        try:
            return _Member(one.node_id, one.place, await one.opening)
        except Exception as exc:  # noqa: BLE001 - the others of the team go on
            _note_failed(one.node_id, exc)
        if one.node_id not in service._remotes:
            return None
        await asyncio.sleep(pause)
        pause = min(2 * pause, OPEN_AGAIN_MOST_SECONDS)
        there = await _roster(service, {one.graph_id})
        members = cluster_members_for(service, one.graph_id)
        if not there or (one.node_id, one.graph_id) not in members:
            return None
        if all(info.creature_id != one.place.creature_id for info in there):
            one.place = replace(one.place, creature_id=there[0].creature_id)
        with typing_as(authority):
            one.opening = asyncio.ensure_future(
                _open(service, one.node_id, one.place, authority)
            )


async def _open_members(
    service: "TerrariumService",
    members: list[tuple[str, str]],
    entry: dict[str, str],
    bound: str,
    called: str,
    authority: CommandAuthority,
) -> tuple[list[_Member], list[_Coming]]:
    """Open the stream of every member graph that has an ``entry`` creature.

    That of the graph ``bound`` is waited for; the others that open late, or whose
    machine is silent, come second.
    """
    late = record_of(service).late
    places = [
        (node_id, ChatPlace(graph_id, entry[graph_id], called))
        for node_id, graph_id in members
        if graph_id in entry
    ]

    def open_one(node_id: str, place: ChatPlace) -> Awaitable[NodeStream]:
        opening = _open(service, node_id, place, authority)
        return opening if place.session_id == bound else late.ask(node_id, opening)

    with typing_as(authority):
        results = await ask_each((one, open_one(*one)) for one in places)
    opened, coming = [], []
    for (node_id, place), result in results:
        if isinstance(result, NotYetError):
            coming.append(_Coming(node_id, place, result.going_on))
        elif isinstance(result, NodeSilentError):
            missed = asyncio.get_running_loop().create_future()
            missed.set_exception(result)
            coming.append(_Coming(node_id, place, missed))
        elif isinstance(result, BaseException):
            _note_failed(node_id, result)
        else:
            opened.append(_Member(node_id, place, result))
    return opened, coming


def _note_failed(node_id: str, why: BaseException) -> None:
    logger.warning("cluster mux: member failed to open", node=node_id, error=str(why))


async def _give_up(coming: list[_Coming]) -> None:
    """The client left before these opened."""
    for one in coming:
        one.opening.cancel()
    for one in coming:
        with suppress(asyncio.CancelledError, Exception):
            await (await one.opening).aclose()


def _routes(
    roster: list[Any], opened: list[_Member | _Coming]
) -> dict[str, _Member | _Coming]:
    """The member stream each id or name of a creature belongs to."""
    by_graph = {member.graph_id: member for member in opened}
    routes: dict[str, _Member | _Coming] = {}
    for info in roster:
        names = {info.creature_id, info.name, *earlier_names(info)}
        for label in {*names, *getattr(info, "former_ids", ())} - {"", None}:
            target = pick_creature(roster, label)
            if target is not None and target.graph_id in by_graph:
                routes[label] = by_graph[target.graph_id]
    return routes


async def attach_io_cluster(
    websocket: WebSocket,
    service: "TerrariumService",
    primary_sid: str,
    bound_creature_id: str,
    authority: CommandAuthority = CommandAuthority(),
    attached: Attached = nobody_waits,
    parts: SessionParts | None = None,
    groups: bool = False,
) -> None:
    """Serve one client of a cluster until it leaves.

    Input follows its target; without one it goes to the creature named in the URL.
    Interactive replies go to every member, because only the router that asked knows
    the event. A lost member ends the connection, so that the client comes back to
    what is left.

    ``attached`` is awaited once the streams are open, and again for each that opens
    late; ``parts`` looks at each frame first. ``groups``: the client takes several
    frames in one message. Raises :class:`KeyError` when the cluster does not hold the
    creature or its node cannot be reached.
    """
    members_fn = getattr(service, "_cluster_members_for", None)
    members: list[tuple[str, str]] = []
    if callable(members_fn):
        try:
            members = list(members_fn(primary_sid))
        except Exception:
            members = []
    if not members:
        raise KeyError(primary_sid)

    graph_ids = {graph_id for _, graph_id in members}
    called = partial(pick_creature, name_or_id=bound_creature_id)
    roster = await _roster(service, graph_ids, called)
    bound = called(roster)
    if bound is None:
        raise KeyError(bound_creature_id)
    entry: dict[str, str] = {}
    for info in roster:
        entry.setdefault(info.graph_id, info.creature_id)
    entry[bound.graph_id] = bound.creature_id

    opened, coming = await _open_members(
        service, members, entry, bound.graph_id, bound_creature_id, authority
    )
    default = next((m for m in opened if m.graph_id == bound.graph_id), None)
    if default is None:
        await _give_up(coming)
        await _close_members(opened)
        raise KeyError(bound_creature_id)
    try:
        await attached()
    except BaseException:
        await _give_up(coming)
        await _close_members(opened)
        raise
    routes = _routes(roster, [*opened, *coming])

    queue: asyncio.Queue = asyncio.Queue()
    copies = _ChannelCopies()

    async def say(frame: dict[str, Any]) -> None:
        queue.put_nowait(frame)

    inputs = TypedInputs(service, authority, say)

    async def pump(member: _Member) -> None:
        try:
            async for frame in member.stream:
                if not inputs.came(frame) and not copies.is_copy(frame):
                    ahead = clock_ahead(service, member.node_id)
                    queue.put_nowait(goes_on_here(frame, ahead))
        except NodeLostError:
            queue.put_nowait(None)
        except Exception as exc:
            logger.warning(
                "cluster mux member ended",
                node=member.node_id,
                error=str(exc),
                exc_info=True,
            )

    async def join(one: _Coming) -> None:
        nonlocal routes
        member = await _open_at_last(service, one, authority)
        if member is None:
            # The client comes back to what is there then.
            queue.put_nowait(None)
            return
        coming.remove(one)
        opened.append(member)
        routes = {
            label: member if place is one else place for label, place in routes.items()
        }
        await attached()
        for frame in one.frames:
            await _send(inputs, member, frame)
        await pump(member)

    tasks = [asyncio.create_task(pump(member)) for member in opened]
    tasks += [asyncio.create_task(join(one)) for one in coming]
    tasks.append(asyncio.create_task(_forward_queue(queue, websocket, groups)))
    try:
        while True:
            frame = await next_frame(websocket)
            if parts is not None:
                parts.check(frame)
            if frame.get("type") in _INPUTS and _target(frame) not in {"", *routes}:
                # It may have been added since.
                called = partial(pick_creature, name_or_id=_target(frame))
                roster = await _roster(service, graph_ids, called)
                routes = _routes(roster, [*opened, *coming])
            for member in _receivers(frame, routes, default, opened, queue):
                if isinstance(member, _Member):
                    await _send(inputs, member, frame)
                elif not await inputs.hold(member.node_id, member.place, frame):
                    member.frames.append(frame)
    finally:
        for task in tasks:
            task.cancel()
        await _give_up(coming)
        await _close_members(opened)
        inputs.close()


def _target(frame: dict[str, Any]) -> str:
    """The creature a client frame names, empty for the one of the connection."""
    return str(frame.get("target") or "").strip()


def _receivers(
    frame: dict[str, Any],
    routes: dict[str, _Member | _Coming],
    default: _Member,
    opened: list[_Member],
    queue: asyncio.Queue,
) -> list[_Member | _Coming]:
    """The members a client frame goes to; an unknown target is answered at once."""
    kind = frame.get("type")
    if kind in ("ui_reply", "ui_dismiss") or kind in WIDGET_CLIENT_FRAMES:
        home = routes.get(_target(frame))
        return [home] if home is not None else opened
    if kind not in _INPUTS:
        return []
    target = _target(frame)
    if not target:
        return [default]
    if target in routes:
        return [routes[target]]
    queue.put_nowait(
        {
            "type": "error",
            "source": target,
            "content": (
                f"Cannot route to creature {target!r}: not found in this session."
            ),
            "event_id": frame.get("event_id"),
            "ts": time.time(),
        }
    )
    return []


async def _send(inputs: TypedInputs, member: _Member, frame: dict[str, Any]) -> None:
    try:
        await inputs.send(member.stream, member.place, frame)
    except Exception as exc:
        logger.warning(
            "cluster mux input forward failed", node=member.node_id, error=str(exc)
        )


__all__ = ["Attached", "attach_io_cluster", "nobody_waits"]
