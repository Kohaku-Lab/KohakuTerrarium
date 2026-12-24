"""Unit tests for :mod:`kohakuterrarium.api.routes.sessions_v2.topology`."""

import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.terrarium.service.dto import SentToChannel
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.api.routes.sessions_v2 import topology as topology_mod
from kohakuterrarium.terrarium.creature.ops import wire_creature_on_engine
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


class _FakeService:
    """A service whose ``get_graph`` reports the session as present.

    ``list_session_channels`` / ``get_session_channel`` / ``merge_sessions``
    make an explicit ``get_graph`` resolution — a test that wants the
    "session missing" branch passes ``graph=None``; a test that needs
    distinct per-id graphs (merge) passes a ``graphs`` map.
    ``connect`` returns ``connect_result`` for the merge path.
    """

    def __init__(
        self, *, graph=object(), graphs=None, connect_result=None, creatures=None
    ):
        self._graph = graph
        self._graphs = graphs
        self._connect_result = connect_result
        self._creatures = creatures
        self.connect_calls: list[tuple[str, str]] = []

    async def get_graph(self, gid):
        if self._graphs is not None:
            return self._graphs.get(gid)
        return self._graph

    async def connect(self, sender_id, receiver_id, *, channel=None, into=None):
        self.connect_calls.append((sender_id, receiver_id))
        return self._connect_result

    async def list_creatures(self):
        from kohakuterrarium.terrarium.service.dto import CreatureInfo

        if self._creatures is not None:
            return tuple(self._creatures)
        return (
            CreatureInfo("a", "a", "g1", False, False, None, [], []),
            CreatureInfo("b", "b", "g1", False, False, None, [], []),
        )


class _FakeGraph:
    def __init__(self, gid, creatures=()):
        self.graph_id = gid
        self.creature_ids = set(creatures)


class _FakeEngine:
    def __init__(self, graphs=None):
        self._graphs = graphs or []

    def list_graphs(self):
        return list(self._graphs)

    def get_graph(self, gid):
        for g in self._graphs:
            if g.graph_id == gid:
                return g
        raise KeyError(gid)


def _app(engine=None, service=None):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: service or _FakeService()
    app.include_router(topology_mod.router, prefix="/topology")
    return app


# ── list_session_channels ──────────────────────────────────────


class TestRenameChannel:
    async def test_local_rename_contract(self, monkeypatch):
        engine = await (
            TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .with_connection("alice", "bob", channel="chat")
            .build()
        )
        try:
            gid = engine.get_creature("alice").graph_id
            service = LocalTerrariumService(engine)
            await engine.add_channel(gid, "private", direct=True)
            client = TestClient(_app(engine, service))
            url = f"/topology/{gid}/channels/chat/rename"
            for invalid in ("", "   ", "a:b", "x" * 65):
                assert client.post(url, json={"name": invalid}).status_code == 400
            for name in ("private", "bob"):
                response = client.post(url, json={"name": name})
                assert response.status_code == 409
                assert response.json()["code"] == "name_taken"
                assert "detail" in response.json()
            assert client.post(url, json={"name": "chat"}).json() == {"name": "chat"}
            response = client.post(url, json={"name": " news "})
            assert response.status_code == 200
            assert response.json() == {"name": "news"}
            assert engine.get_creature("bob").listen_channels == ["news"]
            failures = TestClient(_app(engine, service), raise_server_exceptions=False)
            news_url = f"/topology/{gid}/channels/news/rename"
            original_rename = service.rename_channel
            for failure in (KeyError("internal key"), ValueError("checkpoint failed")):

                async def fail(*args):
                    if isinstance(failure, ValueError):
                        await original_rename(*args)
                    raise failure

                monkeypatch.setattr(service, "rename_channel", fail)
                assert (
                    failures.post(news_url, json={"name": "other"}).status_code == 500
                )
                if isinstance(failure, ValueError):
                    assert "other" in engine.get_graph(gid).channels
                    await original_rename(gid, "other", "news")
            monkeypatch.setattr(service, "rename_channel", original_rename)
            assert client.post(url, json={"name": "other"}).status_code == 404
            direct = client.post(
                f"/topology/{gid}/channels/private/rename", json={"name": "other"}
            )
            assert direct.status_code == 409
            assert direct.json()["code"] == "direct_channel_unsupported"
            assert (
                client.post(
                    "/topology/missing/channels/chat/rename", json={"name": "x"}
                ).status_code
                == 404
            )
        finally:
            await engine.shutdown()


