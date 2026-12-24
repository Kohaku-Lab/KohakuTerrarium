"""Unit tests for :mod:`kohakuterrarium.terrarium.service.remote`.

Exercises every RPC method against a fake LabSender that captures
``(namespace, type, body)`` calls and returns scripted responses.
"""

from types import SimpleNamespace
from typing import Any

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import (
    ChannelRenameError,
    ConflictError,
    InvalidRequestError,
)
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestFailedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.events import ConnectionResult, DisconnectionResult
from kohakuterrarium.terrarium.graph.topology import ChannelInfo, TopologyDelta
from kohakuterrarium.terrarium.service.remote import (
    TURN_REQUEST_TIMEOUT,
    CreatureNotHostedHere,
    RemoteEngineError,
    RemoteTerrariumService,
    _maybe_raise,
)

# ── fakes ─────────────────────────────────────────────────────────


class _FakeSender:
    def __init__(self, responses=None):
        self.responses: dict[str, Any] = responses or {}
        self.calls: list[tuple[str, str, dict]] = []
        self.timeouts: dict[str, float] = {}

    async def request(self, *, to_node, namespace, type, body, timeout=None):
        self.calls.append((namespace, type, dict(body)))
        self.timeouts[type] = timeout
        if type in self.responses:
            return self.responses[type]
        return {}


class _FakeDemux:
    """RemoteStream is exercised in laboratory/test_streams.py; we don't
    need a real demux for the runtime RPC surface, just a placeholder."""


def _make_service(responses=None):
    return RemoteTerrariumService(
        sender=_FakeSender(responses),
        target_node="worker-1",
        demux=_FakeDemux(),
    )


async def test_rename_rejects_remote_without_rpc():
    service = _make_service()
    with pytest.raises(ChannelRenameError) as caught:
        await service.rename_channel("g1", "old", "new")
    assert caught.value.payload() == {
        "code": "remote_node_unsupported",
        "detail": "The session is owned by a remote node",
    }
    assert service._sender.calls == []


def _packed_creature_info():
    return {
        "creature_id": "cid",
        "name": "alice",
        "graph_id": "g1",
        "is_running": True,
        "is_privileged": False,
        "parent_creature_id": None,
        "listen_channels": [],
        "send_channels": [],
    }


# ── _maybe_raise / exception types ───────────────────────────────


_GRAPH = {
    "graph_id": "g1",
    "creature_ids": ["b", "a"],
    "channels": {},
    "listen_edges": {},
    "send_edges": {},
}
_SPAWN = {"first": "unlimited", "ratio": 0.25}
_DELTA = dict(kind="nothing", old_graph_ids=["g"], new_graph_ids=["g"])

