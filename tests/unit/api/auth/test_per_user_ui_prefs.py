"""Preferences of the page belong to the account, or to everybody without accounts."""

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


def test_each_account_has_its_own_and_nobody_the_shared_ones(app, tmp_path):
    where = "/api/settings/ui-prefs"
    with connection() as conn:
        for name in ("alice", "bob"):
            create_user(conn, name, "x", bcrypt_rounds=_TEST_ROUNDS)
    alice, bob, nobody = (TestClient(app) for _ in range(3))
    for client, name in ((alice, "alice"), (bob, "bob")):
        client.post("/api/auth/login", json={"username": name, "password": "x"})
    saved = alice.post(where, json={"values": {"theme": "dark"}})
    assert saved.json()["values"]["theme"] == "dark"
    bob.post(where, json={"values": {"theme": "light"}})
    themes = [c.get(where).json()["values"]["theme"] for c in (alice, bob, nobody)]
    assert themes == ["dark", "light", "system"]
    assert (tmp_path / "users" / "1" / "ui_prefs.json").is_file()
