"""The first look at the session files after a start: it begins with the server, says
how far it is, and is the only one, whoever asks for a list meanwhile."""

import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from kohakuvault import KVault

from kohakuterrarium.api import deps, lifespan
from kohakuterrarium.api.app import create_app
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
    reconcile,
    sidecar_path_for,
)
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(60)

FILES = 12
READING = "/api/sessions/reading"


class Reader:
    """Reads the files as ever, but waits at the third one until it may go on."""

    def __init__(self) -> None:
        self.read: Counter[str] = Counter()
        self.goes_on = threading.Event()
        self._lock = threading.Lock()
        self._read_file = reconcile.read_entry_from_disk

    def __call__(self, path: Path):
        with self._lock:
            self.read[path.name] += 1
            waits = self.read.total() > 2
        if waits:
            assert self.goes_on.wait(30)
        return self._read_file(path)


@pytest.fixture
def reader(monkeypatch, tmp_path):
    """Twelve saved sessions, and the index as a KT of another version left it."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    for number in range(FILES):
        store = SessionStore(str(tmp_path / f"s{number}.kohakutr"))
        store.init_meta(f"s{number}", "agent", "/p", str(tmp_path), ["alice"])
        store.append_event("alice", "user_input", {"content": f"hello {number}"})
        store.close()
    get_session_index_default(tmp_path)
    close_session_index()
    meta = KVault(str(sidecar_path_for(tmp_path)), table="meta")
    meta.enable_auto_pack()
    meta.put("schema_version", 1)
    meta.close()
    reader = Reader()
    monkeypatch.setattr(reconcile, "read_entry_from_disk", reader)
    deps.set_service(LocalTerrariumService(Terrarium(session_dir=str(tmp_path))))
    yield reader
    reader.goes_on.set()
    deps.set_service(None)


def test_every_list_waits_for_the_one_look_that_began_with_the_server(reader, tmp_path):
    with TestClient(create_app()) as client, ThreadPoolExecutor(3) as pool:

        def reading() -> dict | None:
            return client.get(READING).json()["reading"]

        # Nobody has asked for a list yet.
        wait_until_sync(lambda: (reading() or {}).get("done") == 2, what="two files")
        assert reading() == {"done": 2, "total": FILES, "after_update": True}

        lists = ("/api/sessions", "/api/sessions/open", "/api/projects")
        asked = [pool.submit(client.get, path) for path in lists]
        # What needs no list goes on, a deletion too.
        assert client.delete("/api/sessions/s11").status_code == 200
        assert not any(answer.done() for answer in asked)

        reader.goes_on.set()
        saved, _open, projects = (answer.result(timeout=30).json() for answer in asked)
        names = {row["name"] for row in saved["sessions"]}
        assert names == {f"s{number}" for number in range(FILES - 1)}
        assert projects["projects"][0]["session_count"] == FILES - 1
        assert set(reader.read.values()) == {1}
        assert reading() is None

    # The next start has an index of its own version and reads no file.
    with TestClient(create_app()) as client:
        assert client.get("/api/sessions").json()["total"] == FILES - 1
        assert set(reader.read.values()) == {1}


def test_a_server_that_stops_meanwhile_leaves_the_rest_for_the_next(
    reader, monkeypatch
):
    def close() -> None:
        threading.Timer(0.2, reader.goes_on.set).start()
        close_session_index()

    monkeypatch.setattr(lifespan, "close_session_index", close)
    with TestClient(create_app()) as client:
        wait_until_sync(lambda: client.get(READING).json()["reading"], what="the look")
    assert reader.read.total() < FILES

    with TestClient(create_app()) as client:
        assert client.get("/api/sessions").json()["total"] == FILES
