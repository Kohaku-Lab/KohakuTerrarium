"""Old session files after an upgrade: the user sees what they take and deletes them."""

import os
import shutil
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.migrations import MIGRATORS, ensure_latest_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
)
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.api.routes.persistence.lists.converting import converting_rows
from tests.helpers.sessions.session_formats import store_whole

pytestmark = pytest.mark.timeout(60)

OLD = "/api/sessions/old-files"
MIGRATE = MIGRATORS[(3, 4)]


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    deps.set_service(LocalTerrariumService(Terrarium(session_dir=str(tmp_path))))
    with TestClient(create_app()) as client:
        yield client
    deps.set_service(None)


def save(
    path: Path,
    *pictures: str,
    name: str | None = None,
    config: AgentConfig | None = None,
) -> Path:
    """A closed session of format 3 with one message and these pictures."""
    path.parent.mkdir(exist_ok=True)
    store = SessionStore(str(path))
    store.init_meta(path.name.split(".")[0], "agent", "/p", "/w", ["alice"])
    store.meta["name"] = f"About {path.name.split('.')[0]}" if name is None else name
    if config is not None:
        alice = {
            "creature_id": "alice",
            "name": "alice",
            "config_snapshot": pack_agent_config(config),
            "pwd": str(path.parent),
            "is_privileged": True,
        }
        store.meta[MANIFEST_KEY] = {
            "kind": "kohakuterrarium.live_graph",
            "version": 1,
            "revision": 1,
            "graph_id": "graph-saved",
            "creatures": [alice],
            "channels": [],
            "listen": [],
            "send": [],
        }
    for kind in ("user_input", "user_message"):
        store.append_event(
            "alice", kind, {"content": "hello"}, turn_index=1, branch_id=1
        )
    for number in range(200):
        store.append_event("alice", "text", {"content": f"{number} " * 200})
    for picture in pictures:
        store.write_artifact(picture, b"cat")
    store.close()
    store_whole(path)
    return path


def upgrade(path: Path) -> Path:
    return Path(ensure_latest_version(str(path)))


def on_disk(*paths: Path) -> int:
    """The size of these databases with what SQLite keeps beside them."""
    files = [Path(f"{path}{end}") for path in paths for end in ("", "-wal", "-shm")]
    return sum(file.stat().st_size for file in files if file.exists())


