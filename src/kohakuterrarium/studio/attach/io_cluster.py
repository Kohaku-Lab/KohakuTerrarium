"""Serve a session that is spread over several nodes through one client websocket.

One stream is opened per member graph. Their frames are merged, with copies of a
channel message shown once, and input goes to the node that owns its creature.
Creatures of other sessions on the same nodes take no part.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from fastapi import WebSocket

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
from kohakuterrarium.terrarium.multi_node.clocks import clock_ahead, goes_on_here
from kohakuterrarium.terrarium.multi_node.routing import creatures_in
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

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


async def _open_members(
    service: "TerrariumService",
    members: list[tuple[str, str]],
    entry: dict[str, str],
    called: str,
    authority: CommandAuthority,
) -> list[_Member]:
    """Open the stream of every member graph that has an ``entry`` creature."""

    async def open_one(node_id: str, graph_id: str) -> _Member:
        place = ChatPlace(graph_id, entry[graph_id], called)
        stream = await service.node_stream(
            "attach.chat",
            place.to_args(authority),
            creature=place.creature_id,
            node=node_id,
        )
        return _Member(node_id, place, stream)

    wanted = [member for member in members if member[1] in entry]
    with typing_as(authority):
        results = await asyncio.gather(
            *(open_one(*member) for member in wanted), return_exceptions=True
        )
    for (node_id, _), result in zip(wanted, results):
        if isinstance(result, BaseException):
            logger.warning(
                "cluster mux: member failed to open", node=node_id, error=str(result)
            )
    return [result for result in results if isinstance(result, _Member)]


def _routes(roster: list[Any], opened: list[_Member]) -> dict[str, _Member]:
    """The member stream each id or name of a creature belongs to."""
    by_graph = {member.graph_id: member for member in opened}
    routes: dict[str, _Member] = {}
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

    ``attached`` is awaited once every stream is open, and ``parts`` looks at each
    frame first. ``groups``: the client takes several frames in one message. Raises
    :class:`KeyError` when the cluster does not hold the creature or its node cannot be
    reached.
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
    roster = await creatures_in(service, graph_ids)
    bound = pick_creature(roster, bound_creature_id)
    if bound is None:
        raise KeyError(bound_creature_id)
    entry: dict[str, str] = {}
    for info in roster:
        entry.setdefault(info.graph_id, info.creature_id)
    entry[bound.graph_id] = bound.creature_id

    opened = await _open_members(service, members, entry, bound_creature_id, authority)
    default = next((m for m in opened if m.graph_id == bound.graph_id), None)
    if default is None:
        await _close_members(opened)
        raise KeyError(bound_creature_id)
    try:
        await attached()
    except BaseException:
        await _close_members(opened)
        raise
    routes = _routes(roster, opened)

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

    tasks = [asyncio.create_task(pump(member)) for member in opened]
    tasks.append(asyncio.create_task(_forward_queue(queue, websocket, groups)))
    try:
        while True:
            frame = await next_frame(websocket)
            if parts is not None:
                parts.check(frame)
            if frame.get("type") in _INPUTS and _target(frame) not in {"", *routes}:
                # It may have been added since.
                routes = _routes(await creatures_in(service, graph_ids), opened)
            for member in _receivers(frame, routes, default, opened, queue):
                await _send(inputs, member, frame)
    finally:
        for task in tasks:
            task.cancel()
        await _close_members(opened)
        inputs.close()


def _target(frame: dict[str, Any]) -> str:
    """The creature a client frame names, empty for the one of the connection."""
    return str(frame.get("target") or "").strip()


def _receivers(
    frame: dict[str, Any],
    routes: dict[str, _Member],
    default: _Member,
    opened: list[_Member],
    queue: asyncio.Queue,
) -> list[_Member]:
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