class TestUpdateChannel:
    async def test_only_the_given_fields_change(self):
        engine = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            gid = engine.get_creature("alice").graph_id
            await engine.add_channel(gid, "work", "old", creator="alice")
            client = TestClient(_app(engine, LocalTerrariumService(engine)))
            url = f"/topology/{gid}/channels"
            closed = client.patch(f"{url}/work", json={"closed": True})
            assert closed.status_code == 200
            assert closed.json() == {
                "name": "work",
                "type": "broadcast",
                "description": "old",
                "scope": "shared",
                "direct": False,
                "creator": "alice",
                "closed": True,
                "attendance": [],
            }
            client.patch(f"{url}/work", json={"description": "new"})
            listed = {c["name"]: c for c in client.get(url).json()}
            assert listed["work"]["description"] == "new"
            assert listed["work"]["closed"] is True
            wire_creature_on_engine(
                engine, gid, "alice", "work", "listen", enabled=True
            )
            lines = client.get(f"{url}/work").json()["attendance"]
            assert [(line["name"], line["joined"]) for line in lines] == [
                ("alice", True)
            ]
            assert client.patch(f"{url}/none", json={}).status_code == 404
            missing = client.patch("/topology/none/channels/work", json={})
            assert missing.status_code == 404
        finally:
            await engine.shutdown()


class TestListChannels:
    def test_success(self, monkeypatch):
        # ``list_channels`` is now async + service-routed.
        async def fake_list(svc, sid):
            return [{"name": "ch"}]

        monkeypatch.setattr(topology_mod.topology_lib, "list_channels", fake_list)
        client = TestClient(_app())
        resp = client.get("/topology/g1/channels")
        assert resp.status_code == 200
        assert resp.json() == [{"name": "ch"}]

    def test_missing(self, monkeypatch):
        async def boom(svc, sid):
            raise KeyError("no")

        monkeypatch.setattr(topology_mod.topology_lib, "list_channels", boom)
        client = TestClient(_app())
        resp = client.get("/topology/ghost/channels")
        assert resp.status_code == 404

    def test_unknown_session_404(self):
        # ``list_channels`` itself returns ``()`` for any unknown id
        # (can't tell "no channels" from "no session"), so the route
        # makes the existence check explicit via ``get_graph``.
        client = TestClient(_app(service=_FakeService(graph=None)))
        resp = client.get("/topology/ghost/channels")
        assert resp.status_code == 404


# ── add_session_channel ────────────────────────────────────────


class TestAddChannel:
    def test_success(self, monkeypatch):
        async def fake_add(svc, sid, name, **kw):
            return {"name": name}

        monkeypatch.setattr(topology_mod.topology_lib, "add_channel", fake_add)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/channels", json={"name": "ch", "description": "d"}
        )
        assert resp.status_code == 200
        assert resp.json()["channel"]["name"] == "ch"

    def test_validation_error(self, monkeypatch):
        async def boom(*a, **kw):
            raise ValueError("duplicate")

        monkeypatch.setattr(topology_mod.topology_lib, "add_channel", boom)
        client = TestClient(_app())
        resp = client.post("/topology/g1/channels", json={"name": "ch"})
        assert resp.status_code == 400


# ── get / send channel ─────────────────────────────────────────


class TestGetChannel:
    def test_success(self, monkeypatch):
        async def fake_info(svc, sid, ch):
            return {"name": ch, "listeners": ["alice"]}

        monkeypatch.setattr(topology_mod.topology_lib, "channel_info", fake_info)
        client = TestClient(_app())
        resp = client.get("/topology/g1/channels/ch1")
        assert resp.status_code == 200
        # Route returns the channel_info payload verbatim.
        assert resp.json() == {"name": "ch1", "listeners": ["alice"]}

    def test_session_missing(self, monkeypatch):
        async def boom(svc, sid, ch):
            raise KeyError("no")

        monkeypatch.setattr(topology_mod.topology_lib, "channel_info", boom)
        client = TestClient(_app())
        resp = client.get("/topology/ghost/channels/ch1")
        assert resp.status_code == 404

    def test_channel_missing(self, monkeypatch):
        async def fake_none(svc, sid, ch):
            return None

        monkeypatch.setattr(topology_mod.topology_lib, "channel_info", fake_none)
        client = TestClient(_app())
        resp = client.get("/topology/g1/channels/ghost")
        assert resp.status_code == 404

    def test_unknown_session_404(self):
        # Explicit ``get_graph`` existence check — unknown session 404s
        # before ``channel_info`` is consulted.
        client = TestClient(_app(service=_FakeService(graph=None)))
        resp = client.get("/topology/ghost/channels/ch1")
        assert resp.status_code == 404