# Verb, its arguments, what is sent beside the creature, the answer, the result.
_OF_A_CREATURE = [
    ("start_creature", (), {}, {}, None),
    ("remove_creature", (), {}, {}, []),
    ("remove_creature", dict(subtree=True), {"subtree": True}, {}, []),
    ("set_spawn_budget", _SPAWN, {"limits": _SPAWN}, {}, None),
    ("creature_status", (), {}, {"status": {"paused": True}}, {"paused": True}),
    ("interrupt", dict(send_now=True), {"send_now": True}, {}, None),
    ("list_jobs", (), {}, {"jobs": [1]}, [1]),
    ("stop_job", ("j",), {"job_id": "j"}, {"cancelled": True}, True),
    ("promote_job", ("j",), {"job_id": "j"}, {"promoted": True}, True),
    ("job_output", ("j", 3), {"job_id": "j", "after": 3}, {"output": None}, None),
    ("chat_branches", (), {}, {"branches": [1]}, [1]),
    ("rewind", (4,), {"msg_idx": 4}, {}, None),
    ("get_scratchpad", (), {}, {"scratchpad": {"k": "v"}}, {"k": "v"}),
    (
        "patch_scratchpad",
        ({"k": None},),
        {"updates": {"k": None}},
        {"scratchpad": {}},
        {},
    ),
    ("list_triggers", (), {}, {"triggers": [1]}, [1]),
    ("get_env", (), {}, {"env": {"X": "1"}}, {"X": "1"}),
    ("get_working_dir", (), {}, {"working_dir": "/w"}, "/w"),
    ("set_working_dir", ("/n",), {"new_path": "/n"}, {"working_dir": "/r/n"}, "/r/n"),
    ("workspace_changes", ("/r",), {"root": "/r"}, {"files": [1]}, {"files": [1]}),
    (
        "workspace_diff",
        dict(path="a", old_path="b", root="/r", context=9),
        {"path": "a", "old_path": "b", "root": "/r", "context": 9},
        {"hunks": [2]},
        {"hunks": [2]},
    ),
    ("get_native_tool_options", (), {}, {"options": {"t": {}}}, {"t": {}}),
    (
        "set_native_tool_options",
        ("t", {"k": 1}),
        {"tool": "t", "values": {"k": 1}},
        {"options": {"k": 1}},
        {"k": 1},
    ),
    ("switch_model", ("m",), {"model": "m"}, {"model": "openai/m"}, "openai/m"),
    (
        "toggle_plugin",
        ("p", True),
        {"plugin_name": "p", "enabled": True},
        {"enabled": True},
        {"enabled": True},
    ),
    ("list_modules", (), {}, {"modules": [1]}, [1]),
    (
        "set_module_options",
        ("plugin", "n", {"k": 1}),
        {"module_type": "plugin", "module_name": "n", "values": {"k": 1}},
        {"k": 1},
        {"k": 1},
    ),
    ("list_output_wiring", (), {}, {"edges": [1]}, [1]),
    ("unwire_output", ("e",), {"edge_id": "e"}, {"unwired": True}, True),
    ("unwire_output_sink", ("s",), {"sink_id": "s"}, {"unwired": True}, True),
    ("attach_policies", (), {}, {"policies": ["read"]}, ["read"]),
]
_OF_A_GRAPH = [
    ("get_graph", ("g",), {"graph_id": "g"}, {"graph": None}, None),
    ("discard_recipe", ("g",), {"graph_id": "g"}, {}, None),
    (
        "wire_creature",
        ("g", "c", "ch", "listen"),
        {
            "graph_id": "g",
            "creature_id": "c",
            "channel": "ch",
            "direction": "listen",
            "enabled": True,
            "join": False,
        },
        {},
        None,
    ),
    (
        "add_channel",
        ("g", "ch", "d"),
        {"graph_id": "g", "name": "ch", "description": "d"},
        {"channel": {"name": "ch", "description": "d"}},
        ChannelInfo("ch", "d"),
    ),
    (
        "update_channel",
        dict(graph_id="g", name="ch", closed=True),
        {"graph_id": "g", "name": "ch", "description": None, "closed": True},
        {"channel": {"name": "ch", "creator": "a", "closed": True}},
        ChannelInfo("ch", creator="a", closed=True),
    ),
    (
        "remove_channel",
        ("g", "ch"),
        {"graph_id": "g", "name": "ch"},
        {"delta": {**_DELTA, "affected_creatures": ["a"]}},
        TopologyDelta(**_DELTA, affected_creatures={"a"}),
    ),
    (
        "connect",
        dict(sender_id="a", receiver_id="b", channel="ch", into="b"),
        {"sender_id": "a", "receiver_id": "b", "channel": "ch", "into": "b"},
        {"result": {"channel": "ch", "delta_kind": "merge", "graph_id": "g"}},
        ConnectionResult("ch", trigger_id="", delta_kind="merge", graph_id="g"),
    ),
    (
        "disconnect",
        dict(sender_id="a", receiver_id="b", channel="ch"),
        {"sender_id": "a", "receiver_id": "b", "channel": "ch"},
        {"result": {"channels": ["ch"], "delta_kind": "split"}},
        DisconnectionResult(channels=["ch"], delta_kind="split"),
    ),
]


@pytest.mark.parametrize(
    "verb,arguments,sent,answer,result",
    [
        (verb, args, {"creature_id": "cid", **sent}, answer, result)
        for verb, args, sent, answer, result in _OF_A_CREATURE
    ]
    + _OF_A_GRAPH,
    ids=lambda value: value if isinstance(value, str) else "",
)
async def test_a_request_and_its_answer(verb, arguments, sent, answer, result):
    service = _make_service({verb: answer})
    first = ("cid",) if "creature_id" in sent and "graph_id" not in sent else ()
    named = arguments if isinstance(arguments, dict) else {}
    listed = () if named else arguments
    assert await getattr(service, verb)(*first, *listed, **named) == result
    assert [call[1:] for call in service._sender.calls] == [(verb, sent)]


