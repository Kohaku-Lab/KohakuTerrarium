"""A conversation deleted by a quick hand comes back whole, or goes for good."""

import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.upkeep import old_deleted
from kohakuterrarium.cli.entry import ui
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.deletion import delete_row
from kohakuterrarium.studio.persistence.known import known_sessions
from kohakuterrarium.studio.sessions.deletion.recently_deleted import end_old
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.budding.copies import worked_in
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(60)

AT = "/api/sessions"
DELETED = f"{AT}/deleted"


@pytest.fixture
def client(monkeypatch, tmp_path):
    folder = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    deps.set_service(LocalTerrariumService(Terrarium(session_dir=str(folder))))
    with TestClient(create_app()) as client:
        yield client
    deps.set_service(None)


def save(folder: Path, saved_as: str, said: str, **meta) -> None:
    folder.mkdir(exist_ok=True)
    store = SessionStore(str(folder / f"{saved_as}.kohakutr"))
    store.init_meta(saved_as, "agent", "/p", str(folder.parent / "work"), ["alice"])
    store.append_event("alice", "user_input", {"content": said})
    for key, value in meta.items():
        store.meta[key] = value
    store.write_artifact("cat.png", b"cat")
    store.close()


def files_of(folder: Path) -> list[Path]:
    """The files of the conversations as a person has them."""
    return [
        file
        for file in sorted(folder.rglob("*"))
        if file.is_file()
        and not file.name.startswith((".kt-index", ".deleted"))
        and not file.name.endswith(("lock", "-shm", "-wal"))
        and file.parent.name != ".kt-search"
    ]


def contents(folder: Path) -> dict[str, bytes]:
    """What is in :func:`files_of`, by their places."""
    found = files_of(folder)
    return {one.relative_to(folder).as_posix(): one.read_bytes() for one in found}


def test_deleted_brought_back_and_gone_after_its_days(client, tmp_path):
    folder = tmp_path / "sessions"
    save(folder, "trip", "a week in Kyoto", name="Trip to Kyoto")
    save(folder, "bread", "how long does sourdough rest", name="Bread")
    marks = {"names": ["trip"], "pinned": True, "hidden": True}
    client.put(f"{AT}/marks", json=marks).raise_for_status()

    def listed(**query) -> dict[str, dict]:
        query = {"refresh": "true", "hidden": "true", **query}
        found = client.get(AT, params=query).raise_for_status().json()["sessions"]
        return {row["name"]: row for row in found}

    def deleted() -> list[dict]:
        return client.get(DELETED).raise_for_status().json()["items"]

    def restore(*ids: str) -> dict:
        body = {"ids": [*ids]}
        return client.post(f"{DELETED}/restore", json=body).raise_for_status().json()

    before, files = listed(), contents(folder)
    kept_quiet = {"state": "saved", "hidden": True, "given_by": ""}
    assert {*before} == {"trip", "bread"} and deleted() == []

    # The question says for how long; the answer has what Undo needs.
    about = client.get(f"{AT}/trip/deletion").json()
    assert about["days"] == 30 and about["files"] == 1
    done = client.delete(f"{AT}/trip").raise_for_status().json()
    assert {*listed()} == {"bread"}
    assert client.get(f"{AT}/trip/artifacts/cat.png").status_code == 404
    assert restore(done["aside"])["restored"][0]["name"] == "trip"
    assert contents(folder) == files

    # Again, together with another one, and found in the list this time.
    client.post(f"{AT}/delete", json={"names": ["trip", "bread"]}).raise_for_status()
    assert listed() == {} and listed(search="Kyoto") == {}
    assert client.get(f"{AT}/left-files").json()["items"] == []
    rows = {row["name"]: row for row in deleted()}
    assert rows["trip"]["title"] == "Trip to Kyoto" and rows["trip"]["bytes"] > 0
    assert 29 < (rows["trip"]["until"] - time.time()) / 86400 <= 30
    # A plugin that asks keeps what it knows of it, and does not quote it.
    assert known_sessions([folder], ["trip"])["trip"] == kept_quiet
    # A person finds it by its title in a file manager.
    assert list((folder / "Recently deleted").glob("*Trip to Kyoto*/trip.kohakutr*"))
    restore(rows["trip"]["id"])

    # Everything is as it was: name, marks, project, search, pictures.
    back = listed()["trip"]
    for same in ("title", "project", "last_active", "preview"):
        assert back[same] == before["trip"][same]
    assert client.get(f"{AT}/marks").json() == {"pinned": ["trip"], "hidden": ["trip"]}
    assert {*listed(search="Kyoto")} == {"trip"}
    assert client.get(f"{AT}/trip/artifacts/cat.png").content == b"cat"
    assert {n: b for n, b in files.items() if n.startswith("trip")} == {
        n: b for n, b in contents(folder).items() if n.startswith("trip")
    }

    # One for good; its marks go with it.
    client.delete(f"{AT}/trip").raise_for_status()
    trip = next(row["id"] for row in deleted() if row["name"] == "trip")
    left = client.post(f"{DELETED}/delete", json={"ids": [trip]}).json()
    assert [row["name"] for row in left["items"]] == ["bread"]
    assert client.get(f"{AT}/marks").json() == {"pinned": [], "hidden": []}
    assert known_sessions([folder], ["trip"])["trip"]["state"] == "deleted"
    asked = client.post(f"{DELETED}/restore", json={"ids": [trip]})
    assert asked.status_code == 404


