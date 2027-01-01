"""A server with many sessions: the page reads them once, hears what changed, and the
user deletes several after one question."""

import sys
from contextlib import contextmanager
from pathlib import Path
from subprocess import PIPE, Popen

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.recently_deleted import days
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(60)

DELETED = "/api/sessions/deleted"
OPEN = "/api/sessions/open"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    deps.set_service(LocalTerrariumService(Terrarium(session_dir=str(tmp_path))))
    with TestClient(create_app()) as client:
        yield client
    deps.set_service(None)


def save(folder: Path, name: str, picture: str = "") -> SessionStore:
    """A saved session that is open in the sidebar, with a picture it shows."""
    store = SessionStore(str(folder / f"{name}.kohakutr"))
    store.init_meta(name, "agent", "/p", str(folder / "work"), ["alice"])
    store.set_conversation_open(True)
    store.append_event("alice", "user_input", {"content": f"hello {name}"})
    if picture:
        store.write_artifact(picture, b"cat")
        shown = f"![](/api/sessions/{name}/artifacts/{picture})"
        store.append_event("alice", "assistant", {"content": shown})
    return store


HOLD = """
import sys
from kohakuterrarium.utils.file.lock import FileLock
lock = FileLock(sys.argv[1])
lock.acquire()
print("held", flush=True)
sys.stdin.read()
"""


@contextmanager
def held_elsewhere(lock: Path):
    """Another process has the session of ``lock`` open."""
    command = [sys.executable, "-c", HOLD, str(lock)]
    with Popen(command, stdin=PIPE, stdout=PIPE, text=True) as other:
        assert other.stdout.readline() == "held\n"
        yield
        other.stdin.close()


def listed(client: TestClient) -> dict[str, dict]:
    rows = client.get("/api/sessions", params={"limit": 20}).json()["sessions"]
    return {row["name"]: row for row in rows}


class Page:
    """The rows a page has when it only takes in what changed."""

    def __init__(self, client: TestClient) -> None:
        self._client = client
        self._mark = ""
        self.rows: dict[str, dict] = {}

    def take(self, answer: dict) -> set[str]:
        """Put an answer in; the ids of the rows it had to say something of."""
        if answer["whole"]:
            self.rows = {}
        for one in answer["gone"]:
            del self.rows[one]
        self.rows |= {row["id"]: row for row in answer["rows"]}
        self._mark = answer["mark"]
        return {row["id"] for row in answer["rows"]} | {*answer["gone"]}

    def look(self) -> set[str]:
        """Ask for the news, which leave it with what the whole list has."""
        news = self.take(
            self._client.get(OPEN, params={"since": self._mark})
            .raise_for_status()
            .json()
        )
        whole = {row["id"]: row for row in self._client.get(OPEN).json()}
        assert without_clock(self.rows) == without_clock(whole)
        return news


def without_clock(rows: dict[str, dict]) -> dict[str, dict]:
    return {
        key: {**row, "turn": {**(row.get("turn") or {}), "now": None}}
        for key, row in rows.items()
    }


def test_the_sidebar_is_read_once_and_then_told_only_what_changed(client, tmp_path):
    (tmp_path / "work").mkdir()
    for number in range(4):
        save(tmp_path, f"s{number}").close()

    sidebar = client.get("/api/sidebar").json()
    page = Page(client)
    assert page.take(sidebar["open"]) == {row["id"] for row in client.get(OPEN).json()}
    assert len(page.rows) == 4
    assert sidebar["projects"] == client.get("/api/projects").json()
    asked = {"limit": 12, "gems": False, "hidden": False}
    recent = client.get("/api/sessions", params=asked).json()
    assert sidebar["recent"] == recent
    assert page.look() == set()

    creature = tmp_path / "mika"
    creature.mkdir()
    (creature / "config.yaml").write_text("name: mika\nsystem_prompt: Help.\n")
    begun = client.post(
        "/api/sessions/active/creature",
        json={"config_path": str(creature), "pwd": str(tmp_path / "work")},
    ).json()
    (runs,) = page.look()
    assert page.rows[runs]["runtime_id"] == begun["session_id"]

    # The next session is offered the folder of this one.
    told = client.get("/api/configs/server-info").json()["last_workdir"]
    assert Path(told) == tmp_path / "work"

    # Another program has a session open: the list says so while it does.
    with held_elsewhere(tmp_path / "s0.kohakutr.lock"):
        assert "open_in" in listed(client)["s0"]
    assert not any("open_in" in row for row in listed(client).values())

    assert client.put("/api/sessions/s1/title", json={"title": "Cats"}).is_success
    (named,) = page.look()
    assert page.rows[named]["title"] == "Cats"

    assert client.delete("/api/sessions/s2").is_success
    (gone,) = page.look()
    assert gone not in page.rows

    # A page that comes from an earlier start of the server gets everything.
    page.take(client.get(OPEN, params={"since": "earlier.7"}).json())
    assert len(page.rows) == 4
    assert page.look() == set()


