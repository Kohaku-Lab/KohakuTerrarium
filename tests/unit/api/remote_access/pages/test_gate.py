"""Pages of other websites on a KT without a login: refused, paired, and who is spared."""

import socket

import httpx
import pytest
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.gates.asset_token import mint_asset_token
from kohakuterrarium.api.auth.gates.launch_token import LAUNCH_ENV, QUERY_PARAM
from kohakuterrarium.api.mcp import tools as mcp_tools
from kohakuterrarium.mcp_server.config import MCPToolsConfig

from tests.helpers.network.one_loop_client import one_loop_client

BASE = "/api/remote-access"
SITE = "https://kt.example.com"
PAGE = {"Origin": SITE}
FOREIGN = (SITE, "http://evil.example", "https://8.8.8.8", "https://xn--bcher-kva.ch")
CHANGES = "/ws/changes"
TERMINAL = "/ws/sessions/x/creatures/y/pty"
# Reading the keys, starting a creature, and what a form can send without asking first.
REQUESTS = (
    ("GET", "/api/settings/keys", {}),
    ("GET", "/api/auth/capabilities", {}),
    ("POST", "/api/sessions/active/creature", {"json": {"config_path": "@no/such"}}),
    ("POST", "/api/settings/keys", {"content": b"{}"}),
    ("GET", BASE, {}),
    ("POST", f"{BASE}/pages/code", {"json": {}}),
    ("GET", "/readyz", {}),
)


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))

    def client(cfg=None, **options):
        app = create_app()
        app.state.auth_config = cfg or AuthConfig()
        here = {"base_url": "http://127.0.0.1:8001", "client": ("127.0.0.1", 5000)}
        return one_loop_client(app, **here | options)

    return client


def _refused(answer) -> bool:
    if answer.status_code != 403:
        return False
    return answer.json()["detail"]["error"] == "page_not_allowed"


def _socket(client, headers, path=CHANGES):
    """A socket at the client's own address; a bare path would name ``testserver``."""
    address = f"ws://{client.base_url.netloc.decode()}{path}"
    return client.websocket_connect(address, headers=dict(headers))


def _socket_refused(client, headers, path=CHANGES) -> bool:
    try:
        with _socket(client, headers, path) as socket:
            socket.send_json({"watch": ["active_sessions"]})
            socket.receive_json()
    except WebSocketDenialResponse as denied:
        return denied.status_code == 403
    except WebSocketDisconnect:
        return False
    return False


def _pair(client, origin=PAGE, name="Chrome/1 Windows") -> dict[str, str]:
    """Go through every step; the headers of the page that was allowed."""
    code = client.post(f"{BASE}/pages/code", json={}).json()["pages"]["code"]["text"]
    sent = {**origin, "User-Agent": name}
    start = client.post(f"{BASE}/pages/start", json={"code": code}, headers=sent)
    request = client.get(BASE).json()["request"]
    assert request["number"] == start.json()["number"]
    assert request["page"] == origin["Origin"]
    client.post(f"{BASE}/requests/{request['id']}", json={"allow": True})
    ticket = {"ticket": start.json()["ticket"]}
    answer = client.post(f"{BASE}/pages/wait", json=ticket, headers=sent).json()
    assert answer["state"] == "allowed"
    return {**origin, "X-KT-Page-Key": answer["key"]}


@pytest.mark.parametrize("origin", [*FOREIGN, "null"])
def test_a_foreign_page_reads_changes_and_starts_nothing(make, origin):
    page = {"Origin": origin}
    with make() as client:
        let_in = [
            f"{method} {path}"
            for method, path, body in REQUESTS
            if not _refused(client.request(method, path, headers=page, **body))
        ]
        for path in (CHANGES, TERMINAL):
            if not _socket_refused(client, page, path):
                let_in.append(path)
        assert let_in == []
        assert client.get("/healthz", headers=page).status_code == 200


