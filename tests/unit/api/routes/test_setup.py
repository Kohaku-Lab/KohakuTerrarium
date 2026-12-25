"""Setup over HTTP: who may do it, what others see, and the stream of a check."""

import json
from pathlib import Path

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
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes import setup as setup_route
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.resolve import get_default_model
from kohakuterrarium.packages.resolve import resolve_package_path
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.studio.setup.connect import attempt, openrouter
from kohakuterrarium.studio.setup.flow import SetupFlow
from tests.helpers.models.fake_model_server import fake_model_server

KEY = "sk-canary-0123456789"
CHANGES = (
    "detect",
    "connect",
    "code",
    "approvals",
    "start",
    "answered",
    "dismiss",
    "reopen",
    "tutorial",
)


@pytest.fixture
def host(tmp_path, monkeypatch):
    """``host(**auth)`` serves a host with that login policy."""
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    _reset_migration_state_for_tests()
    ensure_migrated()

    def serve(**auth):
        app = create_app()
        app.state.auth_config = AuthConfig(bcrypt_rounds=4, **auth)
        return TestClient(app)

    yield serve
    set_service(None)
    _reset_migration_state_for_tests()


def _account(name: str, role: str = "user") -> dict[str, str]:
    with connection() as conn:
        user = create_user(conn, name, "x", role=role, bcrypt_rounds=4)
        token, _row = create_token(conn, user.id, "test")
    return {"Authorization": f"Bearer {token}"}


def _stream(client, body, **kwargs):
    answer = client.post("/api/setup/connect", json=body, **kwargs)
    assert answer.status_code == 200, answer.text
    return [json.loads(line) for line in answer.text.splitlines()]


def test_without_accounts_whoever_opens_the_server_sets_it_up(host):
    view = host().get("/api/setup", params={"lang": "zh-TW"}).json()
    assert view["audience"] == "owner" and view["needed"]
    assert view["texts"]["title"]["text"] == "連接模型"


@pytest.mark.parametrize("mode", ["optional", "required"])
def test_with_accounts_the_first_administrator_comes_first(host, mode):
    client = host(multi_user=mode)
    view = client.get("/api/setup").json()
    assert (view["audience"], view["reason"]) == ("guest", "admin_first")
    assert "kt admin users add NAME --role admin" in view["texts"]["detail"]["text"]


