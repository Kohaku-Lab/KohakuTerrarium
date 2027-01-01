"""The way back to an old conversation: a user keeps it on top or out of the way, finds it by
what was said, goes on from the middle of it, gives it to somebody and deletes it with others.
"""

import io
import json
import zipfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.manage.caller import Caller, Reach
from kohakuterrarium.studio.manage.look import look
from kohakuterrarium.studio.persistence.session_index.said import reader
from kohakuterrarium.studio.sessions.live import tracking
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(60)

GEM = {"kind": "gem", "id": "ruby"}
PROMPTS = (1000, 5000, 9000)


@contextmanager
def server(folder: Path) -> Iterator[TestClient]:
    deps.set_service(LocalTerrariumService(Terrarium(session_dir=str(folder))))
    try:
        with TestClient(create_app()) as client:
            yield client
    finally:
        deps.set_service(None)


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    monkeypatch.setattr(tracking, "_kept", {})
    # Only a search reads the words.
    monkeypatch.setattr(reader, "START_SECONDS", 3600)
    with server(tmp_path) as client:
        yield client


def turn(store: SessionStore, agent: str, number: int, asked: str, said: str) -> None:
    """One whole turn: the question, the answer, what it used."""
    at = {"turn_index": number, "branch_id": 1}
    prompt = PROMPTS[(number - 1) % 3]
    used = {"prompt_tokens": prompt, "completion_tokens": 10, "cached_tokens": 0}
    store.append_event(agent, "user_input", {"content": asked}, **at)
    store.append_event(agent, "text", {"content": said}, **at)
    store.append_event(agent, "token_usage", used, **at)
    store.save_turn_rollup(agent, number, {"tokens_in": prompt, "tokens_out": 10})


def save(path: Path, agent: str, active: str, *turns: tuple[str, str], **meta) -> None:
    store = SessionStore(str(path))
    store.init_meta(path.name.split(".")[0], "agent", "/p", "/w", [agent])
    for number, (asked, said) in enumerate(turns, 1):
        turn(store, agent, number, asked, said)
    store.save_state(
        agent, token_usage={"last_prompt_tokens": 9000, "total_input_tokens": 15000}
    )
    leave(store, last_active=active, **meta)


def leave(store: SessionStore, **meta) -> None:
    """Close a session that was last active when ``meta`` says."""
    for key, value in meta.items():
        store.meta[key] = value
    store.close(update_status=False)


def _in_a_terminal(monkeypatch, answer: str) -> str:
    """The session that ``kt resume`` opens for this answer to its list, "" for none."""
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda _question: answer)
    path = resolve_session(None)
    return path.name.split(".")[0] if path else ""


def _looked_at(client, tmp_path, **args) -> list[str]:
    """What a creature that manages KT is told by ``kt_look``, line by line."""
    service = LocalTerrariumService(Terrarium())
    who = Caller("gem", "ruby", "Ruby")
    return client.portal.call(
        look, service, Reach(tmp_path), who, None, args
    ).text.splitlines()


