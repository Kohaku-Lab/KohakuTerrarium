"""Answer node calls, node streams and job requests of the host on a worker."""

import asyncio
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.laboratory.streams import StreamDemux
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.limited import received
from kohakuterrarium.terrarium.service.node.jobs import jobs_of
from kohakuterrarium.terrarium.service.node.link import (
    NAMESPACE,
    CreatureNotHostedHere,
    NodeFailedError,
    pack_error,
    unpack_error,
    pack_value,
    unpack_value,
)
from kohakuterrarium.terrarium.service.node.registry import operation, stream_handler
from kohakuterrarium.terrarium.service.node.stream import PortRun
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Frames that wait together travel in one message.
FRAMES_PER_MESSAGE = 64


def _is_fault(error: Exception) -> bool:
    """Whether the host answers with an error of the server, not with a refusal."""
    if isinstance(error, KTError):
        return isinstance(error, NodeFailedError)
    return isinstance(error, (RuntimeError, TypeError))


class TerrariumNodeAdapter:
    """Worker-side ``terrarium.node`` APP extension; only the host is answered."""

    NAMESPACE = NAMESPACE

    def __init__(self, engine: Terrarium, lab_node: LabNode) -> None:
        self._engine = engine
        self._node = lab_node
        self._streams: dict[str, PortRun] = {}
        self._pumps: dict[str, asyncio.Task] = {}
        lab_node.register_app_extension(self.NAMESPACE, self._dispatch)
        lost = getattr(lab_node, "on_node_disconnect", None)
        if callable(lost):
            lost(self._host_lost)
        logger.info("lab adapter registered", namespace=self.NAMESPACE)

    def detach(self) -> None:
        self._node.unregister_app_extension(self.NAMESPACE)
        self._stop_all()

    async def adetach(self) -> None:
        """Unregister, end every stream and stop the running jobs."""
        pumps = list(self._pumps.values())
        self.detach()
        await asyncio.gather(*pumps, return_exceptions=True)
        await jobs_of(self._engine).cancel_all()

    def _host_lost(self, _node_id: str) -> None:
        self._stop_all()

    def _stop_all(self) -> None:
        for run in list(self._streams.values()):
            run.abort()

    @property
    def service(self) -> LocalTerrariumService:
        node_id = getattr(self._node, "client_id", None) or "_host"
        return LocalTerrariumService(self._engine, node_id=node_id)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any] | None:
        if msg.sender_node != HOST_NODE_ID:
            return {"failure": pack_error(PermissionError("only the host may ask"))}
        try:
            body = msg.body or {}
            with received(msg.type, body) as kind:
                return await self._handle(kind, body)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            failure = pack_error(exc)
            if _is_fault(unpack_error(failure)):
                # The host only has its text, so it is explained here.
                logger.exception("node request failed", kind=msg.type)
            else:
                logger.debug("node request refused", kind=msg.type, error=str(exc))
            return {"failure": failure}

    async def _handle(self, kind: str, body: dict[str, Any]) -> dict[str, Any] | None:
        match kind:
            case "call":
                return await self._call(body)
            case "stream_start":
                return await self._start_stream(body)
            case "stream_input":
                run = self._streams.get(body["stream_id"])
                if run is not None:
                    run.port.put(unpack_value(body["frame"]))
                return None
            case "stream_stop":
                await self._stop_stream(body["stream_id"])
                return None
            case "job_start":
                self._require_hosted(body.get("creature"))
                started = await self.service.start_job(
                    body["name"], unpack_value(body["args"]), about=body.get("about")
                )
                return {"job": _packed_job(started)}
            case "job_read":
                job = jobs_of(self._engine).get(body["number"])
                await job.wait(int(body["seen"]), float(body["wait"]))
                return {"job": _packed_job(job.snapshot())}
            case "job_cancel":
                job = await jobs_of(self._engine).cancel(body["number"])
                return {"job": _packed_job(job.snapshot())}
            case "job_list":
                return {"jobs": await self.service.list_jobs_of_node()}
            case _:
                return {"error": {"kind": "unknown_type", "message": kind}}

    async def _call(self, body: dict[str, Any]) -> dict[str, Any]:
        self._require_hosted(body.get("creature"))
        found = operation(body["name"])
        args = unpack_value(body["args"])
        if found.job:
            return {"job": _packed_job(await self.service.start_job(found.name, args))}
        return {"result": pack_value(await found.run(self.service, **args))}

    def _require_hosted(self, creature_id: str | None) -> None:
        if creature_id is not None and creature_id not in self._engine:
            raise CreatureNotHostedHere(creature_id)

    async def _start_stream(self, body: dict[str, Any]) -> dict[str, Any]:
        self._require_hosted(body.get("creature"))
        stream_id = body["stream_id"]
        run = PortRun(
            stream_handler(body["name"]), self.service, unpack_value(body["args"])
        )
        self._streams[stream_id] = run
        try:
            setup = await run.setup()
        except BaseException:
            self._streams.pop(stream_id, None)
            await run.stop()
            raise
        pump = asyncio.create_task(self._pump(stream_id, run))
        self._pumps[stream_id] = pump
        return {"setup": setup}

    async def _stop_stream(self, stream_id: str) -> None:
        run = self._streams.get(stream_id)
        if run is not None:
            await run.stop()

    async def _pump(self, stream_id: str, run: PortRun) -> None:
        """Send the frames of one stream until its handler ends or the host leaves."""
        last: dict[str, Any] = {"eof": True}
        try:
            while (frame := await run.next()) is not None and not run.port.closed:
                frames = [frame, *run.waiting(FRAMES_PER_MESSAGE - 1)]
                await self._send_frames(stream_id, frames)
        except Exception as exc:
            last["failure"] = pack_error(exc)
        finally:
            self._streams.pop(stream_id, None)
            self._pumps.pop(stream_id, None)
            await run.stop()
            await self._send(stream_id, last)

    async def _send_frames(self, stream_id: str, frames: list[dict[str, Any]]) -> None:
        if await self._send(stream_id, {"frames": frames}) or len(frames) == 1:
            return
        # One frame that cannot be written must not take its neighbours with it.
        for frame in frames:
            await self._send(stream_id, {"frames": [frame]})

    async def _send(self, stream_id: str, group: dict[str, Any]) -> bool:
        try:
            await self._node.notify(
                to_node=HOST_NODE_ID,
                namespace=StreamDemux.NAMESPACE,
                type="frame",
                body={**_packed_frames(group), "stream_id": stream_id},
            )
        except Exception as exc:  # noqa: BLE001 - the stream goes on without it
            logger.warning("stream frames not sent", error=str(exc))
            return False
        return True


def _packed_frames(group: dict[str, Any]) -> dict[str, Any]:
    if "frames" not in group:
        return group
    return {**group, "frames": [pack_value(frame) for frame in group["frames"]]}


def _packed_job(state: dict[str, Any]) -> dict[str, Any]:
    if "result" not in state:
        return state
    return {**state, "result": pack_value(state["result"])}


__all__ = ["TerrariumNodeAdapter"]
