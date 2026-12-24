"""What a request says reaches the creature: its text, its place and its wishes."""

import asyncio

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    chat,
    ctl,
    state,
    subagents,
)
from kohakuterrarium.errors import HistoryMutationConflictError, NotFoundError
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


class _Telling(LocalTerrariumService):
    """Keeps what each operation was asked; ``mutation`` stands for a long change."""

    def __init__(self, engine):
        super().__init__(engine)
        self.asked: list = []
        self.mutation = None

    async def interrupt(self, creature_id, *, send_now=False):
        self.asked.append(send_now)

    async def chat(self, creature_id, message):
        self.asked.append(message)
        for part in ("a", "b"):
            yield part

    async def _change(self, on_busy):
        self.asked.append(on_busy)
        if self.mutation is not None:
            return await self.mutation()
        return {
            "status": "completed",
            "request_id": "r",
            "turn_index": 0,
            "branch_id": 0,
            "parent_branch_path": [],
        }

    async def regenerate(self, creature_id, *, on_busy, **_):
        return await self._change(on_busy)

    async def edit_message(self, creature_id, index, content, *, on_busy, **_):
        return await self._change(on_busy)

    async def job_output(self, creature_id, job_id, after=None):
        return {"text": f"after {after}"} if job_id == "j1" else None

    async def stop_job(self, creature_id, job_id):
        return False

    async def channel_history_page(self, session_id, channel, **asked):
        if asked.get("around") == "gone":
            raise NotFoundError("message 'gone' is not in this channel")
        return {"events": [channel, asked["limit"], asked.get("around")]}

    async def set_working_dir(self, creature_id, folder):
        return folder


@pytest.fixture
async def alice():
    """A client below the address of a running creature, and what it was asked."""
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    service, app = _Telling(engine), FastAPI()
    app.dependency_overrides[get_service] = lambda: service
    for part in (chat, ctl, state, subagents):
        app.include_router(part.router)
    session = engine.get_creature("alice").graph_id
    transport = httpx.ASGITransport(app=app)
    base = f"http://kt/{session}/creatures/"
    async with httpx.AsyncClient(transport=transport, base_url=base) as client:
        client.service = service
        yield client
    await engine.shutdown()


async def test_text_and_parts_of_a_message(alice):
    parts = [{"type": "text", "text": "hi"}]
    for body, message in (({"message": "hi"}, "hi"), ({"content": parts}, parts)):
        answer = await alice.post("alice/chat", json=body)
        assert answer.json() == {"response": "ab"}
        assert alice.service.asked[-1] == message
    empty = await alice.post("alice/subagents/writer/send", json={"content": "  "})
    assert empty.status_code == 400


async def test_only_the_body_can_ask_to_send_now(alice):
    await alice.post("alice/interrupt?send_now=true")
    for body in ({}, {"send_now": False}, {"send_now": True}, {"send_now": "m1"}):
        await alice.post("alice/interrupt", json=body)
    assert alice.service.asked == [False, False, False, True, "m1"]


@pytest.mark.parametrize("route", ["alice/regenerate", "alice/messages/0/edit"])
async def test_a_change_of_the_history_waits_for_nothing_unless_asked(alice, route):
    for more, status in (
        ({}, 200),
        ({"on_busy": "clear"}, 200),
        ({"on_busy": "wait"}, 422),
    ):
        answer = await alice.post(route, json={"content": "x", **more})
        assert answer.status_code == status
    assert alice.service.asked == ["reject", "clear"]


async def test_the_output_of_a_job_and_jobs_that_are_not_there(alice):
    more = await alice.get("alice/jobs/j1/output?after=7")
    assert more.json() == {"text": "after 7"}
    assert (await alice.get("alice/jobs/no/output")).status_code == 404
    assert (await alice.post("alice/tasks/no/stop")).status_code == 404


async def test_a_worker_of_an_earlier_version_moves_the_creature_itself(alice):
    async def unknown(*_, **__):
        raise NodeOperationError("no such operation")

    alice.service.node_call = unknown
    answer = await alice.put("alice/working-dir", json={"path": "/new"})
    assert answer.json() == {"status": "saved", "pwd": "/new"}


@pytest.mark.parametrize("who", ["alice", "ch:room"])
@pytest.mark.parametrize(
    "asked", [{"paged": "false"}, {"limit": 0}, {"since_event_id": 0}]
)
async def test_a_whole_history_at_once_is_refused(alice, who, asked):
    assert (await alice.get(f"./{who}/history", params=asked)).status_code == 400


async def test_a_channel_is_read_around_a_message(alice):
    for asked, status in ((None, 200), ("msg_1", 200), ("gone", 404)):
        params = {"around": asked} if asked else {}
        answer = await alice.get("./ch:room/history", params=params)
        assert answer.status_code == status
        if status == 200:
            assert answer.json()["events"] == ["room", 400, asked]


class _Connection:
    """A client that is away from the start, or stays."""

    def __init__(self, away: bool):
        self._away = away

    async def is_disconnected(self) -> bool:
        return self._away


def _until_done(operation, *, away=False):
    return chat.run_mutation_or_disconnect(
        _Connection(away),
        operation,
        operation_name="regenerate",
        session_id="g",
        creature_id="cid",
    )


@pytest.mark.parametrize("ends", ["the client leaves", "the server stops"])
async def test_a_change_ends_with_who_waits_for_it(monkeypatch, ends):
    monkeypatch.setattr(chat, "_DISCONNECT_POLL_S", 0.001)
    started, stopped = asyncio.Event(), []

    async def change():
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.append(True)

    waiting = asyncio.create_task(
        _until_done(change(), away=ends == "the client leaves")
    )
    if ends == "the server stops":
        await started.wait()
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
    else:
        assert await waiting is None
    assert stopped == [True]


async def test_who_stays_gets_the_result_or_the_error():
    async def done():
        return "result"

    async def refused():
        raise HistoryMutationConflictError("jobs running", code="jobs_running", data={})

    assert await _until_done(done()) == "result"
    with pytest.raises(HistoryMutationConflictError):
        await _until_done(refused())
