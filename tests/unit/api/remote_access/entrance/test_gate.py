"""What the gate lets in, what it hands on, and how a device gets paired."""

import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.testclient import WebSocketDenialResponse

from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.gate import COOKIE_SECONDS
from kohakuterrarium.api.remote_access.pairing.devices import TOUCH_SECONDS

from tests.helpers.network.entrance import HERE, Entrance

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

    def test_an_answer_that_is_lost_is_given_again_to_the_same_device(
        self, client, entrance
    ):
        ticket = {"ticket": _start(client, entrance).json()["ticket"]}
        entrance.desk.answer(entrance.desk.request.id, True)
        wait = {"json": ticket, "headers": {"Cookie": ""}}
        given = [client.post("/pair/wait", **wait).cookies for _ in range(3)]
        assert len(entrance.devices.all()) == 1
        (name, second), (_, last) = (next(iter(c.items())) for c in given[1:])
        # An earlier answer may come after all.
        for value in (second, last):
            sent = {"Cookie": f"{name}={value}"}
            assert client.get("/api/x", headers=sent).status_code == 200
            assert client.post("/pair/wait", **wait).json() == {"state": "gone"}

    def test_a_device_removed_before_its_answer_came_stays_removed(
        self, client, entrance
    ):
        ticket = {"ticket": _start(client, entrance).json()["ticket"]}
        entrance.desk.answer(entrance.desk.request.id, True)
        client.post("/pair/wait", json=ticket, headers={"Cookie": ""})
        entrance.devices.remove(entrance.devices.all()[0].id)
        again = client.post("/pair/wait", json=ticket, headers={"Cookie": ""})
        assert again.json() == {"state": "gone"} and entrance.devices.all() == []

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

    def test_nobody_pairs_at_an_address_for_agents(self, client, entrance):
        entrance.gate.for_devices = False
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

    @pytest.mark.parametrize("host", ["127.0.0.1", "kt.example.evil.test", "kt"])
    def test_another_name_for_the_entrance_is_refused(self, client, entrance, host):
        paired = entrance.pair()
        answer = client.get("/", headers={**paired, **PAGE_REQUEST, "Host": host})
        assert answer.status_code == 401 and "/pair/start" not in answer.text
        assert client.get("/", headers=paired).status_code == 200

    def test_nobody_gets_in_before_the_address_is_known(self, client, entrance):
        paired = entrance.pair()
        entrance.gate.address = None
        code = entrance.desk.new_code()
        begun = client.post("/pair/start", json={"code": code})
        # A page that hears 401 takes its device for a stranger.
        for answer in (client.get("/api/x", headers=paired), begun):
            assert (answer.status_code, answer.text) == (503, "")
            assert answer.headers["refresh"] == "1"
        assert entrance.desk.code == code


class TestPairedDevices:
    def test_kt_sees_a_paired_device_and_never_a_local_caller(self, client, entrance):
        paired = entrance.pair()
        paired["Cookie"] += "; kt_session=mine; kt_device=old; kt_device_1f=1f.old"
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
        # Whether the use just now is stored already or not: it is due again.
        entrance.devices._clock = lambda: clock() + 2 * TOUCH_SECONDS
        with client.websocket_connect("/ws/x", headers={**paired, **SOCKET}) as socket:
            sent = dict(socket.extra_headers)
            assert sent[b"set-cookie"].decode() == renewed

    def test_every_page_brings_the_cookie_again(self, client, entrance):
        """Safari keeps the one that came with the answer to a pairing for a week only,
        when the tunnel answered from another address than for the page."""
        paired = entrance.pair()
        page = client.get("/", headers={**paired, **PAGE_REQUEST})
        assert page.headers["set-cookie"].startswith(paired["Cookie"] + ";")

    def test_a_late_answer_does_not_bring_back_a_secret_that_is_over(self, tmp_path):
        later = []

        async def slow(scope, receive, send):
            # Another request used the later secret meanwhile.
            entrance.devices.touch(device.id, PUBLIC.place, later[0])
            await _echo(scope, receive, send)

        entrance = Entrance(slow, tmp_path, PUBLIC)
        paired, (device,) = entrance.pair(), entrance.devices.all()
        later.append(entrance.devices.take_along(device.id, PUBLIC.place))
        with entrance.client() as client:
            late = client.get("/", headers={**paired, **PAGE_REQUEST})
            assert late.status_code == 200 and "set-cookie" not in late.headers
            now = {"Cookie": f"{PUBLIC.cookie_name}={later[0]}"}
            assert client.get("/api/x", headers=now).status_code == 200

    def test_two_kts_of_one_computer_leave_each_other_in(self, tmp_path):
        """Their addresses differ by the port, which cookies do not know."""
        kts = [Entrance(_echo, tmp_path / name, HERE) for name in ("one", "two")]
        jar: dict[str, str] = {}

        def ask(kt, path="/api/x", **more):
            sent = "; ".join(f"{name}={value}" for name, value in jar.items())
            with kt.client() as client:
                headers = {"Cookie": sent, **more.pop("headers", {})}
                answer = client.request("GET", path, headers=headers, **more)
                jar.update(answer.cookies)
            return answer.status_code

        # The first one was paired with a KT that gave one cookie only.
        jar["kt_device"] = kts[0].devices.add("iPhone, Safari", "home")[1]
        assert ask(kts[0], "/", headers=PAGE_REQUEST) == 200
        with kts[1].client() as client:
            ticket = {"ticket": _start(client, kts[1]).json()["ticket"]}
            kts[1].desk.answer(kts[1].desk.request.id, True)
            jar.update(client.post("/pair/wait", json=ticket).cookies)
        for _ in range(2):
            assert [ask(kt, "/", headers=PAGE_REQUEST) for kt in kts] == [200, 200]
