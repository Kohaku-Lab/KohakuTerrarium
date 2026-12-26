"""Building the search index of a session over HTTP and the socket that tells how far."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.persistence import search_index as search_index_mod
from kohakuterrarium.api.ws import search_build as ws_search_build
from kohakuterrarium.session.search.models.embedding import BaseEmbedder
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.search import build as search_build_service


class _FakeEmbedder(BaseEmbedder):
    dimensions = 4

    def __init__(
        self,
        encode_started: threading.Event,
        encode_release: threading.Event,
    ):
        self._encode_started = encode_started
        self._encode_release = encode_release

    def encode(self, texts: list[str]) -> np.ndarray:
        self._encode_started.set()
        if not self._encode_release.wait(timeout=30.0):
            raise TimeoutError("fake embedder was not released")
        rows = [
            [
                float((sum(text.encode("utf-8")) + dimension) % 31 + 1)
                for dimension in range(self.dimensions)
            ]
            for text in texts
        ]
        return np.asarray(rows, dtype=np.float32).reshape(len(texts), self.dimensions)


def _real_session(tmp_path: Path) -> Path:
    path = tmp_path / "alice.kohakutr"
    with closing(SessionStore(path)) as store:
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        said = {"content": "hello world"}
        store.append_event("alice", "user_input", said, turn_index=1)
    return path


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    encode_started = threading.Event()
    encode_release = threading.Event()
    encode_release.set()
    monkeypatch.setattr(
        search_build_service,
        "create_embedder",
        lambda _config: _FakeEmbedder(encode_started, encode_release),
    )
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))

    app = FastAPI()
    app.state.lab_mode = "standalone"
    app.state.embedder_encode_started = encode_started
    app.state.embedder_encode_release = encode_release
    app.include_router(search_index_mod.router, prefix="/api/sessions")
    app.include_router(ws_search_build.router)
    return app


@pytest.fixture
def client(app):
    return TestClient(app)


def test_the_ws_url_of_an_awkward_name_leads_to_the_session(client, tmp_path):
    _real_session(tmp_path).rename(tmp_path / "a b#1.kohakutr")
    ack = client.post("/api/sessions/a%20b%231/search/build", json={})
    path = ack.json()["websocket"]
    assert path == "/ws/sessions/a%20b%231/search/build"
    with client.websocket_connect(path) as ws:
        while "status" not in (frame := json.loads(ws.receive_text())):
            pass
    assert frame["status"] == "ok", frame
    for former in ("search", "memory"):
        told = client.get(f"/api/sessions/a%20b%231/{former}/status").json()
        assert told["indexed"] is True and told["vec_blocks"] >= 1


def _frames(client) -> list[dict]:
    """All that the socket of a build tells until the build is over."""
    frames = []
    with client.websocket_connect("/ws/sessions/alice/search/build") as ws:
        while not frames or "status" not in frames[-1]:
            frames.append(json.loads(ws.receive_text()))
    return frames


def test_a_second_build_of_a_session_does_not_write_beside_the_first(
    app, client, tmp_path
):
    _real_session(tmp_path)
    app.state.embedder_encode_release.clear()
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(_frames, client)
        try:
            assert app.state.embedder_encode_started.wait(timeout=5.0)
            second = _frames(client)[-1]
            assert second["status"] == "failed"
            assert "already running" in second["error"].lower()
        finally:
            app.state.embedder_encode_release.set()
        assert first.result(timeout=30)[-1]["status"] == "ok"
