"""What creatures ask whose machine is away: listed, counted and answered like the rest."""

import asyncio

import pytest

from kohakuterrarium.api.routes.persistence.lists.open_sessions import (
    open_session_rows,
)
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.questions.model import version_id
from kohakuterrarium.studio.attach.asked_away import answer_away, find_asked_away
from kohakuterrarium.studio.attach.held_inputs import (
    ChatPlace,
    answers_alone,
    confirmed_as,
    input_message,
    take_answer_back,
)
from kohakuterrarium.studio.node.sessions.news import SessionNews
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

MAY_IT = OutputEvent(
    type="confirm",
    id="perm-1",
    interactive=True,
    payload={
        "tool": "bash",
        "args": [{"name": "command", "value": "make tea"}],
        "options": [{"id": "allow_once"}, {"id": "deny"}],
    },
)
WHICH = OutputEvent(
    type="ask_text",
    id=version_id("q_c01055", 1),
    interactive=True,
    payload={"question_id": "q_c01055", "title": "Which colour?", "wait": True},
)


async def _creature(one, name, **where):
    session = await lifecycle.start_creature(
        one.service, config=AgentConfig(name=name), **where
    )
    return session.creatures[0]["creature_id"]


async def _asked(one) -> tuple[dict[str, tuple], int]:
    """By creature what the list says it asks, and how much that is in all."""
    rows = await open_session_rows(one.service, one.folders, None)
    questions = [(q, bool(row["is_live"])) for row in rows for q in row["questions"]]
    found = {
        q["creature"]: (q["text"], q["wait"], q.get("away_at"), is_live)
        for q, is_live in questions
    }
    return found, sum(row["to_decide"] for row in rows)


@pytest.mark.parametrize("restarted", [False, True])
async def test_a_question_waits_on_while_its_machine_is_away(
    tmp_path, monkeypatch, restarted
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead = await _creature(one, "lead")
        far = await _creature(one, "far", on_node="w1")
        await one.service.connect(lead, far, channel="talk")
        alone = await _creature(one, "alone", on_node="w1")
        there = {name: one.engine.get_creature(name) for name in (far, alone)}
        asking = {
            name: asyncio.create_task(
                there[name].agent.output_router.emit_and_wait(event)
            )
            for name, event in ((far, MAY_IT), (alone, WHICH))
        }
        await one.service.list_creatures()
        await one.service.saved_teams.settled()

        def copied():
            copies = [
                one.service.mirror.store_for(there[name].graph_id) for name in there
            ]
            return copies[0].open_questions("far") and copies[1].open_questions_noted()

        await wait_until(copied, timeout=10)
        assert (await _asked(one))[1] == 2
        await one.leave()
        if restarted:
            await one.restart_host()
        team_runs = not restarted
        both = {
            "far": ("make tea", True, "w1", team_runs),
            "alone": ("Which colour?", True, "w1", False),
        }
        assert await _asked(one) == (both, 2)

        told = []
        news = SessionNews(lambda: None, lambda: told.append(True))
        news.follow(one.service)

        async def hears(change):
            told.clear()
            await change
            await wait_until(lambda: told, timeout=5)

        me = CommandAuthority()

        async def allow():
            frame = {
                "type": "ui_reply",
                "event_id": MAY_IT.id,
                "action_id": "allow_once",
            }
            frames = answers_alone([confirmed_as(frame)], "far")
            place = ChatPlace(there[far].graph_id, far, "far")
            await one.service.messages.put(input_message(me, place, "w1", frames))

        async def takes_back():
            take_answer_back(one.service, far, MAY_IT.id)

        await hears(allow())
        assert await _asked(one) == ({"alone": both["alone"]}, 1)
        # Taken back, it is asked again.
        await hears(takes_back())
        assert await _asked(one) == (both, 2)
        await hears(allow())
        await hears(
            answer_away(
                one.service,
                await find_asked_away(one.service, WHICH.id),
                me,
                UIReply(WHICH.id, "no"),
            )
        )
        assert await _asked(one) == ({}, 0)
        assert await find_asked_away(one.service, WHICH.id) is None

        told.clear()
        await one.come_back()
        replies = [await asyncio.wait_for(asking[name], 20) for name in (far, alone)]
        assert [reply.action_id for reply in replies] == ["allow_once", "no"]
        await wait_until(lambda: told, timeout=5)
        news.stop()


async def test_what_is_to_be_stopped_or_goes_on_elsewhere_asks_nothing(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        far = await _creature(one, "far", on_node="w1")
        creature = one.engine.get_creature(far)
        asking = asyncio.create_task(creature.agent.output_router.emit_and_wait(MAY_IT))
        await one.service.list_creatures()
        copy = one.service.mirror.store_for(creature.graph_id)
        await wait_until(lambda: copy.open_questions("far"), timeout=10)
        await one.leave()
        assert (await _asked(one))[1] == 1
        await one.service.stop_creature(far)
        assert await _asked(one) == ({}, 0)
        asking.cancel()