def _kept_on_top_or_out_of_the_way(
    client, tmp_path, listed, search, monkeypatch
) -> None:
    """Pin ``login_1`` and put ``paint_1`` and a running session away."""

    def mark(*names: str, **marks: bool) -> dict:
        asked = {"names": names, **marks}
        answer = client.put("/api/sessions/marks", json=asked)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def in_sight() -> tuple[list[str], int]:
        asked = {"hidden": False, "pinned_first": True, "refresh": True}
        page = client.get("/api/sessions", params=asked).json()
        assert page["total"] == len(page["sessions"])
        return [row["name"] for row in page["sessions"]], page["hidden"]

    def in_its_project() -> int:
        [project] = client.get("/api/projects").json()["projects"]
        return project["session_count"]

    counted = in_its_project()
    mark("login_1", pinned=True)
    assert in_sight() == (["login_1", "gem_1", "paint_1"], 0)
    mark("paint_1", hidden=True, pinned=True)
    assert in_sight() == (["login_1", "gem_1"], 1)
    assert in_its_project() == counted - 1
    assert [row["name"] for row in search("red paint")["sessions"]] == ["paint_1"]
    # A terminal and a creature that manages KT are given the same, and find it by a word.
    numbered = [_in_a_terminal(monkeypatch, number) for number in "123"]
    assert numbered == ["login_1", "gem_1", ""]
    assert resolve_session("Paint it").name.startswith("paint_1.")
    first, second, *rest = _looked_at(client, tmp_path, at="recent")
    assert (first.split()[0], second.split()[0]) == ("login_1", "gem_1")
    assert not any(line.startswith("paint_1") for line in rest)
    [found] = _looked_at(client, tmp_path, search="red paint")
    assert found.startswith("paint_1 ")
    # A question of it brings it back, on top as the one used last, until it is answered.
    paint = str(tmp_path / "paint_1.kohakutr")
    asks = {"bob": [{"id": "q", "prompt": "Which red?"}]}
    leave(SessionStore(paint), open_questions=asks)
    assert in_sight() == (["paint_1", "login_1", "gem_1"], 0)
    leave(SessionStore(paint), open_questions={})
    assert in_sight() == (["login_1", "gem_1"], 1)

    # One that runs is put away once it has ended.
    (tmp_path / "solo").mkdir()
    (tmp_path / "solo" / "config.yaml").write_text("name: solo\n", encoding="utf-8")
    solo = {"config_path": str(tmp_path / "solo"), "pwd": str(tmp_path / "solo")}
    runs = client.post("/api/sessions/active/creature", json=solo).json()["session_id"]
    rows = client.get("/api/sessions/open").json()
    [saved] = [row["saved_name"] for row in rows if row["is_live"]]
    mark(saved, hidden=True)
    names, hidden = in_sight()
    assert saved in names and hidden == 1
    recent = client.get("/api/sidebar").json()["recent"]["sessions"]
    assert {row["name"] for row in recent} == {saved, "login_1"}
    for view in ("summary", "tree"):
        told = client.get(f"/api/sessions/{saved}/{view}")
        assert told.status_code == 200, told.text
    assert client.delete(f"/api/sessions/active/{runs}").status_code == 200
    assert in_sight() == (["login_1", "gem_1"], 2)

    # Marks stay for as long as the session can come back, and are taken off one by one.
    gone = client.post("/api/sessions/delete", json={"names": [saved]}).json()
    assert gone["deleted"] == [saved], gone
    assert saved in client.get("/api/sessions/marks").json()["hidden"]
    client.post("/api/sessions/deleted/delete", json={"ids": gone["aside"]})
    kept = {"pinned": ["login_1", "paint_1"], "hidden": ["paint_1"]}
    assert client.get("/api/sessions/marks").json() == kept
    mark("paint_1", hidden=False)
    assert mark("login_1", "paint_1", pinned=False) == {"pinned": [], "hidden": []}
    assert listed(pinned_first=True) == ["gem_1", "paint_1", "login_1"]


