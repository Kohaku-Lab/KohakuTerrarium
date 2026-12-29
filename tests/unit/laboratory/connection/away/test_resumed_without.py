"""A team is resumed while one of its machines is away: it is whole once that is back."""

import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from kohakuterrarium.api import deps
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.restore.boot import restore_on_boot
from kohakuterrarium.api.routes.persistence.resume import absent, resume
from kohakuterrarium.api.routes.sessions_v2.creatures import waiting
from kohakuterrarium.builtins.tools.ask.tool import AskTool
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.machines.answers import (
    TerrariumOutputWireAdapter,
    TerrariumSessionAdapter,
)
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session import run_state
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.multi_node.channels.subscribing import SubscribesOthers
from kohakuterrarium.terrarium.multi_node.group.host import GroupHost
from kohakuterrarium.terrarium.multi_node.names import graph_homes
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.tools.context import waiting_messages
from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool
from kohakuterrarium.terrarium.wiring.wiring import install_output_wiring_resolver
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.two_workers import read_by
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


BOTH = {"lead": True, "far": True}


@asynccontextmanager
async def _team(tmp_path, monkeypatch):
    """``lead`` on the host, whose channel ``far`` on w1 hears; both said something."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        service, ends = one.service, []
        for name, where in (("lead", "_host"), ("far", "w1")):
            session = await lifecycle.start_creature(
                service, config=AgentConfig(name=name), on_node=where
            )
            ends.append(session.creatures[0]["creature_id"])
        copy = service.mirror.path_of(session.session_id)
        await wait_until(copy.exists)
        await service.connect(*ends, channel="plan")
        await service.saved_teams.settled()
        assert await _until_whole(one) == []
        for engine in (one.node.engine, one.engine):
            [creature] = engine.list_creatures()
            assert (await creature.run("Hello", timeout=10)).ok
        yield one


async def _shown(one):
    """Who is in the team, and whether it is there, as a page shows it."""
    [row] = (await one.http.get("/sessions/active")).json()
    whole = await one.http.get(f"/sessions/active/{row['session_id']}")
    return {c["name"]: "away_since" not in c for c in whole.json()["creatures"]}


async def _until_whole(one):
    """What was shown until both are there, but for who is missing in it as away."""
    seen = []
    async with asyncio.timeout(40):
        while (now := await _shown(one)) != BOTH:
            seen.append(now)
            await asyncio.sleep(0.05)
    return [now for now in seen if now.keys() != BOTH.keys()]


@pytest.fixture
def connected_again(monkeypatch):
    """The machines are told to hear each other's channels only while this is set."""
    allowed, tell = asyncio.Event(), SubscribesOthers.proxy_subscribe
    allowed.set()

    async def later(self, *args, **kwargs):
        await allowed.wait()
        return await tell(self, *args, **kwargs)

    monkeypatch.setattr(SubscribesOthers, "proxy_subscribe", later)
    return allowed


@pytest.fixture
def entering(monkeypatch):
    """The host goes on from a list with a session that it has not entered yet only once
    ``seen`` is set; ``listed`` says that it has such a list."""
    step = SimpleNamespace(listed=asyncio.Event(), seen=asyncio.Event())
    list_all = MultiNodeTerrariumService.list_creatures

    async def held_after(self, *args, **kwargs):
        listed = await list_all(self, *args, **kwargs)
        if step.armed and graph_homes(self).keys() - meta_for(self).keys():
            step.listed.set()
            await step.seen.wait()
        return listed

    step.armed = False
    monkeypatch.setattr(MultiNodeTerrariumService, "list_creatures", held_after)
    return step


async def _use(creature, tool, tmp_path, **args):
    context = ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=tmp_path,
        agent=creature.agent,
        environment=creature.agent.environment,
    )
    return await tool()._execute(args, context=context)


def _comes_back_during_the_resume(one, monkeypatch):
    expect = resume.expect_members

    async def come_back_first(*args, **kwargs):
        await one.come_back()
        joining = one.service._record.joining
        await wait_until(lambda: not joining)
        return await expect(*args, **kwargs)

    monkeypatch.setattr(resume, "expect_members", come_back_first)


