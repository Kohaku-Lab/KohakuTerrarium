"""``studio/manage/send.py``, ``change/`` and ``targets.py``."""

import asyncio
import json
import re

import pytest

from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.studio.manage.targets import main_creature
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.service.direct import question_of

from tests.helpers.waiting import wait_until


def _names(desk, session_id):
    return sorted(c.name for c in desk.life.members(session_id))


async def test_a_message_reaches_a_saved_session_under_the_own_name(desk):
    creature = await desk.life.creature("helper", "Old work")
    session_id = desk.life.file_of(creature)
    await creature.agent.run("hello")
    await desk("kt_change", action="stop", at=session_id)
    sent = await asyncio.gather(
        *(desk("kt_send", to=session_id, text=word) for word in ("one", "two"))
    )
    assert [s.failed for s in sent] == [False, False]
    (graph_id,) = desk.life.engine._session_stores
    await desk.life.settled()
    (back,) = desk.life.members(graph_id)
    assert desk.life.file_of(back) == session_id
    history = str(back.agent.controller.conversation.snapshot_messages())
    assert "[direct from Ruby] one" in history and "[direct from Ruby] two" in history


async def test_words_to_a_session_never_reach_an_agent_from_outside(desk):
    creature = await desk.life.creature("helper", "Lead")
    sid = creature.graph_id
    creature.is_privileged = False
    await desk.life.service.seat_guest(
        creature.creature_id, guest_id="g", name="claude", privileged=True
    )
    assert main_creature(desk.life.service, sid) is creature
    assert _names(desk, sid) == ["Lead", "claude"]


async def test_the_user_the_own_session_and_strangers(desk):
    own = await desk.life.creature("jewel", "Ruby")
    desk.home = own.graph_id
    assert (await desk("kt_send", to="user", text="done")).text == "told"
    assert desk.book.told == ["done"]
    assert (await desk("kt_send", to="#chat", text="hello")).text == "posted"
    assert desk.book.told[-1] == ("#chat", "hello") and desk.book.files == []
    for to in (own.graph_id, "nobody", "../../etc/passwd", "C:/x"):
        assert (await desk("kt_send", to=to, text="x")).failed
    assert (await desk("kt_change", action="stop", at=own.graph_id)).failed
    assert own.graph_id in desk.life.engine._session_stores


async def test_words_to_a_creature_that_asks_say_how_to_answer(desk):
    creature = await desk.life.creature("helper", "Asker")
    session = desk.life.file_of(creature)
    await desk.life.service.toggle_plugin(creature.creature_id, "permgate", False)
    turn = asyncio.create_task(creature.agent.run("[direct from me] ask first"))
    await wait_until(lambda: question_of(creature) is not None)
    question = question_of(creature).id
    late = await desk("kt_send", to=session, text="blue")
    assert late.did["do"] == "wrote" and f"To answer, send to {question}" in late.text
    assert question_of(creature).id == question
    answered = await desk("kt_send", to=f"{session}/{question}", text="blue")
    assert answered.did["do"] == "answered"
    await asyncio.wait_for(turn, 10)
    assert question_of(creature) is None


async def test_two_sessions_of_one_name_need_the_id(desk):
    for _ in range(2):
        await desk.life.creature("helper", "Twin")
    refused = await desk("kt_send", to="Twin", text="x")
    assert refused.failed and "2 sessions are called 'Twin'" in refused.text


async def test_the_graph_of_a_session_changes(desk, tmp_path):
    creature = await desk.life.creature("helper", "Lead")
    sid = creature.graph_id
    helper = str(tmp_path / "helper")
    made = await desk(
        "kt_change",
        action="add_creature",
        at=sid,
        args={"with": helper, "name": "second"},
    )
    assert not made.failed, made.text
    assert _names(desk, sid) == ["Lead", "second"]

    made = await desk(
        "kt_change",
        action="channel",
        at=sid,
        args={"name": "#ideas", "listen": ["second"], "send": "Lead"},
    )
    assert not made.failed, made.text
    assert "#ideas" in (await desk("kt_look", at=sid)).text
    second = next(c for c in desk.life.members(sid) if c.name == "second")
    assert second.listen_channels == ["ideas"]
    (hears,) = second.agent.trigger_manager._triggers.values()
    await wait_until(lambda: hears._subscription is not None, timeout=10)
    sent = await desk("kt_send", to=f"{sid}/#ideas", text="a thought")
    assert not sent.failed, sent.text
    conversation = second.agent.controller.conversation
    await wait_until(
        lambda: "a thought" in str(conversation.snapshot_messages()), timeout=10
    )
    await desk.life.settled()

    for args in ({"to": "second"}, {"to": "second", "remove": True}):
        done = await desk("kt_change", action="wire", at=f"{sid}/Lead", args=args)
        assert not done.failed, done.text
    assert desk.life.engine.list_output_wiring(creature.creature_id) == []
    again = await desk("kt_change", action="wire", at=f"{sid}/Lead", args=args)
    assert again.failed and "no wire" in again.text

    gone = await desk("kt_change", action="remove_creature", at=f"{sid}/second")
    assert not gone.failed, gone.text
    assert _names(desk, sid) == ["Lead"]


