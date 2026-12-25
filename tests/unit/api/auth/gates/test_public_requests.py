"""Requests from the internet, on a server with and without a login."""

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig, load_auth_config
from kohakuterrarium.api.auth.gates.public_requests import came_from_public, host_name

PATH = "/api/auth/capabilities"
TUNNEL = {"Host": "blue-cat-1.trycloudflare.com"}


def _scope(**headers):
    raw = [
        (name.replace("_", "-").lower().encode(), value.encode())
        for name, value in headers.items()
    ]
    return {"type": "http", "headers": raw}


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "blue-cat-1.trycloudflare.com"},
        {"Host": "x.ngrok-free.app"},
        {"Host": "kt.example.com:443"},
        {"Host": "KT.Example.com."},
        # The tunnel rewrote the name, or the visitor sent another one.
        {"Host": "localhost:8001", "X_Forwarded_Host": "x.ngrok-free.app"},
        {"Host": "127.0.0.1:8001", "Cf_Connecting_Ip": "203.0.113.7"},
        {"Host": "127.0.0.1:8001", "Cf_Ray": "8f-TPE"},
        {"Host": "my-pc.tail1234.ts.net", "Tailscale_Funnel_Request": "?1"},
        {"Host": "localhost", "X_Forwarded_For": "8.8.8.8"},
        {"Host": "localhost", "X_Forwarded_For": "127.0.0.1, 8.8.8.8:4711"},
        {"Host": "localhost", "X_Real_IP": "2606:4700::1111"},
        {"Host": "localhost", "X_Real_IP": "::ffff:8.8.8.8"},
        {"Host": "localhost", "Forwarded": 'proto=https;for="[2606:4700::1111]:80"'},
    ],
)
def test_what_a_tunnel_or_public_proxy_leaves_behind(headers):
    assert came_from_public(_scope(**headers))


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Host": "localhost:8001"},
        {"Host": "127.0.0.1:8001"},
        {"Host": "[::1]:8001"},
        {"Host": "192.168.1.5:8001"},
        {"Host": "my-pc:8001"},
        {"Host": "my-pc.local:8001"},
        {"Host": "nas.fritz.lan"},
        {"Host": "kt.home.arpa"},
        {"Host": "my-pc.tail1234.ts.net:8001"},
        # A server reached at its own public address is no tunnel.
        {"Host": "8.8.8.8:8001"},
        {"Host": "192.168.1.5", "X_Forwarded_For": "192.168.1.9, 10.0.0.1"},
        {"Host": "192.168.1.5", "X_Forwarded_For": "::ffff:192.168.1.9"},
        {"Host": "localhost", "X_Forwarded_For": "unknown, _hidden"},
    ],
)
def test_the_own_computer_and_network_are_not_public(headers):
    assert not came_from_public(_scope(**headers))


def test_a_host_name_is_read_the_way_a_browser_means_it():
    assert host_name("KT.example.com.:80") == "kt.example.com"
    assert host_name("[::1]:8001") == "::1"
    assert host_name("[broken") == "" and host_name("") == ""


def _client(cfg):
    app = create_app()
    app.state.auth_config = cfg
    return TestClient(app, client=("127.0.0.1", 5000))


def test_without_a_login_a_public_request_is_refused_and_told_what_to_do():
    client = _client(AuthConfig())
    refused = client.get(PATH, headers=TUNNEL)
    assert refused.status_code == 403
    detail = refused.json()["detail"]
    assert detail["error"] == "public_without_login"
    assert "kt serve tunnel" in detail["message"]
    page = client.get("/", headers={**TUNNEL, "Accept": "text/html"})
    assert page.status_code == 403 and page.text == detail["message"]
    with pytest.raises(WebSocketDenialResponse) as denied:
        with client.websocket_connect("/ws/changes", headers=TUNNEL):
            pass
    assert denied.value.status_code == 403

    assert client.get(PATH).status_code == 200
    assert client.get("/healthz", headers=TUNNEL).status_code == 200


@pytest.mark.parametrize(
    "cfg, status",
    [
        (AuthConfig(multi_user="optional"), 403),
        (AuthConfig(admin_token="a"), 403),
        (AuthConfig(host_token="h"), 200),
        (AuthConfig(multi_user="required"), 200),
        (AuthConfig(refuse_public_without_login=False), 200),
    ],
)
def test_only_a_login_or_the_setting_lets_public_requests_in(cfg, status):
    assert _client(cfg).get(PATH, headers=TUNNEL).status_code == status


def test_a_tunnel_on_this_computer_needs_the_host_token():
    client = _client(AuthConfig(host_token="h"))
    path = "/api/configs/server-info"
    assert client.get(path).status_code == 200
    assert client.get(path, headers=TUNNEL).status_code == 401
    token = {**TUNNEL, "X-KT-Host-Token": "h"}
    assert client.get(path, headers=token).status_code == 200


def test_the_setting_is_on_unless_somebody_turns_it_off(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    assert load_auth_config().refuse_public_without_login is True
    text = "[auth]\nrefuse_public_without_login = false\n"
    (tmp_path / "config.toml").write_text(text)
    assert load_auth_config().refuse_public_without_login is False
    monkeypatch.setenv("KT_AUTH_REFUSE_PUBLIC_WITHOUT_LOGIN", "1")
    assert load_auth_config().refuse_public_without_login is True