@pytest.mark.parametrize("several", [False, True])
def test_a_joined_session_is_deleted_with_all_it_was_joined_from(
    client, tmp_path, several
):
    creature = tmp_path / "mika"
    creature.mkdir()
    (creature / "config.yaml").write_text("name: mika\nsystem_prompt: Help.\n")

    def begun(title: str) -> str:
        """The running session of a new creature, with a title and a picture."""
        named = {"config_path": str(creature), "name": title.lower()}
        asked = {**named, "pwd": str(tmp_path)}
        made = client.post("/api/sessions/active/creature", json=asked).json()
        name = saved_name(made["session_id"])
        assert client.put(
            f"/api/sessions/{name}/title", json={"title": title}
        ).is_success
        pictures = tmp_path / f"{name}.artifacts" / "generated_images"
        pictures.mkdir(parents=True)
        (pictures / f"{title}.png").write_bytes(b"cat")
        return made["session_id"]

    def saved_name(running: str) -> str:
        rows = client.get(OPEN).json()
        return next(r["saved_name"] for r in rows if r["runtime_id"] == running)

    def joined(one: str, other: str) -> str:
        answer = client.post(f"/api/sessions/topology/{one}/merge/{other}")
        return answer.raise_for_status().json()["session_id"]

    save(tmp_path, "other").close()
    team = saved_name(joined(joined(begun("Cats"), begun("Dogs")), begun("Birds")))
    # Nobody asks for a new look at the files.
    wait_until_sync(lambda: {*listed(client)} == {team, "other"}, what="one row")
    (now,) = client.get("/api/sessions/active").json()
    birds = f"/api/sessions/active/{now['session_id']}/creatures/birds"
    assert client.delete(birds).is_success
    wait_until_sync(
        lambda: {*listed(client)[team]["creatures"]} == {"cats", "dogs"},
        what="the row without the creature that left",
    )

    before, pictures = {*listed(client)}, {*tmp_path.glob("*.artifacts/*/*.png")}
    assert pictures
    if several:
        names = [team, "other"]
        about = client.post("/api/sessions/deletion", json={"names": names}).json()
        asked = {"names": names, "artifacts": True}
        done = client.post("/api/sessions/delete", json=asked).json()
        assert done["deleted"] == names and not done["failed"]
    else:
        about = client.get(f"/api/sessions/{team}/deletion").json()
        done = client.delete(f"/api/sessions/{team}", params={"artifacts": True}).json()
    assert {"Cats", "Dogs", "Birds"} <= {*about["joined"]}
    assert about["files"] and not about["shown_elsewhere"]
    assert len(done["joined"]) == len(about["joined"])

    rows = client.get("/api/sessions", params={"refresh": True}).json()["sessions"]
    assert [row["name"] for row in rows] == ([] if several else ["other"])
    assert not list(tmp_path.glob("*.artifacts/*/*.png"))

    # They come back as the one row that they were, each with its pictures.
    ids = {"ids": done["aside"] if several else [done["aside"]]}
    assert client.post(f"{DELETED}/restore", json=ids).is_success
    client.get("/api/sessions", params={"refresh": True})
    assert {*listed(client)} == before
    assert {*tmp_path.glob("*.artifacts/*/*.png")} == pictures

    ids = {"ids": [client.delete(f"/api/sessions/{team}").json()["aside"]]}
    assert client.post(f"{DELETED}/delete", json=ids).json()["items"] == []
    assert not list(tmp_path.rglob("*.png"))


def test_several_are_deleted_after_one_question_and_what_others_show_stays(
    client, tmp_path, monkeypatch
):
    monkeypatch.setattr(days, "DEFAULT_DAYS", 0)

    # A fork has its own copy of a picture and names the one of its parent. Of "parent" and
    # "root" (through "middle") one stays; "first" and "second" have only each other.
    def forked(source: SessionStore, name: str) -> SessionStore:
        path = str(tmp_path / f"{name}.kohakutr")
        return source.fork(path, at_event_id=2, name=name)

    first = save(tmp_path, "first", "a.png")
    parent = save(tmp_path, "parent", "b.png")
    root = save(tmp_path, "root", "c.png")
    middle = forked(root, "middle")
    alone, used = save(tmp_path, "alone", "d.png"), save(tmp_path, "used", "e.png")
    stores = [forked(first, "second"), forked(parent, "fork"), forked(middle, "last")]
    for store in [*stores, first, parent, middle, root, alone, used]:
        store.close()
    used = SessionStore(used.path, writer_lock=True)
    chosen = ["first", "second", "parent", "root", "middle", "alone", "used"]

    question = client.post("/api/sessions/deletion", json={"names": chosen}).json()
    assert (question["sessions"], question["files"], question["bytes"]) == (7, 4, 12)
    assert question["shown_elsewhere"] is True

    # Somebody writes "used", and "never" is not there any more.
    asked = {"names": [*chosen, "never"], "artifacts": True}
    done = client.post("/api/sessions/delete", json=asked).json()
    assert done["deleted"] == [*chosen[:-1], "never"]
    assert [one["name"] for one in done["failed"]] == ["used"]
    # The page tells it in its own language, without the process and the file.
    said = done["failed"][0]["said"]
    assert said["en"] != done["failed"][0]["error"]
    assert all(str(used.path) not in one and one for one in said.values())
    assert done["artifacts"] == "kept"
    used.close()

    listed = client.get("/api/sessions", params={"refresh": True}).json()["sessions"]
    left = {row["name"] for row in listed}
    assert left == {"fork", "last", "used"}
    shown = {path.parent.name for path in tmp_path.rglob("*.png")}
    stay = ("parent", "fork", "root", "middle", "last", "used")
    assert shown == {f"{name}.artifacts" for name in stay}
