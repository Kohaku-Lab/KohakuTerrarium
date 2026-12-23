"""Sending a message on another branch: the switch is prepared beside the loop.

Real agents with ``ScriptedLLM``. ``Preparation`` stops the worker thread that
prepares the history, so what a test does meanwhile lands inside that window.
"""

import asyncio

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.conversation.continuation import (
    live_branch_path,
    load_persisted_branch_view,
    persist_branch_view,
)
from kohakuterrarium.core.conversation.slips import without_slip_text
from kohakuterrarium.errors import AgentNotRunningError, HistoryMutationConflictError
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.history_preparation import (
    WAIT,
    Preparation,
    no_log_read_on_the_loop,
)

NAME = "probe"
STEP = "_reload_branch_view"


@pytest.fixture
async def agent(tmp_path):
    """Live on branch 2 of turn 1; branch 1 was answered with ``A``."""
    async with Terrarium() as engine:
        creature = await engine.add_creature(
            AgentConfig(name=NAME, system_prompt="plain"),
            creature_id=NAME,
            io="headless",
            llm=ScriptedLLM(list("ABCDEFGH")),
            session=tmp_path / "probe.kohakutr",
        )
        await creature.wait_restoration_ready()
        await creature.run("FIRST", timeout=WAIT)
        await creature.agent.regenerate_last_response()
        assert live_branch_path(creature.agent) == {1: 2}
        yield creature.agent


async def _send(agent, text, view=None):
    return await asyncio.wait_for(agent.inject_input(text, branch_view=view), WAIT)


def _said(agent, call=-1) -> list[tuple[str, str]]:
    return [(m["role"], m["content"]) for m in agent.llm.call_log[call]][1:]


def _state(agent) -> tuple:
    return (
        agent.controller.conversation.to_messages(include_metadata=True),
        live_branch_path(agent),
        load_persisted_branch_view(agent.session_store, NAME),
        len(agent.llm.call_log),
    )


FIRST_BRANCH = [("user", "FIRST"), ("assistant", "A")]


async def test_the_switch_reads_no_log_on_the_loop(agent, monkeypatch):
    preparation = Preparation(monkeypatch, step=STEP)
    no_log_read_on_the_loop(monkeypatch, agent.session_store)
    assert await _send(agent, "ON", {1: 1})
    assert (preparation.beside, preparation.in_place) == (1, 0)
    assert _said(agent) == [*FIRST_BRANCH, ("user", "ON")]
    assert live_branch_path(agent) == {1: 1, 2: 1}
    assert load_persisted_branch_view(agent.session_store, NAME) == {1: 1}


async def test_a_view_that_names_part_of_the_live_path_prepares_nothing(
    agent, monkeypatch
):
    await _send(agent, "MORE")
    persist_branch_view(agent.session_store, NAME, {1: 2})
    preparation = Preparation(monkeypatch, step=STEP)
    no_log_read_on_the_loop(monkeypatch, agent.session_store)
    assert await _send(agent, "AGAIN", {1: 2})
    assert (preparation.beside, preparation.in_place) == (0, 0)
    assert [text for _, text in _said(agent)] == ["FIRST", "B", "MORE", "C", "AGAIN"]
    with pytest.raises(ValueError, match="branch 9 does not exist for turn 1"):
        await _send(agent, "NOWHERE", {1: 9})
    assert live_branch_path(agent) == {1: 2, 2: 1, 3: 1}


async def test_an_agent_without_a_digest_answers_from_the_log(agent, monkeypatch):
    monkeypatch.setattr(agent.session_store, "event_digest", None)
    await _send(agent, "ON", {1: 1})
    assert _said(agent) == [*FIRST_BRANCH, ("user", "ON")]


@pytest.mark.parametrize("moves, expected", [(1, (2, 0)), (9, (2, 1))])
async def test_a_log_that_moves_is_prepared_again(agent, monkeypatch, moves, expected):
    async def meanwhile(attempt):
        if attempt <= moves:
            agent.session_store.append_event(
                NAME, "processing_error", {"error": "late"}
            )

    preparation = Preparation(monkeypatch, meanwhile, step=STEP)
    await _send(agent, "ON", {1: 1})
    assert (preparation.beside, preparation.in_place) == expected
    assert _said(agent) == [*FIRST_BRANCH, ("user", "ON")]


async def test_what_is_sent_during_a_switch_follows_it(agent, monkeypatch):
    sent = []

    async def meanwhile(_attempt):
        sent.append(asyncio.create_task(_send(agent, "PLAIN")))
        sent.append(asyncio.create_task(_send(agent, "SAME", {1: 1})))
        while not len(agent._event_inbox):
            await asyncio.sleep(0)

    preparation = Preparation(monkeypatch, meanwhile, step=STEP)
    await _send(agent, "ON", {1: 1})
    await asyncio.gather(*sent)
    assert preparation.beside == 1
    said = "\n".join(text for role, text in _said(agent) if role == "user")
    assert without_slip_text(said).split() == ["FIRST", "ON", "PLAIN", "SAME"]
    assert ("assistant", "A") in _said(agent)
    assert ("assistant", "B") not in _said(agent)


@pytest.mark.parametrize(
    "change, error",
    [
        ("pause", HistoryMutationConflictError),
        ("compact", HistoryMutationConflictError),
    ],
)
async def test_an_agent_that_became_busy_refuses_and_stays(
    agent, monkeypatch, change, error
):
    before = _state(agent)

    async def meanwhile(_attempt):
        if change == "pause":
            agent.pause()
        else:
            busy.setattr(type(agent.compact_manager), "is_compacting", True)

    with monkeypatch.context() as busy:
        Preparation(monkeypatch, meanwhile, step=STEP)
        with pytest.raises(error):
            await _send(agent, "ON", {1: 1})
    agent.resume()
    assert _state(agent) == before
    assert agent._consumer_hold is None
    await _send(agent, "NEXT")
    assert _said(agent) == [
        ("user", "FIRST"),
        ("assistant", "B"),
        ("user", "NEXT"),
    ]


async def test_an_agent_that_stops_meanwhile_takes_no_message(agent, monkeypatch):
    before = _state(agent)

    async def meanwhile(_attempt):
        agent._running = False

    Preparation(monkeypatch, meanwhile, step=STEP)
    with pytest.raises(AgentNotRunningError):
        await _send(agent, "ON", {1: 1})
    assert _state(agent) == before
    agent._running = True


async def test_a_cancelled_send_leaves_the_history_and_frees_the_agent(
    agent, monkeypatch
):
    before = _state(agent)
    sending = None

    async def meanwhile(_attempt):
        sending.cancel()

    Preparation(monkeypatch, meanwhile, step=STEP)
    sending = asyncio.create_task(agent.inject_input("ON", branch_view={1: 1}))
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(asyncio.shield(sending), WAIT)
    assert _state(agent) == before
    monkeypatch.undo()
    await _send(agent, "ON", {1: 1})
    assert _said(agent) == [*FIRST_BRANCH, ("user", "ON")]