def test_an_old_conversation_is_found_gone_on_with_given_away_and_deleted(
    client, tmp_path, monkeypatch
):
    login = tmp_path / "login_1.kohakutr"
    save(
        login,
        "alice",
        "2025-03-14T09:00:00+00:00",
        ("Look at the page", "It has a form."),
        ("Why does it fail?", "The amber\nlantern cookie is dropped by the proxy."),
        ("And now?", "It holds."),
        ("Thanks", "Done."),
        name="登入 page",
    )
    store = SessionStore(str(login))
    store.write_artifact("form.png", b"picture")
    leave(store)
    save(
        tmp_path / "paint_1.kohakutr",
        "bob",
        "2025-04-01T00:00:00+00:00",
        ("Paint it", "Red paint."),
    )
    gem = tmp_path / "gem_1.kohakutr"
    save(gem, "ruby", "2026-01-01T00:00:00+00:00", ("", "Quiet."), started_by=GEM)
    tracking.keep(str(gem), GEM)

    def listed(**asked) -> list[str]:
        page = client.get("/api/sessions", params=asked).json()
        return [row["name"] for row in page["sessions"]]

    def search(words: str, **asked) -> dict:
        asked = {"search": words, "read": True, **asked}
        while (page := client.get("/api/sessions", params=asked).json())["unread"]:
            pass
        return page

    # Found by a word from the middle, once it is read; the row shows the place.
    assert listed(refresh=True) == ["gem_1", "paint_1", "login_1"]
    first = client.get("/api/sessions", params={"search": "lantern"}).json()
    assert (first["total"], first["unread"]) == (0, 3)
    (row,) = search("lantern cook")["sessions"]
    assert row["name"] == "login_1"
    assert "lantern cookie" in row["said"]["text"]
    assert (row["said"]["agent"], row["said"]["turn"]) == ("alice", 2)
    assert search("登入")["sessions"][0]["said"] is None

    # What is said later is found as well, and what was read before stays.
    store = SessionStore(str(login))
    turn(store, "alice", 5, "One more", "The harbour is open.")
    told = {"sender": "bob", "content": "The ferry\nleaves at noon.", "ts": 1.0}
    store.save_channel_message("quay", told)
    leave(store, last_active="2025-03-14T10:00:00+00:00")
    assert listed(refresh=True, limit=1, gems=False) == ["paint_1"]
    for word, number in (("harbour", 5), ("lantern", 2)):
        (row,) = search(word)["sessions"]
        assert (row["name"], row["said"]["turn"]) == ("login_1", number)
    (row,) = search("ferry")["sessions"]
    assert row["name"] == "login_1"
    assert row["said"]["text"].split() == "The ferry leaves at noon.".split()

    # By month and by creature.
    march = {"after": "2025-03-01T00:00:00Z", "before": "2025-04-01T00:00:00Z"}
    assert listed(**march) == ["login_1"]
    assert listed(creature="bob") == ["paint_1"]
    assert client.get("/api/sessions", params={"after": "soon"}).status_code == 400
    choices = client.get("/api/sessions/choices").json()
    assert choices["oldest"].startswith("2025-03-14")
    assert {one["name"] for one in choices["creatures"]} == {"alice", "bob", "ruby"}

    _kept_on_top_or_out_of_the_way(client, tmp_path, listed, search, monkeypatch)

    # On from the second answer: the new one has the turns and the numbers up to there.
    fork = client.post("/api/sessions/login_1/fork", json={"at_turn": 2}).json()["name"]
    told = client.get(f"/api/sessions/{fork}/history/alice").json()["events"]
    assert "lantern" in str(told) and "It holds." not in str(told)
    totals = client.get(f"/api/sessions/{fork}/summary").json()["totals"]
    assert (totals["turns"], totals["tokens"]["prompt"]) == (2, 6000)
    beside = ("-wal", "-shm", ".lock")
    (path,) = [
        found
        for found in tmp_path.glob(f"{fork}.kohakutr*")
        if found.is_file() and not found.name.endswith(beside)
    ]
    with closing(SessionStore.open_readonly(path)) as store:
        usage = store.load_token_usage("alice")
    assert (usage["last_prompt_tokens"], usage["total_input_tokens"]) == (5000, 6000)
    wrong = client.post("/api/sessions/login_1/fork", json={"at_turn": 99})
    assert wrong.status_code == 400
    # Each knows the other by its name in the list, and they can be compared.
    for one, other in ((fork, "login_1"), ("login_1", fork)):
        nodes = client.get(f"/api/sessions/{one}/tree").json()["nodes"]
        near = {node["name"]: node["title"] for node in nodes if node.get("name")}
        assert near == {other: "登入 page"}
    compared = client.get("/api/sessions/login_1/diff", params={"other": fork}).json()
    assert not compared["identical"] and compared["b_only"] == []

    # Given to somebody: one file by its title, with the picture, that opens as it was.
    given = client.get("/api/sessions/login_1/file", params={"whole": True})
    assert unquote(given.headers["content-disposition"]).endswith("登入 page.zip")
    with zipfile.ZipFile(io.BytesIO(given.content)) as archive:
        assert "login_1.artifacts/form.png" in archive.namelist()
    opened = client.post(
        "/api/sessions/import", params={"name": "登入 page.zip"}, content=given.content
    ).json()["name"]
    assert opened not in ("login_1", fork)
    picture = client.get(f"/api/sessions/{opened}/artifacts/form.png")
    assert picture.content == b"picture"
    plain = client.get("/api/sessions/paint_1/file", params={"whole": True})
    copy = client.post(
        "/api/sessions/import", params={"name": "a: b?.kohakutr"}, content=plain.content
    ).json()["name"]
    assert "Red paint." in json.dumps(
        client.get(f"/api/sessions/{copy}/history/bob").json()
    )
    before = sorted(tmp_path.iterdir())
    bad = client.post("/api/sessions/import", params={"name": "x"}, content=b"cat")
    assert bad.status_code == 400
    assert sorted(tmp_path.iterdir()) == before

    # What is deleted is no longer found by its words.
    client.get("/api/sessions", params={"refresh": True})
    names = {row["name"] for row in search("lantern")["sessions"]}
    assert names == {"login_1", fork, opened}
    for name in (fork, opened):
        assert client.delete(f"/api/sessions/{name}").status_code == 200
    assert [row["name"] for row in search("lantern")["sessions"]] == ["login_1"]


