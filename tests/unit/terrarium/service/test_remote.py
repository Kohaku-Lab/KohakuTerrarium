"""Unit tests for :mod:`kohakuterrarium.terrarium.service.remote`.

Exercises every RPC method against a fake LabSender that captures
``(namespace, type, body)`` calls and returns scripted responses.
"""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import (
    ConflictError,
    HistoryMutationConflictError,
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
from kohakuterrarium.testing.llm import ScriptedLLM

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
_PEARL, _TEXT = dict(pearl_id="p", version_id="v"), dict(title="T", content="x")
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
        {"plugin_name": "p", "enabled": True, "by_hand": True},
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
    *(
        (verb, given, given, {"answer": verb}, {"answer": verb})
        for verb, given in (
            ("seat_guest", {"guest_id": "g", "name": "claude", "privileged": True}),
            ("guest_request", {"verb": "who", "body": {"a": 1}}),
            ("list_pearls", {"branch_view": {1: 2}}),
            ("read_pearl_version", _PEARL),
            ("restore_pearl", _PEARL),
            ("save_pearl", {**_TEXT, "pearl_id": "p", "based_on": "v"}),
            ("report_page_errors", {**_PEARL, "errors": []}),
            ("make_pearl", {**_TEXT, "kind": "doc", "artifact": None}),
        )
    ),
    (
        "read_pearl_content",
        _PEARL,
        _PEARL,
        {"content_b64": "iQE=", "media_type": "image/png"},
        {"content": b"\x89\x01", "media_type": "image/png"},
    ),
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
        {
            "graph_id": "g",
            "name": "ch",
            "description": None,
            "closed": True,
            "attention": None,
        },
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
        {
            "sender_id": "a",
            "receiver_id": "b",
            "channel": "ch",
            "heard_elsewhere": [],
        },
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

    failing = _make_service({verb: {"error": {"kind": "not_found", "message": "gone"}}})
    with pytest.raises(KeyError, match="gone"):
        await getattr(failing, verb)(*first, *listed, **named)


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


@pytest.mark.parametrize(
    ("said", "cls", "state"),
    [
        ({"kind": "not_found"}, KeyError, {}),
        ({"kind": "invalid"}, InvalidRequestError, {}),
        ({"kind": "conflict"}, ConflictError, {}),
        ({"kind": "creature_not_hosted"}, CreatureNotHostedHere, {}),
        ({"kind": "boom"}, RemoteEngineError, {"kind": "boom", "message": "it"}),
        (
            {"kind": "conflict", "code": "jobs_running", "data": {"jobs": [1]}},
            HistoryMutationConflictError,
            {"code": "jobs_running", "data": {"jobs": [1]}},
        ),
        (
            {"kind": "conflict", "code": "compaction_finishing"},
            HistoryMutationConflictError,
            {"code": "compaction_finishing", "data": {}},
        ),
    ],
)
def test_an_error_of_a_worker_is_raised_as_its_class(said, cls, state):
    with pytest.raises(cls) as raised:
        _maybe_raise({"error": {**said, "message": "it"}})
    assert type(raised.value) is cls
    assert {name: getattr(raised.value, name) for name in state} == state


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

    async def test_what_cannot_travel_to_the_worker_is_refused(self):
        svc, config = _make_service(), AgentConfig(name="alice", agent_path=Path("."))
        live = Creature(creature_id="x", name="x", agent=object())
        for what, given, cls, reason in (
            (live, {}, TypeError, "Creature"),
            (config, {"llm": ScriptedLLM(["x"])}, TypeError, "selector string"),
            (config, {"on_node": "other-worker"}, ValueError, "mismatches"),
        ):
            with pytest.raises(cls, match=reason):
                await svc.add_creature(what, **given)

    async def test_add_creature_sends_enroll_only_when_set(self):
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

    @pytest.mark.parametrize(
        ("verb", "args"), [("regenerate", ()), ("edit_message", (0, "hi"))]
    )
    async def test_only_a_turn_that_may_still_run_is_interrupted(self, verb, args):
        """It would commit its branch after the host has given up on it."""
        for error, asked in (
            (ServiceNotAvailableError("no"), [verb]),
            (RequestAbortedError("gone"), [verb]),
            (RequestFailedError("crashed"), [verb]),
            (RequestTimeoutError("late"), [verb, "interrupt"]),
        ):
            seen = {}

            async def request(*, type, body, **_):
                seen[type] = body
                if type == verb:
                    raise error

            svc = _make_service()
            svc._sender = SimpleNamespace(request=request)
            with pytest.raises(type(error)):
                await getattr(svc, verb)("cid", *args)
            assert list(seen) == asked
            assert seen[verb]["on_busy"] == "reject"
            if "interrupt" in seen:
                assert seen["interrupt"] == {"creature_id": "cid", "by_user": False}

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
