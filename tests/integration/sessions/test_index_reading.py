"""The first look at the session files after a start: it begins with the server, says
how far it is, and is the only one, whoever asks for a list meanwhile. An older KT that
still runs, and keeps its index of the same sessions open, is in the way of none of it.
"""

import os
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from kohakuvault import KVault, TextVault

from kohakuterrarium.api import deps, lifespan
from kohakuterrarium.api.app import create_app
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import (
    SCHEMA_VERSION,
    SEARCH_COLUMNS,
    close_session_index,
    get_session_index_default,
    index_reading,
    reconcile,
    sidecar_path_for,
)
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(60)

FILES = 12
READING = "/api/sessions/reading"


class Reader:
    """Reads the two ``newest`` files, the first in turn, as ever; the others wait until
    they may go on."""

    def __init__(self) -> None:
        self.newest = {"s11.kohakutr", "s10.kohakutr"}
        self.read: Counter[str] = Counter()
        self.goes_on = threading.Event()
        self._lock = threading.Lock()
        self._read_file = reconcile.read_entry_from_disk

    def __call__(self, path: Path, known: dict | None = None):
        with self._lock:
            self.read[path.name] += 1
        if path.name not in self.newest:
            assert self.goes_on.wait(30)
        return self._read_file(path, known)

    def __enter__(self) -> None:
        return None

    def __exit__(self, *_exc) -> None:
        self.goes_on.set()


def _of_another_version(folder: Path) -> None:
    """The index of ``folder`` as a KT of another version left it."""
    meta = KVault(str(sidecar_path_for(folder)), table="meta")
    meta.enable_auto_pack()
    meta.put("schema_version", 1)
    meta.close()