async def test_name_model_and_end(desk):
    creature = await desk.life.creature("helper", "Lead")
    sid, word = creature.graph_id, desk.life.file_of(creature)
    await desk("kt_change", action="rename", at=sid, args={"name": "Better"})
    assert '"Better"' in (await desk("kt_look")).text
    assert (await desk("kt_change", action="model", at=sid)).failed
    store = desk.life.engine._session_stores[sid]
    desk.book.follows[str(store.path)] = True
    ended = await desk("kt_change", action="end", at=sid)
    assert ended.did == {"do": "end", "session": word, "title": "Better", "at": sid}
    assert desk.book.follows == {}, "it does not hear of what it did itself"
    assert desk.life.engine._session_stores == {}


async def _taken_back(desk, text):
    """Make the call that an answer names as the way back."""
    call = re.search(r"Back: kt_change\(action='(.+)', at='(.+)', args=(.+)\)$", text)
    action, at, args = call.groups()
    return await desk("kt_change", action=action, at=at, args=json.loads(args))


async def test_a_change_of_model_names_the_old_one_and_the_way_back(desk):
    save_api_key("openai", "k")
    creature = await desk.life.creature("helper", "Lead")
    word = desk.life.file_of(creature)
    for model in ("openai/gpt-5.4", "openai/gpt-5.4-nano"):
        done = await desk("kt_change", action="model", at=word, args={"model": model})
        assert not done.failed, done.text
    assert "Lead (openai/gpt-5.4-nano)" in (await desk("kt_look", at=word)).text
    changed = [done.did[key] for key in ("creature", "was", "now")]
    assert changed == ["Lead", "openai/gpt-5.4", "openai/gpt-5.4-nano"]
    await _taken_back(desk, done.text)
    assert "Lead (openai/gpt-5.4)" in (await desk("kt_look", at=word)).text


async def test_who_goes_on_without_asking_is_named_and_can_be_switched(desk):
    approvals.choose(False)
    creature = await desk.life.creature("helper", "Lead")
    word, at = desk.life.file_of(creature), "settings/approvals"
    if creature.agent.plugins.is_enabled("permgate"):
        args = {"name": "permgate", "on": False}
        await desk("kt_change", action="switch", at=word, args=args)
        approvals.choose(False)
    done = await desk("kt_set", setting="approvals", values={"ask": "on"})
    assert f'"Lead" ({word}/Lead)' in done.text
    done = await desk("kt_change", action="switch", at=word, args={"name": "permgate"})
    assert not done.failed, done.text
    assert "go on without asking" not in (await desk("kt_look", at=at)).text
    service, one = desk.life.service, creature.creature_id
    gate = await service.get_module_options(one, "plugin", "permgate")
    assert gate["options"]["skip_unchanging"], "reading needs no answer"
    await _taken_back(desk, done.text)
    assert f"{word}/Lead" in (await desk("kt_look", at=at)).text
    args = {"name": "permgat"}
    done = await desk("kt_change", action="switch", at=word, args=args)
    assert done.failed and "near it: permgate" in done.text


@pytest.mark.parametrize(
    ("args", "words"),
    [
        ({"action": "explode", "at": "x"}, "No action"),
        ({"action": "stop"}, "'at'"),
        ({"action": "stop", "at": "saved"}, "No session is called"),
        ({"action": "stop", "at": "x", "args": "y"}, "object"),
    ],
)
async def test_mistakes(desk, args, words):
    done = await desk("kt_change", **args)
    assert done.failed and words in done.text


async def test_an_unknown_operation_and_the_list(desk):
    assert (await desk("kt_fly")).failed
    assert (await desk("kt_work", item="g1")).text == "list ['item']"


async def test_what_it_did_names_the_session_as_the_user_does(desk):
    creature = await desk.life.creature("helper", "Limiter")
    word = desk.life.file_of(creature)
    for name, args in (
        ("kt_send", {"to": word, "text": "hello"}),
        ("kt_change", {"action": "stop", "at": word}),
    ):
        did = (await desk(name, **args)).did
        assert (did["session"], did["title"]) == (word, "Limiter")


async def test_a_wake_is_only_promised_where_there_will_be_one(desk):
    creature = await desk.life.creature("helper", "Friend")
    word = desk.life.file_of(creature)
    assert "You are woken" in (await desk("kt_send", to=word, text="one")).text
    desk.book.hears = False
    told = (await desk("kt_send", to=word, text="two")).text
    assert "You are woken" not in told and "Friend in " in told