@pytest.mark.parametrize(
    "back", ["runs on", "restarted", "during the resume", "after the host"]
)
async def test_who_was_missing_comes_back_with_its_machine(
    tmp_path, monkeypatch, back, connected_again, entering
):
    """Fault: the first list of a machine whose program had run on, or that was back
    before the resume ended, took its member out of the team. What was said to it before
    the channel was connected again stood aside as if it were for nobody. Between the
    list that names it and its entry in the registry it was neither there nor away."""
    async with _team(tmp_path, monkeypatch) as one:
        [lead] = one.node.engine.list_creatures()
        if back == "after the host":
            await one.leave()
            await one.restart_host()
        else:
            await lifecycle.stop_session(one.service, lead.graph_id)
            await wait_until(lambda: not one.engine.list_creatures())
            await one.leave()

        connected_again.clear()
        if back == "during the resume":
            _comes_back_during_the_resume(one, monkeypatch)
        [saved] = one.sessions.glob("*.kohakutr")
        entering.armed = True
        answer = await one.http.post(f"/sessions/{saved.stem}/resume", json={})
        assert answer.status_code == 200, answer.text
        assert [c["name"] for c in answer.json()["absent"]] == ["far"]
        if back in ("runs on", "after the host"):
            await one.come_back()
        elif back == "restarted":
            await one.restart_worker()
        looks = asyncio.create_task(_until_whole(one))
        listed = asyncio.create_task(entering.listed.wait())
        await asyncio.wait({looks, listed}, return_when=asyncio.FIRST_COMPLETED)
        listed.cancel()
        # On a slow computer the session may be entered before anybody lists it.
        if entering.listed.is_set():
            [row] = (await one.http.get("/sessions/active")).json()
            assert (row["creatures"], await _shown(one)) == (2, BOTH)
        entering.seen.set()
        assert await looks == []

        [lead], [far] = one.node.engine.list_creatures(), one.engine.list_creatures()
        said = {"channel": "plan", "message": "a word to you"}
        assert not (await _use(lead, SendChannelTool, tmp_path, **said)).error
        connected_again.set()
        await wait_until(lambda: "a word to you" in read_by(far))