def test_the_refusal_can_be_read_and_says_what_to_do(make):
    with make() as client:
        answer = client.get("/api/settings/keys", headers=PAGE)
        assert answer.headers["access-control-allow-origin"] == "*"
        assert "access-control-allow-credentials" not in answer.headers
        text = answer.json()["detail"]["message"]
        for part in (SITE, "Phone and remote", "Allow another page", "host token"):
            assert part in text
        assert "I protect it myself" in text
        plain = client.get("/", headers={**PAGE, "Accept": "text/html"})
        assert plain.status_code == 403 and plain.text == text
        asks = {**PAGE, "Access-Control-Request-Method": "POST"}
        asks["Access-Control-Request-Headers"] = "x-kt-page-key"
        assert client.options("/api/settings/keys", headers=asks).status_code == 200


def test_a_paired_page_does_everything_and_lets_others_in(make):
    with make() as client:
        page = _pair(client)
        assert client.get("/api/settings/keys", headers=page).status_code == 200
        started = client.post(REQUESTS[2][1], json={"config_path": "x"}, headers=page)
        assert not _refused(started)
        asked = client.get(f"{BASE}/self", headers=page).json()
        assert asked["page"] == SITE and not asked["at_computer"]
        assert asked["device"]["name"] == "Windows, Chrome"

        # It may show a code and answer who brings it.
        code = client.post(f"{BASE}/pages/code", json={}, headers=page).json()
        code = code["pages"]["code"]["text"]
        other = {"Origin": "https://other.example"}
        client.post(f"{BASE}/pages/start", json={"code": code}, headers=other)
        request = client.get(BASE, headers=page).json()["request"]
        path = f"{BASE}/requests/{request['id']}"
        assert _refused(client.post(path, json={"allow": True}, headers=other))
        assert client.post(path, json={"allow": True}, headers=page).status_code == 200


def test_a_key_is_good_for_its_website_only_and_until_it_is_removed(make):
    with make() as client:
        page = _pair(client)
        key = page["X-KT-Page-Key"]
        for headers in (
            {**page, "Origin": "https://evil.example"},
            {**page, "Origin": "http://kt.example.com"},
            {**page, "Origin": "null"},
            {**PAGE, "X-KT-Page-Key": key[:-1]},
            {**PAGE, "Cookie": f"kt_device={key}"},
            PAGE,
        ):
            assert _refused(client.get("/api/settings/keys", headers=headers))
        remote = client.app.state.remote_access
        (device,) = remote.devices.all()
        assert key.partition(".")[2] not in remote.devices._path.read_text()
        # A page's key opens no entrance, and a device's cookie no page.
        assert remote.devices.find(key, SITE) is None
        _, cookie = remote.devices.add("phone", SITE)
        phone = {**PAGE, "X-KT-Page-Key": cookie}
        assert _refused(client.get("/api/settings/keys", headers=phone))
        client.delete(f"{BASE}/devices/{device.id}")
        assert _refused(client.get("/api/settings/keys", headers=page))


def test_a_page_opens_sockets_with_a_ticket_until_it_is_removed(make):
    with make() as client:
        page = _pair(client)

        def ticket(headers=page):
            asked = {"json": {"path": CHANGES}, "headers": headers}
            answer = client.post("/api/auth/socket-ticket", **asked)
            return f"{CHANGES}?kt_ticket={answer.json()['ticket']}"

        assert _socket_refused(client, PAGE)
        # Neither another website nor a ticket of KT's own page helps.
        assert _socket_refused(client, {"Origin": "https://evil.example"}, ticket())
        assert _socket_refused(client, PAGE, ticket({}))
        late = ticket()
        (device,) = client.get(BASE).json()["devices"]
        with _socket(client, PAGE, ticket()) as socket:
            socket.send_json({"watch": ["active_sessions"]})
            assert socket.receive_json()["type"] == "watching"
            assert client.get(BASE).json()["devices"][0]["connected"]
            client.delete(f"{BASE}/devices/{device['id']}")
            with pytest.raises(WebSocketDisconnect) as closed:
                while True:
                    socket.receive_json()
            assert closed.value.code == 4401
        assert _socket_refused(client, PAGE, late)