async def test_after_its_days_it_goes_by_itself(monkeypatch, tmp_path, client):
    """Fewer days end what is older than that, at a quiet moment, and 0 keeps nothing."""
    folder = tmp_path / "sessions"
    now = time.time()
    for name, ago in (("old", 10), ("new", 3)):
        save(folder, name, "last month")
        with monkeypatch.context() as patch:
            patch.setattr(time, "time", lambda ago=ago: now - ago * 86400)
            client.delete(f"{AT}/{name}").raise_for_status()
    assert (await end_old(None, folder)).names == ()
    # Two of a page of one; the press alone ends nothing.
    page = client.get(DELETED, params={"limit": 1, "offset": 1}).json()
    assert ([row["name"] for row in page["items"]], page["total"]) == (["old"], 2)
    listed = client.put(f"{DELETED}/days", json={"days": 7}).json()
    assert [row["name"] for row in listed["items"]] == ["new", "old"]
    assert (await end_old(None, folder)).names == ("old",)
    [row] = client.get(DELETED).json()["items"]
    client.post(f"{DELETED}/delete", json={"ids": None}).raise_for_status()
    assert row["name"] == "new" and contents(folder) == {}

    save(folder, "quick", "no need to keep this")
    client.put(f"{DELETED}/days", json={"days": 0}).raise_for_status()
    done = client.delete(f"{AT}/quick", params={"artifacts": "true"}).json()
    assert done["aside"] == "" and contents(folder) == {}
    assert client.put(f"{DELETED}/days", json={"days": -1}).status_code == 400


def test_what_one_shows_of_another_stays_until_both_are_gone(client, tmp_path):
    """A fork shows the pictures of the conversation that it was made from."""
    folder = tmp_path / "sessions"
    save(folder, "first", "draw a cat")
    fork = {"fork": {"parent_session_id": "first"}}
    save(folder, "second", "and a dog", lineage=fork)
    picture = folder / "first.kohakutr.artifacts" / "cat.png"
    shown = picture if picture.exists() else folder / "first.artifacts" / "cat.png"

    first = client.delete(f"{AT}/first").json()["aside"]
    second = client.delete(f"{AT}/second").json()["aside"]
    assert shown.exists() and client.get(f"{AT}/left-files").json()["items"] == []
    # The fork may come back, and shows the picture still.
    client.post(f"{DELETED}/delete", json={"ids": [first]}).raise_for_status()
    assert shown.exists()
    client.post(f"{DELETED}/restore", json={"ids": [second]}).raise_for_status()
    assert client.get(f"{AT}/first/artifacts/cat.png").content == b"cat"


def test_a_place_that_a_deleted_one_works_in_is_kept(client, tmp_path):
    """The copy of a project that a bud works in goes with its conversation only."""
    folder = tmp_path / "sessions"
    place = tmp_path / "home" / "buds" / "p" / "1"
    save(folder, "bud", "try another way", pwd=str(place))
    named = {Path(one).name for one in worked_in([folder])}
    client.delete(f"{AT}/bud").raise_for_status()
    assert {Path(one).name for one in worked_in([folder])} == named == {"1"}


def test_on_a_disk_that_is_nearly_full_the_room_is_there_at_once(
    client, tmp_path, monkeypatch
):
    folder = tmp_path / "sessions"
    for name in ("one", "two"):
        save(folder, name, "a long talk")
    assert client.get(f"{AT}/one/deletion").json()["frees"] == 0
    left = shutil.disk_usage(tmp_path)._replace(free=300 << 20)
    monkeypatch.setattr(shutil, "disk_usage", lambda _folder: left)
    frees = client.get(f"{AT}/one/deletion").json()["frees"]
    done = client.delete(f"{AT}/one").json()
    [row] = client.get(DELETED).json()["items"]
    assert frees == done["frees"] == row["bytes"] > 3
    done = client.delete(f"{AT}/two", params={"for_good": 1, "artifacts": 1}).json()
    assert done["aside"] == "" and not [one for one in contents(folder) if "two" in one]


def test_one_whose_name_is_taken_says_its_new_one(client, tmp_path):
    folder = tmp_path / "sessions"
    save(folder, "tea", "green")
    aside = client.delete(f"{AT}/tea").json()["aside"]
    save(folder, "tea", "black")
    done = client.post(f"{DELETED}/restore", json={"ids": [aside]}).json()
    [back] = done["restored"]
    assert (back["was"], back["name"]) == ("tea", "tea-2")
    for name, said in (("tea", "black"), ("tea-2", "green")):
        listed = client.get(AT, params={"refresh": True, "search": said}).json()
        assert [row["name"] for row in listed["sessions"]] == [name]


def test_the_server_and_the_terminal_end_the_old_ones_by_themselves(
    tmp_path, monkeypatch
):
    """Each after a while, and not while something works."""
    folder = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    monkeypatch.setattr(old_deleted, "FIRST_SECONDS", 0.05)
    monkeypatch.setattr(old_deleted, "AGAIN_SECONDS", 0.05)

    def deleted_long_ago(name: str) -> None:
        save(folder, name, "long ago")
        now = time.time()
        with monkeypatch.context() as patch:
            patch.setattr(time, "time", lambda: now - 31 * 86400)
            delete_row([name], folder)

    deleted_long_ago("by-server")
    with TestClient(create_app()):
        wait_until_sync(lambda: not files_of(folder), what="the end of the first")
        # It looks again.
        deleted_long_ago("later")
        wait_until_sync(lambda: not files_of(folder), what="the end of the later")

    deleted_long_ago("by-terminal")
    monkeypatch.setattr(ui, "OLD_DELETED_SECONDS", 0.05)
    monkeypatch.setattr(ui, "ktui_unavailable", lambda: "")

    def launched(*_args) -> int:
        wait_until_sync(lambda: not files_of(folder), what="the end of the last")
        return 0

    monkeypatch.setattr(ui, "_run", launched)
    assert ui.main(["@a/creatures/b"]) == 0
