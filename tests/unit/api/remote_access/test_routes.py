"""Who may use the switch: whoever runs this KT; a new device is allowed by somebody KT knows."""

import time

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.gates.entrance_mark import ENTRANCE_SCOPE_KEY
from kohakuterrarium.api.auth.gates.launch_token import LAUNCH_ENV
from kohakuterrarium.api.auth.gates.socket_ticket import TICKET_PARAM
from kohakuterrarium.utils.network.remote_control_key import (
    CONTROL_HEADER,
    sign_request,
)

from tests.helpers.network.entrance import Entrance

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
        "openai": True,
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
def test_a_stranger_allows_no_new_device(app, caller, headers):
    # Also where the owner lets everybody in.
    app.state.auth_config = AuthConfig(refuse_public_without_login=False)
    client = _client(app, caller)
    for allow in (True, False):
        answer = client.post(
            f"{BASE}/requests/x", json={"allow": allow}, headers=headers
        )
        assert answer.status_code == 403
        assert answer.json()["detail"]["error"] == "not_known_here"
    assert client.get(BASE, headers=headers).status_code == 200
    assert client.get(f"{BASE}/self", headers=headers).json() == {
        "can_manage": True,
        "can_answer": False,
        "at_computer": False,
        "device": None,
        "page": None,
    }


def test_whoever_has_the_host_token_lets_a_device_in(app):
    """A server without a screen is used from another computer, with its token."""
    app.state.auth_config = AuthConfig(host_token="secret")
    away = _client(app, "192.168.1.9")
    token = {"Authorization": "Bearer secret"}
    assert away.get(f"{BASE}/self", headers=token).json()["can_answer"] is True
    answer = away.post(f"{BASE}/requests/x", json={"allow": True}, headers=token)
    assert answer.json()["detail"]["error"] == "request_over"
    wrong = {"Authorization": "Bearer other"}
    assert away.get(f"{BASE}/self", headers=wrong).status_code == 401


def test_with_accounts_only_an_admin_may(app):
    app.state.auth_config = AuthConfig(multi_user="required")
    client = _client(app)
    assert client.get(BASE).status_code == 401
    assert client.get(f"{BASE}/self").status_code == 401
    app.state.auth_config = AuthConfig(multi_user="required", admin_token="a")
    admin = {"X-Admin-Token": "a"}
    assert client.get(BASE, headers=admin).status_code == 200
    seen = client.get(f"{BASE}/self", headers=admin).json()
    assert seen == {
        "can_manage": True,
        "can_answer": True,
        "at_computer": True,
        "device": None,
        "page": None,
    }
    away = _client(app, "192.168.1.9")
    assert away.get(BASE, headers=admin).status_code == 200
    answer = away.post(f"{BASE}/requests/x", json={"allow": True}, headers=admin)
    assert answer.json()["detail"]["error"] == "request_over", "a login counts anywhere"
    app.state.auth_config = AuthConfig(multi_user="optional")
    assert client.post(f"{BASE}/public", json={"allow": True}).status_code == 401


def test_a_device_learns_who_it_is_and_can_leave(app, tmp_path):
    remote = app.state.remote_access
    entrance = Entrance(app, tmp_path / "remote-access")
    paired = entrance.pair("iPad, Safari")
    device = remote.devices.all()[0]
    with entrance.client() as client:
        assert client.get(f"{BASE}/self", headers=paired).json() == {
            "can_manage": True,
            "can_answer": True,
            "at_computer": False,
            "device": {"id": device.id, "name": "iPad, Safari"},
            "page": None,
            "elsewhere": [],
        }
        closed = {"address": "https://gone.example"}
        there = client.post(f"{BASE}/self/elsewhere", headers=paired, json=closed)
        assert there.json()["detail"]["error"] == "not_open"
        left = client.post(f"{BASE}/self/leave", headers=paired)
        assert left.json() == {"left": True}
        assert client.get(f"{BASE}/self", headers=paired).status_code == 401
    assert remote.devices.all() == []
    assert _client(app).post(f"{BASE}/self/leave").status_code == 409
    at_the_computer = _client(app).post(f"{BASE}/self/elsewhere", json=closed)
    assert at_the_computer.status_code == 409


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
    assert _client(app, "192.168.1.9").get(BASE, headers=key).status_code == 401
    entrance = Entrance(app, folder)
    with entrance.client() as phone:
        both = {**key, **entrance.pair()}
        assert phone.get(BASE, headers=both).status_code == 401


