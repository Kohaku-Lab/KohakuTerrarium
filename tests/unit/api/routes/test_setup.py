"""Setup over HTTP: who may do it, what others see, and the stream of a check."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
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
    "quiet",
    "installs/agy",
)


@pytest.fixture
def host(tmp_path, monkeypatch):
    """``host(**auth)`` serves a host with that login policy."""
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    # An install with a session is no fresh one.
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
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


def _told(answer) -> list[dict]:
    assert answer.status_code == 200, answer.text
    return [json.loads(line) for line in answer.text.splitlines()]


def _stream(client, body):
    return _told(client.post("/api/setup/connect", json=body))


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
    assert "has not added a provider yet" in guest["texts"]["detail"]["text"]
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
    with host() as client:
        assert not client.get("/api/setup").json()["fresh"]
        SetupFlow().begin()
        with fake_model_server() as server:
            server.key = KEY
            body = {
                "kind": "server",
                "base_url": server.base_url,
                "key": "sk-wrong-123456",
            }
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
        assert client.get("/api/setup").json()["beginning"]
        client.post("/api/setup/quiet", json={"about": "begin"})
        assert not client.get("/api/setup").json()["beginning"]
        client.post("/api/setup/answered")
        view = client.get("/api/setup").json()
        assert (view["step"], view["fresh"]) == ("done", False)


def test_a_sign_in_is_found_again_by_a_page_that_was_closed(host, monkeypatch):
    """The page that began it is gone; another one brings the code and hears the end."""
    got = []

    async def sign_in(show, pasted, *, same_computer):
        await show("https://openrouter.ai/auth?x", True)
        got.append((await pasted, same_computer))
        raise openrouter.problem("code_expired", "new_code")

    monkeypatch.setattr(attempt.openrouter, "sign_in", sign_in)
    monkeypatch.setattr(setup_route, "HEARTBEAT_SECONDS", 0.01)
    with host() as client, ThreadPoolExecutor(1) as first_page:
        assert client.get("/api/setup/connect").status_code == 404
        begun = first_page.submit(_stream, client, {"kind": "openrouter"})
        while not (there := client.get("/api/setup").json()["attempt"]):
            time.sleep(0.01)
        assert there["request"]["kind"] == "openrouter"
        code = {"attempt": there["id"], "code": "the-code"}
        while client.post("/api/setup/code", json=code).status_code != 200:
            time.sleep(0.01)
        told = [begun.result(30), _told(client.get("/api/setup/connect"))]
        for events in told:
            assert [e["type"] for e in events if e["type"] != "ping"] == [
                "attempt",
                "check",
                "sign_in",
                "problem",
            ]
        assert got == [("the-code", False)]
        assert client.post("/api/setup/code", json=code).status_code == 404
        # Another page may have begun a newer one: only the named one is put away.
        client.delete("/api/setup/connect", params={"attempt": "older"})
        assert client.get("/api/setup").json()["attempt"]["id"] == there["id"]
        client.delete("/api/setup/connect", params={"attempt": there["id"]})
        assert client.get("/api/setup").json()["attempt"] is None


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
