"""Unit tests for ``api/ext/owner_routes.py`` — owner RPC over HTTP and WS."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.ext.owner_routes import (
    OUTBOX_LIMIT,
    BoundedOutbox,
    OwnerSocketSession,
)
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.ui_owner import OwnerArgumentError
from kohakuterrarium.studio.identity import ui_extensions
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.testing.terrarium import _FakeAgent


class CounterPlugin(BasePlugin):
    name = "counter"

    def __init__(self):
        super().__init__()
        self.count = 0

    def ui_state(self):
        return {"count": self.count}

    def ui_call(self, action, args):
        if action == "add":
            self.count += int(args.get("n", 1))
            self.ui_emit("state", self.ui_state())
            return self.count
        if action == "explode":
            raise ValueError("an owner bug, not a bad argument")
        raise OwnerArgumentError(f"unknown action {action}")


def _creature(cid: str) -> Creature:
    agent = _FakeAgent(cid)
    agent.plugins = PluginManager()
    agent.plugins.register(CounterPlugin())
    return Creature(creature_id=cid, name=cid, agent=agent)


@pytest.fixture
def runtime(reset_service):
    engine = Terrarium()
    set_service(LocalTerrariumService(engine))
    with TestClient(create_app()) as client:
        yield client, client.portal.call(engine.add_creature, _creature("alice"))


def _ref(creature: Creature, owner: str = "plugin:counter", **extra) -> dict:
    return {
        "owner": owner,
        "session_id": creature.graph_id,
        "creature_id": creature.name,
        **extra,
    }


def test_what_an_owner_refuses_is_told_apart_from_its_faults(runtime):
    client, alice = runtime
    call = "/api/extensions/owner/call"
    bad = client.post(call, json=_ref(alice, action="nope"))
    assert bad.status_code == 400 and bad.json()["detail"]["error"] == "bad_request"
    bug = client.post(call, json=_ref(alice, action="explode"))
    assert bug.status_code == 500 and bug.json()["detail"]["error"] == "owner_failed"

    with client.websocket_connect("/ws/extensions/owner") as ws:
        ws.send_text("not json")
        assert ws.receive_json()["error"] == "bad_request"
        ws.send_json({"op": "dance", "id": "y"})
        assert ws.receive_json()["error"] == "bad_request"

    alice.agent.plugins.disable("counter")
    off = client.post("/api/extensions/owner/state", json=_ref(alice))
    assert off.json()["detail"]["error"] == "owner_not_loaded"


def test_a_plugin_is_seen_and_used_by_the_account_of_its_creature_only(l4_users):
    app, client_a, client_b, user_a, _user_b = l4_users
    engine_a = app.state.scopes.get_or_create(user_a).engine
    alice = client_a.portal.call(engine_a.add_creature, _creature("alice"))
    call, add = "/api/extensions/owner/call", _ref(alice, action="add", args={"n": 3})
    with client_a.websocket_connect("/ws/extensions/owner") as ws:
        ws.send_json({"op": "subscribe", "id": "s1", **_ref(alice)})
        assert ws.receive_json()["type"] == "subscribed"
        done = client_a.post(call, json=add).json()
        assert done == {"owner": "plugin:counter", "result": 3}
        assert ws.receive_json() == {
            "type": "event",
            "id": "s1",
            "event": "state",
            "data": {"count": 3},
        }
        ws.send_json({"op": "unsubscribe", "id": "s1"})
        client_a.post(call, json=add)
        ws.send_json({"op": "ping"})
        assert ws.receive_json() == {"type": "pong"}

    resp = client_b.post("/api/extensions/owner/state", json=_ref(alice))
    assert (
        resp.status_code == 404 and resp.json()["detail"]["error"] == "owner_not_loaded"
    )
    assert client_b.post(call, json=add).status_code == 404
    with client_b.websocket_connect("/ws/extensions/owner") as ws:
        ws.send_json({"op": "subscribe", "id": "x", **_ref(alice)})
        assert ws.receive_json()["error"] == "owner_not_loaded"

    with TestClient(app) as anonymous:
        assert (
            anonymous.post("/api/extensions/owner/state", json=_ref(alice)).status_code
            == 401
        )
        with pytest.raises(WebSocketDenialResponse) as info:
            with anonymous.websocket_connect("/ws/extensions/owner") as ws:
                ws.receive_json()
        assert info.value.status_code == 401


def test_the_routes_of_a_package_reach_the_engine_of_their_caller(ui_package, l4_users):
    app, client_a, client_b, user_a, _b = l4_users
    ui_package("alpha")
    engine_a = app.state.scopes.get_or_create(user_a).engine
    client_a.portal.call(engine_a.add_creature, _creature("alice"))
    hello = [c.get("/api/ext/alpha/hello") for c in (client_a, client_b)]
    assert [answer.json()["creatures"] for answer in hello] == [1, 0]


def test_multi_user_refuses_context_blind_package_owners(ui_package, l4_users):
    app, client_a, client_b, _a, _b = l4_users
    ui_package("blind")
    assert (
        client_a.put("/api/extensions/ui/blind", json={"enabled": True}).status_code
        == 200
    )
    for path, body in (("state", {}), ("call", {"action": "bind"})):
        resp = client_a.post(
            f"/api/extensions/owner/{path}", json={"owner": "package:blind", **body}
        )
        assert resp.status_code == 403
        assert resp.json()["detail"]["error"] == "owner_not_multi_user"
    with client_b.websocket_connect("/ws/extensions/owner") as ws:
        ws.send_json({"op": "subscribe", "id": "s", "owner": "package:blind"})
        assert ws.receive_json()["error"] == "owner_not_multi_user"


def test_multi_user_pushes_reach_only_their_target_user(ui_package, l4_users):
    app, client_a, client_b, user_a, user_b = l4_users
    ui_package("aware", ui={"handler": "{module}:UserHandler"})
    assert (
        client_a.put("/api/extensions/ui/aware", json={"enabled": True}).status_code
        == 200
    )
    ref = {"owner": "package:aware"}
    assert client_a.post("/api/extensions/owner/state", json=ref).json()["state"] == {
        "user": user_a
    }
    with (
        client_a.websocket_connect("/ws/extensions/owner") as ws_a,
        client_b.websocket_connect("/ws/extensions/owner") as ws_b,
    ):
        for ws in (ws_a, ws_b):
            ws.send_json({"op": "subscribe", "id": "s", **ref})
            assert ws.receive_json()["type"] == "subscribed"
        # An untargeted push is never delivered under multi-user mode.
        client_a.post("/api/extensions/owner/call", json={**ref, "action": "broadcast"})
        client_b.post("/api/extensions/owner/call", json={**ref, "action": "ping_me"})
        assert ws_b.receive_json()["data"] == {"for": user_b}
        client_a.post("/api/extensions/owner/call", json={**ref, "action": "ping_me"})
        assert ws_a.receive_json()["data"] == {"for": user_a}
        for ws in (ws_a, ws_b):
            ws.send_json({"op": "ping"})
            assert ws.receive_json() == {"type": "pong"}


def test_runtime_owners_of_a_disabled_package_are_unavailable(ui_package, l4_users):
    app, client_a, _client_b, user_a, _b = l4_users
    ui_package("alpha")  # declares plugin "counter" and owns a panel for it
    engine_a = app.state.scopes.get_or_create(user_a).engine
    alice = client_a.portal.call(engine_a.add_creature, _creature("alice"))
    ui_extensions.set_enabled("alpha", False)
    for path, body in (("state", {}), ("call", {"action": "add"})):
        resp = client_a.post(
            f"/api/extensions/owner/{path}", json={**_ref(alice), **body}
        )
        assert (
            resp.status_code == 404
            and resp.json()["detail"]["error"] == "owner_disabled"
        )
    with client_a.websocket_connect("/ws/extensions/owner") as ws:
        ws.send_json({"op": "subscribe", "id": "s", **_ref(alice)})
        assert ws.receive_json()["error"] == "owner_disabled"
    assert (
        client_a.put("/api/extensions/ui/alpha", json={"enabled": True}).status_code
        == 200
    )
    assert (
        client_a.post("/api/extensions/owner/state", json=_ref(alice)).status_code
        == 200
    )


def test_outbox_is_bounded_and_drops_the_oldest():
    box = BoundedOutbox(limit=3)
    for i in range(10):
        box.put({"n": i})
    assert len(box) == 3 and box.dropped == 7

    async def drain():
        return [await box.get() for _ in range(4)]

    frames = asyncio.run(drain())
    assert frames[0] == {"type": "overflow", "dropped": 7}
    assert [f["n"] for f in frames[1:]] == [7, 8, 9]
    assert box.dropped == 0
    assert OUTBOX_LIMIT >= 64


async def test_session_ends_when_its_sender_dies():
    class DeadSocket:
        def __init__(self):
            self.inbox = asyncio.Queue()
            self.inbox.put_nowait('{"op": "ping"}')

        async def receive_text(self):
            return await self.inbox.get()

        async def send_text(self, _text):
            raise RuntimeError("peer vanished")

    session = OwnerSocketSession(
        DeadSocket(), service=None, auth_config=AuthConfig(), user=None
    )
    await asyncio.wait_for(session.run(), timeout=10)
    assert session.subscriptions == {}


@pytest.mark.parametrize(
    "auth, headers, multi_user, is_admin",
    [
        ({}, {}, False, True),
        ({"multi_user": "optional"}, {}, True, False),
        ({"admin_token": "ADMIN"}, {}, False, False),
        ({"admin_token": "ADMIN"}, {"X-Admin-Token": "ADMIN"}, False, True),
    ],
)
def test_an_owner_knows_whether_an_administrator_asks(
    ui_package, reset_service, auth, headers, multi_user, is_admin
):
    ui_package("who", ui={"handler": "{module}:WhoHandler"})
    app = create_app()
    app.state.auth_config = AuthConfig(**auth)
    who = {"multi_user": multi_user, "is_admin": is_admin, "user": None}
    with TestClient(app, headers=headers) as client:
        for path, body in (("state", {}), ("call", {"action": "x"})):
            body["owner"] = "package:who"
            answer = client.post(f"/api/extensions/owner/{path}", json=body).json()
            assert answer["state" if path == "state" else "result"] == who


def test_forbidden_owner_errors_are_403_and_not_failures(
    ui_package, reset_service, caplog
):
    ui_package("guard", ui={"handler": "{module}:GuardHandler"})
    ref = {"owner": "package:guard"}
    with TestClient(create_app()) as client:
        for path, body in (("state", {}), ("call", {"action": "x"})):
            resp = client.post(f"/api/extensions/owner/{path}", json={**ref, **body})
            assert resp.status_code == 403
            assert resp.json()["detail"] == {
                "error": "owner_forbidden",
                "message": "members only",
            }
        with client.websocket_connect("/ws/extensions/owner") as ws:
            ws.send_json({"op": "subscribe", "id": "g", **ref})
            frame = ws.receive_json()
            assert frame["type"] == "error" and frame["error"] == "owner_forbidden"
    assert "UI owner failed" not in caplog.text
