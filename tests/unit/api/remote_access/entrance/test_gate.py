"""What the gate lets in, what it hands on, and how a device gets paired."""

import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.testclient import WebSocketDenialResponse

from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.gate import (
    CHECK_HEADER,
    COOKIE_SECONDS,
    PROOF_HEADER,
)
from kohakuterrarium.api.remote_access.pairing.devices import TOUCH_SECONDS

from tests.helpers.network.entrance import Entrance

PUBLIC = Address("https://kt.example", "https://kt.example")
# The test client asks another host for sockets.
SOCKET = {"Host": "kt.example"}
PAGE_REQUEST = {"Accept": "text/html,application/xhtml+xml"}


async def _echo(scope, receive, send):
    """Answers what KT would know about the request."""
    if scope["type"] == "websocket":
        await receive()
        await send({"type": "websocket.accept"})
        await send({"type": "websocket.send", "text": scope["scheme"]})
        await send({"type": "websocket.close"})
        return
    request = Request(scope, receive)
    device = device_of(scope)
    answer = {
        "client": request.client.host,
        "scheme": request.url.scheme,
        "headers": dict(request.headers),
        "device": device.name if device else None,
        "body": (await request.body()).decode(),
    }
    await JSONResponse(answer)(scope, receive, send)


@pytest.fixture
def entrance(tmp_path):
    return Entrance(_echo, tmp_path, PUBLIC)


@pytest.fixture
def client(entrance):
    with entrance.client() as client:
        yield client


def _start(client, entrance, **headers):
    code = entrance.desk.new_code()
    return client.post("/pair/start", json={"code": code}, headers=headers)


class TestPairing:
    def test_a_device_is_paired_after_somebody_allows_it(self, client, entrance):
        assert client.get("/", headers=PAGE_REQUEST).status_code == 401
        agent = "Mozilla/5.0 (iPhone) Version/18.0 Mobile Safari/604.1"
        started = _start(client, entrance, **{"User-Agent": agent}).json()
        ticket = {"ticket": started["ticket"]}
        assert started["number"] == entrance.desk.request.number
        waiting = client.post("/pair/wait", json=ticket)
        assert waiting.json() == {"state": "waiting"}
        assert "set-cookie" not in waiting.headers
        assert client.get("/api/x").status_code == 401

        entrance.desk.answer(entrance.desk.request.id, True)
        allowed = client.post("/pair/wait", json=ticket)
        assert allowed.json() == {"state": "allowed"}
        cookie = allowed.headers["set-cookie"]
        assert cookie.startswith("__Host-kt_device=")
        for part in ("HttpOnly", "Secure", "Path=/", "SameSite=lax"):
            assert part in cookie
        assert "domain" not in cookie.lower()
        answer = client.get("/api/x")
        assert answer.status_code == 200 and answer.json()["device"] == "iPhone, Safari"
        # The ticket was good for one cookie.
        again = client.post("/pair/wait", json=ticket, headers={"Cookie": ""})
        assert "set-cookie" not in again.headers
        assert len(entrance.devices.all()) == 1

    def test_a_refused_device_stays_outside(self, client, entrance):
        ticket = {"ticket": _start(client, entrance).json()["ticket"]}
        entrance.desk.answer(entrance.desk.request.id, False)
        answer = client.post("/pair/wait", json=ticket)
        assert answer.json() == {"state": "refused"}
        assert "set-cookie" not in answer.headers and entrance.devices.all() == []

    def test_wrong_codes_and_tickets(self, client, entrance):
        entrance.desk.new_code()
        for body in ({"code": "x"}, {}, [], {"code": None}):
            answer = client.post("/pair/start", json=body)
            assert (answer.status_code, answer.json()) == (
                401,
                {"error": "code_not_valid"},
            )
        assert client.post("/pair/wait", json={"ticket": "x"}).json() == {
            "state": "gone"
        }

    def test_a_code_is_typed_as_people_type(self, client, entrance):
        code = entrance.desk.new_code()
        typed = f" {code[:4].lower()}-{code[4:].lower()} "
        assert "ticket" in client.post("/pair/start", json={"code": typed}).json()

    def test_only_a_short_json_body_of_the_own_page_counts(self, client, entrance):
        code = entrance.desk.new_code()
        as_form = client.post(
            "/pair/start",
            content=f'{{"code": "{code}"}}',
            headers={"Content-Type": "text/plain"},
        )
        assert as_form.json() == {"error": "code_not_valid"}
        long = client.post("/pair/start", json={"code": code, "x": "y" * 3000})
        assert long.json() == {"error": "code_not_valid"}
        foreign = client.post(
            "/pair/start",
            json={"code": code},
            headers={"Origin": "https://evil.example"},
        )
        assert foreign.json()["detail"]["error"] == "pairing_required"
        assert entrance.desk.code == code

    def test_a_waiting_device_goes_on_once_the_address_answers_again(
        self, client, entrance
    ):
        """Fault: its page took the pause for the end, and Allow led nowhere."""
        entrance.gate.pairing_open = False
        assert _start(client, entrance).status_code == 503
        assert entrance.desk.request is None
        entrance.gate.pairing_open = True
        ticket = {"ticket": _start(client, entrance).json()["ticket"]}
        entrance.gate.pairing_open = False
        entrance.desk.answer(entrance.desk.request.id, True)
        # The page asks again after 5xx alone.
        answer = client.post("/pair/wait", json=ticket)
        assert answer.status_code == 503 and entrance.devices.all() == []
        entrance.gate.pairing_open = True
        answer = client.post("/pair/wait", json=ticket)
        assert answer.json() == {"state": "allowed"}

    def test_nobody_pairs_at_an_address_for_agents(self, client, entrance):
        entrance.gate.for_devices = entrance.gate.pairing_open = False
        assert _start(client, entrance).json()["detail"]["error"] == "pairing_required"
        assert entrance.desk.request is None