@pytest.mark.parametrize("wanted,flips", [(True, 0), (False, 1)])
async def test_a_worker_that_only_flips_reaches_the_wanted_state(wanted, flips):
    unknown = {"error": {"kind": "unknown_type", "message": "switch_module"}}
    rows = [
        {"type": "tool", "name": "goal", "enabled": False},
        {"type": "plugin", "name": "goal", "enabled": True},
    ]
    service = _make_service(
        {
            "switch_module": unknown,
            "list_modules": {"modules": rows},
            "toggle_module": {"name": "goal", "enabled": False},
        }
    )
    answer = await service.toggle_module("cid", "plugin", "goal", wanted)
    assert answer["enabled"] is wanted
    assert [call[1] for call in service._sender.calls].count("toggle_module") == flips


async def test_creatures_and_graphs_of_a_worker():
    creature = _packed_creature_info()
    service = _make_service(
        {
            "list_creatures": {"creatures": [creature]},
            "get_creature_info": {"creature_info": None},
            "list_graphs": {"graphs": [_GRAPH]},
        }
    )
    (info,), (graph,) = await service.list_creatures(), await service.list_graphs()
    assert (info.creature_id, info.name, info.graph_id) == ("cid", "alice", "g1")
    assert (graph.graph_id, list(graph.creature_ids)) == ("g1", ["b", "a"])
    assert await service.get_creature_info("cid") is None


class TestMaybeRaise:

    def test_not_found_raises_keyerror(self):
        with pytest.raises(KeyError):
            _maybe_raise({"error": {"kind": "not_found", "message": "no"}})

    def test_invalid_raises_typed_error(self):
        with pytest.raises(InvalidRequestError):
            _maybe_raise({"error": {"kind": "invalid", "message": "bad"}})

    def test_conflict_raises_typed_error(self):
        with pytest.raises(ConflictError):
            _maybe_raise({"error": {"kind": "conflict", "message": "busy"}})

    def test_creature_not_hosted_specific(self):
        with pytest.raises(CreatureNotHostedHere):
            _maybe_raise({"error": {"kind": "creature_not_hosted", "message": "wrong"}})

    def test_unknown_kind_remote_engine_error(self):
        with pytest.raises(RemoteEngineError) as exc:
            _maybe_raise({"error": {"kind": "boom", "message": "x"}})
        assert exc.value.kind == "boom"
        assert exc.value.message == "x"


# ── Lifecycle ────────────────────────────────────────────────────


class TestLifecycle:
    async def test_apply_recipe_targets_one_worker(self):
        graph = {
            "graph_id": "g1",
            "creature_ids": ["alice", "bob"],
            "channels": {},
            "listen_edges": {},
            "send_edges": {},
        }
        info_a = _packed_creature_info()
        info_b = {**info_a, "creature_id": "bob", "name": "bob"}
        svc = _make_service(
            {"apply_recipe": {"graph": graph, "creatures": [info_a, info_b]}}
        )

        out_graph, creatures = await svc.apply_recipe(
            "recipe://team/config.yaml",
            start=False,
            persist=True,
            taken_ids={"coder_2", "coder"},
        )

        assert out_graph.creature_ids == {"alice", "bob"}
        assert [creature.creature_id for creature in creatures] == ["cid", "bob"]
        assert svc._sender.calls[-1][1:] == (
            "apply_recipe",
            {
                "recipe_path": "recipe://team/config.yaml",
                "pwd": None,
                "llm": None,
                "strict": True,
                "start": False,
                "persist": True,
                "taken_ids": ["coder", "coder_2"],
                "models": None,
            },
        )

    async def test_add_creature_with_agent_config(self):
        from pathlib import Path

        cfg = AgentConfig(name="alice", agent_path=Path("."))
        svc = _make_service(
            {"add_creature": {"creature_info": _packed_creature_info()}}
        )
        out = await svc.add_creature(cfg)
        assert out.name == "alice"

    async def test_add_creature_rejects_creature(self):
        svc = _make_service()
        with pytest.raises(TypeError, match="Creature"):
            await svc.add_creature(Creature(creature_id="x", name="x", agent=object()))

    async def test_add_creature_wrong_on_node(self):
        svc = _make_service()
        from pathlib import Path

        cfg = AgentConfig(name="alice", agent_path=Path("."))
        with pytest.raises(ValueError, match="mismatches"):
            await svc.add_creature(cfg, on_node="other-worker")

    async def test_add_creature_rejects_llm_instance(self):
        # Provider instances can't cross node boundaries — only a
        # selector string travels on the wire (E5).
        from pathlib import Path

        from kohakuterrarium.testing.llm import ScriptedLLM

        svc = _make_service()
        cfg = AgentConfig(name="alice", agent_path=Path("."))
        with pytest.raises(TypeError, match="selector string"):
            await svc.add_creature(cfg, llm=ScriptedLLM(["x"]))

    async def test_add_creature_sends_enroll_only_when_set(self):
        from pathlib import Path

        cfg = AgentConfig(name="alice", agent_path=Path("."))
        svc = _make_service(
            {"add_creature": {"creature_info": _packed_creature_info()}}
        )

        await svc.add_creature(cfg)
        plain = svc._sender.calls[-1][2]
        assert "enroll" not in plain

        await svc.add_creature(cfg, enroll=True)
        enrolled = svc._sender.calls[-1][2]
        assert enrolled["enroll"] is True


