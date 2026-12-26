"""Preferences belong to the account, or to all without accounts; a look, to its device."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth import router as auth_router
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    connection,
    ensure_migrated,
    _reset_migration_state_for_tests,
)
from kohakuterrarium.api.routes.identity.ui_prefs import router as ui_prefs_router

_TEST_ROUNDS = 4


@pytest.fixture
def app(tmp_path, monkeypatch) -> FastAPI:
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    ensure_migrated()
    app = FastAPI()
    app.state.auth_config = AuthConfig(
        multi_user="required",
        registration="open",
        bcrypt_rounds=_TEST_ROUNDS,
    )
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(ui_prefs_router, prefix="/api/settings")
    yield app
    _reset_migration_state_for_tests()


WHERE = "/api/settings/ui-prefs"


def test_each_account_has_its_own_and_nobody_the_shared_ones(app, tmp_path):
    with connection() as conn:
        for name in ("alice", "bob"):
            create_user(conn, name, "x", bcrypt_rounds=_TEST_ROUNDS)
    alice, bob, nobody = (TestClient(app) for _ in range(3))
    for client, name in ((alice, "alice"), (bob, "bob")):
        client.post("/api/auth/login", json={"username": name, "password": "x"})
    chosen = {"theme": "dark", "kt-locale": "ja"}
    saved = alice.post(WHERE, json={"values": chosen}).json()["values"]
    assert saved.items() >= chosen.items()
    bob.post(WHERE, json={"values": {"theme": "light", "kt-locale": "de"}})
    seen = [c.get(WHERE).json()["values"] for c in (alice, bob, nobody)]
    assert [one["theme"] for one in seen] == ["dark", "light", "system"]
    assert [one.get("kt-locale") for one in seen] == ["ja", "de", None]
    for name in ("ui_prefs.json", "ui_prefs_devices.json"):
        assert (tmp_path / "users" / "1" / name).is_file()
        assert not (tmp_path / name).exists()


def test_a_browser_is_known_by_its_cookie_and_not_by_its_address(app):
    def look(client, **headers):
        return client.get(WHERE, headers=headers).json()["values"]["theme"]

    def choose(client, theme, **headers):
        body = {"values": {"theme": theme}}
        return client.post(WHERE, json=body, headers=headers).json()["values"]["theme"]

    app.state.auth_config = AuthConfig()
    lan = {"base_url": "http://192.168.1.5:8001"}
    tablet, other = TestClient(app, **lan), TestClient(app, **lan)
    assert tablet.get(WHERE).json()["is_new"]
    assert choose(tablet, "dark") == "dark" and not tablet.get(WHERE).json()["is_new"]
    assert (look(tablet), look(other)) == ("dark", "system")
    # The page of another address says what it wants, and nothing of it is kept.
    foreign = TestClient(app, **lan)
    assert choose(foreign, "light", Origin="http://10.0.0.9:8001") == "light"
    assert not foreign.cookies and look(other) == "system"

    # A proxy that changes the name of the server changes nothing for a known browser.
    assert choose(tablet, "light", Origin="https://kt.example") == "light"
    assert look(tablet) == "light"

    here = {"client": ("127.0.0.1", 5000)}
    window = TestClient(app, base_url="http://127.0.0.1:8001", **here)
    chrome = TestClient(app, base_url="http://127.0.0.1:8001", **here)
    for client, theme in ((window, "dark"), (chrome, "light")):
        client.get(WHERE)
        choose(client, theme)
    # The desktop app comes back at another port, and a browser that forgot everything.
    moved = TestClient(app, base_url="http://127.0.0.1:8002", **here)
    moved.cookies.set("kt_browser", window.cookies["kt_browser"], domain="127.0.0.1")
    assert look(moved) == "dark"
    assert look(TestClient(app, base_url="http://127.0.0.1:8002", **here)) == "light"
