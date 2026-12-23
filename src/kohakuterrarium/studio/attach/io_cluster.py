"""Multiplex cluster-worker attachments through one client websocket.

A cluster must appear as one session even though creature routers and channel
replicas are worker-local. One remote stream is opened per member graph; outbound
frames are merged with replicated channel messages deduplicated, while targeted
input is sent to the worker that owns the named creature. Creatures of other
sessions on the same workers take no part.
"""

import asyncio
import time
from typing import Any

from fastapi import WebSocket

from kohakuterrarium.laboratory.streams import RemoteStream
from kohakuterrarium.studio.attach.session_creature import earlier_names, pick_creature
from kohakuterrarium.studio.attach.widget_frames import WIDGET_CLIENT_FRAMES
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def _forward_queue(queue: asyncio.Queue, ws: WebSocket) -> None:
    """Forward queued frames until the shutdown sentinel arrives."""
    try:
        while True:
            msg = await queue.get()
            if msg is None:
                break
            await ws.send_json(msg)
    except Exception as e:
        logger.warning("cluster mux: forward queue error", error=str(e), exc_info=True)


async def _forward_client_frame(
    service: Any,
    data: dict[str, Any],
    target_routes: dict[str, tuple[str, str, RemoteStream]],
    default_route: tuple[str, str, RemoteStream] | None,
) -> bool:
    """Forward one input operation to the worker that owns its target."""
    if data.get("type") not in {"input", "input_edit", "input_cancel"}:
        return False
    target_name = (data.get("target") or "").strip()
    route = target_routes.get(target_name) if target_name else default_route
    if route is None:
        route = default_route
    if route is None:
        return True
    node_id, _member_sid, remote_stream = route
    await service.host.request(
        to_node=node_id,
        namespace="terrarium.attach",
        type="input",
        body={"stream_id": remote_stream.stream_id, "frame": data},
        timeout=10.0,
    )
    return True


async def _close_upstreams(upstreams: list[tuple[str, str, RemoteStream]]) -> None:
    for _node_id, _sid, rs in upstreams:
        try:
            await rs.aclose()
        except Exception:
            logger.warning("cluster mux: aclose failed", exc_info=True)