def test_a_pin_goes_with_a_session_that_is_merged_into_another(client, tmp_path):
    """Else the pin is lost with the row, and a mark that no row shows stays for ever."""
    paths = {name: tmp_path / f"{name}.kohakutr" for name in ("one", "two", "all")}
    for day, (name, path) in enumerate(paths.items(), 1):
        save(path, name, f"2025-03-0{day}T00:00:00+00:00", ("Hello", name))
    save(tmp_path / "new.kohakutr", "new", "2025-04-01T00:00:00+00:00", ("Hi", "new"))
    marks = "/api/sessions/marks"
    client.put(marks, json={"names": ["one"], "pinned": True})
    client.put(marks, json={"names": ["two"], "hidden": True})
    targets = [{"session_id": "all", "path": str(paths["all"])}]
    merged = {"kind": "merge", "state": "ready", "targets": targets}
    for name in ("one", "two"):
        leave(SessionStore(str(paths[name])), **{SUCCESSOR_KEY: merged})

    asked = {"refresh": True, "pinned_first": True, "hidden": False}
    page = client.get("/api/sessions", params=asked).json()
    assert [row["name"] for row in page["sessions"]] == ["all", "new"]
    assert client.get(marks).json() == {"pinned": ["all"], "hidden": []}
    client.put(marks, json={"names": ["all"], "pinned": False})
    page = client.get("/api/sessions", params=asked).json()
    assert [row["name"] for row in page["sessions"]] == ["new", "all"]


