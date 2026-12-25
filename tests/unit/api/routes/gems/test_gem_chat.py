"""``api/routes/gems/chat.py`` on a server that runs."""

import time
from functools import partial

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.remote_access.pairing.qr import qr_path
from kohakuterrarium.modules.chat_app import ChatSymbol
from kohakuterrarium.studio.persistence.session_index import close_session_index
from tests.helpers.managers.fake_chat import install_fake_chat, picture_bytes
from tests.helpers.managers.gem_life import CREATURE

CHAT = "/api/gems/ruby/chat"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "config" / "sessions"))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    (tmp_path / "jewel").mkdir()
    text = CREATURE.format(name="jewel")
    (tmp_path / "jewel" / "config.yaml").write_text(text, encoding="utf-8")
    set_service(None)
    with TestClient(create_app()) as client:
        body = {"name": "Ruby", "creature": str(tmp_path / "jewel")}
        assert client.post("/api/gems", json=body).status_code == 200
        yield client
    set_service(None)
    close_session_index()


def _until(check, seconds=20):
    end = time.monotonic() + seconds
    while not (found := check()):
        assert time.monotonic() < end, "it does not happen"
        time.sleep(0.05)
    return found


def test_from_connecting_to_leaving(client, monkeypatch):
    chat = install_fake_chat(monkeypatch)
    chat.bot("token-1", "Rubybot", "ann")
    chat.place("a/b", alone=False, where="Office")
    shown = client.get(CHAT).json()
    assert shown["links"] == []
    assert [(a["name"], len(a["steps"])) for a in shown["apps"]] == [("fake", 2)]
    wrong = client.post(f"{CHAT}/links", json={"app": "fake", "token": "no"})
    refused = wrong.json()
    assert wrong.status_code == 400 and "Copy it again." in refused["detail"]
    assert (refused["problem"]["key"], refused["problem"]["values"]) == (
        "token",
        {"app": "Fake"},
    )

    body = {"app": "fake", "token": "token-1", "language": "zh-TW"}
    link = client.post(f"{CHAT}/links", json=body).json()
    assert (link["name"], link["owner"], link["places"]) == ("Rubybot", "ann", [])
    assert "token-1" not in client.get(CHAT).text
    _until(lambda: client.get(CHAT).json()["links"][0]["state"] == "connected")

    def write(author, text, **more):
        at = time.time()
        tell = partial(chat.write, "a/b", author, text, at=at, to_bot=True, **more)
        client.portal.call(tell)

    cat = ChatSymbol(":cat:", "e1", ref="cat")
    chat.pictures["cat"] = picture_bytes(frames=6)
    write("ann", "hi :cat:", symbols=(cat,))
    (place,) = _until(lambda: client.get(CHAT).json()["links"][0]["places"])
    assert (place["id"], place["kind"], place["where"]) == ("a/b", "group", "Office")
    ((name, key),) = _until(
        lambda: [tuple(r.values()) for r in client.get(f"{CHAT}/symbols").json()]
    )
    picture = client.get(f"{CHAT}/symbols/picture", params={"key": key})
    assert (name, picture.headers["content-type"]) == (":cat:", "image/gif")
    assert picture.content == chat.pictures["cat"]
    nothing = client.get(f"{CHAT}/symbols/picture", params={"key": "fake/../e2"})
    assert nothing.status_code == 404
    write("eve", "me too")
    _until(lambda: client.get(CHAT).json()["links"][0]["places"][0]["passers_by"])

    where = f"{CHAT}/links/{link['id']}/places/a%2Fb"
    people = {"ann": "ann", "eve": "eve"}
    changed = client.patch(where, json={"people": people, "everybody": True}).json()
    assert (changed["people"], changed["passers_by"]) == (people, {})
    assert changed["everybody"] and changed["kind"] == "group"
    assert (changed["collect_seconds"], changed["shows_typing"]) == (10, True)
    changed = client.patch(where, json={"collect_seconds": 3}).json()
    assert changed["collect_seconds"] == 3 and changed["everybody"]
    changed = client.patch(where, json={"collect_seconds": None}).json()
    assert changed["collect_seconds"] == 10, "as usual again"
    for wrong in ({"kind": "ours"}, {"collect_seconds": -1}):
        assert client.patch(where, json=wrong).status_code == 400
    assert client.post(f"{CHAT}/links/{link['id']}/check").json()["places"]
    assert client.delete(where).json() == {"status": "removed"}
    assert client.delete(where).status_code == 404
    assert client.delete(f"{CHAT}/links/{link['id']}").status_code == 200
    assert client.get(CHAT).json()["links"] == [] and not chat.online


def test_the_way_to_the_owner_can_be_scanned(client, monkeypatch):
    chat = install_fake_chat(monkeypatch)
    chat.bot("token-2", "Opal", "")
    body = {"app": "fake", "token": "token-2"}
    made = client.post(f"{CHAT}/links", json=body).json()["pair"]
    assert made["url"].endswith(made["code"])
    assert made["qr"] == qr_path(made["url"])
    assert client.get(CHAT).json()["links"][0]["pair"] == made
