"""``studio/manage/watch/questions.py``: a creature that nobody sees asks its manager."""

import asyncio

import pytest

from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.symbionts.host import SymbiontHost
from kohakuterrarium.terrarium.creature.modules import (
    agent_toggle_plugin,
)
from kohakuterrarium.terrarium.service.direct import question_of, send_direct
from kohakuterrarium.terrarium.tools.spawn import GroupAddNodeTool

from tests.helpers.gem_life import MONDAY, call, new_life

from tests.helpers.waiting import wait_until
from tests.unit.terrarium.tools.team import context_of


@pytest.fixture
async def life(tmp_path, monkeypatch):
    """Creatures that print nowhere, so only a manager can answer them."""
    life, minds = new_life(tmp_path, monkeypatch, MONDAY)
    for name in ("jewel", "helper"):
        config = tmp_path / name / "config.yaml"
        text = config.read_text(encoding="utf-8").replace("type: stdout", "type: none")
        config.write_text(text, encoding="utf-8")
    life.minds = minds
    await life.begin()
    yield life
    await life.end()
    close_session_index()


@pytest.fixture
async def claude(life):
    host = SymbiontHost(
        life.service, Reach(session_dir=life.folder / "sessions"), life.clock
    )
    await host.start()
    yield await host.seat("guest_1", "claude")
    await host.stop()


async def _start(life, claude):
    asked = {"with": str(life.folder / "helper"), "task": "work", "title": "Work"}
    said = await claude.handle("call", {"tool": "kt_start", "args": asked})
    assert not said["failed"], said
    (worker,) = life.engine.list_creatures()
    return worker


async def _asks(creature):
    await wait_until(lambda: question_of(creature) is not None)
    return question_of(creature)


def _said(creature):
    messages = creature.agent.controller.conversation.to_messages()
    return [str(message["content"]) for message in messages]


async def test_a_started_creature_and_its_child_ask_who_started_them(life, claude):
    worker = await _start(life, claude)
    added = await GroupAddNodeTool()._execute(
        {"config_path": str(life.folder / "helper"), "name": "child", "task": "work"},
        context_of(life.engine, worker),
    )
    assert added.error is None, added.error
    child = next(c for c in life.engine.list_creatures() if c is not worker)
    for creature in (worker, child):
        cursor = claude.cursor()
        send_direct(creature, "ask first", sender="claude", kind="test")
        question = await _asks(creature)
        await life.clock.advance(30, lambda: asyncio.sleep(0.05))
        news = await claude.handle("wait", {"cursor": cursor, "timeout": 0})
        text = str([m["text"] for m in news["messages"]])
        assert f"asks {question.id}: Blue or red?" in text
        await claude.handle("send", {"to": question.id, "text": "Blue"})
        await wait_until(lambda: "All done." in _said(creature)[-1])
        assert "Blue" in _said(creature)[-2]


async def test_a_gem_that_prints_nowhere_asks_too(life, tmp_path):
    gem = await life.host.create({"name": "Ruby", "creature": str(tmp_path / "jewel")})
    life.minds.gem = [call("ask_user", question="May I?"), "I decided myself."]
    gem.wake_now()
    await wait_until(lambda: gem.session.creature is not None)
    assert (await _asks(gem.session.creature)).text == "May I?"


async def test_a_session_of_the_user_does_not_wait_for_nobody(life, claude):
    """No manager answers there; without a server an unseen creature goes on alone."""
    mine = await life.creature("helper", "Mine")
    await agent_toggle_plugin(mine.agent, "permgate", False)
    send_direct(mine, "ask first", sender="user", kind="test")
    await wait_until(lambda: "no responder" in str(_said(mine)))
    assert question_of(mine) is None
