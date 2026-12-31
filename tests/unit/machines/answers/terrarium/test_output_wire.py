"""Graph-bound Laboratory output-wire routing tests."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.machines.answers.terrarium.output_wire import (
    TerrariumOutputWireAdapter,
)
from kohakuterrarium.terrarium.engine.arrivals import Arrivals
from tests.helpers.waiting import wait_until


class _Messenger:
    def __init__(self, node_id: str, *, response=None):
        self.node_id = node_id
        # Only a worker has a name of its own.
        self.client_id = None if node_id == "_host" else node_id
        self.response = response or {"delivered": True}
        self.request = AsyncMock(return_value=self.response)
        self.handlers = {}

    def register_handler(self, namespace, handler):
        self.handlers[namespace] = handler

    def unregister_handler(self, namespace):
        self.handlers.pop(namespace, None)


class _Agent:
    def __init__(self):
        self._running = True
        self.post_event = Mock()


class _Creature:
    def __init__(self, cid: str, name: str, graph_id: str):
        self.creature_id = cid
        self.name = name
        self.graph_id = graph_id
        self.agent = _Agent()


def _msg(sender: str, body: dict) -> AppMessage:
    return AppMessage(
        sender_node=sender,
        namespace="terrarium.output_wire",
        type="inject",
        body=body,
        request_id="req-1",
        in_reply_to=None,
    )


def _body(**overrides):
    body = {
        "target_name": "target-id",
        "event": {
            "source": "source-id",
            "content": "hello",
            "metadata": {},
        },
        "source_creature_id": "source-id",
        "source_graph_id": "graph-a",
        "hop": 0,
        "peer": "worker-a",
    }
    body.update(overrides)
    return body


class TestGraphScopedCache:
    def test_live_cache_reference_survives_refresh(self):
        messenger = _Messenger("_host")
        cache = {}
        adapter = TerrariumOutputWireAdapter(
            SimpleNamespace(_creatures={}), messenger, names=cache
        )
        cache["worker"] = {("graph-a", "node-a", "id-a")}
        assert adapter.peer_for_target("worker", graph_id="graph-a") == "_host"

    def test_duplicate_name_is_not_last_writer(self):
        messenger = _Messenger("_host")
        adapter = TerrariumOutputWireAdapter(SimpleNamespace(_creatures={}), messenger)
        adapter.set_names(
            {
                "worker": {
                    ("graph-a", "node-a", "id-a"),
                    ("graph-b", "node-b", "id-b"),
                }
            }
        )
        assert adapter.peer_for_target("worker") is None
        assert adapter.peer_for_target("worker", graph_id="graph-a") == "_host"


class TestForwardEnvelope:
    async def test_requires_source_graph_and_runtime_id(self):
        messenger = _Messenger("worker-a")
        adapter = TerrariumOutputWireAdapter(SimpleNamespace(_creatures={}), messenger)
        assert await adapter.forward_event(target_name="target-id", event={}) is False
        messenger.request.assert_not_awaited()


class TestWaitingOutput:
    async def test_it_goes_on_when_its_source_runs_again(self, tmp_path, monkeypatch):
        monkeypatch.setattr(held, "RETRY_SECONDS", 0.02)
        source = SimpleNamespace(graph_id="graph-a", is_running=True, agent=Mock())

        def process(response):
            engine = SimpleNamespace(
                _creatures={},
                _topology=SimpleNamespace(graphs={}),
                arrivals=Arrivals(),
            )
            messenger = _Messenger("worker-a", response=response)
            adapter = TerrariumOutputWireAdapter(engine, messenger)
            shelf = MessageShelf(tmp_path / "waiting.db")
            adapter.keep_on(shelf)
            return engine, messenger, adapter, shelf

        engine, _messenger, adapter, shelf = process({"away": True})
        engine._creatures["source-id"] = source
        for text in ("one", "two"):
            assert not await adapter.forward_event(
                target_name="target",
                event={"content": text},
                source_creature_id="source-id",
                source_graph_id="graph-a",
            )
        adapter.detach()
        shelf.close()

        engine, messenger, adapter, shelf = process({"may_return": True})
        await asyncio.sleep(0.1)
        messenger.request.assert_not_awaited()
        # The session runs again, in a graph with another id.
        source.graph_id = "graph-b"
        engine._creatures["source-id"] = source
        await wait_until(lambda: messenger.request.await_count > 1)
        assert messenger.request.await_args.args[2]["source_graph_id"] == "graph-b"
        assert len(shelf.line("output").everything()) == 2
        messenger.request.return_value = {"delivered": False}
        await wait_until(lambda: shelf.line("output").everything() == [])
        told = [call.args[0].content for call in source.agent.post_event.call_args_list]
        assert len(told) == 2
        assert "'target', which no longer runs. It was: one" in told[0]
        adapter.detach()
        shelf.close()

    @pytest.mark.parametrize("may_return", [True, False])
    async def test_the_host_says_whether_a_target_may_come_back(self, may_return):
        adapter = TerrariumOutputWireAdapter(
            SimpleNamespace(_creatures={}), _Messenger("_host")
        )
        adapter.set_names({"source-id": {("graph-a", "worker-a", "source-id")}})
        adapter.set_may_return(
            lambda graph_id, _name: may_return and graph_id == "graph-a"
        )
        answer = await adapter._dispatch(_msg("worker-a", _body()))
        assert (answer["delivered"], answer["may_return"]) == (False, may_return)


class TestHostRelay:
    @pytest.mark.parametrize(
        "sender, changed",
        [
            ("worker-forged", {"peer": "worker-forged"}),
            ("worker-a", {"event": {"context": {"source": "forged-id"}}}),
            ("worker-a", {"peer": "worker-forged"}),
            ("worker-a", {"hop": 2}),
            ("worker-a", {"target_name": "twice"}),
        ],
        ids=["source", "event source", "peer", "too far", "two of the name"],
    )
    async def test_what_is_forged_or_unclear_goes_nowhere(self, sender, changed):
        messenger = _Messenger("_host")
        adapter = TerrariumOutputWireAdapter(SimpleNamespace(_creatures={}), messenger)
        adapter.set_names(
            {
                "source-id": {("graph-a", "worker-a", "source-id")},
                "target-id": {("graph-a", "worker-b", "target-id")},
                "twice": {("graph-a", "node-a", "id-a"), ("graph-a", "node-b", "id-b")},
            }
        )
        result = await adapter._dispatch(_msg(sender, _body(**changed)))
        assert result["delivered"] is False
        messenger.request.assert_not_awaited()
        # As it is, it reaches its target.
        assert (await adapter._dispatch(_msg("worker-a", _body())))["delivered"]
        assert messenger.request.await_args.args[0] == "worker-b"

    async def test_a_resume_that_ends_before_the_refusal_arrives_is_no_loss(self):
        messenger = _Messenger("_host")
        starting = {"target-id"}

        async def refuse_then_start(*_args):
            starting.clear()
            return {"delivered": False, "error": "target not running"}

        messenger.request = refuse_then_start
        adapter = TerrariumOutputWireAdapter(SimpleNamespace(_creatures={}), messenger)
        adapter.set_names(
            {
                "source-id": {("graph-a", "worker-a", "source-id")},
                "target-id": {("graph-a", "worker-b", "target-id")},
            }
        )
        adapter.set_is_starting(starting.__contains__)
        result = await adapter._dispatch(_msg("worker-a", _body()))
        assert (result["delivered"], result["away"]) == (False, True)
        assert await adapter._dispatch(_msg("worker-a", _body())) == {
            "delivered": False
        }


class TestWorkerDelivery:
    @pytest.mark.parametrize(
        "sender, running, why",
        [
            ("_host", False, "target not running"),
            ("worker-forged", True, "invalid relay peer"),
        ],
    )
    async def test_what_a_target_does_not_get_is_not_reported_as_delivered(
        self, sender, running, why
    ):
        target = _Creature("target-id", "worker", "graph-a")
        target.agent._running = running
        adapter = TerrariumOutputWireAdapter(
            SimpleNamespace(
                _creatures={target.creature_id: target},
                arrivals=Arrivals(),
                _restoring_stores={},
            ),
            _Messenger("worker-b"),
        )
        exact = {"target_graph_id": "graph-a", "target_creature_id": "target-id"}
        result = await adapter._dispatch(
            _msg(sender, _body(peer=sender, hop=1, **exact))
        )
        assert result == {"delivered": False, "error": why}
        target.agent.post_event.assert_not_called()

    async def test_exact_id_same_graph_is_queued_before_success(self):
        messenger = _Messenger("worker-b")
        target = _Creature("target-id", "worker", "graph-a")
        foreign = _Creature("foreign-id", "worker", "graph-b")
        engine = SimpleNamespace(
            _creatures={
                target.creature_id: target,
                foreign.creature_id: foreign,
            },
            _restoring_stores={},
        )
        adapter = TerrariumOutputWireAdapter(engine, messenger)
        result = await adapter._dispatch(
            _msg(
                "_host",
                _body(
                    event={
                        "source": "source-id",
                        "content": "hello",
                        "context": {"source_name": "scout"},
                    },
                    peer="_host",
                    hop=1,
                    target_graph_id="graph-a",
                    target_creature_id="target-id",
                ),
            )
        )
        assert result == {"delivered": True}
        (event,), _ = target.agent.post_event.call_args
        assert event.content == "hello"
        # Shown by the receiver when a turn takes it, marked as from elsewhere.
        assert event.notice.activity == "wire_inbound"
        assert event.notice.metadata["from"] == "scout"
        assert event.notice.metadata["cross_node"] is True
        foreign.agent.post_event.assert_not_called()