@pytest.mark.parametrize("back", ["runs on", "during the resume"])
async def test_what_is_said_while_it_comes_back_arrives_once_in_order(
    tmp_path, monkeypatch, back
):
    """Fault: a direct message or an output from before the team was whole was refused or
    dropped, and what the user typed or answered to one that was just coming back was not
    found."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with _team(tmp_path, monkeypatch) as one:
        [lead], [far] = one.node.engine.list_creatures(), one.engine.list_creatures()
        session_id, far_id = lead.graph_id, far.creature_id
        asked = await _use(far, AskTool, tmp_path, title="Which colour?", wait=False)
        question = asked.metadata["question"]["version"]
        await lifecycle.stop_session(one.service, session_id)
        await wait_until(lambda: not one.engine.list_creatures())
        await one.leave()
        if back == "during the resume":
            _comes_back_during_the_resume(one, monkeypatch)
        said, answers, over, shown = {}, [], asyncio.Event(), asyncio.Event()

        async def on_the_channel(text, me):
            sent = await _use(
                me, SendChannelTool, tmp_path, channel="plan", message=text
            )
            assert not sent.error and "not_delivered_to" not in sent.output

        async def directly(text, me):
            sent = await _use(me, GroupSendTool, tmp_path, to="far", message=text)
            assert not sent.error, sent.error
            answers.append(json.loads(sent.output))

        async def by_wire(text, me):
            wires = install_output_wiring_resolver(one.node.engine)
            await wires.emit(
                source=me.creature_id,
                content=text,
                source_event_type="user_input",
                turn_index=1,
                entries=[OutputWiringEntry(to="far")],
            )

        async def by_the_user(text, _me):
            await shown.wait()
            typed = waiting.TypedInput(content=text, event_id=text)
            await waiting.send_input(
                session_id, far_id, typed, one.service, CommandAuthority()
            )

        async def answered():
            await shown.wait()
            words = {"action_id": "submit", "values": {"text": "as blue as the sea"}}
            answer = {"type": "ui_reply", "event_id": question, **words}
            given = waiting.GivenAnswers(answers=[answer])
            await waiting.send_answers(
                session_id, far_id, given, one.service, CommandAuthority()
            )

        async def talk(way):
            while not over.is_set():
                me = next(iter(one.node.engine.list_creatures()), None)
                if me is not None and me.is_running:
                    texts = said.setdefault(way.__name__, [])
                    texts.append(f"<{way.__name__} {len(texts)}>")
                    await way(texts[-1], me)
                await asyncio.sleep(0.1)

        ways = on_the_channel, directly, by_wire, by_the_user
        talks = [asyncio.create_task(talk(way)) for way in ways]
        talks.append(asyncio.create_task(answered()))
        [saved] = one.sessions.glob("*.kohakutr")
        answer = await one.http.post(f"/sessions/{saved.stem}/resume", json={})
        assert answer.status_code == 200, answer.text
        shown.set()
        if back == "runs on":
            await one.come_back()
        await _until_whole(one)
        await asyncio.sleep(0.2)
        over.set()
        await asyncio.gather(*talks)
        # The host is there and runs who asks: it is not what the message waits for.
        assert "the host" not in {one.get("held_for") for one in answers}
        if back == "during the resume":
            waited = [one for one in answers if one.get("team_comes_back")]
            assert waited and not any(one["delivered"] for one in waited)

        [far] = one.engine.list_creatures()
        last = ["as blue as the sea", *(texts[-1] for texts in said.values())]
        await wait_until(lambda: all(text in read_by(far) for text in last))
        read = read_by(far)
        assert read.count(last[0]) == 1
        for texts in said.values():
            assert [read.count(text) for text in texts] == [1] * len(texts)
            assert texts == sorted(texts, key=read.index)


@pytest.mark.parametrize("end", ["comes back", "does not start", "leaves again"])
async def test_a_word_to_nobody_comes_back_to_its_sender(tmp_path, monkeypatch, end):
    """Fault: a message to a wrong name, sent while a member was just being brought
    back, waited without end when that one did not come back. One to a member that its
    machine went on starting after it had left was given up."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    halfway, go_on = asyncio.Event(), asyncio.Event()
    starts, tried, relayed = asyncio.Event(), asyncio.Event(), asyncio.Event()
    start_agent, bring = Creature._start_agent, GroupHost.deliver
    inject = TerrariumOutputWireAdapter._op_inject

    async def start_later(creature, *args):
        if halfway.is_set():
            await starts.wait()
        await start_agent(creature, *args)

    async def inject_and_tell(*args):
        answer = await inject(*args)
        relayed.set()
        return answer

    async def bring_and_tell(*args):
        answer = await bring(*args)
        tried.set()
        return answer

    monkeypatch.setattr(Creature, "_start_agent", start_later)
    monkeypatch.setattr(GroupHost, "deliver", bring_and_tell)
    monkeypatch.setattr(TerrariumOutputWireAdapter, "_op_inject", inject_and_tell)
    answer_of = TerrariumSessionAdapter._dispatch

    async def slowly(self, message):
        if message.type == "resume":
            halfway.set()
            await go_on.wait()
            if end == "does not start":
                raise RuntimeError("it does not start")
        return await answer_of(self, message)

    monkeypatch.setattr(TerrariumSessionAdapter, "_dispatch", slowly)
    async with _team(tmp_path, monkeypatch) as one:
        [lead] = one.node.engine.list_creatures()
        await lifecycle.stop_session(one.service, lead.graph_id)
        await wait_until(lambda: not one.engine.list_creatures())
        await one.leave()
        _comes_back_during_the_resume(one, monkeypatch)
        [saved] = one.sessions.glob("*.kohakutr")
        answer = await one.http.post(f"/sessions/{saved.stem}/resume", json={})
        assert answer.status_code == 200, answer.text
        [lead] = one.node.engine.list_creatures()
        await asyncio.wait_for(halfway.wait(), 10)

        # Who belongs to the team is not settled yet, so both wait.
        for to in ("fra", "far"):
            words = {"to": to, "message": f"a word to {to}"}
            sent = await _use(lead, GroupSendTool, tmp_path, **words)
            assert json.loads(sent.output)["team_comes_back"], sent.error
        if end == "leaves again":
            await one.leave()
        go_on.set()
        if end != "leaves again":
            starts.set()
        await wait_until(lambda: "to 'fra' was not delivered" in read_by(lead))
        assert "to 'far' was not delivered" not in read_by(lead)
        if end == "leaves again":
            await one.come_back()
            await asyncio.wait_for(tried.wait(), 10)
            [far] = one.engine.list_creatures()
            [on_its_way] = waiting_messages(one.node.engine, lead.creature_id)
            assert on_its_way.startswith("far") and not far.is_running
            wires = install_output_wiring_resolver(one.node.engine)
            await wires.emit(
                source=lead.creature_id,
                content="an output for far",
                source_event_type="user_input",
                turn_index=1,
                entries=[OutputWiringEntry(to="far")],
            )
            typed = waiting.TypedInput(content="typed to far", event_id="typed")
            place = lead.graph_id, far.creature_id
            rights = CommandAuthority()
            await waiting.send_input(*place, typed, one.service, rights)
            relayed.clear()
            await asyncio.wait_for(relayed.wait(), 10)
            starts.set()
        if end == "does not start":
            [waits] = waiting_messages(one.node.engine, lead.creature_id)
            assert waits.startswith("far")
        else:
            await _until_whole(one)
            [far] = one.engine.list_creatures()
            words = ["a word to far"]
            if end == "leaves again":
                words += ["an output for far", "typed to far"]
            await wait_until(lambda: all(w in read_by(far) for w in words))
            assert [read_by(far).count(one) for one in words] == [1] * len(words)
            assert "to 'far' was not delivered" not in read_by(lead)


