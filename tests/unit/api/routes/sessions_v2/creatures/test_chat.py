"""Unit tests for :mod:`kohakuterrarium.api.routes.sessions_v2.creatures.chat`."""

import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2.creatures import chat as chat_mod
from kohakuterrarium.api.schemas import MessageEdit, RegenerateRequest
from kohakuterrarium.errors import (
    ConflictError,
    HistoryMutationConflictError,
    NotFoundError,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import (
    CreatureInfo,
    LocalTerrariumService,
)


def _info(cid="cid", name="alice"):
    return CreatureInfo(
        creature_id=cid,
        name=name,
        graph_id="g",
        is_running=True,
        is_privileged=False,
        parent_creature_id=None,
        listen_channels=(),
        send_channels=(),
    )


class _FakeService:
    def __init__(
        self,
        *,
        creatures=None,
        chat_chunks=None,
        regen_returns=None,
        edit_returns=True,
        history_returns=None,
        branches_returns=None,
        raise_on=None,
    ):
        self._creatures = creatures or [_info()]
        self._chunks = chat_chunks if chat_chunks is not None else ["hi", " ", "there"]
        self._regen = regen_returns
        self._edit_returns = edit_returns
        self._history = history_returns or {"messages": []}
        self._event = {
            "event": {"event_id": 7, "output": "full"},
            "creature_id": "alice",
        }
        self._branches = branches_returns or [{"t": 1}]
        self._raise = raise_on or {}
        self.engine = object()
        self.history_calls = 0

    async def list_creatures(self):
        return tuple(self._creatures)

    def chat(self, cid, message):
        self.last_chat_message = message
        if "chat" in self._raise:

            async def boom():
                raise self._raise["chat"]
                yield  # pragma: no cover

            return boom()

        async def gen():
            for c in self._chunks:
                yield c

        return gen()

    async def regenerate(
        self,
        cid,
        *,
        turn_index=None,
        branch_view=None,
        request_id=None,
        target=None,
        on_busy="reject",
    ):
        if "regenerate" in self._raise:
            raise self._raise["regenerate"]
        self.regen_kwargs = {
            "turn_index": turn_index,
            "branch_view": branch_view,
            "request_id": request_id,
            "target": target,
            "on_busy": on_busy,
        }
        return self._regen or {
            "status": "completed",
            "request_id": request_id or "generated",
            "turn_index": turn_index or 0,
            "branch_id": 0,
            "parent_branch_path": [],
        }

    async def edit_message(
        self,
        cid,
        idx,
        content,
        *,
        turn_index=None,
        user_position=None,
        branch_view=None,
        request_id=None,
        target=None,
        on_busy="reject",
    ):
        if "edit_message" in self._raise:
            raise self._raise["edit_message"]
        if self._edit_returns is False:
            raise ValueError("invalid edit target")
        self.edit_kwargs = {
            "turn_index": turn_index,
            "user_position": user_position,
            "branch_view": branch_view,
            "request_id": request_id,
            "target": target,
            "on_busy": on_busy,
        }
        if self._edit_returns not in (None, True):
            return self._edit_returns
        return {
            "status": "completed",
            "request_id": request_id or "generated",
            "turn_index": turn_index or 0,
            "branch_id": 0,
            "parent_branch_path": [],
        }

    async def rewind(self, cid, idx):
        if "rewind" in self._raise:
            raise self._raise["rewind"]

    async def chat_history(self, cid):
        self.history_calls += 1
        if "chat_history" in self._raise:
            raise self._raise["chat_history"]
        return self._history

    async def chat_history_page(self, cid, **kwargs):
        self.history_calls += 1
        if "chat_history" in self._raise:
            raise self._raise["chat_history"]
        return {
            "messages": self._history.get("messages", []),
            "events": self._history.get("events", []),
        }

    async def channel_history_page(self, session_id, channel, **kwargs):
        if "channel_history_page" in self._raise:
            raise self._raise["channel_history_page"]
        raise KeyError(channel)

    async def node_call(self, name, args, *, creature=None):
        """The one node operation these routes ask for: a saved event."""
        assert (name, args["creature_id"]) == ("creatures.event", creature)
        if "event" in self._raise:
            raise self._raise["event"]
        return self._event

    async def chat_branches(self, cid):
        if "chat_branches" in self._raise:
            raise self._raise["chat_branches"]
        return self._branches


def _client(service):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: service
    app.include_router(chat_mod.router, prefix="/sessions")
    return TestClient(app)


class TestPagedChannelValidation:
    def test_unpaged_history_is_rejected_without_loading_events(self):
        svc = _FakeService()
        client = _client(svc)
        response = client.get(
            "/sessions/g/creatures/alice/history",
            params={"paged": "false"},
        )
        assert response.status_code == 400
        assert "paged" in response.json()["detail"]
        assert svc.history_calls == 0

    def test_unpaged_channel_history_is_rejected(self):
        client = _client(LocalTerrariumService(Terrarium()))
        response = client.get(
            "/sessions/g/creatures/ch:general/history",
            params={"paged": "false"},
        )
        assert response.status_code == 400
        assert "paged" in response.json()["detail"]

    def test_invalid_limit_returns_client_error(self):
        client = _client(LocalTerrariumService(Terrarium()))
        response = client.get(
            "/sessions/g/creatures/ch:general/history",
            params={"paged": "true", "limit": 0},
        )
        assert response.status_code == 400
        assert "limit" in response.json()["detail"]

    def test_numeric_incremental_cursor_is_rejected(self):
        client = _client(LocalTerrariumService(Terrarium()))
        response = client.get(
            "/sessions/g/creatures/ch:general/history",
            params={"paged": "true", "since_event_id": 0},
        )
        assert response.status_code == 400
        assert "since_event_id" in response.json()["detail"]


# ── chat ───────────────────────────────────────────────────────


class TestChat:
    def test_message_field(self):
        svc = _FakeService(chat_chunks=["a", "b"])
        client = _client(svc)
        resp = client.post(
            "/sessions/g/creatures/alice/chat",
            json={"message": "hi"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"response": "ab"}

    def test_content_field(self):
        svc = _FakeService(chat_chunks=["x"])
        client = _client(svc)
        resp = client.post(
            "/sessions/g/creatures/alice/chat",
            json={
                "content": [{"type": "text", "text": "hi"}],
            },
        )
        assert resp.status_code == 200
        assert svc.last_chat_message == [{"type": "text", "text": "hi"}]
        assert all(type(part) is dict for part in svc.last_chat_message)

    def test_unknown_creature(self):
        svc = _FakeService(creatures=[])
        client = _client(svc)
        resp = client.post("/sessions/g/creatures/ghost/chat", json={"message": "x"})
        assert resp.status_code == 404

    def test_chat_keyerror_returns_404(self):
        svc = _FakeService(raise_on={"chat": KeyError("not hosted")})
        client = _client(svc)
        resp = client.post("/sessions/g/creatures/alice/chat", json={"message": "x"})
        assert resp.status_code == 404


# ── regenerate ────────────────────────────────────────────────


class TestRegenerate:
    def test_default_body(self):
        client = _client(_FakeService())
        resp = client.post("/sessions/g/creatures/alice/regenerate", json={})
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"

    def test_on_busy_reaches_the_service(self):
        svc = _FakeService()
        client = _client(svc)
        resp = client.post(
            "/sessions/g/creatures/alice/regenerate",
            json={"on_busy": "clear"},
        )
        assert resp.status_code == 200
        assert svc.regen_kwargs["on_busy"] == "clear"

    def test_on_busy_defaults_to_reject(self):
        svc = _FakeService()
        client = _client(svc)
        resp = client.post("/sessions/g/creatures/alice/regenerate", json={})
        assert resp.status_code == 200
        assert svc.regen_kwargs["on_busy"] == "reject"

    def test_unknown_on_busy_value_is_422(self):
        client = _client(_FakeService())
        resp = client.post(
            "/sessions/g/creatures/alice/regenerate",
            json={"on_busy": "explode"},
        )
        assert resp.status_code == 422

    def test_on_jobs_field_is_ignored(self):
        svc = _FakeService()
        client = _client(svc)
        resp = client.post(
            "/sessions/g/creatures/alice/regenerate",
            json={"on_jobs": "cancel"},
        )
        assert resp.status_code == 200
        assert "on_jobs" not in svc.regen_kwargs

    def test_history_conflict_returns_object_detail(self):
        jobs = [{"id": "j1", "label": "tool"}]
        exc = HistoryMutationConflictError(
            "jobs running", code="jobs_running", data={"jobs": jobs}
        )
        client = _client(_FakeService(raise_on={"regenerate": exc}))
        resp = client.post("/sessions/g/creatures/alice/regenerate", json={})
        assert resp.status_code == 409
        assert resp.json()["detail"] == {
            "code": "jobs_running",
            "message": "jobs running",
            "jobs": jobs,
        }

    def test_plain_conflict_keeps_string_detail(self):
        exc = ConflictError("busy")
        client = _client(_FakeService(raise_on={"regenerate": exc}))
        resp = client.post("/sessions/g/creatures/alice/regenerate", json={})
        assert resp.status_code == 409
        assert resp.json()["detail"] == "busy"

    def test_with_turn_index(self):
        client = _client(_FakeService())
        resp = client.post(
            "/sessions/g/creatures/alice/regenerate",
            json={"turn_index": 3},
        )
        body = resp.json()
        assert body["turn_index"] == 3

    def test_unknown_creature(self):
        client = _client(_FakeService(creatures=[]))
        resp = client.post("/sessions/g/creatures/ghost/regenerate", json={})
        assert resp.status_code == 404

    def test_keyerror_returns_404(self):
        svc = _FakeService(raise_on={"regenerate": KeyError("no")})
        client = _client(svc)
        resp = client.post("/sessions/g/creatures/alice/regenerate", json={})
        assert resp.status_code == 404

    def test_conflict_logs_one_warning_with_context(self, monkeypatch):
        seen = []
        monkeypatch.setattr(
            chat_mod.logger, "warning", lambda msg, **kw: seen.append((msg, kw))
        )
        svc = _FakeService(
            raise_on={"regenerate": ConflictError("harness owns the history")}
        )
        client = _client(svc)
        resp = client.post("/sessions/g/creatures/alice/regenerate", json={})
        assert resp.status_code == 409
        assert resp.json()["detail"] == "harness owns the history"
        assert seen == [
            (
                "regenerate refused",
                {
                    "operation": "regenerate",
                    "session_id": "g",
                    "creature_id": "cid",
                    "error": "harness owns the history",
                },
            )
        ]

    def test_history_conflict_logs_one_warning_with_context(self, monkeypatch):
        seen = []
        monkeypatch.setattr(
            chat_mod.logger, "warning", lambda msg, **kw: seen.append((msg, kw))
        )
        exc = HistoryMutationConflictError(
            "jobs running", code="jobs_running", data={"jobs": [{"id": "j1"}]}
        )
        svc = _FakeService(raise_on={"regenerate": exc})
        client = _client(svc)
        resp = client.post("/sessions/g/creatures/alice/regenerate", json={})
        assert resp.status_code == 409
        assert resp.json()["detail"]["code"] == "jobs_running"
        assert seen == [
            (
                "regenerate refused",
                {
                    "operation": "regenerate",
                    "session_id": "g",
                    "creature_id": "cid",
                    "error": "jobs running",
                },
            )
        ]


# ── edit_message ──────────────────────────────────────────────


class TestEditMessage:
    def test_success(self):
        client = _client(_FakeService(edit_returns=True))
        resp = client.post(
            "/sessions/g/creatures/alice/messages/0/edit",
            json={"content": "new text"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"

    def test_on_busy_reaches_the_service(self):
        svc = _FakeService(edit_returns=True)
        client = _client(svc)
        resp = client.post(
            "/sessions/g/creatures/alice/messages/0/edit",
            json={"content": "x", "on_busy": "clear"},
        )
        assert resp.status_code == 200
        assert svc.edit_kwargs["on_busy"] == "clear"

    def test_on_busy_defaults_to_reject(self):
        svc = _FakeService(edit_returns=True)
        client = _client(svc)
        resp = client.post(
            "/sessions/g/creatures/alice/messages/0/edit",
            json={"content": "x"},
        )
        assert resp.status_code == 200
        assert svc.edit_kwargs["on_busy"] == "reject"

    def test_history_conflict_returns_object_detail(self):
        exc = HistoryMutationConflictError(
            "turn active", code="turn_active", data={"turn": 3}
        )
        client = _client(_FakeService(raise_on={"edit_message": exc}))
        resp = client.post(
            "/sessions/g/creatures/alice/messages/0/edit",
            json={"content": "x"},
        )
        assert resp.status_code == 409
        assert resp.json()["detail"] == {
            "code": "turn_active",
            "message": "turn active",
            "turn": 3,
        }

    def test_with_content_list(self):
        client = _client(_FakeService(edit_returns=True))
        resp = client.post(
            "/sessions/g/creatures/alice/messages/0/edit",
            json={"content": [{"type": "text", "text": "x"}]},
        )
        assert resp.status_code == 200

    def test_not_edited(self):
        client = _client(_FakeService(edit_returns=False))
        resp = client.post(
            "/sessions/g/creatures/alice/messages/0/edit",
            json={"content": "x"},
        )
        assert resp.status_code == 409

    def test_keyerror(self):
        svc = _FakeService(raise_on={"edit_message": KeyError("no")})
        client = _client(svc)
        resp = client.post(
            "/sessions/g/creatures/alice/messages/0/edit",
            json={"content": "x"},
        )
        assert resp.status_code == 404

    def test_conflict_logs_one_warning_with_context(self, monkeypatch):
        seen = []
        monkeypatch.setattr(
            chat_mod.logger, "warning", lambda msg, **kw: seen.append((msg, kw))
        )
        svc = _FakeService(
            raise_on={"edit_message": ConflictError("harness owns the history")}
        )
        client = _client(svc)
        resp = client.post(
            "/sessions/g/creatures/alice/messages/0/edit",
            json={"content": "x"},
        )
        assert resp.status_code == 409
        assert resp.json()["detail"] == "harness owns the history"
        assert seen == [
            (
                "edit_message refused",
                {
                    "operation": "edit_message",
                    "session_id": "g",
                    "creature_id": "cid",
                    "error": "harness owns the history",
                },
            )
        ]


# ── rewind ────────────────────────────────────────────────────


class TestRewind:
    def test_success(self):
        client = _client(_FakeService())
        resp = client.post("/sessions/g/creatures/alice/messages/0/rewind")
        assert resp.status_code == 200
        assert resp.json()["status"] == "rewound"

    def test_keyerror(self):
        svc = _FakeService(raise_on={"rewind": KeyError("no")})
        client = _client(svc)
        resp = client.post("/sessions/g/creatures/alice/messages/0/rewind")
        assert resp.status_code == 404

    def test_conflict_logs_one_warning_with_context(self, monkeypatch):
        seen = []
        monkeypatch.setattr(
            chat_mod.logger, "warning", lambda msg, **kw: seen.append((msg, kw))
        )
        svc = _FakeService(
            raise_on={"rewind": ConflictError("harness owns the history")}
        )
        client = _client(svc)
        resp = client.post("/sessions/g/creatures/alice/messages/0/rewind")
        assert resp.status_code == 409
        assert resp.json()["detail"] == "harness owns the history"
        assert seen == [
            (
                "rewind refused",
                {
                    "operation": "rewind",
                    "session_id": "g",
                    "creature_id": "cid",
                    "error": "harness owns the history",
                },
            )
        ]


# ── history / branches ────────────────────────────────────────


class TestHistoryBranches:
    def test_history_creature(self):
        svc = _FakeService(history_returns={"messages": [{"role": "user"}]})
        client = _client(svc)
        resp = client.get("/sessions/g/creatures/alice/history")
        assert resp.status_code == 200
        assert resp.json()["messages"][0]["role"] == "user"

    def test_history_channel_route_uses_service(self):
        async def fake_channel_history_page(gid, name, **kwargs):
            assert (gid, name) == ("g", "chat-ch")
            assert kwargs.get("limit") == 400
            return {
                "events": [
                    {"type": "channel_message", "content": "from-w1"},
                    {"type": "channel_message", "content": "from-w2"},
                ]
            }

        svc = _FakeService()
        svc.channel_history_page = fake_channel_history_page
        client = _client(svc)
        resp = client.get("/sessions/g/creatures/ch:chat-ch/history")
        assert resp.status_code == 200
        body = resp.json()
        assert [event["content"] for event in body["events"]] == [
            "from-w1",
            "from-w2",
        ]

    def test_history_channel_around_a_message(self):
        asked = []

        async def page(gid, name, **kwargs):
            asked.append(kwargs.get("around"))
            if kwargs.get("around") == "gone":
                raise NotFoundError("message 'gone' is not in this channel")
            return {"events": []}

        svc = _FakeService()
        svc.channel_history_page = page
        client = _client(svc)
        url = "/sessions/g/creatures/ch:room/history"
        assert client.get(url, params={"around": "msg_1"}).status_code == 200
        assert client.get(url).status_code == 200
        assert client.get(url, params={"around": "gone"}).status_code == 404
        assert asked == ["msg_1", None, "gone"]

    def test_history_keyerror(self):
        svc = _FakeService(raise_on={"chat_history": KeyError("no")})
        client = _client(svc)
        resp = client.get("/sessions/g/creatures/alice/history")
        assert resp.status_code == 404

    def test_history_numeric_cursor_is_rejected(self):
        svc = _FakeService()
        client = _client(svc)
        resp = client.get("/sessions/g/creatures/alice/history?since_event_id=1")
        assert resp.status_code == 400
        assert "since_event_id" in resp.json()["detail"]
        assert svc.history_calls == 0

    def test_history_page_returns_bounded_events(self):
        svc = _FakeService(
            history_returns={
                "messages": [],
                "events": [{"event_id": 4, "type": "text"}],
            }
        )
        client = _client(svc)
        resp = client.get("/sessions/g/creatures/alice/history")
        assert resp.status_code == 200
        body = resp.json()
        assert [e["event_id"] for e in body["events"]] == [4]
        assert svc.history_calls == 1

    def test_event_fetch(self):
        svc = _FakeService()
        client = _client(svc)
        resp = client.get("/sessions/g/creatures/alice/events/7")
        assert resp.status_code == 200
        assert resp.json()["event"]["output"] == "full"

    def test_event_fetch_missing(self):
        svc = _FakeService(raise_on={"event": KeyError("event 99 not found")})
        client = _client(svc)
        resp = client.get("/sessions/g/creatures/alice/events/99")
        assert resp.status_code == 404

    def test_branches(self):
        svc = _FakeService(branches_returns=[{"t": 1}, {"t": 2}])
        client = _client(svc)
        resp = client.get("/sessions/g/creatures/alice/branches")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_branches_keyerror(self):
        svc = _FakeService(raise_on={"chat_branches": KeyError("no")})
        client = _client(svc)
        resp = client.get("/sessions/g/creatures/alice/branches")
        assert resp.status_code == 404


class TestRewindConflictDetail:
    def test_history_conflict_returns_object_detail(self):
        jobs = [{"id": "j9"}]
        exc = HistoryMutationConflictError(
            "jobs running", code="jobs_running", data={"jobs": jobs}
        )
        client = _client(_FakeService(raise_on={"rewind": exc}))
        resp = client.post("/sessions/g/creatures/alice/messages/5/rewind")
        assert resp.status_code == 409
        assert resp.json()["detail"] == {
            "code": "jobs_running",
            "message": "jobs running",
            "jobs": jobs,
        }

    def test_plain_conflict_keeps_string_detail(self):
        exc = ConflictError("busy")
        client = _client(_FakeService(raise_on={"rewind": exc}))
        resp = client.post("/sessions/g/creatures/alice/messages/5/rewind")
        assert resp.status_code == 409
        assert resp.json()["detail"] == "busy"


class TestSchemaDefaults:
    def test_regenerate_defaults(self):
        req = RegenerateRequest()
        assert req.on_busy == "reject"
        assert "on_jobs" not in RegenerateRequest.model_fields

    def test_edit_defaults(self):
        req = MessageEdit(content="x")
        assert req.on_busy == "reject"
        assert "on_jobs" not in MessageEdit.model_fields

    def test_all_on_busy_values_are_accepted(self):
        for busy in ("reject", "clear"):
            assert RegenerateRequest(on_busy=busy).on_busy == busy
            assert MessageEdit(content="x", on_busy=busy).on_busy == busy


class TestDisconnectCancellation:
    """on_busy="clear" mutations are cancelled when the client goes away."""

    def _fake_request(self, *, flip_after: int):
        state = {"polls": 0}

        class _Req:
            async def is_disconnected(self):
                state["polls"] += 1
                return state["polls"] > flip_after

        return _Req()

    async def test_helper_cancels_the_operation_on_disconnect(self):
        started = asyncio.Event()
        cancelled = []

        async def slow_mutation():
            started.set()
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                cancelled.append(True)
                raise

        req = self._fake_request(flip_after=2)
        out = await chat_mod.run_mutation_or_disconnect(
            req,
            slow_mutation(),
            operation_name="edit_message",
            session_id="g",
            creature_id="cid",
        )
        assert out is None
        assert cancelled == [True]

    async def test_cancelling_the_handler_cancels_the_operation(self):
        started = asyncio.Event()
        cancelled = []

        async def slow_mutation():
            started.set()
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                cancelled.append(True)
                raise

        req = self._fake_request(flip_after=1000)
        handler = asyncio.ensure_future(
            chat_mod.run_mutation_or_disconnect(
                req,
                slow_mutation(),
                operation_name="edit_message",
                session_id="g",
                creature_id="cid",
            )
        )
        await started.wait()
        handler.cancel()
        with pytest.raises(asyncio.CancelledError):
            await handler
        assert cancelled == [True]

    async def test_helper_returns_the_result_when_connected(self):

        async def quick_mutation():
            return {"status": "completed"}

        req = self._fake_request(flip_after=1000)
        out = await chat_mod.run_mutation_or_disconnect(
            req,
            quick_mutation(),
            operation_name="regenerate",
            session_id="g",
            creature_id="cid",
        )
        assert out == {"status": "completed"}

    async def test_helper_propagates_conflict_errors(self):
        exc = HistoryMutationConflictError(
            "jobs running", code="jobs_running", data={"jobs": []}
        )

        async def refused_mutation():
            raise exc

        req = self._fake_request(flip_after=1000)
        with pytest.raises(HistoryMutationConflictError):
            await chat_mod.run_mutation_or_disconnect(
                req,
                refused_mutation(),
                operation_name="edit_message",
                session_id="g",
                creature_id="cid",
            )

    async def test_helper_no_exception_leaks_from_cancellation(self):
        cancelled = []

        async def slow_mutation():
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                cancelled.append(True)
                raise

        req = self._fake_request(flip_after=1)
        out = await chat_mod.run_mutation_or_disconnect(
            req,
            slow_mutation(),
            operation_name="regenerate",
            session_id="g",
            creature_id="cid",
        )
        assert out is None
        assert cancelled == [True]

    def test_reject_path_never_polls_the_connection(self):
        polls = []

        class _Req:
            async def is_disconnected(self):
                polls.append(True)
                return True

        original = chat_mod.run_mutation_or_disconnect

        async def spy(request, operation, **kwargs):
            polls.append("helper-called")
            return await original(request, operation, **kwargs)

        chat_mod.run_mutation_or_disconnect = spy
        try:
            client = _client(_FakeService())
            resp = client.post(
                "/sessions/g/creatures/alice/messages/0/edit",
                json={"content": "x", "on_busy": "reject"},
            )
            assert resp.status_code == 200
            assert resp.json()["status"] == "completed"
        finally:
            chat_mod.run_mutation_or_disconnect = original
        assert polls == []

    def test_clear_path_runs_through_the_disconnect_helper(self):
        helper_calls = []
        original = chat_mod.run_mutation_or_disconnect

        async def spy(request, operation, **kwargs):
            helper_calls.append(kwargs["operation_name"])
            return await original(request, operation, **kwargs)

        chat_mod.run_mutation_or_disconnect = spy
        try:
            client = _client(_FakeService())
            resp = client.post(
                "/sessions/g/creatures/alice/messages/0/edit",
                json={"content": "x", "on_busy": "clear"},
            )
            assert resp.status_code == 200
            assert resp.json()["status"] == "completed"
            resp = client.post(
                "/sessions/g/creatures/alice/regenerate",
                json={"on_busy": "clear"},
            )
            assert resp.status_code == 200
            assert helper_calls == ["edit_message", "regenerate"]
        finally:
            chat_mod.run_mutation_or_disconnect = original
