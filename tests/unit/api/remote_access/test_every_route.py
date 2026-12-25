"""Every route and socket of the app, asked through the entrance.

The tables walk the routes ``create_app`` mounts, so a new one is covered as soon as
it exists: an unpaired device reaches none of them, and a paired one all of them. The one
thing kept for the computer, allowing a new device or agent, is refused by its own routes.
"""

import pytest
from starlette.responses import JSONResponse
from starlette.testclient import WebSocketDenialResponse

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.gates.asset_token import mint_asset_token
from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.remote_access.entrance.address import Address

from tests.helpers.network.entrance import Entrance
from tests.helpers.network.served_routes import served_routes

REACHED = 299
PAIR_FIRST = {
    "detail": {"error": "pairing_required", "message": "this device is not paired"}
}


class _Recorder:
    """Stands in for KT and notes what got through."""

    def __init__(self) -> None:
        self.reached: list[tuple[str, str]] = []
        self.devices: set[str] = set()

    async def __call__(self, scope, receive, send):
        kind = "WS" if scope["type"] == "websocket" else scope["method"]
        self.reached.append((kind, scope["path"]))
        device = device_of(scope)
        self.devices.add(device.name if device else "")
        await JSONResponse({"reached": True}, REACHED)(scope, receive, send)


def _ask(client, method, path, headers):
    if method == "WS":
        with pytest.raises(WebSocketDenialResponse) as denied:
            with client.websocket_connect(path, headers=headers):
                pass
        return denied.value
    return client.request(method, path, headers=headers)


@pytest.fixture(params=["standalone", "lab-host"])
def app(request):
    return create_app(
        lab_mode=request.param, lab_bind="127.0.0.1:0", lab_token="worker-token"
    )


def _strangers(app, folder) -> dict[str, dict[str, str]]:
    """Everything a caller without a device of this address may bring along."""
    elsewhere = Entrance(None, folder, Address("https://old.example", "https://old"))
    other = elsewhere.pair()["Cookie"].partition("=")[2]
    return {
        "nothing": {},
        "local claims": {
            "X-Forwarded-For": "127.0.0.1",
            "X-Real-IP": "127.0.0.1",
            "Forwarded": "for=127.0.0.1",
        },
        "other logins": {
            "Authorization": "Bearer anything",
            "X-Admin-Token": "anything",
            "X-KT-Host-Token": "anything",
            "X-KT-Control": "anything",
        },
        "device of another address": {"Cookie": f"kt_device={other}"},
        "made-up device": {"Cookie": "kt_device=0123456789abcdef.secret"},
    }


def test_an_unpaired_device_reaches_no_route(app, tmp_path):
    served = served_routes(app)
    # The walk itself must see REST, sockets and mounted package apps.
    assert {
        ("GET", "/api/sessions/active"),
        ("GET", "/healthz"),
        ("POST", "/api/files/write"),
        ("WS", "/ws/runtime/graph"),
        ("WS", "/api/ext/package/anything"),
    } <= set(served)
    kt = _Recorder()
    entrance = Entrance(kt, tmp_path)
    token, _ = mint_asset_token(app.state.ui_asset_secret, "pkg")
    served += [
        ("GET", "/"),
        ("GET", "/assets/index.js"),
        ("GET", f"/api/ext/pkg/ui/{token}/main.js"),
        ("GET", "/pair/start"),
        ("WS", "/pair/start"),
    ]
    with entrance.client() as client:
        for name, headers in _strangers(app, tmp_path).items():
            answered = [
                (name, method, path)
                for method, path in served
                for answer in [_ask(client, method, path, headers)]
                if answer.status_code != 401
                or (method != "HEAD" and answer.json() != PAIR_FIRST)
            ]
            assert answered == []
    assert kt.reached == []


def test_the_table_fails_on_an_entrance_that_does_not_check(app, tmp_path):
    kt = _Recorder()
    entrance = Entrance(kt, tmp_path)
    served = served_routes(app)
    # The mistake the table is there for: everybody counts as the paired device.
    device, _ = entrance.devices.add("anybody", "home")
    entrance.gate._device_of = lambda headers: device
    with entrance.client() as client:
        answered = [r for r in served if _ask(client, *r, {}).status_code == REACHED]
    assert len(answered) > len(served) / 2
    assert len(kt.reached) == len(answered)


def test_a_paired_device_reaches_every_route(app, tmp_path):
    kt = _Recorder()
    entrance = Entrance(kt, tmp_path)
    served = [r for r in served_routes(app) if r[1] != "/api/ext/package/anything"]
    paired = entrance.pair()
    with entrance.client() as client:
        refused = [r for r in served if _ask(client, *r, paired).status_code != REACHED]
    assert refused == [] and kt.reached == served
    assert kt.devices == {"iPhone, Safari"}


def test_no_page_about_use_from_outside_is_kept_from_a_paired_device(app, tmp_path):
    base = "/api/remote-access"
    entrance = Entrance(app, tmp_path)
    paired = entrance.pair()
    own = {r for r in served_routes(app) if r[1].startswith(base) and r[0] != "HEAD"}
    # The own phone of an account, which this server has none of.
    own = {route for route in own if not route[1].startswith(f"{base}/mine")}
    assert ("GET", base) in own and ("POST", f"{base}/public") in own
    with entrance.client() as client:
        kept = [
            route
            for route in sorted(own)
            for answer in [client.request(*route, headers=paired, json={"allow": True})]
            if answer.status_code in (401, 403)
        ]
    assert kept == []
