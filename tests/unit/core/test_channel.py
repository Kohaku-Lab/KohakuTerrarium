"""Unit tests for :mod:`kohakuterrarium.core.channel`."""

import asyncio

import pytest

from kohakuterrarium.core.channel import (
    QUOTE_CHARS,
    AgentChannel,
    ChannelMessage,
    ChannelRegistry,
    SubAgentChannel,
    is_message,
    quote_of,
    short_id,
)

# ── SubAgentChannel ───────────────────────────────────────────────


class TestSubAgentChannel:
    async def test_a_message_is_taken_once_and_a_wait_for_the_next_ends(self):
        ch = SubAgentChannel("worker")
        await ch.send(ChannelMessage(sender="a", content="hi"))
        msg = await ch.receive()
        assert (msg.content, msg.channel) == ("hi", "worker")
        with pytest.raises(asyncio.TimeoutError):
            await ch.receive(timeout=0.01)


@pytest.mark.parametrize("kind", [SubAgentChannel, AgentChannel])
class TestEveryChannel:
    async def test_the_history_keeps_the_newest_messages(self, kind):
        ch = kind("x")
        for i in range(205):
            await ch.send(ChannelMessage(sender="a", content=str(i)))
        assert [m.content for m in ch.history] == [str(i) for i in range(5, 205)]

    async def test_who_watches_neither_stops_a_message_nor_hears_after_leaving(
        self, kind
    ):
        ch = kind("x")
        seen = []

        def boom(name, message):
            raise RuntimeError("nope")

        def watch(name, message):
            seen.append((name, message.content))

        ch.on_send(boom)
        ch.on_send(watch)
        await ch.send(ChannelMessage(sender="a", content="one"))
        ch.remove_on_send(watch)
        await ch.send(ChannelMessage(sender="a", content="two"))
        assert seen == [("x", "one")]
        assert [m.content for m in ch.history] == ["one", "two"]


# ── AgentChannel (broadcast) ──────────────────────────────────────


class TestAgentChannel:

    async def test_subscribing_again_loses_nothing_that_came_before(self):
        ch = AgentChannel("x")
        ch.subscribe("alice")
        await ch.send(ChannelMessage(sender="bob", content="hi"))
        again = ch.subscribe("alice")
        assert ch.subscriber_count == 1
        assert again.try_receive().content == "hi"

    async def test_sender_does_not_echo(self):
        ch = AgentChannel("x")
        alice = ch.subscribe("alice")
        bob = ch.subscribe("bob")
        await ch.send(ChannelMessage(sender="alice", content="self"))
        # Bob receives, Alice does not.
        assert (await bob.receive()).content == "self"
        assert alice.empty is True


# ── ChannelRegistry ───────────────────────────────────────────────


class TestChannelRegistry:

    def test_remove(self):
        reg = ChannelRegistry()
        reg.get_or_create("a")
        assert reg.remove("a") is True
        assert reg.get("a") is None
        # Idempotent.
        assert reg.remove("a") is False


# ── Answers and their quotes ──────────────────────────────────────


class TestQuote:
    async def test_an_answer_carries_who_wrote_the_other_and_its_start(self):
        ch = AgentChannel("room")
        first = ChannelMessage(sender="a", sender_id="a_1", content="one\n two  " * 60)
        await ch.send(first)
        answer = ChannelMessage(sender="b", content="ok", reply_to=first.message_id)
        await ch.send(answer)
        text = answer.quote.pop("text")
        assert answer.quote == {"sender": "a", "sender_id": "a_1"}
        assert text.startswith("one two one two") and text.endswith("…")
        assert QUOTE_CHARS - 5 < len(text) <= QUOTE_CHARS + 1
        assert first.quote is None

    def test_pictures_and_inline_ui_are_named_not_copied(self):
        picture = {"type": "image_url", "image_url": {"url": "data:image/png;base64,A"}}
        parts = [{"type": "text", "text": "see"}, picture]
        text = quote_of({"sender": "a", "content": parts})["text"]
        assert text == "see [image]"
        block = "Pick one <ui>\n<button>Yes</button>\n</ui> now"
        assert quote_of({"content": block})["text"] == "Pick one [inline UI] now"

    async def test_the_short_id_names_the_newest_message_and_becomes_whole(self):
        ch = AgentChannel("room")
        for last, text in (("111111", "old"), ("222222", "new")):
            await ch.send(ChannelMessage("a", text, message_id=f"msg_abcdef{last}"))
        for wanted in ("abcdef", "#abcdef", "msg_abcdef222222"):
            answer = ChannelMessage("b", "ok", reply_to=wanted)
            await ch.send(answer)
            assert answer.quote["text"] == "new"
            assert answer.reply_to == "msg_abcdef222222"
        first = ChannelMessage("b", "ok", reply_to="msg_abcdef111111")
        await ch.send(first)
        assert first.quote["text"] == "old"

    def test_a_piece_of_an_id_is_no_id(self):
        whole = "msg_abcdef123456"
        assert short_id(whole) == "abcdef"
        assert is_message(whole, "abcdef") and is_message(whole, whole)
        for wrong in ("", "abc", "abcdef1", "msg_abcdef", "bcdef1"):
            assert not is_message(whole, wrong)
        assert not is_message(None, "abcdef") and not is_message("", "")

    async def test_an_older_message_is_found_in_the_record(self):
        ch = AgentChannel("room")

        async def find(message_id):
            return {"sender": "a", "content": "old"} if message_id == "m1" else None

        ch.find_recorded = find
        for wanted, text in (("m1", "old"), ("m2", None)):
            answer = ChannelMessage(sender="b", content="ok", reply_to=wanted)
            await ch.send(answer)
            assert answer.reply_to == wanted
            assert (answer.quote or {}).get("text") == text

    async def test_a_failing_record_does_not_stop_the_message(self):
        ch = AgentChannel("room")

        async def find(message_id):
            raise OSError("gone")

        ch.find_recorded = find
        heard = ch.subscribe("x")
        await ch.send(ChannelMessage(sender="b", content="ok", reply_to="m1"))
        assert (await heard.receive(timeout=30)).quote is None

    async def test_a_given_quote_stays(self):
        ch = AgentChannel("room")
        await ch.send(ChannelMessage(sender="a", content="here", message_id="m1"))
        given = {"sender": "a", "sender_id": None, "text": "there"}
        await ch.send(ChannelMessage("b", "ok", reply_to="m1", quote=given))
        assert ch.history[-1].quote == given
