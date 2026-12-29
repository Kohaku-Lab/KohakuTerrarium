"""Messages go both ways between a guest, the creatures, the channels and the user."""

import asyncio
import json

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.guest.requests import GUEST_VERBS, handle
from kohakuterrarium.terrarium.guest.seat import leave, record_of, take_seat
from kohakuterrarium.terrarium.tools.send import GroupSendTool

from tests.unit.terrarium.guest.conftest import creature_config, script, until


async def seated(engine, ada, **kwargs):
    guest = await take_seat(
        engine, ada.graph_id, guest_id="guest_1", name="claude", **kwargs
    )
    return guest, record_of(guest).end()


async def group_send(engine, sender, to, text):
    """What the model of ``sender`` gets when it calls ``group_send``."""
    context = ToolContext(
        agent_name=sender.name,
        creature_id=sender.creature_id,
        session=None,
        working_dir=".",
        environment=engine._environments[sender.graph_id],
    )
    return await GroupSendTool().execute({"to": to, "message": text}, context)


async def wait(engine, guest, cursor, timeout=30):
    return await handle(engine, guest, "wait", {"cursor": cursor, "timeout": timeout})


def brief(messages):
    return [(m["channel"], m["from"], m["to"], m["text"]) for m in messages]


@pytest.fixture(params=["graph", "graph_without_session"])
def any_graph(request):
    return request.getfixturevalue(request.param)


class TestToTheGuest:
    async def test_direct_message_of_an_ordinary_creature(self, any_graph):
        engine, _ada, bob = any_graph
        assert not bob.is_privileged
        guest, cursor = await seated(engine, bob)
        result = await group_send(engine, bob, "claude", "look at the tests")
        assert json.loads(result.output)["delivered"] is True

        answer = await wait(engine, guest, cursor)
        assert brief(answer["messages"]) == [
            (None, "bob", "claude", "look at the tests")
        ]
        # Read once: the same point does not bring it again.
        again = await wait(engine, guest, answer["cursor"], timeout=0)
        assert again["messages"] == []

    async def test_channel_message(self, any_graph):
        engine, ada, _bob = any_graph
        guest, cursor = await seated(engine, ada)
        channel = engine._environments[ada.graph_id].shared_channels.get("plans")
        await channel.send(
            ChannelMessage(sender="ada", sender_id=ada.creature_id, content="step 1")
        )
        # Said to nobody in particular, it is read with the next that is for the guest.
        answer = await wait(engine, guest, cursor, timeout=0.05)
        assert answer["messages"] == []
        said = ChannelMessage(
            sender="ada", sender_id=ada.creature_id, content="@claude step 2"
        )
        await channel.send(said)
        answer = await wait(engine, guest, cursor)
        assert brief(answer["messages"]) == [
            ("plans", "ada", None, "step 1"),
            ("plans", "ada", None, "@claude step 2"),
        ]

    async def test_message_of_the_user_in_its_chat(self, any_graph):
        engine, ada, _bob = any_graph
        guest, cursor = await seated(engine, ada)
        await guest.inject_input("please stop")
        answer = await wait(engine, guest, cursor)
        assert brief(answer["messages"]) == [(None, "user", "claude", "please stop")]

    async def test_a_channel_it_dropped_is_read_but_does_not_wake(self, graph):
        engine, ada, _bob = graph
        guest, cursor = await seated(engine, ada)
        await handle(engine, guest, "listen", {"channel": "plans", "on": False})
        channel = engine._environments[ada.graph_id].shared_channels.get("plans")
        await channel.send(ChannelMessage(sender="ada", content="chatter"))
        answer = await wait(engine, guest, cursor, timeout=0.05)
        assert answer["messages"] == []
        read = await handle(engine, guest, "read", {"last": 5})
        assert [m["text"] for m in read["messages"]] == ["chatter"]

    async def test_a_closed_channel_is_as_closed_as_for_a_creature(self, graph):
        engine, ada, _bob = graph
        await engine.add_channel(ada.graph_id, "private", closed=True)
        guest, cursor = await seated(engine, ada)
        channel = engine._environments[ada.graph_id].shared_channels.get("private")
        await channel.send(ChannelMessage(sender="ada", content="secret"))
        assert (await wait(engine, guest, cursor, timeout=0.05))["messages"] == []
        assert (await handle(engine, guest, "read", {}))["messages"] == []
        for verb, body in (
            ("listen", {"channel": "private", "on": True}),
            ("send", {"to": "#private", "text": "hi"}),
        ):
            with pytest.raises(InvalidRequestError, match="is closed"):
                await handle(engine, guest, verb, body)

        lead = await take_seat(
            engine, ada.graph_id, guest_id="guest_2", name="codex", privileged=True
        )
        read = await handle(engine, lead, "read", {})
        assert [m["text"] for m in read["messages"]] == ["secret"]
        await handle(engine, lead, "listen", {"channel": "private", "on": True})
        assert "private" in lead.listen_channels

    async def test_a_new_channel_is_heard_without_doing_anything(self, graph):
        engine, ada, _bob = graph
        guest, cursor = await seated(engine, ada)
        await engine.add_channel(ada.graph_id, "news")
        await handle(engine, guest, "who", {})
        channel = engine._environments[ada.graph_id].shared_channels.get("news")
        await channel.send(ChannelMessage(sender="ada", content="fresh"))
        assert brief((await wait(engine, guest, cursor))["messages"]) == [
            ("news", "ada", None, "fresh")
        ]

    async def test_losing_the_seat_ends_the_wait(self, graph):
        engine, ada, _bob = graph
        guest, cursor = await seated(engine, ada)
        waiting = asyncio.create_task(wait(engine, guest, cursor, timeout=20))
        await until(lambda: guest.agent.presence()["waiting"])
        await engine.remove_creature(guest)
        with pytest.raises(NotFoundError):
            await asyncio.wait_for(waiting, 30)

    async def test_nothing_is_missed_when_graphs_merge(self, graph, tmp_path):
        engine, ada, _bob = graph
        eve = await engine.add_creature(
            creature_config("eve", tmp_path), pwd=str(tmp_path)
        )
        guest, cursor = await seated(engine, eve)
        await group_send(engine, eve, "claude", "read already")
        cursor = (await wait(engine, guest, cursor))["cursor"]
        await group_send(engine, eve, "claude", "before the merge")
        await until(lambda: record_of(guest).end()["ends"].get("@direct/claude") == 2)
        await engine.connect(ada, eve, channel="bridge")
        assert guest.graph_id == ada.graph_id == eve.graph_id
        await group_send(engine, eve, "claude", "after the merge")
        texts = []
        while len(texts) < 2:
            answer = await wait(engine, guest, cursor)
            cursor = answer["cursor"]
            texts += [m["text"] for m in answer["messages"]]
        assert texts == ["before the merge", "after the merge"]


