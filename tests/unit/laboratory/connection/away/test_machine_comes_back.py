"""A machine that went on alone with a session the user went on with elsewhere.

When it is back there is one conversation with two branches: the one that went on is
shown, and a line where they part leads to what the machine did.
"""

import asyncio
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, HTTPException

from kohakuterrarium.api import node as api_node
from kohakuterrarium.api.deps import (
    get_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.routes.persistence import history, saved
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.persistence.resume.absent import (
    bring_back,
    missed_sessions,
    try_now,
)
from kohakuterrarium.api.routes.persistence.viewer import subagents
from kohakuterrarium.api.routes.sessions_v2 import active
from kohakuterrarium.api.routes.sessions_v2.creatures import (
    chat,
    command,
    subagents as live_subagents,
)
from kohakuterrarium.api.routes.sessions_v2.creatures.waiting import (
    TypedInput,
    send_input,
)
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.machines.answers import (
    TerrariumSessionAdapter,
    _worker_session,
)
from kohakuterrarium.session.conversation.chosen import load_persisted_branch_view
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.machines.parts import COMPLETE_KEY, PART_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terminal.ktui.remote.absence import absence_in
from kohakuterrarium.terrarium.service import history as live_history
from tests.helpers.machines.host_and_worker import another_worker, host_and_worker
from tests.helpers.sessions.slow_opening import being_opened
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(90)


@asynccontextmanager
async def _page(one):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: one.service
    app.dependency_overrides[get_service_factory] = lambda: lambda: one.service
    app.dependency_overrides[resolve_request_session_dir] = lambda: one.sessions
    app.include_router(subagents.router, prefix="/sessions")
    app.include_router(chat.router, prefix="/sessions")
    app.include_router(command.router, prefix="/sessions")
    app.include_router(active.router, prefix="/active")
    app.include_router(resume.router, prefix="/sessions")
    app.include_router(history.router, prefix="/sessions")
    app.include_router(saved.router, prefix="/sessions")
    app.include_router(live_subagents.router, prefix="/live")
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


def _work(store, job):
    """Have a sub-agent of the creature end its work ``job``."""
    talk = [{"role": "assistant", "content": f"did {job}"}]
    number = store.next_subagent_run("bay", "explore")
    store.save_subagent("bay", "explore", number, {"job_id": job}, talk)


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

    async def works(self, *jobs, live=True):
        """Wait until a page can read what these sub-agent runs did."""
        at = f"/sessions/{self.session_id}/subagents/conversation"
        if live:
            at = f"/live/{self.session_id}/creatures/{self.creature_id}"
            at += "/subagents/conversation"
        told = {}
        for _ in range(400):
            for job in jobs:
                asked = {"job_id": job, "parent": "bay"}
                answer = (await self.http.get(at, params=asked)).json()
                told[job] = [one["content"] for one in answer.get("messages", ())]
            if told == {job: [f"did {job}"] for job in jobs}:
                return
            await asyncio.sleep(0.05)
        raise AssertionError(told)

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
        [creature] = self.one.engine.list_creatures()
        there = creature.agent.session_store.load_conversation("bay")
        assert texts[-1] in [message["content"] for message in there]
        await wait_until(
            lambda: store(self.session_id).load_conversation("bay") == there,
            timeout=10,
            what="the conversation in the copy",
        )


@asynccontextmanager
async def _journey(tmp_path, monkeypatch):
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        session = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="bay"), on_node="w1"
        )
        creature_id = session.creatures[0]["creature_id"]
        it = _Journey(one, http, session.session_id, creature_id)
        [creature] = one.engine.list_creatures()
        # What only this machine says to its creatures.
        creature.agent.set_system_prompt_section("tides", "## Tides\n\nHigh at noon.")
        creature.agent.refresh_system_prompt()
        it.sent = (await it.say(one.engine, "together")).llm.call_log[-1]
        assert "High at noon." in it.sent[0]["content"]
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
        for job in ("alone a", "alone b"):
            _work(away.session_store, job)
        await it.resume("_host")
        here = one.node.engine
        goes_on = await it.say(here, "here 1")
        store = goes_on.session_store
        # The model reads the same beginning, which its service has in the cache.
        import difflib

        a, b = it.sent[0]["content"], goes_on.llm.call_log[-1][0]["content"]
        assert not list(
            difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0)
        ), chr(10).join(
            difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0)
        )
        assert goes_on.llm.call_log[-1][: len(it.sent)] == it.sent
        _work(store, "here a")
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
        await it.works("alone a", "alone b", "here a")
        _work(store, "here b")
        await it.works("alone a", "alone b", "here a", "here b")

        # What is said next goes on where the page is.
        await it.say(here, "here 2")
        assert (await it.shown())[0] == ["together", "here 1", "here 2"]
        # It stays shown when the session is stopped, and resumed.
        await it.stop()
        texts, lines = await it.saved()
        assert (texts, len(lines)) == (["together", "here 1", "here 2"], 1)
        await it.works("alone a", "alone b", "here a", "here b", live=False)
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
        away = await it.say(it.one.engine, "alone 1", "alone 2")
        _work(away.session_store, "alone a")
        await it.resume("_host")
        async with being_opened(away.session_store.path, monkeypatch):
            await it.back(True)
            texts, [line] = await it.lines(1, it.shown)
            await it.works("alone a")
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
        _work((await it.say(one.engine, "alone 1")).session_store, "alone 1")
        await it.resume("_host")
        _work((await it.say(one.node.engine, "here 1")).session_store, "here 1")
        await it.stop()
        await it.back(True)

        texts, _ = await it.lines(1, it.saved)
        assert texts == ["together", "here 1"]
        await it.works("alone 1", "here 1", live=False)

        # The machine gets the session back, leaves again, and a third one goes on.
        await it.resume("w1")
        await it.say(one.engine, "on w1")
        await it.mirrored("together", "here 1", "alone 1", "on w1")
        async with another_worker(one, "w2", tmp_path / "w2") as w2:
            await one.leave()
            away = await it.say(one.engine, "alone again")
            _work(away.session_store, "alone again")
            await it.resume("w2")
            there = (await it.say(w2, "on w2")).session_store
            _work(there, "on w2")
            await it.back(False)
            texts, [first, second] = await it.lines(2, it.shown)
            assert texts == ["together", "here 1", "on w1", "on w2"]
            assert (first["turn"], second["turn"]) == (2, 4)
            jobs = ["alone 1", "here 1", "alone again", "on w2"]
            await it.works(*jobs)
            # The third machine does not know the numbers that were given here.
            _work(there, "on w2 later")
            await it.works(*jobs, "on w2 later", live=False)
            await it.works(*jobs, "on w2 later")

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