def test_a_page_can_leave(make):
    with make() as client:
        page = _pair(client)
        left = client.post(f"{BASE}/self/leave", headers=page)
        assert left.json() == {"left": True}
        assert client.get(BASE).json()["devices"] == []


def test_pairing_starts_at_the_computer_and_only_there(make):
    with make() as client:

        def start(code, headers=PAGE):
            steps = f"{BASE}/pages/start"
            return client.post(steps, json={"code": code}, headers=headers)

        assert start("ABCD-EFGH").json() == {"error": "code_not_valid"}
        assert client.get(BASE).json()["request"] is None
        shown = client.post(f"{BASE}/pages/code", json={}).json()["pages"]["code"]
        # A website that guesses loses its tries; the code stays good for another one.
        guesser = {"Origin": "https://evil.example"}
        for _ in range(5):
            assert start("WRONG", guesser).status_code == 401
        assert start(shown["text"], guesser).status_code == 401
        assert _refused(start(shown["text"], {"Origin": "null"}))
        assert client.get(BASE).json()["request"] is None
        typed = f" {shown['text'].lower().replace('-', ' ')} "
        ticket = {"ticket": start(typed).json()["ticket"]}
        # Another website cannot fetch the answer, and a refusal gives no key.
        wait = f"{BASE}/pages/wait"
        stolen = client.post(wait, json=ticket, headers=guesser)
        assert stolen.json() == {"state": "gone"}
        assert client.post(wait, json=ticket, headers=PAGE).json()["state"] == "waiting"
        request = client.get(BASE).json()["request"]
        client.post(f"{BASE}/requests/{request['id']}", json={"allow": False})
        answer = client.post(wait, json=ticket, headers=PAGE).json()
        assert answer == {"state": "refused"}
        assert client.get(BASE).json()["devices"] == []


@pytest.mark.parametrize(
    "cfg",
    [
        AuthConfig(host_token="h"),
        AuthConfig(multi_user="required"),
        AuthConfig(refuse_public_without_login=False),
    ],
)
def test_with_a_login_or_own_protection_no_page_needs_a_code(make, cfg):
    with make(cfg) as client:
        assert client.get("/api/auth/capabilities", headers=PAGE).status_code == 200
        app = client.app
        assert app.state.remote_access.status()["pages"]["offered"] is False
        app.state.auth_config = AuthConfig(refuse_public_without_login=False)
        asked = client.post(f"{BASE}/pages/code", json={})
        assert asked.json()["detail"]["error"] == "not_needed"


def test_accounts_that_nobody_has_to_use_are_no_login(make):
    with make(AuthConfig(multi_user="optional")) as client:
        assert _refused(client.get("/api/settings/keys", headers=PAGE))


def test_the_last_refused_website_is_counted_without_a_question(make):
    with make() as client:
        for _ in range(3):
            client.get("/api/settings/keys", headers={"Origin": "https://evil.example"})
        for _ in range(2):
            client.get("/api/settings/keys", headers=PAGE)
        status = client.get(BASE).json()
        assert status["pages"]["refused"]["name"] == SITE
        assert status["pages"]["refused"]["count"] == 2
        assert status["request"] is None and status["public"]["refused"] is None
        found = client.get("/api/audit").json()["findings"]
        (line,) = [f for f in found if f["id"] == "reach.page_refused"]
        assert (line["level"], line["fix"]) == ("note", "remote")
        assert line["values"] == {"page": SITE, "count": "2"}
        client.post(f"{BASE}/public", json={"allow": True})
        assert client.get("/api/settings/keys", headers=PAGE).status_code == 200


# ── what must work without any pairing ─────────────────────────────────


def _works(client, headers) -> bool:
    asked = [client.request(m, p, headers=headers, **b) for m, p, b in REQUESTS]
    if any(answer.status_code in (401, 403) for answer in asked):
        return False
    with _socket(client, headers) as socket:
        socket.send_json({"watch": ["active_sessions"]})
        return socket.receive_json()["type"] == "watching"