class TestFromTheGuest:
    async def test_to_a_creature_as_itself(self, graph):
        engine, ada, bob = graph
        llm = script(bob, "fine")
        guest, cursor = await seated(engine, ada)
        sent = await handle(engine, guest, "send", {"to": "@bob", "text": "hi"})
        assert sent["to"] == "bob"
        await until(lambda: llm.call_count == 1)
        heard = llm.call_log[0][-1]["content"]
        assert heard == "[direct from claude, an agent outside KT] hi"
        # What it sent itself never wakes it.
        assert (await wait(engine, guest, cursor, timeout=0.05))["messages"] == []

    async def test_ask_brings_the_answer_back(self, any_graph):
        engine, ada, bob = any_graph
        llm = script(bob, "It is 42.")
        guest, cursor = await seated(engine, ada)
        asked = await handle(
            engine, guest, "send", {"to": "bob", "text": "how much?", "ask": True}
        )
        [answer] = (await wait(engine, guest, cursor))["messages"]
        assert (answer["from"], answer["text"]) == ("bob", "It is 42.")
        assert answer["reply_to"] == asked["id"]
        assert "sent back to claude" in llm.call_log[0][-1]["content"]

    async def test_ask_that_gets_no_text_still_ends(self, graph):
        engine, ada, bob = graph
        script(bob, "")
        guest, cursor = await seated(engine, ada)
        await handle(engine, guest, "send", {"to": "bob", "text": "?", "ask": True})
        [answer] = (await wait(engine, guest, cursor))["messages"]
        assert answer["text"] == "(finished without a written answer)"

    async def test_to_a_channel_the_others_hear_it(self, any_graph):
        engine, ada, bob = any_graph
        llm = script(bob, "ok")
        guest, _cursor = await seated(engine, ada)
        await handle(engine, guest, "send", {"to": "#plans", "text": "I take part 2"})
        await until(lambda: llm.call_count == 1)
        assert "claude" in llm.call_log[0][-1]["content"]
        assert "I take part 2" in llm.call_log[0][-1]["content"]
        own = (await handle(engine, guest, "read", {}))["messages"]
        assert [(m["text"], m["own"]) for m in own][:1] == [("I take part 2", True)]

    async def test_an_answer_to_one_channel_message_quotes_it(self, any_graph):
        engine, ada, bob = any_graph
        llm = script(bob, "ok", "ok")
        guest, cursor = await seated(engine, ada)
        channel = engine._environments[ada.graph_id].shared_channels.get("plans")
        said = ChannelMessage(
            sender="ada", sender_id=ada.creature_id, content="@claude who takes part 2?"
        )
        await channel.send(said)
        [heard] = (await wait(engine, guest, cursor))["messages"]
        assert heard["id"] == said.message_id and heard["quote"] is None
        # Its own time, not that of its arrival, puts it before the answer to it.
        assert heard["ts"] == said.timestamp.timestamp()
        assert said.message_id.startswith(f"msg_{heard['ref']}")

        body = {"to": "#plans", "text": "@bob I do", "reply_to": f"#{heard['ref']}"}
        mine = await handle(engine, guest, "send", body)
        assert mine["quoted"] is True
        await until(lambda: "I do" in str(llm.call_log))
        assert "who takes part 2?" in str(llm.call_log[-1][-1]["content"])

        cursor = record_of(guest).end()
        await channel.send(
            ChannelMessage(
                sender="bob",
                sender_id=bob.creature_id,
                content="good",
                reply_to=mine["id"],
            )
        )
        [answer] = (await wait(engine, guest, cursor))["messages"]
        assert (answer["text"], answer["reply_to"]) == ("good", mine["id"])
        assert (answer["quote"]["sender"], answer["quote"]["text"]) == (
            "claude",
            "@bob I do",
        )
        own = (await handle(engine, guest, "read", {}))["messages"][1]
        assert (own["id"], own["reply_to"]) == (mine["id"], said.message_id)

    async def test_one_channel_is_read_in_the_order_it_was_said(self, graph):
        """Also with a clock that stands still or is set back, over many messages."""
        engine, ada, _bob = graph
        guest, _cursor = await seated(engine, ada)
        store = engine._session_stores[ada.graph_id]
        for n in range(450):
            row = {"sender": "ada", "content": str(n), "message_id": f"msg_{n:06}"}
            store.save_channel_message("plans", {**row, "ts": 5000.0 - (n > 300) * 60})
        said = [m["text"] for m in await record_of(guest).history()]
        assert said == [str(n) for n in range(450)]
        said = [m["text"] for m in await record_of(guest).history(last=250)]
        assert said == [str(n) for n in range(200, 450)]

    async def test_an_unknown_id_is_sent_and_said_to_quote_nothing(self, graph):
        engine, ada, _bob = graph
        guest, _cursor = await seated(engine, ada)
        body = {"to": "#plans", "text": "x", "reply_to": "ffffff"}
        assert (await handle(engine, guest, "send", body))["quoted"] is False
        with pytest.raises(InvalidRequestError, match="message of a channel"):
            await handle(engine, guest, "send", {**body, "to": "bob"})

    async def test_only_words_to_the_user_travel_on_output_wires(self, graph):
        engine, ada, bob = graph
        llm = script(bob, "ok", "ok")
        guest, _cursor = await seated(engine, ada)
        await engine.wire_output(guest, {"to": "bob"})
        channel_free = {"to": "@ada", "text": "private to ada"}
        await handle(engine, guest, "send", channel_free)
        await handle(engine, guest, "send", {"to": "@user", "text": "done"})
        await until(lambda: llm.call_count == 1)
        assert "done" in llm.call_log[0][-1]["content"]
        assert "private to ada" not in str(llm.call_log)

    @pytest.mark.parametrize(
        "to, text, error, says",
        [
            ("@nobody", "x", NotFoundError, "ada, bob"),
            ("#nothing", "x", NotFoundError, "#plans"),
            ("@bob", "  ", InvalidRequestError, "empty"),
            ("@claude", "x", InvalidRequestError, "own name"),
        ],
    )
    async def test_mistakes_say_what_exists(self, graph, to, text, error, says):
        engine, ada, _bob = graph
        guest, _cursor = await seated(engine, ada)
        with pytest.raises(error, match=says):
            await handle(engine, guest, "send", {"to": to, "text": text})

    async def test_a_channel_cannot_be_asked(self, graph):
        engine, ada, _bob = graph
        guest, _cursor = await seated(engine, ada)
        with pytest.raises(InvalidRequestError, match="by name"):
            await handle(
                engine, guest, "send", {"to": "#plans", "text": "x", "ask": True}
            )

    async def test_a_stopped_creature_is_said_to_be_stopped(self, graph):
        engine, ada, bob = graph
        guest, _cursor = await seated(engine, ada)
        await engine.stop(bob)
        with pytest.raises(InvalidRequestError, match="stopped"):
            await handle(engine, guest, "send", {"to": "@bob", "text": "x"})


