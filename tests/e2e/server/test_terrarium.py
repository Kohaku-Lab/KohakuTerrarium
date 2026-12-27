"""E2E journey — the HTTP+WS terrarium usage path.

One fat journey: drive the real :func:`create_app` FastAPI app through
``fastapi.testclient.TestClient`` over both HTTP and WebSocket, the
exact way the Vue frontend's ``terrariumAPI`` / ``runtimeGraphAPI`` /
the ``/ws/runtime/graph`` + ``/ws/sessions/.../chat`` streams drive a
multi-creature terrarium session.

The whole stack runs for real: ``create_app()``, a real
:class:`LocalTerrariumService` over a real :class:`Terrarium`
installed via :func:`api.deps.set_service`, the engine, the on-disk
session store, topology mutation, the runtime-graph WS pump, the IO
attach loop. The ONLY seam is the LLM — both ``create_llm_provider``
bind points (``bootstrap.llm`` and ``bootstrap.agent_init``) are
monkeypatched to a deterministic :class:`ScriptedLLM`.

The journey, in one method:

1. ``create_app()`` + ``TestClient`` over a real service; recipe
   written to disk; ``KT_SESSION_DIR`` redirected at ``tmp_path``.
2. POST a terrarium session from a recipe → GET it in the active
   session list with its two creatures.
3. Open ``/ws/runtime/graph`` → assert the ``subscribed`` + ``snapshot``
   frames reflect the recipe topology.
4. Declare a channel + send a message on it → assert delivery on the
   runtime-graph WS channel-message frame and the channel read.
5. Hot-plug a third creature into the session → assert it joins the
   graph.
6. Chat with a creature over the WS chat endpoint.
7. Hit the topology endpoints — graph snapshot, creature list,
   connect/disconnect, wire/unwire.
8. Remove the hot-plugged creature → assert the topology shrinks back.
9. Stop the session → assert it leaves the active list.
"""

from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.core.agent import model as _agent_model
from kohakuterrarium.session.readonly.reader import SessionReader
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

pytestmark = pytest.mark.timeout(30)

# Deterministic assistant replies. ScriptedLLM hands out the next
# unused entry per LLM call; one plain creature turn = one call.
_REPLY_ONE = "Hello from the scripted terrarium creature."
_REPLY_TWO = "Second scripted terrarium reply."

# A two-creature recipe with one declared shared channel. The creature
# entries are full inline agent configs (the shape
# ``load_terrarium_config`` builds and ``build_agent_config`` resolves);
# no ``base_config`` indirection so the test owns every byte on disk.
_RECIPE_YAML = """\
terrarium:
  name: scripted-team
  channels:
    relay:
      type: broadcast
      description: shared relay channel
  creatures:
    - name: alice
      system_prompt: "You are alice, a deterministic e2e creature."
      tool_format: bracket
      input:
        type: none
      output:
        type: stdout
      channels:
        listen: [relay]
        can_send: [relay]
    - name: bob
      system_prompt: "You are bob, a deterministic e2e creature."
      tool_format: bracket
      input:
        type: none
      output:
        type: stdout
      channels:
        listen: [relay]
"""

# A standalone creature config directory — the hot-plug source. The
# add-creature route wraps the path as a ``base_config`` reference, so
# this must be a resolvable on-disk agent config.
_CREATURE_CONFIG = """\
name: carol
system_prompt: "You are carol, a deterministic hot-plugged creature."
tool_format: bracket
input:
  type: none
output:
  type: stdout
"""


# ── fixtures ──────────────────────────────────────────────────────────


@pytest.fixture
def scripted_llm(monkeypatch: pytest.MonkeyPatch) -> ScriptedLLM:
    """Share deterministic replies across startup and model switching."""
    llm = ScriptedLLM([_REPLY_ONE, _REPLY_TWO, _REPLY_TWO, _REPLY_TWO])

    def _fake_create(config, selector=None):
        return llm

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_model, "create_llm_from_profile_name", lambda name: llm)
    return llm


@pytest.fixture
def recipe_dir(tmp_path: Path) -> Path:
    """Write the multi-creature terrarium recipe to disk."""
    rdir = tmp_path / "team"
    rdir.mkdir()
    (rdir / "terrarium.yaml").write_text(_RECIPE_YAML, encoding="utf-8")
    return rdir


@pytest.fixture
def creature_dir(tmp_path: Path) -> Path:
    """Write the standalone creature config used by the hot-plug step."""
    cdir = tmp_path / "carol"
    cdir.mkdir()
    (cdir / "config.yaml").write_text(_CREATURE_CONFIG, encoding="utf-8")
    return cdir