async def attach_io_cluster(
    websocket: WebSocket,
    service: "TerrariumService",
    primary_sid: str,
    bound_creature_id: str,
    authority: CommandAuthority = CommandAuthority(),
) -> None:
    """Run the cluster attachment until the client websocket disconnects.

    Targeted input follows the owning worker; untargeted input uses the URL-bound
    creature's worker. Interactive replies and dismissals are broadcast because only
    the originating router recognizes the event ID. Outbound frames retain arrival
    order, and replicated channel messages are deduplicated by message ID or a stable
    content-derived fallback key.

    Raises :class:`KeyError` when the cluster does not hold the URL-bound creature or
    its worker cannot be reached.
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

    queue: asyncio.Queue = asyncio.Queue()
    upstreams: list[tuple[str, str, RemoteStream]] = []
    target_routes: dict[str, tuple[str, str, RemoteStream]] = {}
    default_route: tuple[str, str, RemoteStream] | None = None

    by_graph: dict[str, list[Any]] = {sid: [] for _node_id, sid in members}
    for info in await service.list_creatures():
        if info.graph_id in by_graph:
            by_graph[info.graph_id].append(info)
    roster = [info for infos in by_graph.values() for info in infos]
    bound = pick_creature(roster, bound_creature_id)
    if bound is None:
        raise KeyError(bound_creature_id)

    async def _open_upstream(node_id: str, member_sid: str) -> None:
        nonlocal default_route
        member_creatures = by_graph[member_sid]
        if not member_creatures:
            return
        holds_bound = bound.graph_id == member_sid
        cid = (bound if holds_bound else member_creatures[0]).creature_id
        rs = await RemoteStream.open(
            demux=service.demux,
            sender=service.host,
            target_node=node_id,
            start_namespace="terrarium.attach",
            start_type="start",
            cancel_namespace="terrarium.attach",
            body={
                "creature_id": cid,
                "session_id": member_sid,
                **authority.to_body(node_id),
            },
        )
        upstreams.append((node_id, member_sid, rs))
        if holds_bound:
            default_route = (node_id, member_sid, rs)
        setup = (rs.start_response or {}).get("setup")
        if isinstance(setup, dict):
            try:
                queue.put_nowait(setup)
            except asyncio.QueueFull:
                logger.debug("cluster mux: setup queue full")

    results = await asyncio.gather(
        *(_open_upstream(node_id, sid) for node_id, sid in members),
        return_exceptions=True,
    )
    for (node_id, _sid), result in zip(members, results):
        if isinstance(result, Exception):
            logger.warning(
                "cluster mux: upstream failed to open", node=node_id, error=str(result)
            )
    if default_route is None:
        await _close_upstreams(upstreams)
        raise KeyError(bound_creature_id)

    opened = {route[1]: route for route in upstreams}
    for info in roster:
        names = {info.creature_id, info.name, *earlier_names(info)}
        for label in {*names, *getattr(info, "former_ids", ())} - {"", None}:
            target = pick_creature(roster, label)
            if target is not None and target.graph_id in opened:
                target_routes[label] = opened[target.graph_id]

    seen_msg_ids: set[str] = set()

    async def _pump_upstream(node_id: str, rs: RemoteStream) -> None:
        try:
            async for frame in rs:
                if "eof" in frame:
                    break
                ws_frame = {k: v for k, v in frame.items() if k != "stream_id"}
                if ws_frame.get("type") == "channel_message":
                    mid = ws_frame.get("message_id")
                    if isinstance(mid, str) and mid:
                        if mid in seen_msg_ids:
                            continue
                        seen_msg_ids.add(mid)
                    else:
                        key = (
                            ws_frame.get("channel"),
                            ws_frame.get("sender"),
                            str(ws_frame.get("content")),
                            ws_frame.get("timestamp"),
                        )
                        skey = "|".join(str(x) for x in key)
                        if skey in seen_msg_ids:
                            continue
                        seen_msg_ids.add(skey)
                try:
                    queue.put_nowait(ws_frame)
                except asyncio.QueueFull:
                    logger.debug("cluster mux: outbox queue full")
        except Exception as exc:
            logger.warning(
                "cluster mux upstream ended",
                node=node_id,
                error=str(exc),
                exc_info=True,
            )

    pump_tasks = [
        asyncio.create_task(_pump_upstream(node_id, rs))
        for node_id, _sid, rs in upstreams
    ]
    fwd_task = asyncio.create_task(_forward_queue(queue, websocket))

    async def _send_input(route: tuple[str, str, RemoteStream], frame: dict) -> None:
        node_id, _sid, rs = route
        try:
            await service.host.request(
                to_node=node_id,
                namespace="terrarium.attach",
                type="input",
                body={"stream_id": rs.stream_id, "frame": frame},
                timeout=10.0,
            )
        except Exception as exc:
            logger.warning(
                "cluster mux input forward failed", error=str(exc), exc_info=True
            )

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")
            if msg_type in ("input", "input_edit", "input_cancel"):
                target_name = (data.get("target") or "").strip()
                if target_name and target_name not in target_routes:
                    try:
                        queue.put_nowait(
                            {
                                "type": "error",
                                "source": target_name,
                                "content": (
                                    f"Cannot route to creature {target_name!r}: "
                                    "not found in this session."
                                ),
                                "ts": time.time(),
                            }
                        )
                    except asyncio.QueueFull:
                        logger.debug("cluster mux: error queue full")
                    continue
                try:
                    await _forward_client_frame(
                        service,
                        data,
                        target_routes,
                        default_route,
                    )
                except Exception as exc:
                    logger.warning("cluster mux input forward failed", error=str(exc))
            elif msg_type in ("ui_reply", "ui_dismiss") or (
                msg_type in WIDGET_CLIENT_FRAMES
            ):
                for node_id, _sid, rs in upstreams:
                    try:
                        await service.host.request(
                            to_node=node_id,
                            namespace="terrarium.attach",
                            type="input",
                            body={"stream_id": rs.stream_id, "frame": data},
                            timeout=10.0,
                        )
                    except Exception:
                        logger.warning(
                            "cluster mux: ui_reply forward failed",
                            node=node_id,
                            exc_info=True,
                        )
    finally:
        try:
            queue.put_nowait(None)
        except asyncio.QueueFull:
            pass
        fwd_task.cancel()
        for t in pump_tasks:
            t.cancel()
        await _close_upstreams(upstreams)


__all__ = ["attach_io_cluster"]