async def test_a_first_word_waits_for_who_is_about_to_come_back(tmp_path, monkeypatch):
    """Fault: between the list of a machine that is back and the resume of its member
    there was no such creature for who wrote to it first at that moment."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    before_resume, go_on = asyncio.Event(), asyncio.Event()
    may_return = absent.may_return

    async def slowly(*args):
        before_resume.set()
        await go_on.wait()
        return await may_return(*args)

    async with _team(tmp_path, monkeypatch) as one:
        [lead] = one.node.engine.list_creatures()
        await lifecycle.stop_session(one.service, lead.graph_id)
        await wait_until(lambda: not one.engine.list_creatures())
        await one.leave()
        [saved] = one.sessions.glob("*.kohakutr")
        answer = await one.http.post(f"/sessions/{saved.stem}/resume", json={})
        assert answer.status_code == 200, answer.text
        [lead] = one.node.engine.list_creatures()
        monkeypatch.setattr(absent, "may_return", slowly)
        await one.come_back()
        await asyncio.wait_for(before_resume.wait(), 10)

        words = {"to": "far", "message": "a word to far"}
        sent = await _use(lead, GroupSendTool, tmp_path, **words)
        assert not sent.error and json.loads(sent.output)["team_comes_back"]
        wrong = await _use(lead, GroupSendTool, tmp_path, to="fra", message="hello")
        assert "no creature 'fra'" in wrong.error
        go_on.set()
        await _until_whole(one)
        [far] = one.engine.list_creatures()
        await wait_until(lambda: "a word to far" in read_by(far))


async def test_who_was_removed_there_meanwhile_does_not_come_back(
    tmp_path, monkeypatch
):
    """Fault: the host, which was started again, brought back what a creature of the
    machine had removed while they did not reach each other."""
    app = SimpleNamespace(state=SimpleNamespace(scopes=None, auth_config=AuthConfig()))
    async with _team(tmp_path, monkeypatch) as one:
        await one.leave()
        [far] = one.engine.list_creatures()
        await one.engine.remove_creature(far.creature_id)
        await one.restart_host()
        monkeypatch.setattr(run_state, "BOOT_ID", "the next boot")
        monkeypatch.setenv("KT_SESSION_DIR", str(one.sessions))
        deps.set_service(one.service)
        try:
            [came] = await restore_on_boot(app)
            assert came["status"] == "restored", came
            assert await _shown(one) == {"lead": True, "far": False}
            await one.come_back()
            await wait_until(lambda: not one.service._record.joining)
            assert await _shown(one) == {"lead": True}
            assert not one.engine.list_creatures()
        finally:
            deps.set_service(None)
