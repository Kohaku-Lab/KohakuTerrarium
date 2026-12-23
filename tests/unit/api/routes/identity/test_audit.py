"""``/api/audit``: login facts, who may read it, and its buttons."""

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.tokens import create_token
from kohakuterrarium.api.auth.users import create_user
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.identity.audit import login_findings
from kohakuterrarium.studio.setup import approvals


class _Device:
    id = place = "x"
    added_at = used_at = 0.0

    def __init__(self, name):
        self.name = name


def _ids(*args):
    return [finding.id for finding in login_findings(*args)]


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "localhost", "::1", "[::1]", "127.0.0.2"]
)
def test_a_server_for_this_computer_alone_is_not_open(host):
    assert _ids(AuthConfig(), host) == []


@pytest.mark.parametrize("host", ["", "0.0.0.0", "::", "192.168.1.5", "kt.lan"])
def test_a_reachable_server_is_open_until_every_request_needs_a_login(host):
    assert _ids(AuthConfig(), host) == ["reach.no_login"]
    assert _ids(AuthConfig(admin_token="a"), host) == ["reach.no_login"]
    assert _ids(AuthConfig(multi_user="optional"), host) == ["reach.no_login"]
    assert _ids(AuthConfig(multi_user="required"), host) == []
    assert _ids(AuthConfig(host_token="t"), host) == []


def test_answering_the_internet_without_a_login_is_open_unless_one_is_needed():
    off = {"refuse_public_without_login": False}
    assert _ids(AuthConfig(**off), "127.0.0.1") == ["reach.public_allowed"]
    assert _ids(AuthConfig(host_token="t", **off), "127.0.0.1") == []


def test_an_open_tunnel_is_shown_and_its_devices_are_only_counted(host):
    with host() as client:
        remote = client.app.state.remote_access
        ids = [f["id"] for f in client.get("/api/audit").json()["findings"]]
        assert "reach.tunnel" not in ids
        remote._state, remote._origin = "open", "https://a.example"
        remote.devices.all = lambda: [_Device("iPhone")]
        answer = client.get("/api/audit")
        (tunnel,) = [f for f in answer.json()["findings"] if f["id"] == "reach.tunnel"]
        assert (tunnel["level"], tunnel["fix"]) == ("owner", "remote")
        assert tunnel["values"] == {"address": "https://a.example", "devices": "1"}
        assert "iPhone" not in answer.text


def test_open_registration_counts_only_with_accounts():
    assert _ids(AuthConfig(registration="open"), "127.0.0.1") == []
    config = AuthConfig(multi_user="required", registration="open")
    assert _ids(config, "127.0.0.1") == ["accounts.open_registration"]


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)

    def make(bound_host="127.0.0.1", **auth):
        app = create_app()
        app.state.auth_config = AuthConfig(bcrypt_rounds=4, **auth)
        app.state.bound_host = bound_host
        return TestClient(app)

    yield make
    set_service(None)
    _reset_migration_state_for_tests()


def _account(name, role):
    with connection() as conn:
        user = create_user(conn, name, "x", role=role, bcrypt_rounds=4)
        return {"Authorization": f"Bearer {create_token(conn, user.id, 'test')[0]}"}


def test_the_page_shows_what_is_open_and_asks_again(host):
    approvals.choose(False)
    with host("0.0.0.0") as client:
        found = client.get("/api/audit").json()
        assert found["silent"] == []
        first, second = found["findings"]
        assert (first["id"], first["level"]) == ("reach.no_login", "others")
        assert "0.0.0.0" in first["meaning"] and first["node"] == ""
        assert (second["id"], second["fix"]) == ("approvals.off", "ask")
        assert client.post("/api/audit/ask", json={}).json() == {"changed": True}
        ids = [f["id"] for f in client.get("/api/audit").json()["findings"]]
        assert ids == ["reach.no_login"]
        missing = {"creature": "nobody", "tool": "bash"}
        assert client.post("/api/audit/forget", json=missing).status_code == 404


def test_with_accounts_it_belongs_to_the_administrators(host):
    with host(multi_user="required", registration="open") as client:
        ann, root = _account("ann", "user"), _account("root", "admin")
        for path in ("ask", "forget"):
            body = {"creature": "c", "tool": "bash"}
            asked = client.post(f"/api/audit/{path}", json=body, headers=ann)
            assert asked.status_code == 403
        assert client.get("/api/audit", headers=ann).status_code == 403
        assert client.get("/api/audit").status_code == 401
        found = client.get("/api/audit", headers=root).json()["findings"]
        assert found[0]["id"] == "accounts.open_registration"
