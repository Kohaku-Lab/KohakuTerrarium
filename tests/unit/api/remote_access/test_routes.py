"""Who may use the switch: only somebody at this computer, on one of its own pages."""

import time

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.entrance_mark import ENTRANCE_SCOPE_KEY
from kohakuterrarium.api.auth.launch_token import LAUNCH_ENV
from kohakuterrarium.utils.remote_control_key import CONTROL_HEADER, sign_request

from tests.helpers.entrance import Entrance

BASE = "/api/remote-access"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    return create_app()


def _client(app, client="127.0.0.1", base_url="http://127.0.0.1:8001"):
    return TestClient(app, client=(client, 5000), base_url=base_url)


def test_the_page_at_the_computer_sees_and_changes_the_switch(app):
    client = _client(app)
    status = client.get(BASE).json()
    assert status["state"] == "closed" and status["devices"] == []
    ways = {way["id"]: way["experimental"] for way in status["ways"]}
    assert ways == {
        "home": False,
        "cloudflare_quick": True,
        "cloudflare_fixed": False,
        "ngrok": False,
    }
    own_page = {"Origin": "http://localhost:5173"}
    refused = client.post(f"{BASE}/open", json={"way": "x"}, headers=own_page)
    assert refused.status_code == 409
    assert refused.json()["detail"]["error"] == "unknown_way"
    assert client.post(f"{BASE}/code").json()["detail"]["error"] == "not_open"
    answer = client.post(f"{BASE}/requests/x", json={"allow": True})
    assert answer.json()["detail"]["error"] == "request_over"
    assert client.delete(f"{BASE}/devices/x").status_code == 404
    nothing = client.post(f"{BASE}/ways/home/download")
    assert nothing.json()["detail"]["error"] == "nothing_to_download"
    wrong = [
        client.post(f"{BASE}/ways/home/login"),
        client.post(f"{BASE}/ways/ngrok/login"),
        client.delete(f"{BASE}/ways/home/setup"),
    ]
    assert {w.json()["detail"]["error"] for w in wrong} == {"wrong_step"}
    typed = client.post(f"{BASE}/ways/ngrok/setup", json={"key": "short"})
    assert typed.json()["detail"]["error"] == "key_invalid"
    secret = "2abcDEF_" * 5
    kept = client.post(f"{BASE}/ways/ngrok/setup", json={"key": f"ngrok {secret}"})
    assert kept.status_code == 200 and secret not in kept.text
    assert client.delete(f"{BASE}/ways/ngrok/setup").status_code == 200
    assert client.post(f"{BASE}/close").json()["state"] == "closed"


@pytest.mark.parametrize(
    "caller, headers",
    [
        ("192.168.1.9", {}),
        ("127.0.0.1", {"Origin": "https://evil.example"}),
        ("127.0.0.1", {"Origin": "null"}),
        # A name of the attacker that points at this computer.
        ("127.0.0.1", {"Host": "rebound"}),
        ("127.0.0.1", {"Host": "192.168.1.5:8001"}),
        ("127.0.0.1", {"X-Forwarded-For": "192.168.1.9"}),
        ("127.0.0.1", {"X-Forwarded-Host": "192.168.1.5"}),
    ],
)
def test_nobody_else_can_open_pair_or_read_the_code(app, caller, headers):
    client = _client(app, caller)
    asked = [
        client.get(BASE, headers=headers),
        client.post(f"{BASE}/open", json={"way": "home"}, headers=headers),
        client.post(f"{BASE}/requests/x", json={"allow": True}, headers=headers),
        client.post(f"{BASE}/ways/cloudflare_quick/download", headers=headers),
        client.post(f"{BASE}/ways/cloudflare_fixed/login", headers=headers),
        client.post(f"{BASE}/ways/ngrok/setup", json={"key": "k"}, headers=headers),
        client.delete(f"{BASE}/ways/ngrok/setup", headers=headers),
    ]
    for answer in asked:
        assert answer.status_code == 403
        assert answer.json()["detail"]["error"] == "only_at_computer"
    assert client.get(f"{BASE}/self", headers=headers).json() == {
        "can_manage": False,
        "at_computer": False,
        "device": None,
    }


