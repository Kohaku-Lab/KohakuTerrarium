"""A machine that went on alone with a session the user went on with elsewhere.

When it is back there is one conversation with two branches: the one that went on is
shown, and a line where they part leads to what the machine did.
"""

import asyncio
import threading
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import (
    get_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.routes.persistence import history, saved
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.sessions_v2 import active
from kohakuterrarium.api.routes.sessions_v2.creatures import chat, command
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.service import history as live_history
from tests.helpers.host_and_worker import another_worker, host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(90)


@asynccontextmanager
async def _page(one):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: one.service
    app.dependency_overrides[get_service_factory] = lambda: lambda: one.service
    app.dependency_overrides[resolve_request_session_dir] = lambda: one.sessions
    app.include_router(chat.router, prefix="/sessions")
    app.include_router(command.router, prefix="/sessions")
    app.include_router(active.router, prefix="/active")
    app.include_router(resume.router, prefix="/sessions")
    app.include_router(history.router, prefix="/sessions")
    app.include_router(saved.router, prefix="/sessions")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        yield http


def _users(events, view):
    view = {int(turn): branch for turn, branch in (view or {}).items()}
    messages = replay_conversation(events, branch_view=view)
    return [
        one["content"]
        for one in messages
        if one["role"] == "user" and "[system]" not in one["content"]
    ]


def _lines(events):
    return [event for event in events if event["type"] == "file_note"]


class _Journey:
    def __init__(self, one, http, session_id, creature_id):
        self.one, self.http = one, http
        self.session_id, self.creature_id = session_id, creature_id

    async def say(self, engine, *texts):
        """Talk to the creature that ``engine`` runs."""
        [creature] = engine.list_creatures()
        for text in texts:
            assert (await creature.run(text, timeout=10)).ok
        return creature.agent

    async def shown(self):
        """The user's messages a page shows of the running session, and its lines."""
        at = f"/sessions/{self.session_id}/creatures/{self.creature_id}/history"
        page = (await self.http.get(at)).json()
        return _users(page["events"], page["branch_view"]), _lines(page["events"])

    async def saved(self):
        """The same of the session once it is stopped."""
        at = f"/sessions/{self.session_id}/history/bay"
        page = (await self.http.get(at, params={"paged": True})).json()
        return _users(page["events"], page["branch_view"]), _lines(page["events"])

    async def lines(self, count, read):
        """What ``read`` answers once it has so many lines."""
        for _ in range(400):
            texts, lines = await read()
            if len(lines) == count:
                return texts, lines
            await asyncio.sleep(0.05)
        raise AssertionError(f"{len(lines)} lines instead of {count}: {texts}")

    async def resume(self, node):
        answer = await self.http.post(
            f"/sessions/{self.session_id}/resume", json={"on_node": node}
        )
        assert answer.status_code == 200, answer.text
        [creature] = answer.json()["session"]["creatures"]
        self.creature_id = creature["creature_id"]

    async def stop(self):
        await lifecycle.stop_session(self.one.service, self.session_id)

    async def back(self, restarted):
        await (self.one.restart_worker() if restarted else self.one.come_back())

    async def mirrored(self, *texts):
        """Wait until the host's copy has the messages."""
        store = self.one.service.mirror.store_for
        await wait_until(
            lambda: [
                e["content"]
                for e in store(self.session_id).get_events("bay")
                if e["type"] == "user_message"
            ]
            == list(texts),
            timeout=10,
        )


@asynccontextmanager
async def _journey(tmp_path, monkeypatch):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        session = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="bay"), on_node="w1"
        )
        creature_id = session.creatures[0]["creature_id"]
        it = _Journey(one, http, session.session_id, creature_id)
        await it.say(one.engine, "together")
        await it.mirrored("together")
        yield it