class TestReadAgain:
    async def test_what_was_said_while_it_was_away(self, graph):
        engine, ada, bob = graph
        guest, _cursor = await seated(engine, ada)
        await group_send(engine, bob, "claude", "before")
        await until(
            lambda: record_of(guest)._store.channel_ends().get("@direct/claude")
        )
        [before] = (await handle(engine, guest, "read", {}))["messages"]
        await leave(engine, guest)
        channel = engine._environments[ada.graph_id].shared_channels.get("plans")
        for number in range(3):
            await channel.send(ChannelMessage(sender="ada", content=f"away {number}"))

        back, _ = await seated(engine, ada)
        read = await handle(engine, back, "read", {"after": before["ts"]})
        assert [m["text"] for m in read["messages"]] == ["away 0", "away 1", "away 2"]
        last = await handle(engine, back, "read", {"last": 1})
        assert [m["text"] for m in last["messages"]] == ["away 2"]
        everything = await handle(engine, back, "read", {})
        assert len(everything["messages"]) == 4

    async def test_long_history_is_read_back_in_order(self, graph):
        engine, ada, _bob = graph
        guest, _cursor = await seated(engine, ada)
        store = engine._session_stores[ada.graph_id]
        for number in range(450):
            store.save_channel_message(
                "plans",
                {"sender": "ada", "content": str(number), "ts": float(number + 1)},
            )
        after = await handle(engine, guest, "read", {"after": 100.0})
        assert [m["text"] for m in after["messages"]] == [
            str(n) for n in range(100, 450)
        ]
        last = await handle(engine, guest, "read", {"last": 300})
        assert [m["text"] for m in last["messages"]] == [
            str(n) for n in range(150, 450)
        ]

    async def test_another_guest_does_not_see_its_direct_messages(self, graph):
        engine, ada, bob = graph
        await seated(engine, ada)
        other = await take_seat(engine, ada.graph_id, guest_id="guest_2", name="codex")
        cursor = record_of(other).end()
        await group_send(engine, bob, "claude", "only for claude")
        assert (await wait(engine, other, cursor, timeout=0.1))["messages"] == []
        assert (await handle(engine, other, "read", {}))["messages"] == []


