"""WebSocket — stream index-build progress for a saved session.

Mounted under the root prefix (no ``/api`` prefix) so the URL
matches the contract returned by ``POST /api/sessions/{name}/search/build``:
``/ws/sessions/{name}/search/build``.

Frames:

- ``{"phase": "scan"|"embed"|"write", "percent": int,
     "blocks_indexed": int, "blocks_total": int, "agent": str}``
- terminal: ``{"status": "ok"|"failed"|"cancelled",
              "error": str | None, "stats": dict | None}``
"""

import asyncio
import json
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth.ws_auth import accept_with_auth_echo
from kohakuterrarium.api.routes.persistence.search_index import run_build_sync
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


_VALID_EMBEDDERS = {"auto", "model2vec", "sentence-transformer", "api"}

# Each session permits one build at a time because concurrent
# clear-and-reindex operations could leave its search index inconsistent.
# The folder is part of the key: two accounts may use the same session name.
_Build = tuple[Path, str]
_INFLIGHT_BUILDS: set[_Build] = set()
_INFLIGHT_LOCK = asyncio.Lock()
_BUILD_FUTURES: dict[_Build, asyncio.Future] = {}


def _build_finished(build: _Build, future: asyncio.Future) -> None:
    """Release the session only after its worker has actually stopped."""
    if not future.cancelled():
        future.exception()  # Retrieve failures even when the socket detached.
    if _BUILD_FUTURES.get(build) is future:
        del _BUILD_FUTURES[build]
        _INFLIGHT_BUILDS.discard(build)


def _parse_query(ws: WebSocket) -> dict[str, Any]:
    """Parse optional build arguments from the WebSocket query string.

    Handshake parameters avoid a separate claim-ticket exchange after the
    HTTP endpoint returns the canonical build request.
    """
    q = dict(ws.query_params)
    embedder = q.get("embedder", "auto")
    if embedder not in _VALID_EMBEDDERS:
        embedder = "auto"
    model = q.get("model") or None
    dim_raw = q.get("dimensions")
    dimensions: int | None
    if dim_raw:
        try:
            dimensions = int(dim_raw)
        except ValueError:
            dimensions = None
    else:
        dimensions = None
    force = q.get("force", "false").lower() in ("1", "true", "yes")
    return {
        "embedder": embedder,
        "model": model,
        "dimensions": dimensions,
        "force": force,
    }


async def _stream_progress(ws: WebSocket, build: _Build, args: dict[str, Any]) -> None:
    """Run an index build in a worker thread and stream its progress frames."""
    folder, name = build
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=128)

    accepting_progress = True

    def enqueue(frame: dict[str, Any]) -> None:
        if accepting_progress:
            _queue_put_nowait(queue, frame)

    def progress(frame: dict[str, Any]) -> None:
        """Transfer worker-thread progress without blocking the build."""
        # Slow consumers lose intermediate progress rather than stalling the
        # indexing thread.
        try:
            loop.call_soon_threadsafe(enqueue, frame)
        except RuntimeError:
            # A disconnected client may close the loop while the worker finishes.
            pass

    build_future = loop.run_in_executor(
        None,
        partial(
            run_build_sync,
            name,
            SessionFolders(folder),
            embedder=args["embedder"],
            model=args["model"],
            dimensions=args["dimensions"],
            force=args["force"],
            progress=progress,
        ),
    )
    _BUILD_FUTURES[build] = build_future
    build_future.add_done_callback(partial(_build_finished, build))

    async def sender() -> None:
        """Forward queued progress frames until the sentinel arrives."""
        while True:
            frame = await queue.get()
            if frame is None:
                return
            await ws.send_text(json.dumps(frame))

    sender_task = asyncio.create_task(sender())

    try:
        result = await asyncio.shield(build_future)
        terminal = {
            "status": "ok",
            "error": None,
            "stats": result.get("stats") or {},
            "indexed_per_agent": result.get("indexed_per_agent") or {},
        }
    except asyncio.CancelledError:
        sender_task.cancel()
        raise
    except LookupError as e:
        terminal = {"status": "failed", "error": str(e), "stats": None}
    except Exception as e:  # pragma: no cover - defensive
        logger.exception("index build failed")
        terminal = {"status": "failed", "error": str(e), "stats": None}
    finally:
        try:
            # Drain queued worker callbacks on both successful and failed builds.
            await asyncio.sleep(0)
        finally:
            accepting_progress = False
            # Never wait for space: a disconnected sender may have stopped draining.
            _queue_put_nowait(queue, None)
            try:
                await asyncio.wait_for(
                    asyncio.gather(sender_task, return_exceptions=True), timeout=2.0
                )
            except asyncio.TimeoutError:
                pass

    try:
        await asyncio.wait_for(ws.send_text(json.dumps(terminal)), timeout=2.0)
    except (asyncio.TimeoutError, WebSocketDisconnect, OSError, RuntimeError):
        return


def _queue_put_nowait(queue: asyncio.Queue, frame: dict[str, Any] | None) -> None:
    """Queue progress without blocking, preferring the newest frame."""
    try:
        queue.put_nowait(frame)
    except asyncio.QueueFull:
        # The newest progress state is more useful than a stale intermediate one.
        try:
            _ = queue.get_nowait()
        except asyncio.QueueEmpty:
            return
        try:
            queue.put_nowait(frame)
        except asyncio.QueueFull:  # pragma: no cover - defensive
            pass


@router.websocket("/ws/sessions/{session_name}/search/build")
@router.websocket("/ws/sessions/{session_name}/memory/build")
async def ws_search_build(
    ws: WebSocket,
    session_name: str,
    folders: SessionFolders = Depends(get_session_folders),
) -> None:
    """Stream one guarded index build for a session."""
    await accept_with_auth_echo(ws)
    folder = await asyncio.to_thread(folders.folder_of, session_name)
    build = (folder, session_name)
    # Overlapping clear-and-reindex operations could produce inconsistent FTS rows.
    async with _INFLIGHT_LOCK:
        already = build in _INFLIGHT_BUILDS
        if not already:
            _INFLIGHT_BUILDS.add(build)
    if already:
        try:
            await ws.send_text(
                json.dumps(
                    {
                        "status": "failed",
                        "error": (
                            "another build is already running for this session; "
                            "wait for it to finish or cancel it first"
                        ),
                        "stats": None,
                    }
                )
            )
        finally:
            try:
                await ws.close()
            except Exception:  # pragma: no cover - already closed
                pass
        return

    args = _parse_query(ws)
    try:
        await _stream_progress(ws, build, args)
    except WebSocketDisconnect:
        return
    except asyncio.CancelledError:
        return
    finally:
        async with _INFLIGHT_LOCK:
            if build not in _BUILD_FUTURES:
                _INFLIGHT_BUILDS.discard(build)
        try:
            await ws.close()
        except Exception:  # pragma: no cover - already closed
            pass


__all__ = ["router"]