@pytest.fixture
def reader(monkeypatch, tmp_path):
    """Twelve saved sessions, of which there is no index."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    for number in range(FILES):
        store = SessionStore(str(tmp_path / f"s{number}.kohakutr"))
        store.init_meta(f"s{number}", "agent", "/p", str(tmp_path / "old"), ["alice"])
        store.append_event("alice", "user_input", {"content": f"hello {number}"})
        store.close()
        at = time.time() - 60 + number
        os.utime(store.path, (at, at))
    reader = Reader()
    monkeypatch.setattr(reconcile, "read_entry_from_disk", reader)
    deps.set_service(LocalTerrariumService(Terrarium(session_dir=str(tmp_path))))
    yield reader
    reader.goes_on.set()
    deps.set_service(None)


def _joined(folder: Path, name: str, into: str) -> None:
    """Note in the file of a session that it goes on in another one, as joining does."""
    path, target = folder / f"{name}.kohakutr", str(folder / f"{into}.kohakutr")
    changed = path.stat().st_mtime
    store = SessionStore(str(path))
    store.meta[SUCCESSOR_KEY] = {
        "kind": "merge",
        "state": "ready",
        "targets": [{"path": target}],
    }
    store.close(update_status=False)
    os.utime(path, (changed, changed))


def test_every_list_waits_for_the_one_look_that_began_with_the_server(reader, tmp_path):
    _joined(tmp_path, "s0", into="s11")
    with TestClient(create_app()) as client, ThreadPoolExecutor(3) as pool, reader:

        def reading() -> dict | None:
            return client.get(READING).json()["reading"]

        # Nobody has asked for a list yet.
        wait_until_sync(lambda: (reading() or {}).get("done") == 2, what="two files")
        assert reading() == {"done": 2, "total": FILES, "after_update": False}

        lists = ("/api/sessions", "/api/sessions/open", "/api/projects")
        asked = [pool.submit(client.get, path) for path in lists]
        # What needs no list goes on: a new session, those that run, a deletion.
        creature = tmp_path / "work" / "mika"
        creature.mkdir(parents=True)
        (creature / "config.yaml").write_text("name: mika\nsystem_prompt: Help.\n")
        begun = client.post(
            "/api/sessions/active/creature",
            json={"config_path": str(creature), "pwd": str(tmp_path / "work")},
        ).json()
        (runs,) = client.get("/api/sessions/open?running=true").json()
        assert (runs["runtime_id"], runs["project"]["name"]) == (
            begun["session_id"],
            "work",
        )
        assert client.delete("/api/sessions/s11").json()["joined"] == ["s0"]
        assert not any(answer.done() for answer in asked)

        reader.goes_on.set()
        saved, _open, projects = (answer.result(timeout=30).json() for answer in asked)
        names = {row["name"] for row in saved["sessions"]}
        old = {f"s{number}" for number in range(1, FILES - 1)}
        assert names - {runs["saved_name"]} == old
        counts = {one["name"]: one["session_count"] for one in projects["projects"]}
        assert counts["old"] == len(old)
        assert {reader.read[f"s{number}.kohakutr"] for number in range(FILES)} == {1}
        assert reading() is None

    # The next start has an index of its own version and reads no file.
    with TestClient(create_app()) as client:
        assert client.get("/api/sessions").json()["total"] == FILES - 1
        assert {reader.read[f"s{number}.kohakutr"] for number in range(FILES)} == {1}


def test_after_an_update_the_lists_are_there_while_the_files_are_read(reader, tmp_path):
    reader.goes_on.set()
    get_session_index_default(tmp_path)
    close_session_index()
    _of_another_version(tmp_path)
    changed = SessionStore(str(tmp_path / "s3.kohakutr"))
    changed.meta["name"] = "Moss"
    changed.close(update_status=False)
    reader.read.clear()
    reader.newest = {"s3.kohakutr", "s11.kohakutr"}
    reader.goes_on.clear()

    with TestClient(create_app()) as client, reader:

        def names() -> set[str]:
            listed = client.get("/api/sessions?refresh=true&limit=50").json()
            return {row["title"] or row["name"] for row in listed["sessions"]}

        def reading() -> dict | None:
            return client.get(READING).json()["reading"]

        wait_until_sync(lambda: (reading() or {}).get("done") == 2, what="two files")
        assert reading() == {"done": 2, "total": FILES, "after_update": True}
        assert len(names()) == FILES
        assert client.get("/api/projects").json()["projects"][0]["session_count"]
        found = client.get("/api/sessions?search=agent").json()
        assert found["total"] == FILES
        assert client.delete("/api/sessions/s11").status_code == 200

        reader.goes_on.set()
        every = {f"s{number}" for number in range(FILES - 1)} - {"s3"} | {"Moss"}
        wait_until_sync(lambda: reading() is None and names() == every, what="all")
        assert max(reader.read.values()) == 1


def test_a_server_that_stops_meanwhile_leaves_the_rest_for_the_next(
    reader, monkeypatch, tmp_path
):
    def go_on() -> None:
        # An index that is being closed tells of no reading any more.
        wait_until_sync(lambda: index_reading(tmp_path) is None, what="the stop")
        reader.goes_on.set()

    def close() -> None:
        threading.Thread(target=go_on).start()
        close_session_index()

    monkeypatch.setattr(lifespan, "close_session_index", close)
    with TestClient(create_app()) as client:
        wait_until_sync(lambda: client.get(READING).json()["reading"], what="the look")
    assert reader.read.total() < FILES

    with TestClient(create_app()) as client:
        assert client.get("/api/sessions").json()["total"] == FILES


def _of_an_older_kt(folder: Path, stamp: int, columns: list[str]) -> Path:
    """The index that KT 2.2.7 left of ``folder``, with a name that no file has any more."""
    file = sidecar_path_for(folder)
    words = TextVault(str(file), table="search", columns=list(SEARCH_COLUMNS[:-1]))
    rows, meta = KVault(str(file), table="entries"), KVault(str(file), table="meta")
    for table in (rows, meta):
        table.enable_auto_pack()
    row = dict.fromkeys(("config_path", "pwd", "node_id", "preview", "created_at"), "")
    row |= {"filename": "s0.kohakutr", "name": "s0", "title": "Moss", "agents": ["a"]}
    row |= {"file_mtime": 1.0, "file_size": 1, "config_type": "agent"}
    row |= {"status": "paused", "last_active": "2026-01-01", "format_version": 2}
    rows.put("s0.kohakutr", row)
    # No rows of a session.
    rows.put("odd.kohakutr", {"filename": "odd.kohakutr"})
    rows.put("bare.kohakutr", "not a row")
    meta.put("schema_version", stamp)
    meta.put("search_columns", columns)
    for table in (words, rows, meta):
        table.close()
    return file


@contextmanager
def _held(file: Path):
    """``file`` open in another program, which on Windows nobody can delete then."""
    table, delete = KVault(str(file), table="meta"), Path.unlink

    def unlink(path: Path, missing_ok: bool = False) -> None:
        if path.name.startswith(file.name):
            raise PermissionError(13, "in use by another process", str(path))
        delete(path, missing_ok=missing_ok)

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(Path, "unlink", unlink)
        yield
    table.close()


@pytest.mark.parametrize("still_runs", [True, False])
@pytest.mark.parametrize(
    "stamp, columns",
    [
        (6, list(SEARCH_COLUMNS[:-1])),
        # What KT 3.0.0rc1 wrote on it while it was held.
        (SCHEMA_VERSION, list(SEARCH_COLUMNS)),
    ],
    ids=["as 2.2.7 left it", "stamped as new"],
)
def test_the_index_of_an_older_kt(reader, tmp_path, stamp, columns, still_runs):
    # Its name is known before it is read, which is the last of all.
    reader.newest = {f"s{number}.kohakutr" for number in range(1, FILES)}
    file = _of_an_older_kt(tmp_path, stamp, columns)
    (tmp_path / "s0.kohakutr").write_bytes(b"not a database" * 100)
    os.utime(tmp_path / "s0.kohakutr", (1.0, 1.0))

    def lists() -> None:
        """Every list has every session, and what was said in one is found."""
        with TestClient(create_app()) as client:
            wait_until_sync(
                lambda: client.get("/api/sessions?refresh=true").json()["total"]
                == FILES,
                what="all sessions",
            )
            reader.goes_on.set()
            wait_until_sync(
                lambda: client.get(READING).json()["reading"] is None, what="the last"
            )
            assert client.get("/api/sessions/open").status_code == 200
            assert client.get("/api/projects").json()["projects"]
            found = client.get("/api/sessions?search=hello").json()["sessions"]
            assert len(found) == FILES - 1
            # The file is damaged: only the index still knew its name.
            (moss,) = client.get("/api/sessions?search=Moss").json()["sessions"]
            assert (moss["name"], moss["damage"] != "") == ("s0", True)

    with _held(file) if still_runs else nullcontext():
        lists()
        used = Path(get_session_index_default(tmp_path).path)
        assert (used != file) == still_runs
        close_session_index()
        reader.read.clear()
        lists()
        close_session_index()
    # Free again: what was read stays, in the place of the old one.
    lists()
    assert get_session_index_default(tmp_path).path == str(file)
    assert used == file or not used.exists()
    assert reader.read.total() == 0