def damage_middle(path: Path) -> None:
    """Overwrite pages in the middle, so that the start and the length look right."""
    size = path.stat().st_size
    with path.open("r+b") as file:
        file.seek(size // 4)
        file.write(os.urandom(size // 2))


def test_old_files_are_listed_with_their_size_and_only_safe_ones_are_deleted(
    client, tmp_path
):
    done = save(tmp_path / "done.kohakutr", "a.png", "b.png")
    with closing(sqlite3.connect(f"{done}.drives")) as db, db:
        db.execute("CREATE TABLE drives (id)")
    done_now = upgrade(done)
    # One that was upgraded twice, with the file of each format.
    twice = save(tmp_path / "twice.kohakutr", "c.png")
    second = Path(shutil.copy(twice, f"{twice}.v3"))
    shutil.copytree(tmp_path / "twice.artifacts", f"{twice}.artifacts")
    store_whole(twice, version=2)
    upgrade(second)
    ancient = save(tmp_path / "ancient.kt", "k.png", name="")
    ancient_now = upgrade(ancient)
    with closing(SessionStore(ancient_now)) as store:
        store.append_event("alice", "user_input", {"content": "since then"})
    away = save(tmp_path / "mirror" / "away.kohakutr")
    away_now = upgrade(away)
    held = save(tmp_path / "held.kohakutr")
    upgrade(held)
    hurt = save(tmp_path / "hurt.kohakutr")
    damage_middle(upgrade(hurt))
    # An older KT went on in this one after the upgrade.
    wrote = save(tmp_path / "wrote.kohakutr")
    upgrade(wrote)
    with closing(sqlite3.connect(wrote)) as db, db:
        db.execute("CREATE TABLE later (id)")
    cut = save(tmp_path / "cut.kohakutr")
    with upgrade(cut).open("r+b") as file:
        file.truncate(5000)
    never = save(tmp_path / "never.kohakutr")

    listed = client.get(OLD).json()
    rows = {row["name"]: row for row in listed["items"]}
    assert set(rows) == {"done", "twice", "ancient", "away", "held", "hurt"}
    assert rows["done"]["title"] == "About done"
    assert (rows["ancient"]["title"], rows["ancient"]["creature"]) == ("hello", "alice")
    drives = Path(f"{done}.drives")
    assert rows["done"]["bytes"] == on_disk(done, drives) + 6
    assert rows["twice"]["bytes"] == on_disk(twice, second) + 3
    assert listed["bytes"] == sum(row["bytes"] for row in rows.values())

    # Meanwhile one goes on in its new file, a program holds an old one, and an
    # older KT writes into another.
    running = SessionStore(done_now, writer_lock=True)
    lock = acquire_writer_lock(str(held))
    try:
        ids = [row["id"] for row in rows.values()]
        after = client.post(f"{OLD}/delete", json={"ids": [*ids, "0/wrote.kohakutr"]})
    finally:
        release_writer_lock(lock)
        running.close()
    after = after.json()
    kept = {one["name"]: one["reason"] for one in after["kept"]}
    assert kept == {"held": "in_use", "hurt": "damaged", "wrote": "changed"}
    assert {row["name"] for row in after["items"]} == {"held", "hurt"}
    for gone in (done, drives, twice, second, ancient, away):
        assert not gone.exists()
    for stays in (done_now, Path(f"{done_now}.drives"), away_now, held, hurt, wrote):
        assert stays.is_file()
    assert cut.is_file() and never.is_file()

    # The sessions are whole: what was said and every picture.
    for name, picture in (("done", "a.png"), ("done", "b.png"), ("twice", "c.png")):
        shown = client.get(f"/api/sessions/{name}/artifacts/{picture}")
        assert shown.content == b"cat", name
        told = client.get(f"/api/sessions/{name}/history/alice").json()
        assert any(event.get("content") == "hello" for event in told["events"])
    told = client.get("/api/sessions/ancient/history/alice").json()
    assert "since then" in [event.get("content") for event in told["events"]]
    listing = client.get("/api/sessions?refresh=true").json()["sessions"]
    assert [one["name"] for one in listing].count("ancient") == 1
    # Whoever kept the path of an old file still gets to the session.
    assert resolve_session(str(done)) == done_now
    assert resolve_session(str(away)) == away_now
    assert not (tmp_path / "done.artifacts").exists()
    assert client.get("/api/sessions/left-files").json()["items"] == []


def test_a_conversion_is_told_to_every_page_and_done_once(
    client, tmp_path, monkeypatch
):
    """Fault caught: a page that is loaded again, or another one, sees nothing of the
    conversion it waits for, or begins a second one."""
    old = save(tmp_path / "long.kohakutr", config=AgentConfig(name="alice"))
    before = old.read_bytes()
    is_read, go_on, begun = threading.Event(), threading.Event(), []

    def held(source: str, target: str) -> None:
        begun.append(source)
        is_read.set()
        assert go_on.wait(30)
        MIGRATE(source, target)

    monkeypatch.setitem(MIGRATORS, (3, 4), held)
    url = "/api/sessions/long/resume"

    def told(at: str) -> list[bool]:
        rows = client.get(at).json()
        rows = rows if isinstance(rows, list) else rows["sessions"]
        return [row["converts"] for row in rows]

    lists = ("/api/sessions?refresh=true", "/api/sessions/open")
    assert [told(at) for at in lists] == [[True], [True]]
    assert client.post(f"{url}/preflight", json={}).json()["converts"] is True
    assert client.get("/api/sessions/long/history").json()["converts"] is True
    assert client.get("/api/sessions/converting").json() == {"converting": []}

    first = client.post(url, params={"wait": "false"})
    assert first.status_code == 202, first.text
    assert is_read.wait(30)
    [row] = client.get("/api/sessions/converting").json()["converting"]
    assert (row["name"], row["title"], row["converts"]) == ("long", "About long", True)
    assert 0 <= row["done"] < row["total"]
    # With accounts: who may see this folder beside their own, and who only their own.
    own = tmp_path / "own"
    [seen] = converting_rows(SessionFolders(own, tmp_path))
    assert (seen["name"], seen["title"]) == ("long", "About long")
    assert converting_rows(SessionFolders(own)) == []
    second = client.post(url, params={"wait": "false"})
    assert second.json()["operation"] == first.json()["operation"]

    go_on.set()
    ended = client.post(url)
    assert ended.status_code == 200, ended.text
    assert client.get("/api/sessions/converting").json() == {"converting": []}
    assert told(lists[0]) == [False]
    assert len(begun) == 1
    assert old.read_bytes() == before


def test_a_picture_only_the_old_folder_has_stays(client, tmp_path):
    old = save(tmp_path / "s.kohakutr", "a.png", "b.png", "c.png")
    now = upgrade(old)
    newer = tmp_path / "s.kohakutr.artifacts"
    (newer / "b.png").unlink()
    store = SessionStore(now)
    store.delete_artifact("c.png")
    store.close()

    [row] = client.get(OLD).json()["items"]
    client.post(f"{OLD}/delete", json={"ids": [row["id"]]})
    assert not old.exists()
    assert client.get("/api/sessions/s/artifacts/b.png").content == b"cat"
    left = {path.name for path in (tmp_path / "s.artifacts").iterdir()}
    assert left == {"b.png"}