def test_with_accounts_only_an_admin_at_the_computer_may(app):
    app.state.auth_config = AuthConfig(multi_user="required")
    client = _client(app)
    assert client.get(BASE).status_code == 401
    assert client.get(f"{BASE}/self").status_code == 401
    app.state.auth_config = AuthConfig(multi_user="required", admin_token="a")
    admin = {"X-Admin-Token": "a"}
    assert client.get(BASE, headers=admin).status_code == 200
    seen = client.get(f"{BASE}/self", headers=admin).json()
    assert seen == {"can_manage": True, "at_computer": True, "device": None}


def test_a_device_learns_who_it_is_and_can_leave(app, tmp_path):
    remote = app.state.remote_access
    entrance = Entrance(app, tmp_path / "remote-access")
    paired = entrance.pair("iPad, Safari")
    device = remote.devices.all()[0]
    with entrance.client() as client:
        assert client.get(f"{BASE}/self", headers=paired).json() == {
            "can_manage": False,
            "at_computer": False,
            "device": {"id": device.id, "name": "iPad, Safari"},
        }
        left = client.post(f"{BASE}/self/leave", headers=paired)
        assert left.json() == {"left": True}
        assert client.get(f"{BASE}/self", headers=paired).status_code == 401
    assert remote.devices.all() == []
    assert _client(app).post(f"{BASE}/self/leave").status_code == 409


@pytest.mark.parametrize("tail", ["", "/", "%0A", "%0a%0A", "%0D", "%00", "?x=1"])
def test_no_spelling_of_a_reserved_path_reaches_its_route(app, tmp_path, tail):
    entrance = Entrance(app, tmp_path / "remote-access")
    paired = entrance.pair()
    with entrance.client() as client:
        for path in ("/api/settings/keys", "/api/remote-access/open"):
            answer = client.post(path + tail, headers=paired, json={})
            assert answer.status_code in (400, 403), (path + tail, answer.text)


def test_a_paired_device_passes_the_desktop_and_host_token_gates(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv(LAUNCH_ENV, "launch")
    app = create_app()
    app.state.auth_config = AuthConfig(host_token="h", loopback_bypass=False)
    assert _client(app).get(f"{BASE}/self").status_code == 401
    entrance = Entrance(app, tmp_path / "remote-access")
    with entrance.client() as client:
        assert client.get(f"{BASE}/self").status_code == 401
        paired = entrance.pair()
        assert client.get(f"{BASE}/self", headers=paired).status_code == 200
        # The login of an account still comes after pairing.
        app.state.auth_config = AuthConfig(multi_user="required")
        answer = client.get(f"{BASE}/self", headers=paired)
        assert answer.headers["x-auth-required"] == "user"


def _raw(value: str) -> dict[str, bytes]:
    return {CONTROL_HEADER: value.encode("latin-1")}


def test_the_command_line_needs_the_key_of_the_config_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv(LAUNCH_ENV, "launch")
    app = create_app()
    app.state.auth_config = AuthConfig(multi_user="required", host_token="h")
    client = _client(app)
    # No key was made yet: an empty or invented one opens nothing.
    for supplied in ("", "x", "None", ".", "\u00b2.x", "9" * 5000 + ".x"):
        assert client.get(BASE, headers=_raw(supplied)).status_code == 401
    folder = tmp_path / "remote-access"
    key = sign_request(folder, "GET", BASE)
    assert client.get(BASE, headers=key).json()["state"] == "closed"
    # A signature is good for its own request, for a minute.
    assert client.post(f"{BASE}/close", headers=key).status_code == 401
    with monkeypatch.context() as later:
        now = time.time()
        later.setattr(time, "time", lambda: now + 120)
        assert client.get(BASE, headers=key).status_code == 401
    # It opens these paths only, and only from this computer.
    for path in ("/api/configs/server-info", f"{BASE}x", f"{BASE}/../auth/users"):
        signed = sign_request(folder, "GET", path)
        assert client.get(path, headers=signed).status_code == 401
    assert _client(app, "192.168.1.9").get(BASE, headers=key).status_code == 403


def test_the_mark_cannot_be_sent(app):
    forged = {ENTRANCE_SCOPE_KEY: "x", "kohakuterrarium-entrance": "x"}
    answer = _client(app).get(f"{BASE}/self", headers=forged)
    assert answer.json()["device"] is None
