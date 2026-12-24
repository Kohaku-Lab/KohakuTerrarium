"""The way back to an old conversation: a user finds it by what was said, goes on from the
middle of it, gives it to somebody and deletes it with others."""

import io
import json
import zipfile
from contextlib import closing
from pathlib import Path
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.live import tracking
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium

pytestmark = pytest.mark.timeout(60)

GEM = {"kind": "gem", "id": "ruby"}
PROMPTS = (1000, 5000, 9000)


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    monkeypatch.setattr(tracking, "_kept", {})
    deps.set_service(LocalTerrariumService(Terrarium(session_dir=str(tmp_path))))
    with TestClient(create_app()) as client:
        yield client
    deps.set_service(None)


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


def test_an_old_conversation_is_found_gone_on_with_given_away_and_deleted(
    client, tmp_path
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
    leave(store, last_active="2025-03-14T10:00:00+00:00")
    assert listed(refresh=True, limit=1, gems=False) == ["paint_1"]
    for word, number in (("harbour", 5), ("lantern", 2)):
        (row,) = search(word)["sessions"]
        assert (row["name"], row["said"]["turn"]) == ("login_1", number)

    # By month and by creature.
    march = {"after": "2025-03-01T00:00:00Z", "before": "2025-04-01T00:00:00Z"}
    assert listed(**march) == ["login_1"]
    assert listed(creature="bob") == ["paint_1"]
    assert client.get("/api/sessions", params={"after": "soon"}).status_code == 400
    choices = client.get("/api/sessions/choices").json()
    assert choices["oldest"].startswith("2025-03-14")
    assert {one["name"] for one in choices["creatures"]} == {"alice", "bob", "ruby"}

    # On from the second answer: the new one has the turns and the numbers up to there.
    fork = client.post("/api/sessions/login_1/fork", json={"at_turn": 2}).json()["name"]
    told = client.get(f"/api/sessions/{fork}/history/alice").json()["events"]
    assert "lantern" in str(told) and "It holds." not in str(told)
    totals = client.get(f"/api/sessions/{fork}/summary").json()["totals"]
    assert (totals["turns"], totals["tokens"]["prompt"]) == (2, 6000)
    path = next(tmp_path.glob(f"{fork}.kohakutr*"))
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
