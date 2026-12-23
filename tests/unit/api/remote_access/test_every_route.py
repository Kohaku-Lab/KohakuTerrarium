"""Every route and socket of the app, asked through the entrance.

The tables walk the routes ``create_app`` mounts, so a new one is covered as soon as
it exists: an unpaired device must not reach it, and one that changes something must be
listed here as usual or be kept for the computer in ``entrance/reserved.py``.
"""

import pytest
from starlette.responses import JSONResponse
from starlette.testclient import WebSocketDenialResponse

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.asset_token import mint_asset_token
from kohakuterrarium.api.auth.entrance_mark import device_of
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.reserved import RESERVED

from tests.helpers.entrance import Entrance
from tests.helpers.served_routes import served_routes

REACHED = 299
PAIR_FIRST = {
    "detail": {"error": "pairing_required", "message": "this device is not paired"}
}

# What a paired device may change. A path ending in ``/`` covers everything below it.
USUAL = {
    "/api/sessions/": "conversations",
    "/api/link/": "conversations, with an invitation or key",
    "/api/persistence/": "conversations",
    "/api/projects": "conversations",
    "/api/projects/": "conversations",
    "/api/files/": "files",
    "/api/setup/answered": "first-run guide",
    "/api/setup/approvals": "whether creatures ask, as in /module-defaults",
    "/api/setup/dismiss": "first-run guide",
    "/api/setup/reopen": "first-run guide",
    "/api/setup/start": "first-run guide",
    "/api/catalog/": "creatures and packages",
    "/api/studio/": "creatures and packages",
    "/api/registry/": "creatures and packages",
    "/api/extensions/": "package pages",
    "/api/nodes/": "creatures and packages",
    "/api/lab/clients/": "other machines of a team",
    "/api/auth/login": "login after pairing",
    "/api/auth/logout": "login after pairing",
    "/api/settings/codex-reset-consume": "provider usage",
    "/api/settings/default-model": "models",
    "/api/settings/profiles": "models",
    "/api/settings/profiles/": "models",
    "/api/settings/backends/x/models": "reads a list",
    "/api/settings/mcp/x/test": "changes nothing",
    "/api/settings/drives": "drives",
    "/api/settings/drives/": "drives",
    "/api/settings/module-defaults/": "tools and plugins",
    "/api/settings/session-summary": "conversations",
    "/api/settings/spawn": "how large a team may grow",
    "/api/settings/ui-prefs": "look of the page",
    "/api/remote-access/self/leave": "the device itself",
    "/ws/": "live updates and the terminal",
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


def _usual(path) -> str | None:
    return next(
        (e for e in USUAL if path == e or e.endswith("/") and path.startswith(e)), None
    )


def test_a_paired_device_does_the_usual_and_nothing_kept_for_the_computer(
    app, tmp_path
):
    kt = _Recorder()
    entrance = Entrance(kt, tmp_path)
    served = [r for r in served_routes(app) if r[1] != "/api/ext/package/anything"]
    paired = entrance.pair()
    kept: dict[tuple[str, str], str] = {}
    with entrance.client() as client:
        for route in served:
            answer = _ask(client, *route, paired)
            if answer.status_code == REACHED:
                continue
            assert answer.status_code == 403, route
            detail = answer.json()["detail"] if route[0] != "HEAD" else {}
            assert detail.get("error") == "only_at_computer", route
            kept[route] = detail["subject"]
    assert kt.devices == {"iPhone, Safari"}

    # Each subject the owner kept for the computer holds what it is named after.
    assert {
        ("GET", "/api/remote-access"): "remote_access",
        ("POST", "/api/remote-access/open"): "remote_access",
        ("DELETE", "/api/remote-access/devices/x"): "remote_access",
        ("POST", "/api/auth/users"): "accounts",
        ("POST", "/api/auth/me/password"): "accounts",
        ("POST", "/api/auth/admin/rotate-host-token"): "accounts",
        ("POST", "/api/lab/pairing-tokens/rotate"): "accounts",
        ("POST", "/api/settings/keys"): "keys",
        ("POST", "/api/settings/backends"): "keys",
        ("PUT", "/api/settings/config-files/x/content"): "keys",
        ("POST", "/api/app/update"): "updates",
        ("WS", "/ws/app/update"): "updates",
    }.items() <= kept.items()
    assert set(kept.values()) == {entry.subject for entry in RESERVED}
    assert ("WS", "/ws/sessions/x/creatures/x/pty") in kt.reached

    changing = [r for r in served if r[0] not in ("GET", "HEAD", "OPTIONS")]
    unnamed = [r for r in changing if r not in kept and not _usual(r[1])]
    assert unnamed == [], "name these in USUAL, or keep them in reserved.py"
    used = {_usual(path) for _, path in changing}
    assert set(USUAL) - used == set()