async def test_the_machine_has_it_again_before_its_sub_agents_are_there(
    tmp_path, monkeypatch
):
    send, go_on = _worker_session.send_left_runs, asyncio.Event()

    async def later(*args):
        await go_on.wait()
        return await send(*args)

    monkeypatch.setattr(_worker_session, "send_left_runs", later)
    async with _journey(tmp_path, monkeypatch) as it:
        await it.one.leave()
        _work((await it.say(it.one.engine, "alone 1")).session_store, "alone 1")
        await it.resume("_host")
        await it.say(it.one.node.engine, "here 1")
        await it.back(True)
        await it.lines(1, it.shown)
        await it.stop()
        await it.resume("w1")
        go_on.set()
        await it.works("alone 1")


async def test_the_session_is_no_more(tmp_path, monkeypatch):
    """What the machine did alone, and its sub-agents, are a saved session.

    That one stays as it is when the machine sends the same again.
    """
    async with host_and_worker(tmp_path, monkeypatch) as one, _page(one) as http:
        part = {"id": ".part-0123456789", "session_id": "gone", "machine": "w1"}
        folder = one.service.mirror.parts_folder
        folder.mkdir(parents=True, exist_ok=True)

        async def sent():
            for name in (part["id"], f"{part['id']}-runs"):
                store = SessionStore(folder / f"{name}.kohakutr")
                store.init_meta(name, "agent", "/c", "/w", ["bay"])
                done = {"on_node": "w1", PART_KEY: part, COMPLETE_KEY: True}
                store.meta.update(done)
                if name == part["id"]:
                    said = {"content": "alone"}
                    store.append_event("bay", "user_message", said, turn_index=1)
                else:
                    _work(store, "alone")
                store.close()
            await one.restart_host()
            await wait_until(lambda: not [*folder.glob("*.kohakutr")], timeout=20)

        await sent()
        it = _Journey(one, http, "gone-fork-01234567", "")
        await it.works("alone", live=False)
        store = SessionStore(one.sessions / "mirror" / f"{it.session_id}.kohakutr")
        store.append_event("bay", "user_message", {"content": "since"}, turn_index=2)
        store.close()
        await sent()
        await it.works("alone", live=False)
        assert (await it.saved())[0] == ["alone", "since"]