class TestRemoveChannel:
    def test_success_returns_delta(self, monkeypatch):
        captured = {}

        async def fake_remove(svc, sid, name):
            captured.update(sid=sid, name=name)
            return {"removed": name, "delta": {"kind": "split"}}

        monkeypatch.setattr(topology_mod.topology_lib, "remove_channel", fake_remove)
        client = TestClient(_app())
        resp = client.delete("/topology/g1/channels/tasks")
        assert resp.status_code == 200
        assert resp.json() == {"removed": "tasks", "delta": {"kind": "split"}}
        assert captured == {"sid": "g1", "name": "tasks"}

    def test_unknown_channel_404(self, monkeypatch):
        async def boom(svc, sid, name):
            raise KeyError(f"channel {name!r} not in graph")

        monkeypatch.setattr(topology_mod.topology_lib, "remove_channel", boom)
        client = TestClient(_app())
        resp = client.delete("/topology/g1/channels/ghost")
        assert resp.status_code == 404

    def test_unknown_session_404_before_removal(self, monkeypatch):
        called = False

        async def fake_remove(*args):
            nonlocal called
            called = True

        monkeypatch.setattr(topology_mod.topology_lib, "remove_channel", fake_remove)
        client = TestClient(_app(service=_FakeService(graph=None)))
        resp = client.delete("/topology/ghost/channels/tasks")
        assert resp.status_code == 404
        assert called is False


class TestSendChannel:
    def test_success(self, monkeypatch):
        answered = []

        async def fake_send(eng, sid, ch, content, sender, *, reply_to):
            answered.append(reply_to)
            return SentToChannel("msg-1", held_for=("w2",))

        monkeypatch.setattr(topology_mod.topology_lib, "send_to_channel", fake_send)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/channels/ch/send",
            json={"content": "hi", "sender": "alice", "reply_to": "msg-0"},
        )
        assert answered == ["msg-0"]
        assert resp.status_code == 200
        assert resp.json() == {
            "message_id": "msg-1",
            "status": "sent",
            "held_for": ["w2"],
        }

    def test_multipart_content_reaches_channel_as_plain_dicts(self, monkeypatch):
        received = {}

        async def fake_send(eng, sid, ch, content, sender, *, reply_to):
            received["content"] = content
            return SentToChannel("msg-2")

        monkeypatch.setattr(topology_mod.topology_lib, "send_to_channel", fake_send)
        client = TestClient(_app())
        parts = [
            {"type": "text", "text": "look at this"},
            {
                "type": "image_url",
                "image_url": {"url": "data:image/png;base64,AAAA", "detail": "low"},
            },
        ]
        resp = client.post(
            "/topology/g1/channels/ch/send",
            json={"content": parts, "sender": "human"},
        )

        assert resp.status_code == 200
        assert all(type(part) is dict for part in received["content"])
        assert received["content"][0] == {"type": "text", "text": "look at this"}
        assert received["content"][1]["image_url"]["url"].startswith("data:")
        json.dumps(received["content"])

    def test_value_error(self, monkeypatch):
        async def boom(eng, sid, ch, content, sender, *, reply_to):
            raise ValueError("bad payload")

        monkeypatch.setattr(topology_mod.topology_lib, "send_to_channel", boom)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/channels/ch/send",
            json={"content": "hi"},
        )
        assert resp.status_code == 400


# ── merge_sessions ─────────────────────────────────────────────