# ── Chat ops ────────────────────────────────────────────────────


class TestChatOps:

    async def test_branch_mutation_rejects_legacy_response(self):
        svc = _make_service({"edit_message": {"edited": True}})
        with pytest.raises(RemoteEngineError, match="missing"):
            await svc.edit_message("cid", 0, "hi")

    async def test_a_turn_that_ended_is_not_interrupted(self):
        """Only a turn that may still be running needs the interrupt."""
        for error, asked in (
            (ServiceNotAvailableError("no"), ["regenerate"]),
            (RequestAbortedError("gone"), ["regenerate"]),
            (RequestFailedError("crashed"), ["regenerate"]),
            (RequestTimeoutError("late"), ["regenerate", "interrupt"]),
        ):
            seen = []

            async def request(*, type, **_):
                seen.append(type)
                raise error

            svc = _make_service({})
            svc._sender = SimpleNamespace(request=request)
            with pytest.raises(type(error)):
                await svc.regenerate("cid", turn_index=2)
            assert seen == asked

    async def test_turn_blocking_requests_use_long_timeout(self):
        svc = _make_service(
            {
                "regenerate": {
                    "status": "completed",
                    "turn_index": 2,
                    "branch_id": 2,
                    "parent_branch_path": [],
                },
                "edit_message": {
                    "status": "completed",
                    "turn_index": 1,
                    "branch_id": 2,
                    "parent_branch_path": [],
                },
                "chat_history": {"history": {}},
            }
        )
        await svc.regenerate("cid", turn_index=2)
        await svc.edit_message("cid", 0, "hi")
        await svc.chat_history("cid")
        timeouts = svc._sender.timeouts
        assert timeouts["regenerate"] == TURN_REQUEST_TIMEOUT
        assert timeouts["edit_message"] == TURN_REQUEST_TIMEOUT
        # Control-plane reads keep the default.
        assert timeouts["chat_history"] == 30.0

    async def test_timeout_fires_best_effort_interrupt_then_reraises(self):
        # The worker's handler task keeps running past the host's
        # deadline and would commit the branch later — the timeout must
        # interrupt the creature so the orphaned mutation can't land.
        import pytest

        from kohakuterrarium.laboratory._internal.client import (
            RequestTimeoutError,
        )

        svc = _make_service()

        async def request(*, to_node, namespace, type, body, timeout=None):
            svc._sender.calls.append((namespace, type, dict(body)))
            if type in ("regenerate", "edit_message"):
                raise RequestTimeoutError("deadline expired")
            return {}

        svc._sender.request = request
        with pytest.raises(RequestTimeoutError):
            await svc.regenerate("cid", turn_index=2)
        ops = [c[1] for c in svc._sender.calls]
        assert ops == ["regenerate", "interrupt"]
        assert svc._sender.calls[1][2] == {"creature_id": "cid", "by_user": False}

        svc._sender.calls.clear()
        with pytest.raises(RequestTimeoutError):
            await svc.edit_message("cid", 0, "hi")
        ops = [c[1] for c in svc._sender.calls]
        assert ops == ["edit_message", "interrupt"]

    async def test_dead_link_skips_interrupt(self):
        # RequestAbortedError = the link is gone; sending an interrupt
        # over it is pointless. Re-raise untouched.
        import pytest

        from kohakuterrarium.laboratory._internal.client import (
            RequestAbortedError,
        )

        svc = _make_service()

        async def request(*, to_node, namespace, type, body, timeout=None):
            svc._sender.calls.append((namespace, type, dict(body)))
            raise RequestAbortedError("client disconnected")

        svc._sender.request = request
        with pytest.raises(RequestAbortedError):
            await svc.regenerate("cid")
        assert [c[1] for c in svc._sender.calls] == ["regenerate"]