# A second two-creature recipe with DISTINCT creature names — the engine
# creature namespace is process-wide, so the cross-session merge step
# needs a recipe whose creatures don't collide with ``alice`` / ``bob``.
_RECIPE_TWO_YAML = """\
terrarium:
  name: scripted-team-two
  channels:
    relay2:
      type: broadcast
      description: second shared relay channel
  creatures:
    - name: dave
      system_prompt: "You are dave, a deterministic e2e creature."
      tool_format: bracket
      input:
        type: none
      output:
        type: stdout
      channels:
        listen: [relay2]
        can_send: [relay2]
    - name: erin
      system_prompt: "You are erin, a deterministic e2e creature."
      tool_format: bracket
      input:
        type: none
      output:
        type: stdout
      channels:
        listen: [relay2]
"""


@pytest.fixture
def recipe_two_dir(tmp_path: Path) -> Path:
    """Write the second (distinct-names) terrarium recipe to disk."""
    rdir = tmp_path / "team_two"
    rdir.mkdir()
    (rdir / "terrarium.yaml").write_text(_RECIPE_TWO_YAML, encoding="utf-8")
    return rdir


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    scripted_llm: ScriptedLLM,
) -> Iterator[TestClient]:
    """A TestClient over a real ``create_app()`` with a real service.

    ``KT_SESSION_DIR`` is redirected at ``tmp_path`` so the engine's
    session-store writes and the studio-tier persistence reads share
    the same isolated directory.
    """
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))

    # Drive-enabled so the journey can exercise the web Drive record surface
    # (design §12.3). Injection is additive — existing creature panels/tools are
    # unaffected — and the generic registration is all the record lifecycle needs.
    from kohakuterrarium.terrarium.drive.config import (
        DriveRuntimeConfig,
        default_registrations,
    )

    engine = Terrarium(
        session_dir=str(session_dir),
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    )
    service = LocalTerrariumService(engine)
    set_service(service)

    app = create_app()
    # ``with TestClient`` runs the lifespan: startup attaches the
    # runtime-graph prompt, shutdown drives ``engine.shutdown()``.
    with TestClient(app) as test_client:
        yield test_client

    set_service(None)


def _stream_turn(ws, message: str, target: str | None = None) -> str:
    """Send one user input over an attached IO WebSocket and collect
    the streamed assistant text up to the post-turn ``idle`` frame."""
    frame: dict = {"type": "input", "content": message}
    if target is not None:
        frame["target"] = target
    ws.send_json(frame)
    chunks: list[str] = []
    while True:
        msg = ws.receive_json()
        if msg.get("type") == "text":
            chunks.append(msg["content"])
        elif msg.get("type") == "idle":
            break
        elif msg.get("type") == "error":
            raise AssertionError(f"WS chat error frame: {msg!r}")
    return "".join(chunks)


def _drain_until(ws, predicate, *, limit: int = 60) -> dict:
    """Pull runtime-graph WS frames until ``predicate(frame)`` is true.

    The runtime-graph stream interleaves topology + channel-message
    frames; a test waiting for one specific frame must skip the others
    rather than assert on frame ordering.
    """
    for _ in range(limit):
        frame = ws.receive_json()
        if predicate(frame):
            return frame
    raise AssertionError("expected runtime-graph WS frame never arrived")


# ── the journey ───────────────────────────────────────────────────────