def test_the_mark_cannot_be_sent_to_the_normal_port(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    names = (ENTRANCE_SCOPE_KEY, "kohakuterrarium-entrance", "kt_device")
    values = ("x", "true", '{"id": "d", "name": "n"}')
    forged = [{n: v} for n in names for v in values]
    forged += [{"Cookie": f"{n}={v}"} for n in names for v in values[:2]]
    forged += [Entrance(None, tmp_path / "remote-access").pair()]
    strict = AuthConfig(host_token="h", loopback_bypass=False)
    for launch in ("", "launch"):
        monkeypatch.setenv(LAUNCH_ENV, launch)
        app = create_app()
        app.state.auth_config = strict
        client = _client(app)
        for headers in forged:
            for path in (BASE, f"{BASE}?{ENTRANCE_SCOPE_KEY}=x&kt_device=x"):
                assert client.get(path, headers=headers).status_code == 401
                with pytest.raises((WebSocketDenialResponse, WebSocketDisconnect)):
                    with client.websocket_connect("/ws/changes", headers=headers) as ws:
                        ws.receive_json()
    monkeypatch.delenv(LAUNCH_ENV, raising=False)
    app = create_app()
    for headers in forged:
        assert (
            _client(app).get(f"{BASE}/self", headers=headers).json()["device"] is None
        )


def test_one_click_lets_public_requests_in_and_stays_after_a_restart(app):
    tunnel = {"Host": "kt.example.com"}
    client = _client(app)
    assert client.get(BASE).json()["public"] == {
        "login": False,
        "allowed": False,
        "refused": None,
        "app": False,
        "names": [],
    }
    assert client.get(BASE, headers=tunnel).status_code == 403
    assert client.get(BASE).json()["public"]["refused"]["name"] == "kt.example.com"
    # The visitor cannot press the button.
    pressed = client.post(f"{BASE}/public", json={"allow": True}, headers=tunnel)
    assert pressed.status_code == 403
    allowed = client.post(f"{BASE}/public", json={"allow": True}).json()["public"]
    assert allowed["allowed"] and allowed["refused"] is None
    assert client.get(BASE, headers=tunnel).status_code == 200
    later = _client(create_app())
    assert later.get(BASE, headers=tunnel).status_code == 200
    # Such a visitor is still nobody at the computer.
    asked = later.post(f"{BASE}/requests/x", json={"allow": True}, headers=tunnel)
    assert asked.status_code == 403
    later.post(f"{BASE}/public", json={"allow": False})
    assert later.get(BASE, headers=tunnel).status_code == 403


def test_a_settings_file_that_cannot_be_kept_is_left_alone(app, tmp_path):
    text = "[auth.more]\nx = 1\n"
    (tmp_path / "config.toml").write_text(text)
    answer = _client(app).post(f"{BASE}/public", json={"allow": True})
    assert answer.json()["detail"]["error"] == "config_toml_unsupported_shape"
    assert (tmp_path / "config.toml").read_text() == text
    assert app.state.auth_config.refuse_public_without_login


def test_a_ticket_of_a_device_opens_a_socket_at_the_entrance_only(app, tmp_path):
    entrance = Entrance(app, tmp_path / "remote-access")
    paired, other = entrance.pair(), entrance.pair("iPad, Safari")

    def ticket():
        answer = phone.post(
            "/api/auth/socket-ticket", json={"path": "/ws/changes"}, headers=paired
        )
        return f"/ws/changes?{TICKET_PARAM}={answer.json()['ticket']}"

    with entrance.client() as phone:
        with phone.websocket_connect(ticket(), headers=paired) as socket:
            socket.send_json({"watch": ["active_sessions"]})
            assert socket.receive_json()["type"] == "watching"
        for client, headers in ((_client(app), {}), (phone, other)):
            with pytest.raises(WebSocketDisconnect) as closed:
                with client.websocket_connect(ticket(), headers=headers) as socket:
                    socket.receive_json()
            assert closed.value.code == 4401