async def test_a_member_is_listed_all_the_time_its_machine_starts_again(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        started = [
            await lifecycle.start_creature(
                one.service, config=AgentConfig(name=name), on_node=where
            )
            for name, where in (("lead", "_host"), ("bay", "w1"))
        ]
        ends = [session.creatures[0]["creature_id"] for session in started]
        await one.service.connect(*ends, channel="room")
        lead, bay = (session.session_id for session in started)
        await wait_until(lambda: one.service.mirror.path_of(bay).exists(), timeout=10)
        away, back = [("bay", False), ("lead", True)], [("bay", True), ("lead", True)]
        seen = []

        async def look():
            while seen[-1:] != [back]:
                rows = await one.http.get(f"/sessions/active/{lead}/creatures")
                there = sorted((r["name"], "away_since" not in r) for r in rows.json())
                if there not in seen[-1:]:
                    seen.append(there)
                await asyncio.sleep(0)

        await one.leave()
        looking = asyncio.create_task(look())
        await one.restart_worker()
        await asyncio.wait_for(looking, 20)
        assert seen == [away, back]


@pytest.mark.parametrize("leaves", ["while it comes back", "while that is undone"])
async def test_a_machine_that_leaves_again_is_not_brought_anything_any_more(
    leaves, tmp_path, monkeypatch
):
    """What was begun for it cannot be undone there; nothing goes on for it either."""
    taken_in, reached, goes_on = [], threading.Event(), threading.Event()
    take_in, write = api_node.take_in, resume._persist_remote_workspace_meta

    async def told_how_it_ends(service, node):
        try:
            await take_in(service, node)
        except asyncio.CancelledError:
            taken_in.append("cancelled")
            raise
        taken_in.append("whole")

    def slow_write(*args, **kwargs):
        reached.set()
        goes_on.wait(20)
        return write(*args, **kwargs)

    def no_write(*_args, **_kwargs):
        raise OSError("the disk is full")

    async def slow_undoing(_adapter, _body):
        reached.set()
        await asyncio.to_thread(goes_on.wait, 20)
        return {"ok": True}

    monkeypatch.setattr(api_node, "take_in", told_how_it_ends)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        started = [
            await lifecycle.start_creature(
                one.service, config=AgentConfig(name=name), on_node=where
            )
            for name, where in (("lead", "_host"), ("bay", "w1"))
        ]
        ends = [session.creatures[0]["creature_id"] for session in started]
        await one.service.connect(*ends, channel="room")
        copy = one.service.mirror.path_of(started[1].session_id)
        await wait_until(copy.exists, timeout=10)
        await one.leave()
        is_undone = leaves == "while that is undone"
        writes = no_write if is_undone else slow_write
        monkeypatch.setattr(resume, "_persist_remote_workspace_meta", writes)
        monkeypatch.setattr(
            TerrariumSessionAdapter, "_op_rollback_resume", slow_undoing
        )
        try:
            await one.restart_worker()
            await wait_until(reached.is_set, timeout=10, what="the return of bay")
            await one.leave()
        finally:
            goes_on.set()
        await wait_until(lambda: len(taken_in) == 2, timeout=10, what="its end")
        assert taken_in == ["whole", "cancelled"]


@asynccontextmanager
async def _one_copy_is_broken(tmp_path, monkeypatch, *, not_yet=False):
    """A team of a creature here and two of a machine that is away, and one alone there;
    the copy of one member, the first by its id, cannot be read, or ``not_yet``. The
    sessions by role."""
    async with host_and_worker(tmp_path, monkeypatch) as one:

        async def start(name, where="w1"):
            session = await lifecycle.start_creature(
                one.service, config=AgentConfig(name=name), on_node=where
            )
            return session.session_id, session.creatures[0]["creature_id"]

        lead, alone = await start("lead", "_host"), await start("alone")
        broken, whole = sorted([await start("bay"), await start("fern")])
        for _, creature in (broken, whole):
            await one.service.connect(lead[1], creature, channel="room")
        mirror = one.service.mirror
        copies = [mirror.path_of(sid) for sid, _ in (broken, whole, alone)]
        await wait_until(lambda: all(copy.exists() for copy in copies), timeout=10)
        await one.leave()
        if not not_yet:
            mirror.release(broken[0])
            copies[0].write_bytes(b"broken" * 1000)
        yield one, lead[0], alone[0], broken[0], whole[0]


async def _team_of(one, lead):
    """The creatures a page shows in the team of ``lead``, by their session."""
    rows = (await one.http.get(f"/sessions/active/{lead}/creatures")).json()
    return {row["graph_id"]: row for row in rows}


async def test_a_copy_that_nobody_can_read_keeps_only_itself_away(
    tmp_path, monkeypatch
):
    broken_copy = _one_copy_is_broken(tmp_path, monkeypatch)
    async with broken_copy as (one, lead, alone, broken, whole):
        await one.restart_worker()

        def back():
            return {graph.graph_id for graph in one.engine.list_graphs()}

        await wait_until(lambda: back() == {whole, alone}, timeout=10, what="both")
        team = await _team_of(one, lead)
        assert team.keys() == {lead, broken, whole}
        assert "is damaged" in team[broken]["return_failed"]["error"]
        assert "return_failed" not in team[whole]


@pytest.mark.parametrize("broken_is", ["another", "the one asked for", "the one here"])
async def test_a_team_opens_without_the_one_that_nobody_can_read(
    tmp_path, monkeypatch, broken_is
):
    """The user opens it as the page does."""
    monkeypatch.setenv("KT_AUTO_RESUME", "0")
    here = broken_is == "the one here"
    broken_copy = _one_copy_is_broken(tmp_path, monkeypatch, not_yet=here)
    async with broken_copy as (one, _lead, _alone, broken, _whole):
        [store] = one.node.engine._session_stores.values()
        saved = Path(store.path)
        await one.restart_host()
        if here:
            saved.write_bytes(b"broken" * 1000)
        copy = saved if here else one.service.mirror.path_of(broken)
        name = broken if broken_is == "the one asked for" else saved.stem
        await one.restart_worker()
        check = await one.http.post(f"/sessions/{name}/resume/preflight", json={})
        assert check.status_code == 200 and check.json()["ready"], check.text
        members = [
            {"sid": part["sid"], "on_node": part["on_node"]}
            for part in check.json()["members"]
        ]
        # The page names the machine of the one it asks for.
        asked = {"members": members} | ({"on_node": "w1"} if name == broken else {})
        opened = await one.http.post(f"/sessions/{name}/resume", json=asked)
        assert opened.status_code == 200, opened.text
        rows = (await _team_of(one, opened.json()["instance_id"])).values()
        [row] = [r for r in rows if "return_failed" in r]
        assert row["return_failed"]["path"] == str(copy)
        # A terminal promises a message only to one whose machine takes it later.
        hint = absence_in(row).input_hint(row["name"])
        assert ("not reachable" in hint) is here
        # The page shows the reason in its own language.
        said = row["return_failed"]["said"]
        assert "已損壞" in said["zh-TW"] and copy.name in said["zh-TW"]
        [place] = missed_sessions(one.service)
        why = await try_now(one.service, place)
        assert why is not None and "damaged" in why.error
        if here:
            # A message for one of this computer is not kept: nothing brings it there.
            words, sid = TypedInput(content="Hi", event_id="1"), opened.json()
            with pytest.raises(HTTPException) as refused:
                await send_input(
                    sid["instance_id"], saved.stem, words, one.service, None
                )
            assert refused.value.detail == why.error
        assert len(one.engine.list_graphs()) + len(one.node.engine.list_graphs()) == 2


async def test_a_copy_that_nobody_can_read_does_not_part_a_team(tmp_path, monkeypatch):
    """The server starts again while the machine is still away."""
    broken_copy = _one_copy_is_broken(tmp_path, monkeypatch)
    async with broken_copy as (one, lead, _alone, broken, whole):
        [store] = one.node.engine._session_stores.values()
        saved = Path(store.path)
        await one.restart_host()
        await resume_session(one.service, saved, restore_runs=False)
        await bring_back(one.service, saved)
        team = await _team_of(one, lead)
        assert {sid for sid, row in team.items() if "away_since" in row} == {
            broken,
            whole,
        }