class TestStrangers:
    def test_a_browser_gets_the_pairing_page_everywhere(self, client):
        for path in ("/", "/sessions/x", "/api/sessions/active", "/assets/x.js"):
            answer = client.get(path, headers=PAGE_REQUEST)
            assert answer.status_code == 401
            assert "/pair/start" in answer.text
            assert answer.headers["cache-control"] == "no-store"
            assert answer.headers["x-frame-options"] == "DENY"

    def test_any_page_learns_that_a_kt_is_here_and_nothing_else(self, client):
        mark = "access-control-allow-origin"
        page = {"Origin": "http://127.0.0.1:8001"}
        known = client.get("/healthz", headers=page)
        assert (known.status_code, known.headers[mark]) == (401, "*")
        assert known.json()["detail"]["error"] == "pairing_required"
        assert mark not in client.get("/api/sessions", headers=page).headers

    def test_a_refusal_is_signed_for_whoever_asks_with_a_value(self, client, entrance):
        answer = client.get("/api/x", headers={CHECK_HEADER: "abc"})
        assert answer.headers[PROOF_HEADER] == entrance.gate.proof("abc")
        assert entrance.gate.proof("abc") != entrance.gate.proof("abd")
        assert PROOF_HEADER not in client.get("/api/x").headers
        too_long = client.get("/api/x", headers={CHECK_HEADER: "a" * 65})
        assert PROOF_HEADER not in too_long.headers

    @pytest.mark.parametrize("host", ["127.0.0.1", "kt.example.evil.test", "kt"])
    def test_another_name_for_the_entrance_is_refused(self, client, entrance, host):
        paired = entrance.pair()
        answer = client.get("/", headers={**paired, **PAGE_REQUEST, "Host": host})
        assert answer.status_code == 401 and "/pair/start" not in answer.text
        assert client.get("/", headers=paired).status_code == 200

    def test_nobody_gets_in_before_the_address_is_known(self, client, entrance):
        paired = entrance.pair()
        entrance.gate.address = None
        assert client.get("/api/x", headers=paired).status_code == 401
        code = entrance.desk.new_code()
        answer = client.post("/pair/start", json={"code": code})
        assert answer.json()["detail"]["error"] == "pairing_required"


class TestPairedDevices:
    def test_kt_sees_a_paired_device_and_never_a_local_caller(self, client, entrance):
        paired = entrance.pair()
        paired["Cookie"] += "; kt_session=mine; kt_device=old"
        spoofed = {
            "X-Forwarded-For": "127.0.0.1",
            "Forwarded": "for=127.0.0.1",
            "Cf-Connecting-Ip": "127.0.0.1",
            "X-Real-IP": "127.0.0.1",
        }
        answer = client.post("/api/x", headers={**paired, **spoofed}, content=b"hello")
        seen = answer.json()
        assert seen["client"] == "paired-device" and seen["scheme"] == "https"
        assert seen["device"] == "iPhone, Safari" and seen["body"] == "hello"
        assert seen["headers"]["cookie"] == "kt_session=mine"
        assert not {name.lower() for name in spoofed} & seen["headers"].keys()

    def test_a_socket_of_a_paired_device_is_handed_on(self, client, entrance):
        with client.websocket_connect(
            "/ws/x", headers={**entrance.pair(), **SOCKET}
        ) as socket:
            assert socket.receive_text() == "wss"

    def test_pages_of_other_sites_cannot_use_the_device(self, client, entrance):
        paired = entrance.pair()
        own = {**paired, "Origin": "https://kt.example"}
        assert client.post("/api/x", headers=own).status_code == 200
        for origin in ("https://evil.example", "null", "http://kt.example"):
            foreign = {**paired, "Origin": origin}
            answer = client.post("/api/x", headers=foreign)
            assert answer.json()["detail"]["error"] == "foreign_page"
            with pytest.raises(WebSocketDenialResponse) as denied:
                with client.websocket_connect("/ws/x", headers={**foreign, **SOCKET}):
                    pass
            assert denied.value.status_code == 403

    def test_a_removed_device_is_a_stranger_again(self, client, entrance):
        paired = entrance.pair()
        assert client.get("/api/x", headers=paired).status_code == 200
        entrance.devices.remove(entrance.devices.all()[0].id)
        assert client.get("/api/x", headers=paired).status_code == 401

    def test_a_device_that_is_used_gets_its_cookie_again(self, client, entrance):
        paired = entrance.pair()
        assert "set-cookie" not in client.get("/api/x", headers=paired).headers
        clock = entrance.devices._clock
        entrance.devices._clock = lambda: clock() + TOUCH_SECONDS
        renewed = client.get("/api/x", headers=paired).headers["set-cookie"]
        assert renewed.startswith(paired["Cookie"] + ";")
        assert f"Max-Age={COOKIE_SECONDS}" in renewed and "HttpOnly" in renewed
