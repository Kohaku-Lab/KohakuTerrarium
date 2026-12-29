"""WS — /ws/daemon/logs backlog + level filter."""

import asyncio
import json
import tracemalloc
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, WebSocketDisconnect
from fastapi.testclient import TestClient

from kohakuterrarium.api.ws import daemon_logs as dl_mod


@pytest.fixture
def client(tmp_path, monkeypatch):
    log_path = tmp_path / "run" / "web.log"
    log_path.parent.mkdir()
    log_path.write_text(
        "\n".join(
            [
                "[10:00:00] [boot] [INFO] starting",
                "[10:00:01] [worker] [DEBUG] internal",
                "[10:00:02] [worker] [WARNING] something",
                "[10:00:03] [worker] [ERROR] oops",
                "[10:00:04] [worker] [INFO] still alive",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    app = FastAPI()
    app.include_router(dl_mod.router)
    return TestClient(app)


def _lines(client, query):
    """Every line up to the last frame, which says that the stream is closed."""
    lines = []
    with client.websocket_connect(f"/ws/daemon/logs?follow=false{query}") as ws:
        while "status" not in (frame := json.loads(ws.receive_text())):
            lines.append(frame["line"])
    assert frame == {"status": "closed", "reason": "follow=false"}
    return [line.rsplit("] ", 1)[-1] for line in lines]


@pytest.mark.parametrize(
    "query, shown",
    [
        ("&lines=10", ["starting", "something", "oops", "still alive"]),
        ("&level=ERROR", ["oops"]),
        ("&lines=0", []),
        # No other file of the computer is read.
        ("&level=ERROR&path={secret}", ["oops"]),
    ],
)
def test_the_last_lines_of_the_level_asked_for(client, tmp_path, query, shown):
    secret = tmp_path / "secret.txt"
    secret.write_text("[1] [x] [ERROR] SECRET\n", encoding="utf-8")
    assert _lines(client, query.format(secret=secret.as_posix())) == shown


def test_the_end_of_a_large_log_is_read_without_the_rest(tmp_path):
    path = tmp_path / "large.log"
    path.write_bytes(b"old line\n" * 500_000 + b"last\n")
    tracemalloc.start()
    try:
        assert dl_mod._read_backlog(path, 2) == ["old line", "last"]
        assert tracemalloc.get_traced_memory()[1] < path.stat().st_size // 4
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"one",
        b"a\r\nb\r\n",
        b"a\rb\rc",
        "中文\u2028last".encode(),
        b"bad\xff\nlast",
    ],
)
def test_the_lines_are_those_of_the_whole_text(tmp_path, monkeypatch, payload):
    path = tmp_path / "web.log"
    path.write_bytes(payload)
    monkeypatch.setattr(dl_mod, "_READ_CHUNK_BYTES", 4)
    for lines in (1, 2, 100):
        assert (
            dl_mod._read_backlog(path, lines)
            == payload.decode("utf-8", errors="replace").splitlines()[-lines:]
        )
    path.unlink()
    assert dl_mod._read_backlog(path, 10) == []


async def test_new_lines_are_sent_whole_also_of_a_log_begun_anew(tmp_path, monkeypatch):
    path = tmp_path / "web.log"
    path.write_bytes(b"")
    monkeypatch.setattr(dl_mod, "_READ_CHUNK_BYTES", 4)
    without_pause = {**vars(asyncio), "sleep": lambda _: sleep(0)}
    sleep = asyncio.sleep
    monkeypatch.setattr(dl_mod, "asyncio", SimpleNamespace(**without_pause))
    read = dl_mod._read_chunk
    stage = 0

    def read_after_a_write(path, pos):
        nonlocal stage
        if stage == 0:
            path.write_bytes("中文\npart".encode())
            stage = 1
        elif stage == 1 and pos == path.stat().st_size:
            with path.open("ab") as f:
                f.write(b"ial\nold-partial")
            stage = 2
        elif stage == 2 and pos == path.stat().st_size:
            path.write_bytes(b"new\n")
            stage = 3
        return read(path, pos)

    monkeypatch.setattr(dl_mod, "_read_chunk", read_after_a_write)
    lines = []

    async def send(line):
        lines.append(line)
        if len(lines) == 3:
            raise WebSocketDisconnect()

    await asyncio.wait_for(dl_mod._tail(path, send), timeout=30)
    assert lines == ["中文", "partial", "new"]