def test_only_an_administrator_sets_up_a_host_with_accounts(host, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    client = host(multi_user="required")
    admin, ann = _account("root", "admin"), _account("ann")
    assert client.get("/api/setup").json()["reason"] == "sign_in"
    guest = client.get("/api/setup", headers=ann).json()
    assert (guest["reason"], guest["needed"]) == ("not_ready", True)
    assert "has not connected a model yet" in guest["texts"]["detail"]["text"]
    assert not {"found", "other", "host_name", "defaults", "model"} & set(guest)
    assert client.get("/api/setup", headers=admin).json()["audience"] == "owner"
    for name in CHANGES:
        assert client.post(f"/api/setup/{name}", json={}).status_code == 401
        assert client.post(f"/api/setup/{name}", headers=ann).status_code == 403


def test_the_admin_token_is_asked_for_when_there_is_one(host):
    guest = host(multi_user="optional", admin_token="secret")
    ann, root = _account("ann"), _account("root", "admin")
    assert guest.get("/api/setup", headers=ann).json()["reason"] == "not_ready"
    assert guest.get("/api/setup", headers=root).json()["audience"] == "owner"
    assert guest.get("/api/setup").json()["reason"] == "admin_token"
    client = host(admin_token="secret")
    assert client.get("/api/setup").json()["reason"] == "admin_token"
    token = {"X-Admin-Token": "secret"}
    assert client.get("/api/setup", headers=token).json()["audience"] == "owner"
    assert client.post("/api/setup/dismiss").status_code == 401
    assert client.post("/api/setup/dismiss", headers=token).status_code == 200
    assert not client.get("/api/setup", headers=token).json()["needed"]


@pytest.mark.real_llm_provider
def test_a_server_is_connected_and_the_first_creature_prepared(host):
    client = host()
    assert not client.get("/api/setup").json()["fresh"]
    SetupFlow().begin()
    with fake_model_server() as server:
        server.key = KEY
        body = {"kind": "server", "base_url": server.base_url, "key": "sk-wrong-123456"}
        events = _stream(client, body)
        assert events[0]["type"] == "attempt"
        assert events[-1]["problem"]["id"] == "key_rejected"
        assert get_default_model() == ""
        events = _stream(client, {**body, "key": KEY})
    assert events[-1]["type"] == "done"
    assert KEY not in json.dumps(events)
    view = client.get("/api/setup").json()
    assert (view["needed"], view["step"]) == (False, "ready")
    started = client.post("/api/setup/start", json={"choice": "own"}).json()
    assert started["creature"] == "@/creatures/my-creature"
    assert Path(started["folder"]).is_dir() and started["message"]
    own = load_agent_config(resolve_package_path(started["creature"]))
    assert {"read", "grep", "write", "edit", "bash"} <= {t.name for t in own.tools}
    kept = client.post("/api/setup/start", json={}).json()
    assert kept["creature"] == started["creature"]
    assert client.get("/api/setup").json()["fresh"]
    client.post("/api/setup/answered")
    view = client.get("/api/setup").json()
    assert (view["step"], view["fresh"]) == ("done", False)


def test_the_pasted_code_reaches_the_waiting_sign_in(host, monkeypatch):
    client = host()
    monkeypatch.setattr(setup_route, "HEARTBEAT_SECONDS", 0.01)
    got = []

    async def sign_in(show, pasted, *, same_computer):
        await show("https://openrouter.ai/auth?x", True)
        name = next(iter(setup_route._running))
        body = setup_route.CodeBody(attempt=name, code="the-code")
        await setup_route.paste_code(body)
        got.append((await pasted, same_computer))
        raise openrouter.problem("code_expired", "new_code")

    monkeypatch.setattr(attempt.openrouter, "sign_in", sign_in)
    events = _stream(client, {"kind": "openrouter"})
    assert [e["type"] for e in events if e["type"] != "ping"] == [
        "attempt",
        "check",
        "sign_in",
        "problem",
    ]
    assert got == [("the-code", False)]
    assert setup_route._running == {}
    late = {"attempt": events[0]["attempt"], "code": "x"}
    assert client.post("/api/setup/code", json=late).status_code == 404


def test_the_approvals_question_is_answered_for_the_whole_kt(host):
    client = host()
    question = client.get("/api/setup").json()["approvals"]
    assert (question["answered"], question["chosen"]) == (False, "ask")
    assert [option["id"] for option in question["options"]] == ["ask", "free"]
    for choice in ("free", "ask"):
        body = {"choice": choice}
        said = client.post("/api/setup/approvals", json=body).json()
        assert (said["answered"], said["chosen"]) == (True, choice)
        assert approvals.asks() is (choice == "ask")
    client.post("/api/setup/approvals", json={"choice": "free"})
    url = "/api/settings/module-defaults/plugin/permgate"
    assert client.put(url, json={"values": {}, "enabled": True}).status_code == 200
    assert client.get("/api/setup").json()["approvals"]["chosen"] == "ask"


@pytest.mark.real_llm_provider
def test_the_tutorial_opens_a_practice_session_and_ends(host, tmp_path):
    client = host()
    own = tmp_path / "own"
    own.mkdir()
    (own / "config.yaml").write_text(
        "name: own\ncontroller: {llm: demo/demo-en}\n", encoding="utf-8"
    )

    def do(action, **more):
        answer = client.post("/api/setup/tutorial", json={"action": action, **more})
        assert answer.status_code == 200, answer.text
        return answer.json()

    with client:
        view = do("start", demo=True)
        assert view["lesson"]["id"] == "creature" and view["session_id"]
        assert client.get("/api/setup").json()["step"] == "tutorial"
        todo = do("act")["todo"]
        assert (todo["send"], todo["card"]) == ("What is in this folder?", None)
        assert todo["creature"] == "guide"
        assert Path(client.get("/api/setup").json()["practice"]).is_dir()
        assert do("done", lesson="creature")["lesson"]["done"]
        assert do("next")["lesson"]["number"] == 2

        def begin_own() -> str:
            """Start a session outside the practice; the one that was put away for it."""
            body = {"config_path": str(own), "pwd": str(tmp_path)}
            answer = client.post("/api/sessions/active/creature", json=body)
            assert answer.status_code == 200, answer.text
            return answer.json().get("put_away", "")

        assert begin_own() == "", "its lessons go on"
        assert do("leave")["lesson"] is None
        assert not client.get("/api/setup").json()["lessons_over"]
        practised = client.get("/api/setup/tutorial").json()["session_id"]
        assert practised and begin_own() == practised
        open_now = [s["session_id"] for s in client.get("/api/sessions/active").json()]
        assert practised not in open_now and len(open_now) == 2

        # through to the end, they are over
        view = do("start", demo=True)
        while view["lesson"]:
            view = do("next")
        assert client.get("/api/setup").json()["lessons_over"]
        assert not do("remove")["session_id"]
        assert client.get("/api/setup").json()["practice"] == ""


def test_the_view_lists_the_logins_in_use_until_they_are_withdrawn(host):
    client = host()

    def logins():
        return client.get("/api/setup").json()["logins"]

    login = login_consent.login_path("codex-cli")
    login.parent.mkdir(parents=True, exist_ok=True)
    login.write_text("{}", "utf-8")
    assert logins() == []
    login_consent.allow("codex-cli")
    [used] = logins()
    assert used["source"] == "codex-cli" and used["title"]["text"]
    assert used["path"] == login_consent.shown_path("codex-cli")
    client.post("/api/setup/withdraw", json={"source": "codex-cli"})
    assert logins() == []


def test_wrong_choices_are_refused(host):
    client = host()
    body = {"action": "x"}
    assert client.post("/api/setup/tutorial", json=body).status_code == 400
    assert client.post("/api/setup/approvals", json={"choice": "x"}).status_code == 400
    assert client.post("/api/setup/connect", json={"kind": "x"}).status_code == 400
    assert client.post("/api/setup/start", json={"choice": "x"}).status_code == 400
    assert client.post("/api/setup/withdraw", json={"source": "x"}).status_code == 400
    login_consent.allow("codex-cli")
    client.post("/api/setup/withdraw", json={"source": "codex-cli"})
    assert not login_consent.allowed("codex-cli")