class TestMergeSessions:
    # ``merge_sessions`` is now service-routed: it resolves both session
    # ids via ``service.get_graph`` (works for host-local AND
    # worker-hosted graphs) and bridges via ``service.connect``.

    def test_missing_ids(self):
        client = TestClient(_app())
        # The route is /{a_session_id}/merge/{b_session_id}; empty path
        # segments leave no route to match → FastAPI 404 (not a 400 from
        # the handler, which never runs).
        resp = client.post("/topology//merge/")
        assert resp.status_code == 404

    def test_same_session(self):
        client = TestClient(_app())
        resp = client.post("/topology/g1/merge/g1")
        assert resp.status_code == 200
        assert resp.json() == {"session_id": "g1", "merged": False}

    def test_first_missing(self):
        svc = _FakeService(graphs={"g1": _FakeGraph("g1", ["c"])})
        client = TestClient(_app(service=svc))
        resp = client.post("/topology/ghost/merge/g1")
        assert resp.status_code == 404

    def test_second_missing(self):
        svc = _FakeService(graphs={"g1": _FakeGraph("g1", ["c"])})
        client = TestClient(_app(service=svc))
        resp = client.post("/topology/g1/merge/ghost")
        assert resp.status_code == 404

    def test_empty_graph(self):
        svc = _FakeService(graphs={"g1": _FakeGraph("g1"), "g2": _FakeGraph("g2")})
        client = TestClient(_app(service=svc))
        resp = client.post("/topology/g1/merge/g2")
        assert resp.status_code == 400

    def test_success_bridges_via_service_connect(self):
        from kohakuterrarium.terrarium.events import ConnectionResult

        svc = _FakeService(
            graphs={
                "g1": _FakeGraph("g1", ["a"]),
                "g2": _FakeGraph("g2", ["b"]),
            },
            connect_result=ConnectionResult(channel="ch", graph_id="g1"),
        )
        client = TestClient(_app(service=svc))
        resp = client.post("/topology/g1/merge/g2")
        assert resp.status_code == 200
        assert resp.json() == {"session_id": "g1", "merged": True}
        # The bridge went through ``service.connect`` — the only path
        # that works cross-node (host-local graph merge is impossible
        # across separate worker processes).
        assert svc.connect_calls == [("a", "b")]

    def test_cross_node_merge_routes_through_service(self):
        # Both sessions live on workers.
        from kohakuterrarium.terrarium.events import ConnectionResult

        svc = _FakeService(
            graphs={
                "graph_w1": _FakeGraph("graph_w1", ["alice"]),
                "graph_w2": _FakeGraph("graph_w2", ["bob"]),
            },
            connect_result=ConnectionResult(
                channel="alice_to_bob", delta_kind="cross_node"
            ),
        )
        client = TestClient(_app(service=svc))
        resp = client.post("/topology/graph_w1/merge/graph_w2")
        assert (
            resp.status_code == 200
        ), f"cross-node merge 404'd instead of bridging: {resp.text}"
        assert resp.json()["merged"] is True
        assert svc.connect_calls == [("alice", "bob")]


# ── connect / disconnect ───────────────────────────────────────


class TestConnectDisconnect:
    def test_connect_success(self, monkeypatch):
        captured = {}

        async def fake_connect(svc, s, r, **kw):
            captured["sender"] = s
            captured["receiver"] = r
            return {"channel": "ch", "delta_kind": "nothing"}

        monkeypatch.setattr(topology_mod.topology_lib, "connect", fake_connect)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/connect", json={"sender": "a", "receiver": "b"}
        )
        assert resp.status_code == 200
        # Route forwards sender/receiver and returns the lib result verbatim.
        assert captured == {"sender": "a", "receiver": "b"}
        assert resp.json() == {"channel": "ch", "delta_kind": "nothing"}

    def test_connect_value_error(self, monkeypatch):
        async def boom(*a, **kw):
            raise ValueError("bad")

        monkeypatch.setattr(topology_mod.topology_lib, "connect", boom)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/connect", json={"sender": "a", "receiver": "b"}
        )
        assert resp.status_code == 400

    def test_disconnect_success(self, monkeypatch):
        captured = {}

        async def fake(svc, s, r, **kw):
            captured.update(sender=s, receiver=r)
            return {"channels": ["ch"]}

        monkeypatch.setattr(topology_mod.topology_lib, "disconnect", fake)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/disconnect",
            json={"sender": "a", "receiver": "b"},
        )
        assert resp.status_code == 200
        # Route returns the disconnect lib result verbatim.
        assert resp.json() == {"channels": ["ch"]}
        assert captured == {"sender": "a", "receiver": "b"}

    def test_disconnect_rejects_creature_outside_url_session(self, monkeypatch):
        from kohakuterrarium.terrarium.service.dto import CreatureInfo

        called = False

        async def fake(*args, **kwargs):
            nonlocal called
            called = True

        monkeypatch.setattr(topology_mod.topology_lib, "disconnect", fake)
        creatures = [
            CreatureInfo("a", "a", "g1", False, False, None, (), ()),
            CreatureInfo("foreign", "foreign", "g2", False, False, None, (), ()),
        ]
        client = TestClient(_app(service=_FakeService(creatures=creatures)))
        resp = client.post(
            "/topology/g1/disconnect",
            json={"sender": "a", "receiver": "foreign", "channel": "chat"},
        )
        assert resp.status_code == 404
        assert called is False

    def test_disconnect_value_error(self, monkeypatch):
        async def boom(svc, s, r, **kw):
            raise ValueError("no such channel")

        monkeypatch.setattr(topology_mod.topology_lib, "disconnect", boom)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/disconnect", json={"sender": "a", "receiver": "b"}
        )
        assert resp.status_code == 400

    def test_disconnect_key_error(self, monkeypatch):
        async def boom(svc, s, r, **kw):
            raise KeyError("creature gone")

        monkeypatch.setattr(topology_mod.topology_lib, "disconnect", boom)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/disconnect", json={"sender": "a", "receiver": "b"}
        )
        assert resp.status_code == 400