@pytest.mark.parametrize("restarted", [False, True], ids=["runs on", "restarted"])
async def test_both_sides_wrote(tmp_path, monkeypatch, restarted):
    async with _journey(tmp_path, monkeypatch) as it:
        one = it.one
        await one.leave()
        away = await it.say(one.engine, "alone 1", "alone 2")
        picture = away.session_store.write_artifact("made/away.png", b"away")
        assert picture.exists()
        await it.resume("_host")
        here = one.node.engine
        store = (await it.say(here, "here 1")).session_store
        # A page asks before the machine is back, and is answered after its records.
        read, asked, go_on = (
            live_history.history_page,
            threading.Event(),
            threading.Event(),
        )

        def held(*args, **kwargs):
            asked.set()
            go_on.wait(60)
            return read(*args, **kwargs)

        monkeypatch.setattr(live_history, "history_page", held)
        early = asyncio.create_task(it.shown())
        assert await asyncio.to_thread(asked.wait, 10)
        await it.back(restarted)
        await wait_until(lambda: _lines(store.get_events("bay")), timeout=20)
        go_on.set()
        texts, [line] = await early
        assert texts == ["together", "here 1"]
        assert await it.shown() == (texts, [line])
        assert (line["machine"], line["messages"], line["turn"]) == ("w1", 4, 2)
        assert line["since"] < line["until"]
        assert not one.engine.list_graphs()
        # One conversation: no second session, here or in the list.
        files = {p.name.partition(".")[0] for p in one.sessions.rglob("*.kohakutr*")}
        assert files - {""} == {it.session_id}
        kept = here.get_creature(it.creature_id).agent.session_store.artifacts_dir
        assert (kept / "made" / "away.png").read_bytes() == b"away"

        # What is said next goes on where the page is.
        await it.say(here, "here 2")
        assert (await it.shown())[0] == ["together", "here 1", "here 2"]
        # It stays shown when the session is stopped, and resumed.
        await it.stop()
        texts, lines = await it.saved()
        assert (texts, len(lines)) == (["together", "here 1", "here 2"], 1)
        await it.resume("_host")
        agent = here.get_creature(it.creature_id).agent
        said = [m["content"] for m in agent.conversation_history if m["role"] == "user"]
        assert said == ["together", "here 1", "here 2"]

        # The line leads to the other branch, which goes on like any other.
        turn, branch = line["last"]
        await agent.select_branch(turn, branch)
        assert (await it.shown())[0] == ["together", "alone 1", "alone 2"]
        told_model = agent.conversation_history[-1]["content"]
        assert "'w1'" in told_model
        await it.say(here, "after")
        assert (await it.shown())[0] == ["together", "alone 1", "alone 2", "after"]
        await agent.select_branch(line["turn"], line["here"])
        assert (await it.shown())[0] == ["together", "here 1", "here 2"]


async def test_nothing_was_said_here_meanwhile(tmp_path, monkeypatch):
    async with _journey(tmp_path, monkeypatch) as it:
        await it.one.leave()
        await it.say(it.one.engine, "alone 1", "alone 2")
        await it.resume("_host")
        await it.back(True)

        texts, [line] = await it.lines(1, it.shown)
        assert texts == ["together", "alone 1", "alone 2"]
        assert line["here"] is None
        here = it.one.node.engine
        said = (await it.say(here, "after")).conversation_history
        said = [m["content"] for m in said if m["role"] == "user"]
        assert said[:3] == ["together", "alone 1", "alone 2"]
        # The creature is told where its files are together with the next message.
        assert "'w1'" in said[3] and said[3].endswith("after")


async def test_the_session_is_stopped_or_elsewhere_and_the_machine_leaves_again(
    tmp_path, monkeypatch
):
    async with _journey(tmp_path, monkeypatch) as it:
        one = it.one
        await one.leave()
        await it.say(one.engine, "alone 1")
        await it.resume("_host")
        await it.say(one.node.engine, "here 1")
        await it.stop()
        await it.back(True)

        texts, _ = await it.lines(1, it.saved)
        assert texts == ["together", "here 1"]

        # The machine gets the session back, leaves again, and a third one goes on.
        await it.resume("w1")
        await it.say(one.engine, "on w1")
        await it.mirrored("together", "here 1", "alone 1", "on w1")
        async with another_worker(one, "w2", tmp_path / "w2") as w2:
            await one.leave()
            await it.say(one.engine, "alone again")
            await it.resume("w2")
            await it.say(w2, "on w2")
            await it.back(False)
            texts, [first, second] = await it.lines(2, it.shown)
            assert texts == ["together", "here 1", "on w1", "on w2"]
            assert (first["turn"], second["turn"]) == (2, 4)

            def kept():
                """What the copy of this computer shows."""
                copy = one.service.mirror.store_for(it.session_id)
                events = copy.get_events("bay")
                view = load_persisted_branch_view(copy, "bay")
                return _users(events, view), _lines(events)

            await wait_until(lambda: len(kept()[1]) == 2, timeout=10)
            assert kept()[0] == texts
            agent = w2.get_creature(it.creature_id).agent
            await agent.select_branch(*second["last"])
            assert (await it.shown())[0] == [
                "together",
                "here 1",
                "on w1",
                "alone again",
            ]
            await wait_until(lambda: kept()[0][-1] == "alone again", timeout=10)
            # The copy of this computer has all of it, for the next resume.
            store = agent.session_store
            await wait_until(
                lambda: one.service.mirror.store_for(it.session_id).event_ends()
                == store.event_ends(),
                timeout=10,
            )
        # Its own file was not touched, and nothing is sent a second time.
        await one.leave()
        await it.back(True)
        file = SessionStore.open_readonly(one.there / f"{it.session_id}.kohakutr")
        try:
            assert _users(file.get_events("bay"), None) == ["together", "alone 1"]
        finally:
            file.close(update_status=False)
