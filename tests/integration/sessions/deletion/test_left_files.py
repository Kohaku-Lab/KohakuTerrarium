"""Files that sessions left on the disk: the user sees what they are and deletes them."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.session.migrations import ensure_latest_version
from kohakuterrarium.session.building import building_name
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.studio.persistence.recently_deleted import days
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.budding.folder import make_own
from kohakuterrarium.terrarium.session.files import partial_path
from kohakuterrarium.utils.config_dir import config_dir
from tests.helpers.packages.git_tree import Tree
from tests.helpers.sessions.session_formats import store_whole

pytestmark = pytest.mark.timeout(60)

LEFT = "/api/sessions/left-files"
COPIES = "/api/sessions/bud-copies"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    # Only what goes at once can leave files.
    monkeypatch.setattr(days, "DEFAULT_DAYS", 0)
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


def test_copies_of_buds_are_counted_and_go_when_nothing_is_lost(client, tmp_path):
    """The user sees what the copies take; one with work, or of an open session, stays."""
    project = Tree(tmp_path / "project")
    project.commit(**{"a.txt": "one\n"})
    place, copies = config_dir() / "buds", {}
    for name in ("idle", "work", "live"):
        session = tmp_path / f"{name}.kohakutr"
        copies[name] = Path(make_own(str(project.root), place, name, str(session)).root)
    (copies["work"] / "a.txt").write_text("work\n")
    live = save(tmp_path / "live.kohakutr")
    live.meta["pwd"] = str(copies["live"])
    live.close()
    live = SessionStore(str(tmp_path / "live.kohakutr"), writer_lock=True)

    listed = client.get(COPIES).json()
    rows = {row["name"]: row for row in listed["items"]}
    assert set(rows) == {"idle", "work"} and listed["count"] == 3
    assert rows["idle"]["project"] == "project" and rows["idle"]["bytes"] > 0
    after = client.post(
        f"{COPIES}/delete", json={"ids": [row["id"] for row in rows.values()]}
    ).json()
    assert after["kept"] == [rows["work"]["id"]] and after["count"] == 2
    assert [one for one in copies if copies[one].exists()] == ["work", "live"]
    live.close()
    # A saved session goes on in it: the user may delete it, and is told so.
    [saved] = [r for r in client.get(COPIES).json()["items"] if r["name"] == "live"]
    assert saved["session"]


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


def save_old(path: Path, *pictures: str, version: int = 3) -> Path:
    """A closed session as an older KT left it."""
    save(path, *pictures).close()
    store_whole(path, version=version)
    return path


@pytest.mark.parametrize(
    ("first", "between"), [(2, False), (3, False), (2, True)], ids=["2", "3", "2-3"]
)
def test_the_folder_from_before_an_upgrade_is_left_once_its_file_is_gone(
    client, tmp_path, first, between
):
    """``between``: the file of a KT 2.x that upgraded the session before still lies there."""
    old = save_old(tmp_path / "s.kohakutr", "a.png", "b.png", "c.png", version=first)
    if between:
        second = Path(shutil.copy(old, f"{old}.v3"))
        store_whole(second)
        shutil.copytree(tmp_path / "s.artifacts", f"{old}.artifacts")
    now = Path(ensure_latest_version(old))
    assert now.name == "s.kohakutr-v4"
    store = SessionStore(now)
    store.delete_artifact("b.png")
    store.write_artifact("d.png", b"cat")
    store.close()
    # Only the older folder has this one.
    (tmp_path / "s.kohakutr.artifacts" / "c.png").unlink()
    assert client.get(LEFT).json()["items"] == []

    old.unlink()
    [row] = client.get(LEFT).json()["items"]
    assert (row["kind"], row["name"], row["files"]) == ("before_upgrade", "s", 2)
    after = client.post(f"{LEFT}/delete", json={"ids": [row["id"]]}).json()
    assert (after["items"], after["kept"]) == ([], [])
    assert [path.name for path in (tmp_path / "s.artifacts").iterdir()] == ["c.png"]
    for picture in ("a.png", "c.png", "d.png"):
        shown = client.get(f"/api/sessions/s/artifacts/{picture}")
        assert shown.content == b"cat", picture

    # Deleted with its files or without: nothing of one format passes for a session.
    assert client.delete("/api/sessions/s").status_code == 200
    [row] = client.get(LEFT).json()["items"]
    assert (row["kind"], row["files"]) == ("deleted_session", 3)
    client.post(f"{LEFT}/delete", json={"ids": [row["id"]]})
    assert not list(tmp_path.glob("*.artifacts"))


def test_files_that_something_may_still_need_are_not_listed(client, tmp_path):
    kept = []

    def keep(folder: Path) -> None:
        folder.mkdir(exist_ok=True)
        (folder / "a.png").write_bytes(b"cat")
        kept.append(folder / "a.png")

    # One that is converted right now, and one that a merge is still writing.
    session = tmp_path / "s.kohakutr"
    keep(Path(f"{building_name(session)}.artifacts"))
    keep(artifacts_folder(partial_path(session)))
    # The first ending of a session file, after its upgrade.
    first = save_old(tmp_path / "first.kt", "a.png", version=2)
    assert Path(ensure_latest_version(first)).name == "first.kt-v4"
    first.unlink()
    keep(tmp_path / "first.artifacts")
    keep(tmp_path / "first.kt.artifacts")
    # A file that was put aside as damaged, from before the upgrade or after it.
    for name, hurt in (("early", ""), ("late", "-v4")):
        old = save_old(tmp_path / f"{name}.kohakutr", "a.png")
        ensure_latest_version(old)
        Path(f"{old}{hurt}").rename(f"{old}{hurt}.damaged-1")
        if hurt:
            old.unlink()
        keep(tmp_path / f"{name}.artifacts")
        keep(tmp_path / f"{name}.kohakutr.artifacts")
    # A newer KT went on with this one.
    save_old(tmp_path / "next.kohakutr", "a.png").rename(tmp_path / "next.kohakutr-v9")
    keep(tmp_path / "next.artifacts")
    keep(tmp_path / "next.kohakutr.artifacts")
    # Written with other letters, as Windows allows.
    save_old(tmp_path / "Loud.kohakutr", "a.png").rename(tmp_path / "loud.kohakutr")
    keep(tmp_path / "Loud.artifacts")

    found = client.get(LEFT).json()["items"]
    assert [(row["name"], row["kind"]) for row in found] == []
    client.post(f"{LEFT}/delete", json={"ids": [f"0/{p.parent.name}" for p in kept]})
    assert all(path.is_file() for path in kept)