class TestRequests:
    async def test_who_is_here(self, graph):
        engine, ada, _bob = graph
        guest, _cursor = await seated(engine, ada, privileged=True)
        here = await handle(engine, guest, "who", {})
        assert here["you"] == {
            "name": "claude",
            "privileged": True,
            "session": ada.graph_id,
        }
        assert [(c["name"], c["state"]) for c in here["creatures"]] == [
            ("ada", "idle"),
            ("bob", "idle"),
        ]
        assert here["channels"] == [
            {"name": "plans", "description": "", "listening": True}
        ]

    async def test_graph_tools_run_with_the_rights_of_its_kind(self, graph):
        engine, ada, _bob = graph
        guest, _cursor = await seated(engine, ada, privileged=True)
        offered = await handle(engine, guest, "tools", {})
        names = {tool["name"] for tool in offered["tools"]}
        assert "group_channel" in names and "group_send" not in names
        made = await handle(
            engine,
            guest,
            "call",
            {
                "tool": "group_channel",
                "args": {"action": "create", "channel": "reviews"},
            },
        )
        assert made["failed"] is False
        assert "reviews" in engine.get_graph(ada.graph_id).channels
        for hidden in ("skill", "group_send"):
            with pytest.raises(NotFoundError, match="kt-link tools"):
                await handle(engine, guest, "call", {"tool": hidden})

    async def test_leave_and_unknown_requests(self, graph):
        engine, ada, _bob = graph
        guest, _cursor = await seated(engine, ada)
        with pytest.raises(InvalidRequestError, match="Unknown request"):
            await handle(engine, guest, "dance", {})
        with pytest.raises(InvalidRequestError, match="point to read from"):
            await handle(engine, guest, "wait", {})
        assert await handle(engine, guest, "leave", {}) == {"left": True}
        assert guest.creature_id not in engine._creatures
        assert set(GUEST_VERBS) >= {"send", "wait", "read"}