def test_the_words_are_read_without_a_search_and_go_on_after_a_restart(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    monkeypatch.setattr(tracking, "_kept", {})
    # One event at a time: whoever began anew each time would never come to the last one.
    waits = {"SLICE": 0, "REST": 0, "REST_BUSY": 0, "START": 0, "AGAIN": 0.01}
    for name, seconds in waits.items():
        whole = name if name.startswith("REST") else f"{name}_SECONDS"
        monkeypatch.setattr(reader, whole, seconds)
    save(
        tmp_path / "harbour_1.kohakutr",
        "alice",
        "2025-03-14T09:00:00+00:00",
        ("Hello", "The lantern is lit."),
        ("And now?", "The walrus sleeps."),
        ("Thanks", "Bye."),
    )

    for word, turn_of_it in (("lantern", 1), ("walrus", 2)):
        with server(tmp_path) as client:

            def found() -> list[dict]:
                asked = {"search": word}
                return client.get("/api/sessions", params=asked).json()["sessions"]

            [row] = wait_until_sync(found, what=f"{word} to be read")
            assert row["said"]["turn"] == turn_of_it


@pytest.mark.parametrize(
    "copied, then",
    [("fork", "joined"), ("import", "joined"), ("fork", "divided")],
)
def test_a_copy_goes_on_beside_the_session_it_comes_from(
    client, tmp_path, copied, then
):
    """The file of a changed team is called after its graph id, which a copy brings along."""

    def did(answer) -> dict:
        assert answer.status_code < 300, answer.text
        return answer.json()

    def start(name: str) -> str:
        home = tmp_path / f"home-{name}"
        home.mkdir()
        (home / "config.yaml").write_text(f"name: {name}\n", encoding="utf-8")
        body = {"config_path": str(home), "pwd": str(home)}
        made = did(client.post("/api/sessions/active/creature", json=body))
        return made["session_id"]

    def say(session: str, name: str, text: str) -> None:
        url = f"/api/sessions/{session}/creatures/{name}/chat"
        did(client.post(url, json={"message": text}))

    def join(session: str, other: str) -> str:
        url = f"/api/sessions/topology/{session}/merge/{other}"
        return did(client.post(url, params={"channel": "team"}))["session_id"]

    def running() -> dict[str, str]:
        """The file name of each session that runs."""
        rows = did(client.get("/api/sessions/open"))
        return {r["runtime_id"]: r["saved_name"] for r in rows if r["is_live"]}

    def copy_of(name: str) -> str:
        if copied == "fork":
            asked = {"at_turn": 1 if then == "joined" else 2, "agent": "alice"}
            return did(client.post(f"/api/sessions/{name}/fork", json=asked))["name"]
        whole = client.get(f"/api/sessions/{name}/file", params={"whole": True})
        asked = {"name": "again.kohakutr"}
        sent = client.post("/api/sessions/import", params=asked, content=whole.content)
        return did(sent)["name"]

    def said(name: str) -> str:
        told = did(client.get(f"/api/sessions/{name}/history"))
        agents = told["targets"]
        return json.dumps(
            [did(client.get(f"/api/sessions/{name}/history/{one}")) for one in agents]
        )

    first = start("alice")
    say(first, "alice", "Hello.")
    if then == "joined":
        copy = copy_of(running()[first])
    team = join(first, start("bob"))
    say(team, "bob", "Only for the first one.")
    original = running()[team]
    if then == "divided":
        say(team, "alice", "And now?")
        copy = copy_of(original)
    did(client.delete(f"/api/sessions/active/{team}"))

    did(client.post(f"/api/sessions/{copy}/resume", json={}))
    [again] = running()
    if then == "joined":
        again = join(again, start("carol"))
        say(again, "carol", "Only for the copy.")
    else:
        ends = {"sender": "alice", "receiver": "bob", "channel": "team"}
        did(client.post(f"/api/sessions/topology/{again}/disconnect", json=ends))
        say(again, "alice", "Only for the copy.")
    # While it runs, the name of the first one still leads to the first one.
    assert original not in {*running(), *running().values()}
    assert "Only for the copy." not in said(original)
    did(client.put(f"/api/sessions/{original}/title", json={"title": "The first"}))
    rows = did(client.get("/api/sessions", params={"refresh": True}))["sessions"]
    called = [row["name"] for row in rows if row["title"] == "The first"]
    assert called == [original]
    for session in running():
        did(client.delete(f"/api/sessions/active/{session}"))
    assert "Only for the first one." in said(original)
    assert "Only for the copy." not in said(original)
    did(client.post(f"/api/sessions/{original}/resume", json={}))
    assert list(running().values()) == [original]