class TestApiTerrariumJourney:
    """One fat journey over the real HTTP + WS terrarium API surface."""

    def test_stopping_the_server_closes_the_terrarium_session_file(
        self,
        scripted_llm: ScriptedLLM,
        recipe_dir: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        session_dir = tmp_path / "sessions"
        session_dir.mkdir()
        monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))
        set_service(LocalTerrariumService(Terrarium(session_dir=str(session_dir))))
        try:
            with TestClient(create_app()) as client:
                resp = client.post(
                    "/api/sessions/active/terrariums",
                    json={"config_path": str(recipe_dir)},
                )
                assert resp.status_code == 200
                session_id = resp.json()["terrarium_id"]
        finally:
            set_service(None)

        # The server has stopped: the file is closed cleanly, its writer lock is
        # free, and the session is marked as paused and still open.
        with closing(
            SessionStore(session_dir / f"{session_id}.kohakutr", writer_lock=True)
        ) as store:
            meta = store.load_meta()
            assert meta["status"] == "paused"
            assert bool(meta["conversation_open"]) is True

    def test_terrarium_session_full_journey(
        self,
        client: TestClient,
        recipe_dir: Path,
        recipe_two_dir: Path,
        creature_dir: Path,
        scripted_llm: ScriptedLLM,
        tmp_path: Path,
    ) -> None:
        # 1. POST create a terrarium session from the recipe
        #    (frontend: terrariumAPI.create).
        resp = client.post(
            "/api/sessions/active/terrariums",
            json={"config_path": str(recipe_dir)},
        )
        assert resp.status_code == 200
        created = resp.json()
        assert created["status"] == "running"
        session_id = created["terrarium_id"]
        assert session_id

        # 2. GET it in the canonical active-session list with its two
        #    recipe creatures.
        resp = client.get("/api/sessions/active")
        assert resp.status_code == 200
        active = resp.json()
        assert [s["session_id"] for s in active] == [session_id]

        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert resp.status_code == 200
        assert {c["name"] for c in resp.json()} == {"alice", "bob"}

        # 3. Declare a NEW shared channel BEFORE the runtime-graph WS
        #    connects, so the WS's initial ``sync_channel_observers``
        #    pass registers a send-observer on it — a channel created
        #    after connect races the engine-event pump.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/channels",
            json={"name": "ops", "description": "operations channel"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "created"

        # Open the runtime-graph WS — the ``subscribed`` then
        # ``snapshot`` frames reflect the recipe topology + the new
        # ``ops`` channel.
        with client.websocket_connect("/ws/runtime/graph") as graph_ws:
            subscribed = graph_ws.receive_json()
            assert subscribed["type"] == "subscribed"
            snap_frame = graph_ws.receive_json()
            assert snap_frame["type"] == "snapshot"
            graphs = {g["graph_id"]: g for g in snap_frame["snapshot"]["graphs"]}
            assert session_id in graphs
            graph = graphs[session_id]
            assert {c["name"] for c in graph["creatures"]} == {"alice", "bob"}
            # Both the recipe-declared ``relay`` and the just-declared
            # ``ops`` channel are in the snapshot.
            assert {"relay", "ops"} <= {c["name"] for c in graph["channels"]}

            # 4. Send a message on the channel; the runtime-graph WS
            #    delivers a channel-message frame for it.
            resp = client.post(
                f"/api/sessions/topology/{session_id}/channels/ops/send",
                json={"content": "status: green", "sender": "human"},
            )
            assert resp.status_code == 200
            assert resp.json()["status"] == "sent"

            chan_frame = _drain_until(
                graph_ws,
                lambda f: f.get("type") == "channel_message"
                and f.get("channel") == "ops",
            )
            assert chan_frame["sender"] == "human"
            assert chan_frame["content"] == "status: green"
            assert chan_frame["graph_id"] == session_id

        # The channel + its message are observable on the channel read.
        resp = client.get(f"/api/sessions/topology/{session_id}/channels/ops")
        assert resp.status_code == 200
        assert resp.json()["name"] == "ops"

        resp = client.get(f"/api/sessions/topology/{session_id}/channels")
        assert resp.status_code == 200
        assert "ops" in {c["name"] for c in resp.json()}

        # 5. Hot-plug a third creature into the SAME session.
        resp = client.post(
            f"/api/sessions/active/{session_id}/creatures",
            json={"name": "carol", "config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        carol_id = resp.json()["creature_id"]
        assert resp.json()["status"] == "running"

        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert resp.status_code == 200
        assert {c["name"] for c in resp.json()} == {"alice", "bob", "carol"}

        # The runtime-graph HTTP snapshot reflects the hot-plug too.
        resp = client.get("/api/runtime/graph")
        assert resp.status_code == 200
        graphs = {g["graph_id"]: g for g in resp.json()["graphs"]}
        assert {c["name"] for c in graphs[session_id]["creatures"]} == {
            "alice",
            "bob",
            "carol",
        }

        models_before = {
            c["creature_id"]: c["llm_name"] for c in graphs[session_id]["creatures"]
        }
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{carol_id}/model",
            json={"model": "openai/gpt-5.4-nano"},
        )
        assert resp.status_code == 200, resp.text
        canonical_model = resp.json()["model"]
        assert canonical_model == "openai/gpt-5.4-nano"
        assert models_before[carol_id] != canonical_model
        resp = client.get("/api/runtime/graph")
        assert resp.status_code == 200
        switched_graph = next(
            g for g in resp.json()["graphs"] if g["graph_id"] == session_id
        )
        models_after = {
            c["creature_id"]: c["llm_name"] for c in switched_graph["creatures"]
        }
        assert models_after == {**models_before, carol_id: canonical_model}

        # A hot-plugged creature joins the graph with NO channel edges.
        # Wire carol to listen on the recipe's ``relay`` channel so it
        # shares a connected component with alice + bob. Even without
        # this wire, carol is a session member: an unrelated topology
        # change no longer splits it off.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/creatures/{carol_id}/wire",
            json={"channel": "relay", "direction": "listen"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "wired"}

        # 6. Chat with a creature over the WS chat endpoint. ``alice``'s
        #    creature_id equals its recipe name. A multi-creature graph
        #    with shared-channel history replays that history first, so
        #    drain up to the ``session_info`` activity frame.
        ws_url = f"/ws/sessions/{session_id}/creatures/alice/chat"
        with client.websocket_connect(ws_url) as chat_ws:
            info = _drain_until(
                chat_ws,
                lambda f: f.get("activity_type") == "session_info",
            )
            assert info["agent_name"] == "alice"
            reply = _stream_turn(chat_ws, "hello alice", target="alice")
        assert reply == _REPLY_ONE
        assert scripted_llm.call_count == 1

        # The turn is observable on the per-creature history endpoint.
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/alice/history",
            params={"stream": "snapshot", "limit": 400},
        )
        assert resp.status_code == 200
        messages = resp.json().get("messages", [])
        roles = {m.get("role") for m in messages}
        assert "user" in roles and "assistant" in roles
        joined = " ".join(
            m.get("content", "") if isinstance(m.get("content"), str) else ""
            for m in messages
        )
        assert "hello alice" in joined
        assert _REPLY_ONE in joined

        # 6b. Per-creature studio panels — every panel the frontend opens
        #     on a creature routes through these endpoints. Drive the
        #     full read surface plus the scratchpad write round-trip.
        # system prompt — exactly what the recipe declared for alice.
        resp = client.get(f"/api/sessions/{session_id}/creatures/alice/system-prompt")
        assert resp.status_code == 200
        assert "alice" in resp.json()["text"]
        # scratchpad — starts empty, PATCH sets a key, GET reads it back.
        resp = client.get(f"/api/sessions/{session_id}/creatures/alice/scratchpad")
        assert resp.status_code == 200
        assert resp.json() == {}
        resp = client.patch(
            f"/api/sessions/{session_id}/creatures/alice/scratchpad",
            json={"updates": {"task": "e2e-check"}},
        )
        assert resp.status_code == 200
        assert resp.json()["task"] == "e2e-check"
        resp = client.get(f"/api/sessions/{session_id}/creatures/alice/scratchpad")
        assert resp.json() == {"task": "e2e-check"}
        # a framework-reserved key is a 400.
        resp = client.patch(
            f"/api/sessions/{session_id}/creatures/alice/scratchpad",
            json={"updates": {"__reserved__": "x"}},
        )
        assert resp.status_code == 400
        # triggers — alice's recipe ``relay`` listen edge installed a
        # live ChannelTrigger.
        resp = client.get(f"/api/sessions/{session_id}/creatures/alice/triggers")
        assert resp.status_code == 200
        triggers = resp.json()
        assert any(t["trigger_type"] == "ChannelTrigger" for t in triggers)
        # env — pwd present, secrets redacted.
        resp = client.get(f"/api/sessions/{session_id}/creatures/alice/env")
        assert resp.status_code == 200
        env_body = resp.json()
        assert "pwd" in env_body
        assert not any("API_KEY" in k.upper() for k in env_body["env"])
        # working dir — GET then PUT round-trip.
        resp = client.get(f"/api/sessions/{session_id}/creatures/alice/working-dir")
        assert resp.status_code == 200
        assert resp.json()["pwd"]
        # plugins — every engine creature carries the built-in plugins.
        resp = client.get(f"/api/sessions/{session_id}/creatures/alice/plugins")
        assert resp.status_code == 200
        plugin_names = {p["name"] for p in resp.json()}
        assert "sandbox" in plugin_names and "budget" in plugin_names
        # toggle a real built-in plugin off then on.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/alice/plugins/budget/toggle",
            json={"enabled": False},
        )
        assert resp.status_code == 200
        assert resp.json() == {"plugin": "budget", "enabled": False}
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/alice/plugins/budget/toggle",
            json={"enabled": True},
        )
        assert resp.status_code == 200
        assert resp.json() == {"plugin": "budget", "enabled": True}
        # toggling a non-existent plugin is a 404.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/alice/plugins/ghost/toggle",
            json={"enabled": True},
        )
        assert resp.status_code == 404
        # modules — the unified plugin / native-tool / tool / sub-agent catalog; the
        # engine's channel tool is listed with its origin and state.
        resp = client.get(f"/api/sessions/{session_id}/creatures/alice/modules")
        assert resp.status_code == 200
        mods = resp.json()["modules"]
        kinds = {m["type"] for m in mods}
        assert kinds <= {"plugin", "native_tool", "tool", "subagent"}
        send = next(m for m in mods if m["name"] == "send_channel")
        assert (send["type"], send["enabled"]) == ("tool", True)
        assert send["origin"]["label"] == "builtin"
        assert any(m["name"] == "sandbox" for m in mods)
        # jobs — no tool/sub-agent jobs in flight after a plain turn.
        resp = client.get(f"/api/sessions/{session_id}/creatures/alice/jobs")
        assert resp.status_code == 200
        assert resp.json() == []
        # interrupt is idempotent — a no-op when nothing is processing.
        resp = client.post(f"/api/sessions/{session_id}/creatures/alice/interrupt")
        assert resp.status_code == 200
        assert resp.json() == {"status": "interrupted"}
        # command — a built-in slash command runs against the creature.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/alice/command",
            json={"command": "status", "args": ""},
        )
        assert resp.status_code == 200
        assert resp.json()["command"] == "status"
        assert resp.json()["success"] is True

        # 6c. Output-wiring endpoints (mounted at /api/sessions/wiring) —
        #     wire alice → bob as a direct round-output edge, list it,
        #     then unwire it by edge id.
        wire_base = f"/api/sessions/wiring/{session_id}/creatures/alice/outputs"
        resp = client.post(wire_base, json={"to": "bob", "with_content": True})
        assert resp.status_code == 200
        edge_id = resp.json()["edge_id"]
        assert edge_id and resp.json()["status"] == "wired"
        resp = client.get(wire_base)
        assert resp.status_code == 200
        assert any(e["to"] == "bob" for e in resp.json()["outputs"])
        resp = client.delete(f"{wire_base}/{edge_id}")
        assert resp.status_code == 200
        assert resp.json() == {"status": "unwired"}
        resp = client.get(wire_base)
        assert resp.json()["outputs"] == []

        # 7. Topology endpoints — connect, then verify the wiring, then
        #    disconnect, then wire/unwire a single creature edge.
        #
        #    alice and bob are kept together by the recipe's ``relay``
        #    channel, so connecting / disconnecting them over a SECOND
        #    channel (``ops``) exercises the wire delta without tripping
        #    the auto-split that fires when a disconnect strands a node.
        #
        # 7a. connect alice -> bob over the ``ops`` channel.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/connect",
            json={"sender": "alice", "receiver": "bob", "channel": "ops"},
        )
        assert resp.status_code == 200

        resp = client.get("/api/runtime/graph")
        assert resp.status_code == 200
        graphs = {g["graph_id"]: g for g in resp.json()["graphs"]}
        creatures = {c["name"]: c for c in graphs[session_id]["creatures"]}
        assert "ops" in creatures["alice"]["send_channels"]
        assert "ops" in creatures["bob"]["listen_channels"]

        # 7b. disconnect drops the alice -> bob link on ``ops``; the two
        #     stay in one graph (``relay`` still bridges them).
        resp = client.post(
            f"/api/sessions/topology/{session_id}/disconnect",
            json={"sender": "alice", "receiver": "bob", "channel": "ops"},
        )
        assert resp.status_code == 200

        resp = client.get("/api/runtime/graph")
        assert resp.status_code == 200
        graphs = {g["graph_id"]: g for g in resp.json()["graphs"]}
        creatures = {c["name"]: c for c in graphs[session_id]["creatures"]}
        assert "ops" not in creatures["alice"]["send_channels"]
        assert "ops" not in creatures["bob"]["listen_channels"]
        # All three creatures are still in the one session graph.
        assert {c["name"] for c in graphs[session_id]["creatures"]} == {
            "alice",
            "bob",
            "carol",
        }

        # 7c. wire a single creature edge: bob gets a send edge on ``ops``.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/creatures/bob/wire",
            json={"channel": "ops", "direction": "send"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "wired"}

        resp = client.get("/api/runtime/graph")
        graphs = {g["graph_id"]: g for g in resp.json()["graphs"]}
        creatures = {c["name"]: c for c in graphs[session_id]["creatures"]}
        assert "ops" in creatures["bob"]["send_channels"]

        # 7d. unwire it back off.
        resp = client.request(
            "DELETE",
            f"/api/sessions/topology/{session_id}/creatures/bob/wire",
            json={"channel": "ops", "direction": "send"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "unwired"}

        resp = client.get("/api/runtime/graph")
        graphs = {g["graph_id"]: g for g in resp.json()["graphs"]}
        creatures = {c["name"]: c for c in graphs[session_id]["creatures"]}
        assert "ops" not in creatures["bob"]["send_channels"]

        # 7d-bis. Unwiring carol's only link leaves every member in the
        #     session: they share a session member group.
        resp = client.request(
            "DELETE",
            f"/api/sessions/topology/{session_id}/creatures/{carol_id}/wire",
            json={"channel": "relay", "direction": "listen"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "unwired"}

        resp = client.get("/api/runtime/graph")
        graphs = {g["graph_id"]: g for g in resp.json()["graphs"]}
        names = {c["name"] for c in graphs[session_id]["creatures"]}
        assert {"alice", "bob", "carol"} == names

        # 7e. Topology error branches — every route's reject path.
        #     connect with a missing creature is rejected as 404 during
        #     session-scoped identity resolution; channel send on a missing channel
        #     is a 404; a missing session's channel list is a 404.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/connect",
            json={"sender": "alice", "receiver": "ghost", "channel": "ops"},
        )
        assert resp.status_code == 404
        resp = client.get(
            f"/api/sessions/topology/{session_id}/channels/no_such_channel"
        )
        assert resp.status_code == 404
        resp = client.post(
            f"/api/sessions/topology/{session_id}/channels/no_such_channel/send",
            json={"content": "x", "sender": "human"},
        )
        assert resp.status_code == 400
        resp = client.get("/api/sessions/topology/no_such_session/channels")
        assert resp.status_code == 404
        # declaring a duplicate channel is a 400.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/channels",
            json={"name": "ops", "description": "dup"},
        )
        assert resp.status_code == 400

        # 7f. The merge endpoint — merging a session with itself is a
        #     no-op; merging two unknown sessions is a 404. All three
        #     recipe creatures already share one graph (the session id),
        #     so a self-merge is the reachable observable case.
        resp = client.post(f"/api/sessions/topology/{session_id}/merge/{session_id}")
        assert resp.status_code == 200
        assert resp.json() == {"session_id": session_id, "merged": False}
        resp = client.post("/api/sessions/topology/ghost_a/merge/ghost_b")
        assert resp.status_code == 404

        # 7g. Observer WS — open the session channel-observer stream,
        #     send on a channel, and assert the message flows through.
        with client.websocket_connect(f"/ws/sessions/{session_id}/observer") as obs_ws:
            resp = client.post(
                f"/api/sessions/topology/{session_id}/channels/ops/send",
                json={"content": "observer-probe", "sender": "human"},
            )
            assert resp.status_code == 200
            obs_frame = _drain_until(
                obs_ws,
                lambda f: f.get("type") == "channel_message"
                and f.get("content") == "observer-probe",
            )
            assert obs_frame["channel"] == "ops"
            assert obs_frame["sender"] == "human"
        # Observing a non-existent session yields an explicit error frame.
        with client.websocket_connect(
            "/ws/sessions/no_such_session/observer"
        ) as bad_obs:
            err_frame = bad_obs.receive_json()
            assert err_frame["type"] == "error"
            assert "not found" in err_frame["content"]

        # 8. Closing a creature keeps its history and the peers alive.
        with client.websocket_connect(
            f"/ws/sessions/{session_id}/creatures/{carol_id}/chat"
        ) as chat_ws:
            _drain_until(chat_ws, lambda f: f.get("activity_type") == "session_info")
            assert (
                _stream_turn(chat_ws, "keep Carol's history", target="carol")
                == _REPLY_TWO
            )
            # A channel made while the chat is open: its first message arrives there.
            topology = f"/api/sessions/topology/{session_id}/channels"
            assert client.post(topology, json={"name": "late"}).status_code == 200
            resp = client.post(
                f"{topology}/late/send", json={"content": "hello", "sender": "human"}
            )
            assert resp.status_code == 200
            late = _drain_until(chat_ws, lambda f: f.get("channel") == "late")
            assert (late["type"], late["content"]) == ("channel_message", "hello")
        client.put(
            f"/api/sessions/{session_id}/creatures/{carol_id}/memory",
            json={"name": "project", "text": "old note"},
        ).raise_for_status()

        with SessionReader(tmp_path / "sessions" / f"{session_id}.kohakutr") as reader:
            carol_events = reader.events("carol")
        assert carol_events
        resp = client.delete(f"/api/sessions/active/{session_id}/creatures/{carol_id}")
        assert resp.status_code == 200
        assert resp.json() == {"status": "removed", "waiting": [], "copies": []}

        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert resp.status_code == 200
        assert {c["name"] for c in resp.json()} == {"alice", "bob"}
        assert all(c["running"] for c in resp.json())
        with SessionReader(tmp_path / "sessions" / f"{session_id}.kohakutr") as reader:
            assert reader.events("carol")[: len(carol_events)] == carol_events
            assert any(
                m.get("content") == "keep Carol's history"
                for m in reader.conversation("carol")
            )

        # 8b. Cross-session merge — create a SECOND terrarium session
        #     from the same recipe, then merge it into the first via the
        #     topology merge endpoint. The merge unions the two graphs
        #     (engine ``ensure_same_graph``): the survivor hosts every
        #     creature from both sessions and the absorbed session id
        #     stops being a standalone graph.
        resp = client.post(
            "/api/sessions/active/terrariums",
            json={"config_path": str(recipe_two_dir)},
        )
        assert resp.status_code == 200
        second_id = resp.json()["terrarium_id"]
        assert second_id != session_id
        # A valid creature from another graph must never be removed through
        # the wrong session URL (for example, a stale graph menu).
        second_creatures = client.get(
            f"/api/sessions/active/{second_id}/creatures"
        ).json()
        foreign_id = second_creatures[0]["creature_id"]
        assert (
            client.delete(
                f"/api/sessions/active/{session_id}/creatures/{foreign_id}"
            ).status_code
            == 404
        )
        assert (
            client.get(f"/api/sessions/active/{second_id}/creatures").json()
            == second_creatures
        )
        # Two distinct graphs are live in the runtime snapshot.
        resp = client.get("/api/runtime/graph")
        graph_ids = {g["graph_id"] for g in resp.json()["graphs"]}
        assert {session_id, second_id} <= graph_ids
        # Merge the second session into the first.
        resp = client.post(f"/api/sessions/topology/{session_id}/merge/{second_id}")
        assert resp.status_code == 200, resp.text
        merge_body = resp.json()
        assert merge_body["merged"] is True
        survivor = merge_body["session_id"]
        # The survivor graph now hosts all four creatures: alice + bob
        # from the first recipe, dave + erin from the second.
        resp = client.get("/api/runtime/graph")
        graphs = {g["graph_id"]: g for g in resp.json()["graphs"]}
        assert survivor in graphs
        assert {c["name"] for c in graphs[survivor]["creatures"]} == {
            "alice",
            "bob",
            "dave",
            "erin",
        }
        # The merged graph pools the channels from both recipes.
        merged_channels = {c["name"] for c in graphs[survivor]["channels"]}
        assert {"relay", "relay2"} <= merged_channels

        recreated = client.post(
            f"/api/sessions/active/{survivor}/creatures",
            json={"name": "carol", "config_path": str(creature_dir)},
        ).json()["creature_id"]
        assert recreated != carol_id
        for address in (recreated, "carol"):
            base = f"/api/sessions/{survivor}/creatures/{address}"
            assert not any(
                e["type"] == "user_input"
                for e in client.get(f"{base}/history").json()["events"]
            )
            assert client.get(f"{base}/memory").json()["notes"] == []
        with client.websocket_connect(
            f"/ws/sessions/{survivor}/creatures/carol/chat"
        ) as chat_ws:
            _drain_until(chat_ws, lambda f: f.get("activity_type") == "session_info")
            assert _stream_turn(chat_ws, "new request", target=recreated)
        hits = client.get(
            f"/api/sessions/{survivor}/search",
            params={"mode": "fts", "agent": "carol", "q": "request"},
        ).json()["results"]
        assert {hit["agent"] for hit in hits} == {recreated}
        saved_carol = client.get(f"/api/sessions/{survivor}/history/carol").json()
        assert [
            e["content"] for e in saved_carol["events"] if e["type"] == "user_input"
        ] == ["keep Carol's history"]
        client.delete(
            f"/api/sessions/active/{survivor}/creatures/{recreated}"
        ).raise_for_status()

        # 8c. Drive record surface — the web Drives panel's own calls against
        #     the live survivor graph (design §12.3): create -> redacted list ->
        #     detail -> CAS patch -> assign to a real creature -> transition ->
        #     conflict -> disabled-kind 422 -> deliveries. session_id == graph_id.
        alice_id = next(
            c["creature_id"]
            for c in graphs[survivor]["creatures"]
            if c["name"] == "alice"
        )
        created = client.post(
            f"/api/sessions/{survivor}/drives",
            json={"kind": "generic", "title": "watch deploy", "spec": {"k": 1}},
        )
        assert created.status_code == 200
        drive = created.json()
        did, drive_rev = drive["drive_id"], drive["revision"]
        assert drive["spec"] == {"k": 1} and drive["created_by"] == "user:local"

        rows = client.get(f"/api/sessions/{survivor}/drives").json()["drives"]
        listed = next(r for r in rows if r["drive_id"] == did)
        assert "spec" not in listed and listed["allowed_actions"]

        detail = client.get(f"/api/sessions/{survivor}/drives/{did}").json()
        assert detail["spec"] == {"k": 1}

        renamed = client.patch(
            f"/api/sessions/{survivor}/drives/{did}",
            json={"expected_revision": drive_rev, "title": "watch prod"},
        )
        assert renamed.status_code == 200 and renamed.json()["title"] == "watch prod"
        assigned = client.post(
            f"/api/sessions/{survivor}/drives/{did}/assign",
            json={
                "assignee_creature_id": alice_id,
                "expected_revision": renamed.json()["revision"],
            },
        )
        assert assigned.status_code == 200
        assert assigned.json()["assignee_creature_id"] == alice_id
        paused = client.post(
            f"/api/sessions/{survivor}/drives/{did}/transition",
            json={
                "target_status": "paused",
                "expected_revision": assigned.json()["revision"],
            },
        )
        assert paused.status_code == 200 and paused.json()["status"] == "paused"
        # A stale revision is an honest 409; a malformed goal spec (the goal
        # registration is enabled by default and requires a non-empty
        # 'objective') is a typed 400.
        assert (
            client.patch(
                f"/api/sessions/{survivor}/drives/{did}",
                json={"expected_revision": drive_rev, "title": "x"},
            ).status_code
            == 409
        )
        assert (
            client.post(
                f"/api/sessions/{survivor}/drives",
                json={"kind": "goal", "title": "t"},
            ).status_code
            == 400
        )
        assert (
            client.get(f"/api/sessions/{survivor}/drives/{did}/deliveries").status_code
            == 200
        )

        # 9. Stop the session — it leaves the active list. After the
        #    merge the two original sessions collapsed into one survivor,
        #    so stopping it clears the whole active list.
        resp = client.delete(f"/api/sessions/active/{survivor}")
        assert resp.status_code == 200
        assert not resp.json()["waiting"]
        assert client.get("/api/sessions/active").json() == []
        # Neither it nor the session that became part of it comes back by itself.
        assert client.get("/api/sessions/restore-state").json()["rows"] == []

        # 10. Saved-session lifecycle for a recipe terrarium — the flow
        #     a user runs daily: spawn → stop → it shows in the saved
        #     list as a terrarium → resume it (NO ghost store file may
        #     appear: the engine's autosession must stay out of the
        #     studio/resume-managed paths) → stop → DELETE the saved
        #     file (a leaked second store handle 409s here on Windows).
        session_dir = Path(tmp_path) / "sessions"
        resp = client.post(
            "/api/sessions/active/terrariums",
            json={"config_path": str(recipe_dir), "name": "journey replay"},
        )
        assert resp.status_code == 200
        replay_id = resp.json()["terrarium_id"]
        # One graph store file appeared for the new session.
        assert (session_dir / f"{replay_id}.kohakutr").exists()
        # Channels made while it runs: one is written to and gets a new name, one is
        # written to and removed, and one is never used.
        channels = f"/api/sessions/topology/{replay_id}/channels"
        for name in ("draft", "gone", "quiet"):
            assert client.post(channels, json={"name": name}).status_code == 200
        for name in ("draft", "gone"):
            sent = {"content": f"about {name}", "sender": "human"}
            assert client.post(f"{channels}/{name}/send", json=sent).status_code == 200
        renamed = client.post(f"{channels}/draft/rename", json={"name": "plan"})
        assert renamed.status_code == 200
        assert client.delete(f"{channels}/gone").status_code == 200
        resp = client.delete(f"/api/sessions/active/{replay_id}")
        assert resp.status_code == 200

        resp = client.get("/api/sessions", params={"refresh": "true"})
        assert resp.status_code == 200
        saved_by_name = {s["name"]: s for s in resp.json()["sessions"]}
        assert replay_id in saved_by_name
        assert saved_by_name[replay_id]["config_type"] == "terrarium"
        saved = client.get(f"/api/sessions/{replay_id}/history").json()
        assert saved["targets"][:2] == ["alice", "bob"]
        assert sorted(saved["targets"][2:]) == [
            "ch:gone",
            "ch:plan",
            "ch:quiet",
            "ch:relay",
        ]
        for name, said in (("plan", "about draft"), ("gone", "about gone")):
            page = client.get(f"/api/sessions/{replay_id}/history/ch:{name}").json()
            assert [one["content"] for one in page["messages"]] == [said]

        files_before = sorted(f.name for f in session_dir.glob("*.kohakutr"))
        resp = client.post(f"/api/sessions/{replay_id}/resume")
        assert resp.status_code == 200
        assert resp.json()["type"] == "terrarium"
        live_id = resp.json()["instance_id"]
        resp = client.get(f"/api/sessions/active/{live_id}")
        assert resp.status_code == 200
        assert {c["name"] for c in resp.json()["creatures"]} == {"alice", "bob"}
        # The resume reused the SAVED store — the session dir carries
        # exactly the same file set as before the resume.
        assert sorted(f.name for f in session_dir.glob("*.kohakutr")) == files_before

        # Removing its creatures one by one ends the session like stopping it does.
        members = client.get(f"/api/sessions/active/{live_id}/creatures").json()
        last = members[-1]["name"]
        for member in members:
            url = f"/api/sessions/active/{live_id}/creatures/{member['creature_id']}"
            assert client.delete(url).status_code == 200
        saved = client.get("/api/sessions", params={"refresh": "true"}).json()
        row = next(s for s in saved["sessions"] if s["name"] == replay_id)
        assert (row["status"], row["stop_reason"]) == ("paused", "user")
        assert "running" not in client.get("/api/sessions/stats").json()["by_status"]
        opened = client.get("/api/sessions/open").json()
        assert {o["status"] for o in opened} == {"paused"}
        assert client.get("/api/sessions/active").json() == []
        # No session is brought back at the next start of the server.
        assert client.get("/api/sessions/restore-state").json()["rows"] == []
        # It opens again, and the creature that was in it to the end runs.
        resp = client.post(f"/api/sessions/{replay_id}/resume")
        assert resp.status_code == 200, resp.text
        live_id = resp.json()["instance_id"]
        members = client.get(f"/api/sessions/active/{live_id}/creatures").json()
        assert {m["name"]: m["running"] for m in members}[last] is True

        resp = client.delete(f"/api/sessions/active/{live_id}")
        assert resp.status_code == 200
        # The saved file is deletable right after stop.
        resp = client.delete(f"/api/sessions/{replay_id}")
        assert resp.status_code == 200
        assert resp.json()["status"] == "deleted"
        assert not (session_dir / f"{replay_id}.kohakutr").exists()
