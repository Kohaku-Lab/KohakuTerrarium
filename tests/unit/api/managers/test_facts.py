"""``api/managers/facts.py``: what a server tells its managers of its settings."""

import json

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.managers.facts import server_facts
from kohakuterrarium.hosting.tunnel import installed

HOST, ADMIN = "host-Zebra4711", "admin-Quagga4711"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "config" / "sessions"))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    set_service(None)
    yield tmp_path
    set_service(None)


def test_a_server_without_accounts_tells_everything_but_no_secret(folder):
    config = AuthConfig(host_token=HOST, admin_token=ADMIN)
    app = create_app()
    app.state.auth_config = config
    with TestClient(app) as client:
        client.app.state.bound_host = "0.0.0.0"
        facts = server_facts(client.app, None, None)
    assert facts["runs_host"] is True
    assert facts["accounts"] == {
        "on": False,
        "name": "",
        "mode": config.multi_user,
        "registration": config.registration,
        "count": 0,
        "host_token": True,
        "admin_token": True,
    }
    assert facts["machines"]["takes"] is False
    assert facts["machines"]["switch"]["state"] == "closed"
    assert facts["remote"]["state"] and facts["remote"]["devices"] == []
    told = json.dumps(facts)
    assert not any(part in told for part in ("Zebra", "Quagga", "4711"))


def test_no_program_is_searched_for_until_the_page_from_outside_asks(
    folder, monkeypatch
):
    asked = []
    monkeypatch.setattr(installed, "_answers", {})
    monkeypatch.setattr(installed, "_search", lambda name, path: asked.append(name))
    with TestClient(create_app()) as client:
        # The keepers of the server look by themselves, too.
        assert server_facts(client.app, None, None)["remote"]["state"] == "closed"
        assert asked == []
        ways = client.get("/api/remote-access").json()["ways"]
    assert {"cloudflared", "ngrok"} <= set(asked)
    assert {way["id"]: way["missing"] for way in ways}["ngrok"] == "ngrok_missing"


def test_an_account_is_told_what_it_may_see(folder):
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as conn:
        admin = create_user(conn, "ann", "x", role="admin", bcrypt_rounds=4)
        user = create_user(conn, "bob", "x", role="user", bcrypt_rounds=4)
    config = AuthConfig(multi_user="required")
    app = create_app()
    app.state.auth_config = config
    with TestClient(app) as client:
        facts = server_facts(client.app, admin, None)
        assert facts["runs_host"] and facts["changes_host"]
        assert facts["accounts"]["count"] == 2
        assert server_facts(client.app, user, None) == {
            "runs_host": False,
            "changes_host": False,
            "accounts": {"on": True, "name": "bob"},
            "machines": {"takes": False, "connected": [], "away": []},
        }
        nobody = server_facts(client.app, None, None)
        assert nobody["runs_host"] is False
