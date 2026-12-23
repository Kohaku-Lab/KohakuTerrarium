"""Memory build progress teardown and worker ownership."""

import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from starlette.websockets import WebSocket, WebSocketDisconnect

from kohakuterrarium.api.session_folders import SessionFolders
from kohakuterrarium.api.ws import search_build as mod

FOLDERS = SessionFolders(Path("sessions"))


def socket(frames, send_hook=None):
    async def receive():
        return {"type": "websocket.connect"}

    async def send(message):
        if message["type"] == "websocket.send":
            frame = json.loads(message["text"])
            if send_hook:
                await send_hook(frame)
            frames.append(frame)

    return WebSocket(
        {"type": "websocket", "headers": [], "query_string": b""}, receive, send
    )


async def test_disconnected_sender_with_full_queue_releases_guard(monkeypatch):
    disconnected = threading.Event()
    finished = threading.Event()

    async def disconnect(frame):
        disconnected.set()
        raise WebSocketDisconnect()

    def build(*args, progress, **kwargs):
        try:
            progress({"percent": 0})
            assert disconnected.wait(3)
            for i in range(200):
                progress({"percent": i})
            return {"stats": {"blocks": 1}}
        finally:
            finished.set()

    monkeypatch.setattr(mod, "run_build_sync", build)
    task = asyncio.create_task(
        mod.ws_search_build(socket([], disconnect), "full-queue", FOLDERS)
    )
    try:
        assert await asyncio.to_thread(finished.wait, 3)
        done, _ = await asyncio.wait({task}, timeout=1)
        assert task in done, "finished worker must not strand the handler"
        await task
        assert (FOLDERS.own, "full-queue") not in mod._INFLIGHT_BUILDS
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def test_cancellation_keeps_guard_until_worker_really_finishes(monkeypatch):
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()
    calls = []

    def build(*args, progress, **kwargs):
        calls.append(1)
        started.set()
        try:
            assert release.wait(5)
            progress({"percent": 100})
            return {"stats": {}}
        finally:
            finished.set()

    monkeypatch.setattr(mod, "run_build_sync", build)
    task = asyncio.create_task(
        mod.ws_search_build(socket([]), "cancelled-build", FOLDERS)
    )
    try:
        assert await asyncio.to_thread(started.wait, 3)
        task.cancel()
        await asyncio.wait_for(task, 1)
        assert (FOLDERS.own, "cancelled-build") in mod._INFLIGHT_BUILDS
        frames = []
        await mod.ws_search_build(socket(frames), "cancelled-build", FOLDERS)
        assert "already running" in frames[-1]["error"]
        assert len(calls) == 1
    finally:
        release.set()
        assert await asyncio.to_thread(finished.wait, 3)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    for _ in range(100):
        if (FOLDERS.own, "cancelled-build") not in mod._INFLIGHT_BUILDS:
            break
        await asyncio.sleep(0.01)
    assert (FOLDERS.own, "cancelled-build") not in mod._INFLIGHT_BUILDS
    frames = []
    await mod.ws_search_build(socket(frames), "cancelled-build", FOLDERS)
    assert frames[-1]["status"] == "ok"
    assert len(calls) == 2


@pytest.mark.parametrize(
    "error", [None, LookupError("missing session"), RuntimeError("failed build")]
)
async def test_progress_precedes_terminal_and_failure_releases_guard(
    monkeypatch, error
):
    def build(*args, progress, **kwargs):
        progress({"phase": "scan", "percent": 0})
        progress({"phase": "write", "percent": 100})
        if error:
            raise error
        return {"stats": {"blocks": 1}}

    monkeypatch.setattr(mod, "run_build_sync", build)
    frames = []
    await mod.ws_search_build(socket(frames), "terminal-build", FOLDERS)
    assert [frame["percent"] for frame in frames[:-1]] == [0, 100]
    assert frames[-1]["status"] == ("failed" if error else "ok")
    assert (FOLDERS.own, "terminal-build") not in mod._INFLIGHT_BUILDS


@pytest.mark.parametrize("error_type", [LookupError, RuntimeError])
async def test_completed_worker_failure_drains_scheduled_progress(
    monkeypatch, error_type
):
    loop = asyncio.get_running_loop()

    def build(*args, progress, **kwargs):
        progress({"phase": "scan", "percent": 0})
        progress({"phase": "write", "percent": 100})
        raise error_type("build failed")

    def completed_worker(executor, callback):
        # Model a worker result ready before its queued progress callbacks run.
        future = loop.create_future()
        with ThreadPoolExecutor(max_workers=1) as pool:
            worker = pool.submit(callback)
            try:
                future.set_result(worker.result(timeout=3))
            except error_type as error:
                future.set_exception(error)
        return future

    monkeypatch.setattr(mod, "run_build_sync", build)
    monkeypatch.setattr(loop, "run_in_executor", completed_worker)
    frames = []
    await mod.ws_search_build(socket(frames), "completed-worker", FOLDERS)
    assert [frame["percent"] for frame in frames[:-1]] == [0, 100]
    assert frames[-1]["status"] == "failed"
    assert (FOLDERS.own, "completed-worker") not in mod._INFLIGHT_BUILDS


async def test_a_build_blocks_the_name_only_in_its_own_folder(monkeypatch):
    seen = []

    def build(name, folders, **_options):
        seen.append((name, folders.own))
        return {"stats": {}}

    monkeypatch.setattr(mod, "run_build_sync", build)
    monkeypatch.setattr(mod, "_INFLIGHT_BUILDS", {(FOLDERS.own, "same")})
    other = SessionFolders(Path("other"))
    for folders, status in ((FOLDERS, "failed"), (other, "ok")):
        frames = []
        await mod.ws_search_build(socket(frames), "same", folders)
        assert frames[-1]["status"] == status
    await mod.ws_search_build(socket([]), "..\\same", other)
    assert seen == [("same", other.own), ("..\\same", other.own)]