# ── wire / unwire ──────────────────────────────────────────────


class TestWireRoutes:
    def test_wire_success(self, monkeypatch):
        captured = {}

        async def fake_wire(svc, sid, cid, ch, direction, *, enabled):
            captured["creature_id"] = cid
            return None

        monkeypatch.setattr(topology_mod.topology_lib, "wire_creature", fake_wire)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/creatures/a/wire",
            json={"channel": "ch", "direction": "listen"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "wired"}
        assert captured == {"creature_id": "a"}

    def test_wire_rejects_creature_outside_url_session(self, monkeypatch):
        from kohakuterrarium.terrarium.service.dto import CreatureInfo

        called = False

        async def fake_wire(*args, **kwargs):
            nonlocal called
            called = True

        monkeypatch.setattr(topology_mod.topology_lib, "wire_creature", fake_wire)
        creatures = [
            CreatureInfo("foreign", "foreign", "g2", False, False, None, (), ())
        ]
        client = TestClient(_app(service=_FakeService(creatures=creatures)))
        resp = client.post(
            "/topology/g1/creatures/foreign/wire",
            json={"channel": "ch", "direction": "listen"},
        )
        assert resp.status_code == 404
        assert called is False

    def test_wire_value_error(self, monkeypatch):
        async def boom(*a, **kw):
            raise ValueError("bad")

        monkeypatch.setattr(topology_mod.topology_lib, "wire_creature", boom)
        client = TestClient(_app())
        resp = client.post(
            "/topology/g1/creatures/a/wire",
            json={"channel": "ch", "direction": "listen"},
        )
        assert resp.status_code == 400

    def test_unwire_success(self, monkeypatch):
        async def fake(svc, sid, cid, ch, direction, *, enabled):
            return None

        monkeypatch.setattr(topology_mod.topology_lib, "wire_creature", fake)
        client = TestClient(_app())
        resp = client.request(
            "DELETE",
            "/topology/g1/creatures/a/wire",
            json={"channel": "ch", "direction": "send"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "unwired"}

    def test_unwire_value_error(self, monkeypatch):
        async def boom(*a, **kw):
            raise ValueError("not wired")

        monkeypatch.setattr(topology_mod.topology_lib, "wire_creature", boom)
        client = TestClient(_app())
        resp = client.request(
            "DELETE",
            "/topology/g1/creatures/a/wire",
            json={"channel": "ch", "direction": "send"},
        )
        assert resp.status_code == 400

    def test_unwire_key_error(self, monkeypatch):
        async def boom(*a, **kw):
            raise KeyError("creature gone")

        monkeypatch.setattr(topology_mod.topology_lib, "wire_creature", boom)
        client = TestClient(_app())
        resp = client.request(
            "DELETE",
            "/topology/g1/creatures/a/wire",
            json={"channel": "ch", "direction": "send"},
        )
        assert resp.status_code == 400
