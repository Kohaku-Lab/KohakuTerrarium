"""Files that sessions left on the disk: the user sees what they are and deletes them."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium

pytestmark = pytest.mark.timeout(60)

LEFT = "/api/sessions/left-files"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    deps.set_service(LocalTerrariumService(Terrarium(session_dir=str(tmp_path))))
    with TestClient(create_app()) as client:
        yield client
    deps.set_service(None)


def save(path: Path, *pictures: str) -> SessionStore:
    path.parent.mkdir(exist_ok=True)
    store = SessionStore(str(path))
    name = path.name.split(".")[0]
    store.init_meta(name, "agent", "/p", "/w", ["alice"])
    store.append_event("alice", "user_input", {"content": "hello"})
    for picture in pictures:
        store.write_artifact(picture, b"cat")
    return store


def test_what_sessions_left_is_listed_and_only_that_is_deleted(client, tmp_path):
    save(tmp_path / "gone.kohakutr", "a.png", "b.txt").close()
    save(tmp_path / "mirror" / "away.kohakutr", "c.png").close()
    kept = save(tmp_path / "kept.kohakutr", "d.png")
    parent = save(tmp_path / "parent.kohakutr", "e.png")
    parent.append_event(
        "alice", "assistant", {"content": "![](/api/sessions/parent/artifacts/e.png)"}
    )
    parent.fork(str(tmp_path / "fork.kohakutr"), at_event_id=2, name="fork").close()
    # After the upgrade "f" was deleted, "h" came along, and "g" is only in the old folder.
    save(tmp_path / "old.kohakutr", "f.png", "g.png", "h.png").close()
    upgraded = save(tmp_path / "old.kohakutr.v3", "h.png", "new.png")
    upgraded.delete_artifact("f.png")
    # A damaged file that was put aside is no deleted session.
    save(tmp_path / "hurt.kohakutr", "i.png").close()
    (tmp_path / "hurt.kohakutr").rename(tmp_path / "hurt.kohakutr.damaged-1")
    for store in (kept, parent, upgraded):
        store.close()

    assert client.get(LEFT).json() == {"items": [], "files": 0, "bytes": 0}
    (tmp_path / "old.kohakutr").unlink()
    for name in ("gone", "away", "parent"):
        assert client.delete(f"/api/sessions/{name}").status_code == 200
    left = client.get(LEFT).json()
    rows = {row["name"]: row for row in left["items"]}
    assert {name: (row["kind"], row["files"]) for name, row in rows.items()} == {
        "gone": ("deleted_session", 2),
        "away": ("deleted_session", 1),
        "parent": ("deleted_session", 1),
        "old": ("before_upgrade", 2),
    }
    assert (left["files"], left["bytes"]) == (6, 18)
    assert [name for name, row in rows.items() if row["maybe_shown"]] == ["parent"]
    for name in ("gone", "away"):
        (one,) = rows[name]["samples"]
        shown = client.get(
            f"/api/sessions/{one['session']}/artifacts/{one['artifact']}"
        )
        assert shown.content == b"cat"

    ids = [rows[name]["id"] for name in ("gone", "away", "old")]
    after = client.post(f"{LEFT}/delete", json={"ids": [*ids, "0/kept"]}).json()
    assert [row["name"] for row in after["items"]] == ["parent"]
    assert after["kept"] == []
    files = {path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*.png")}
    assert files >= {"kept.artifacts/d.png", "parent.artifacts/e.png"}
    assert files >= {"old.artifacts/g.png", "hurt.artifacts/i.png"}
    assert not files & {
        "old.artifacts/f.png",
        "old.artifacts/h.png",
        "gone.artifacts/a.png",
    }
    for picture in ("g.png", "h.png", "new.png"):
        shown = client.get(f"/api/sessions/old/artifacts/{picture}")
        assert shown.content == b"cat", picture
    assert not artifacts_folder(tmp_path / "mirror" / "away.kohakutr").exists()


def test_the_files_of_a_deleted_parent_are_marked_while_a_fork_of_its_fork_shows_them(
    client, tmp_path
):
    grandparent = save(tmp_path / "first.kohakutr", "a.png")
    grandparent.append_event(
        "alice", "assistant", {"content": "![](/api/sessions/first/artifacts/a.png)"}
    )
    second = grandparent.fork(
        str(tmp_path / "second.kohakutr"), at_event_id=2, name="second"
    )
    third = second.fork(str(tmp_path / "third.kohakutr"), at_event_id=2, name="third")
    for store in (third, second, grandparent):
        store.close()
    for name in ("first", "second"):
        assert client.delete(f"/api/sessions/{name}").status_code == 200
    rows = {row["name"]: row for row in client.get(LEFT).json()["items"]}
    assert rows["first"]["maybe_shown"] is True