def _tailscale(monkeypatch, *addresses):
    """Names of Tailscale lead to ``addresses`` for this computer."""
    ask = socket.getaddrinfo

    def answer(name, *args, **more):
        if not str(name).endswith(".ts.net"):
            return ask(name, *args, **more)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, 0)) for a in addresses]

    monkeypatch.setattr(socket, "getaddrinfo", answer)


@pytest.mark.parametrize(
    "addresses", [(), ("208.111.34.7",), ("100.64.0.1", "8.8.8.8")]
)
def test_a_tailscale_website_of_somebody_else_is_refused(make, monkeypatch, addresses):
    _tailscale(monkeypatch, *addresses)
    with make() as client:
        page = {"Origin": "https://site.tail9.ts.net"}
        assert _refused(client.get("/api/settings/keys", headers=page))


def test_the_own_programs_pages_and_network_keep_working(make, monkeypatch):
    _tailscale(monkeypatch, "100.101.102.104")
    with make() as client:
        for header in (
            {"User-Agent": "python-httpx"},
            # The VS Code extension: its process, and its views.
            {"User-Agent": "node"},
            {"Origin": "vscode-webview://0a1b2c3d4e5f"},
            # The vite dev server, here and from another device.
            {"Origin": "http://localhost:5173"},
            {"Origin": "http://192.168.1.5:5173"},
            {"Origin": "http://127.0.0.1:8001"},
            {"Origin": "http://localhost:8002"},
            {"Origin": "http://192.168.1.6:8001"},
            {"Origin": "http://[fd00::1]:8001"},
            {"Origin": "http://my-pc:8001"},
            {"Origin": "http://my-pc.local:8001"},
            {"Origin": "https://my-pc.tail1234.ts.net"},
            {"Origin": "http://100.101.102.103:8001"},
        ):
            assert _works(client, header), header


def test_a_kt_at_its_own_public_address_keeps_working(make):
    with make(base_url="http://8.8.8.8:8001") as client:
        assert _works(client, {"Origin": "http://8.8.8.8:8001"})
        assert _refused(client.get("/api/settings/keys", headers=PAGE))


def test_the_desktop_app_keeps_working_and_offers_no_code(make, monkeypatch):
    monkeypatch.setenv(LAUNCH_ENV, "launch")
    with make() as client:
        client.get(f"/?{QUERY_PARAM}=launch", follow_redirects=False)
        cookie = "; ".join(f"{name}={value}" for name, value in client.cookies.items())
        window = {"Origin": "http://127.0.0.1:8001", "Cookie": cookie}
        assert _works(client, window)
        assert client.get(BASE).json()["pages"]["offered"] is False
        asked = client.post(f"{BASE}/pages/code", json={})
        assert asked.json()["detail"]["error"] == "desktop_only"
        assert client.get("/api/settings/keys", headers=PAGE).status_code == 403


def test_the_files_of_an_extension_frame_keep_loading(make):
    with make() as client:
        token, _ = mint_asset_token(client.app.state.ui_asset_secret, "pkg")
        path = f"/api/ext/pkg/ui/{token}/main.js"
        for origin in ("null", SITE):
            frame = {"Origin": origin}
            # The package is not installed; what counts is who answers.
            assert client.get(path, headers=frame).status_code == 404
            assert _refused(client.get(path.replace(token, "0.x"), headers=frame))
            assert _refused(client.post(path, headers=frame))


async def test_the_mcp_server_page_and_the_mcp_server_keep_working(make, tmp_path):
    with make() as client:
        own = {"Origin": "http://127.0.0.1:8001"}
        assert client.get("/api/settings/mcp", headers=own).status_code == 200
    # The server itself is an app of its own, behind its public address and secret path.
    secret = "a" * 43
    config = MCPToolsConfig(workspace=tmp_path)
    app = mcp_tools.create_app(config, secret=secret, public_origin=SITE)
    hello = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    accept = {"accept": "application/json, text/event-stream"}
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app)
        async with httpx.AsyncClient(transport=transport, base_url=SITE) as http:
            answer = await http.post(
                f"/mcp/{secret}", json=hello, headers={**accept, **PAGE}
            )
    assert answer.status_code == 200 and "result" in answer.json()
