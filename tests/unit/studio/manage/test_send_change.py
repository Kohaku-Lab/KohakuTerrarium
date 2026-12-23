"""``studio/manage/send.py``, ``change/`` and ``targets.py``."""

import asyncio

import pytest

from kohakuterrarium.studio.manage.targets import main_creature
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


@pytest.mark.parametrize(
    ("args", "words"),
    [
        ({"action": "explode", "at": "x"}, "No action"),
        ({"action": "stop"}, "'at'"),
        ({"action": "stop", "at": "saved"}, "not running"),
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
