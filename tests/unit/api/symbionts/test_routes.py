"""``/api/symbionts`` and the door of ``kt-link`` to the whole KT, by account."""

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.nodes.scopes import Scopes, user_is_admin
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.studio.persistence.session_index import close_session_index

from tests.helpers.managers.gem_life import CREATURE

URL = "/api/symbionts"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "config" / "sessions"))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "helper").mkdir()
    text = CREATURE.format(name="helper")
    (tmp_path / "helper" / "config.yaml").write_text(text, encoding="utf-8")
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)
    yield tmp_path
    set_service(None)
    close_session_index()
    _reset_migration_state_for_tests()


def _join(client, headers=None, name="claude"):
    code = client.post(f"{URL}/invitations", headers=headers).json()["code"]
    seat = client.post("/api/link/join", json={"code": code, "name": name})
    assert seat.status_code == 200, seat.text
    return seat.json()


def _ask(client, seat, verb, **body):
    return client.post(
        "/api/link/call",
        json={"verb": verb, "body": body},
        headers={"X-KT-Link-Key": seat["key"]},
    )


def test_an_invitation_is_listed_used_once_and_taken_back(folder):
    with TestClient(create_app()) as client:
        made = client.post(f"{URL}/invitations").json()
        (open_one,) = client.get(URL).json()["invitations"]
        assert open_one["guest_id"] == made["guest_id"]
        assert f"kt-link join {made['code']} --at http://testserver\n" in made["text"]
        named = client.post(f"{URL}/invitations", json={"at": "http://box:9"}).json()
        assert f"join {named['code']} --at http://box:9\n" in named["text"]
        client.delete(f"{URL}/{named['guest_id']}")
        assert client.delete(f"{URL}/{made['guest_id']}").status_code == 200
        refused = client.post("/api/link/join", json={"code": made["code"]})
        assert refused.status_code == 403
        # It is gone already, which is what was asked for.
        assert client.delete(f"{URL}/{made['guest_id']}").status_code == 200
        never = client.delete(f"{URL}/never-there")
        assert never.status_code == 404 and "never-there" not in never.text

        seat = _join(client)
        assert seat["whole_kt"] and seat["cursor"] == {"seq": 1}
        assert client.get(URL).json()["invitations"] == []
        assert client.app.state.symbiont_keeper.has_any()
        assert _ask(client, seat, "leave").json() == {"left": True}
        gone = _ask(client, seat, "who")
        assert gone.status_code == 403
        assert gone.json()["detail"]["code"] == "link_void"
        assert not client.app.state.symbiont_keeper.has_any()
        (row,) = client.get(URL).json()["symbionts"]
        assert row["left"]
        said = client.post(f"{URL}/{row['id']}/messages", json={"text": "hi"})
        assert said.status_code == 409


def test_every_account_has_its_own(folder):
    with connection() as conn:
        for name in ("ann", "ben"):
            create_user(conn, name, "x", bcrypt_rounds=4)
        tokens = [create_token(conn, user_id, "test")[0] for user_id in (1, 2)]
    ann, ben = ({"Authorization": f"Bearer {token}"} for token in tokens)
    app = create_app()
    with TestClient(app) as client:
        app.state.scopes = Scopes(max_active=4, admin_resolver=user_is_admin)
        app.state.auth_config = AuthConfig(multi_user="optional", bcrypt_rounds=4)
        assert client.get(URL).status_code == 401
        assert client.post(f"{URL}/invitations").status_code == 401
        hers, his = _join(client, ann), _join(client, ben)
        assert hers["name"] == his["name"] == "claude"

        task = {"with": str(folder / "helper"), "task": "go", "title": "Secret"}
        started = _ask(client, hers, "call", tool="kt_start", args=task).json()
        assert not started["failed"], started["text"]
        (session,) = _ask(client, hers, "who").json()["sessions"]
        assert session["title"] == "Secret"
        assert _ask(client, his, "who").json()["sessions"] == []
        hidden = _ask(client, his, "read", at=session["name"])
        assert hidden.status_code == 400 and "Nothing is called" in hidden.text

        (mine,) = client.get(URL, headers=ann).json()["symbionts"]
        for path in ("timeline", "work"):
            assert client.get(f"{URL}/{mine['id']}/{path}", headers=ann).is_success
            other = client.get(f"{URL}/{mine['id']}/{path}", headers=ben)
            assert other.status_code == 404
        assert client.delete(f"{URL}/{mine['id']}", headers=ben).status_code == 404
        assert _ask(client, hers, "who").status_code == 200


def test_a_laboratory_host_has_them_too(folder):
    app = create_app(lab_mode="lab-host", lab_bind="127.0.0.1:0", lab_token="t")
    with TestClient(app) as client:
        seat = _join(client)
        task = {"with": str(folder / "helper"), "task": "go", "title": "Here"}
        started = _ask(client, seat, "call", tool="kt_start", args=task).json()
        assert not started["failed"], started["text"]
        (session,) = _ask(client, seat, "who").json()["sessions"]
        assert session["title"] == "Here"
