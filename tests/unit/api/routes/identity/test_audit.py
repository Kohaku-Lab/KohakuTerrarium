"""``/api/audit``: login facts, who may read it, and its buttons."""

from datetime import datetime
from types import SimpleNamespace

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
from kohakuterrarium.api.deps import set_service, shared_node
from kohakuterrarium.api.routes.identity.audit import login_findings, machine_findings
from kohakuterrarium.laboratory._internal.transport import ws
from kohakuterrarium.studio.setup import approvals
from tests.helpers.machines.lab_sockets import join, laboratory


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
    assert "reach.no_login" not in _ids(AuthConfig(host_token="t"), host)


def test_what_the_user_protects_is_stated_without_a_warning():
    off = {"refuse_public_without_login": False}
    (found,) = login_findings(AuthConfig(**off), "127.0.0.1")
    assert (found.id, found.level) == ("reach.public_allowed", "chosen")
    meaning = found.as_dict()["meaning"]
    assert "website" in meaning and "tunnel" in meaning
    assert _ids(AuthConfig(multi_user="required", **off), "127.0.0.1") == []


def test_a_token_this_computer_is_not_asked_for_is_stated_without_a_warning():
    (found,) = login_findings(AuthConfig(host_token="t"), "0.0.0.0")
    assert (found.id, found.level, found.fix) == ("reach.token_local", "chosen", "")
    assert "website" in found.as_dict()["meaning"]
    asked = AuthConfig(host_token="t", loopback_bypass=False)
    assert _ids(asked, "0.0.0.0") == []
    assert _ids(AuthConfig(host_token="t", multi_user="required"), "0.0.0.0") == []


@pytest.mark.parametrize(
    "way, address, finding",
    [
        ("cloudflare", "https://a.example", "reach.tunnel"),
        ("home", "http://192.168.1.5:8031", "reach.home"),
    ],
)
def test_an_open_address_counts_only_the_devices_that_get_in_there(
    host, way, address, finding
):
    with host() as client:
        remote = client.app.state.remote_access
        ids = [f["id"] for f in client.get("/api/audit").json()["findings"]]
        assert finding not in ids
        opening = SimpleNamespace(
            way=SimpleNamespace(id=way),
            state="open",
            origin=address,
            reason=None,
            detail="",
            is_open=True,
            is_running=False,
            audiences=[],
        )
        remote._phones.enter(opening)
        for name, place in [("iPhone", "https://a.example"), ("iPad", "home")]:
            remote.devices.add(name, place)
        remote.devices.add("old phone", "https://gone.example")
        answer = client.get("/api/audit")
        (reach,) = [
            f for f in answer.json()["findings"] if f["id"].startswith("reach.")
        ]
        assert (reach["id"], reach["level"], reach["fix"]) == (
            finding,
            "owner",
            "remote",
        )
        assert reach["values"] == {"address": address, "devices": "1"}
        assert "iPhone" not in answer.text


def test_devices_nobody_uses_can_be_removed_also_while_no_address_is_open(host):
    with host() as client:
        devices = client.app.state.remote_access.devices
        now = devices._clock()
        devices._clock = lambda: now - 91 * 24 * 3600
        old, _ = devices.add("old phone", "https://a.example")
        devices._clock = lambda: now
        devices.add("iPhone", "https://a.example")

        def unused():
            found = client.get("/api/audit").json()["findings"]
            return [f for f in found if f["id"] == "devices.unused"]

        (finding,) = unused()
        assert (finding["level"], finding["fix"]) == ("owner", "remove_device")
        (item,) = finding["items"]
        assert (item["label"], item["device"]) == ("old phone", old.id)
        assert item["detail"] == datetime.fromtimestamp(old.used_at).date().isoformat()
        assert "90 days" in finding["title"]
        removed = client.delete(f"/api/remote-access/devices/{item['device']}")
        assert removed.status_code == 200
        assert unused() == []
        assert [device.name for device in devices.all()] == ["iPhone"]


async def test_machines_without_encryption_are_named_and_keep_working(monkeypatch):
    assert machine_findings(None) == []
    async with laboratory("near") as (lab, _near):
        assert machine_findings(lab) == []
        # The addresses of this machine count as those of two computers.
        monkeypatch.setattr(ws, "on_one_computer", lambda local, peer: False)
        far = await join(lab, "far")
        (finding,) = machine_findings(lab)
        assert (finding.id, finding.level) == ("lab.unencrypted", "others")
        assert finding.items == ({"label": "far"},)
        assert "encryption" in finding.as_dict()["title"]
        assert lab.alive_clients() == {"near", "far"}
        await far.stop()


def test_the_page_asks_the_laboratory_of_this_host(host, monkeypatch):
    with host() as client:
        laboratory = shared_node().laboratory
        monkeypatch.setattr(laboratory, "unencrypted_clients", lambda: ["far"])
        found = client.get("/api/audit").json()["findings"]
        assert [
            i for f in found if f["id"] == "lab.unencrypted" for i in f["items"]
        ] == [{"label": "far"}]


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


def _account(name, role, kind="trusted"):
    with connection() as conn:
        user = create_user(conn, name, "x", role=role, bcrypt_rounds=4, kind=kind)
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


@pytest.mark.parametrize("kind, full", [("trusted", ["1"]), ("limited", [])])
def test_with_accounts_it_belongs_to_the_administrators(host, kind, full):
    with host(multi_user="required", registration="open") as client:
        ann, root = _account("ann", "user", kind), _account("root", "admin")
        for path in ("ask", "forget"):
            body = {"creature": "c", "tool": "bash"}
            asked = client.post(f"/api/audit/{path}", json=body, headers=ann)
            assert asked.status_code == 403
        assert client.get("/api/audit", headers=ann).status_code == 403
        assert client.get("/api/audit").status_code == 401
        found = client.get("/api/audit", headers=root).json()["findings"]
        assert found[0]["id"] == "accounts.open_registration"
        may_all = [f for f in found if f["id"] == "accounts.full"]
        assert [f["values"]["count"] for f in may_all] == full
        assert all((f["level"], f["fix"]) == ("others", "accounts") for f in may_all)
