"""E2E journey: a session on a worker that is old, and then damaged on both machines.

A host and a worker are real ``kt`` processes; the only seam is the model. The session
runs on the worker and is only ever opened through the host, which has a copy of it.
It was saved by an older KT and is continued. Then a part of the file on the worker is
destroyed, and later a part of the copy.
"""

import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pytest

from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.session_formats import store_whole
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

TOKEN = "for-this-test"


def _sessions(kt: Kt, ending: str) -> list[Path]:
    return [path for path in kt.home.rglob(f"*{ending}") if path.is_file()]


def _is_free(path: Path) -> bool:
    """Whether the process that had ``path`` open is gone, its last writes included."""
    try:
        # Windows renames no file that is open.
        for file in path.parent.glob(f"{path.name}*"):
            file.rename(file)
        with closing(sqlite3.connect(path)) as db:
            return not db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
    except (sqlite3.OperationalError, OSError):
        return False


def _destroy_part(path: Path, name: str) -> None:
    """Overwrite the first page of the table or index ``name``."""
    wait_until_sync(lambda: _is_free(path), what=f"{path} to be free", timeout=30)
    with closing(sqlite3.connect(path)) as db:
        size = db.execute("PRAGMA page_size").fetchone()[0]
        query = "SELECT rootpage FROM sqlite_master WHERE name=?"
        page = db.execute(query, (name,)).fetchone()[0]
    with path.open("r+b") as file:
        file.seek((page - 1) * size)
        file.write(b"\xff" * size)


def test_an_old_and_then_a_damaged_session_on_a_worker(tmp_path):
    host = Kt(tmp_path / "host", ["OK"])
    laptop = Kt(tmp_path / "laptop", ["An answer."] * 40)
    config = laptop.home / "alice"
    config.mkdir()
    (config / "config.yaml").write_text(
        "name: alice\nsystem_prompt: You help.\ntool_format: bracket\n",
        encoding="utf-8",
    )
    door, port = f"127.0.0.1:{free_port()}", free_port()
    options = ("--dev", "--mode", "lab-host", "--lab-bind", door, "--lab-token", TOKEN)
    place = ("", "")

    def join():
        address = ("--host", f"ws://{door}", "--token", TOKEN)
        return laptop.start("lab-client", *address, "--name", "laptop")

    def connected(server: Server) -> None:
        def here() -> bool:
            return bool(server.get("/api/lab/status")["clients"])

        wait_until_sync(here, what="the laptop to be connected", timeout=60)

    def history(server: Server, **options) -> dict:
        path = f"/api/sessions/{place[0]}/creatures/{place[1]}/history"
        return server.get(path, **options)

    def said(server: Server) -> list[str]:
        messages = history(server, stream="snapshot")["messages"]
        return [m["content"] for m in messages if m["role"] in ("user", "assistant")]

    def ask(server: Server, question: str) -> None:
        before = len(said(server))
        path = f"/api/sessions/{place[0]}/creatures/{place[1]}/input"
        server.post(path, {"content": question, "event_id": uuid4().hex})
        wait_until_sync(
            lambda: len(said(server)) == before + 2,
            what=f"the answer to {question}",
            timeout=60,
        )

    def go_on(server: Server) -> None:
        """Open the session on the laptop; the first try has to succeed."""
        nonlocal place
        connected(server)
        resumed = server.http.post(
            f"/api/sessions/{place[0]}/resume", json={"on_node": "laptop"}
        )
        assert resumed.status_code == 200, resumed.text
        opened = resumed.json()["session"]
        place = (opened["session_id"], opened["creatures"][0]["creature_id"])

    def answered(*questions: str) -> list[str]:
        return [text for question in questions for text in (question, "An answer.")]

    with host.serve(*options, port=port) as server, join():
        connected(server)
        body = {
            "config_path": str(config),
            "pwd": str(laptop.work),
            "on_node": "laptop",
        }
        made = server.post("/api/sessions/active/creature", body)
        place = (made["session_id"], made["creatures"][0]["creature_id"])
        ask(server, "one")
        ask(server, "two")

    for kt in (host, laptop):
        [path] = _sessions(kt, ".kohakutr")
        wait_until_sync(lambda: _is_free(path), what=f"{path} to be free", timeout=30)
        store_whole(path)

    with host.serve(*options, port=port) as server, join():
        go_on(server)
        assert said(server) == answered("one", "two")
        ask(server, "three")

    [converted] = _sessions(laptop, ".kohakutr-v4")
    _destroy_part(converted, "events")

    with host.serve(*options, port=port) as server, join():
        go_on(server)
        assert said(server) == answered("one", "two", "three")
        ask(server, "four")

    for copy in _sessions(host, ".kohakutr"):
        _destroy_part(copy, "sqlite_autoindex_events_1")

    with host.serve(*options, port=port) as server, join():
        go_on(server)
        assert said(server) == answered("one", "two", "three", "four")
        ask(server, "five")

    with host.serve(*options, port=port) as server, join():
        go_on(server)
        assert said(server) == answered("one", "two", "three", "four", "five")
        events = history(server)["events"]
        kinds = [e["kind"] for e in events if e["type"] == "file_note"]
        assert kinds == ["damaged"]
        assert len(server.get("/api/sessions", refresh="true")["sessions"]) == 1
