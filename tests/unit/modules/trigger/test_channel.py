"""Unit tests for :mod:`kohakuterrarium.modules.trigger.channel`.

Behavior-first: the channel trigger wakes on a delivered message,
applies sender filtering / self-ignore, renders prompt templates with
message metadata, and cleans up its subscription on stop.
"""

import asyncio


from kohakuterrarium.core.channel import ChannelMessage, ChannelRegistry
from kohakuterrarium.core.events import EventType
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.modules.trigger.channel import ChannelTrigger

_IMAGE_URL = "data:image/png;base64," + "A" * 4000
_IMAGE_MESSAGE = [
    {"type": "text", "text": "look"},
    {"type": "image_url", "image_url": {"url": _IMAGE_URL}},
]


def _broadcast_registry():
    """A registry whose channels are broadcast (AgentChannel)."""
    return ChannelRegistry()


async def _deliver(registry, name, *messages):
    """Send each ChannelMessage kwargs dict to a broadcast channel.

    Yields control first so a concurrently-awaited ChannelTrigger has a
    chance to create its subscription before the broadcast lands.
    """
    await asyncio.sleep(0.05)
    channel = registry.get_or_create(name, channel_type="broadcast")
    for msg_kwargs in messages:
        await channel.send(ChannelMessage(**msg_kwargs))


async def _wait_with_delivery(trigger, registry, name, *messages):
    """Await trigger.wait_for_trigger while delivering messages alongside."""
    deliverer = asyncio.create_task(_deliver(registry, name, *messages))
    try:
        return await asyncio.wait_for(trigger.wait_for_trigger(), timeout=3)
    finally:
        await deliverer


class TestFireOnMessage:
    async def test_wakes_on_delivered_message(self):
        reg = _broadcast_registry()
        t = ChannelTrigger(channel_name="inbox", registry=reg)
        await t.start()
        ev = await _wait_with_delivery(
            t, reg, "inbox", {"sender": "alice", "content": "hi there"}
        )
        assert ev is not None
        assert ev.type == EventType.CHANNEL_MESSAGE
        assert ev.context["sender"] == "alice"
        assert ev.context["channel"] == "inbox"
        # No prompt template → event content is the raw message content.
        assert ev.content == "hi there"

    async def test_wait_returns_none_when_not_running(self):
        reg = _broadcast_registry()
        t = ChannelTrigger(channel_name="inbox", registry=reg)
        assert await t.wait_for_trigger() is None


class TestDrainReady:
    """UXI-08b: on fire, a trigger drains its whole ready backlog so a
    burst is absorbed in one turn instead of one round per message."""

    async def _primed(self, reg, **kwargs):
        """A started trigger whose broadcast subscription already exists
        (created by consuming one delivered message via wait_for_trigger)."""
        reg.get_or_create("inbox", channel_type="broadcast")
        t = ChannelTrigger(channel_name="inbox", registry=reg, **kwargs)
        await t.start()
        ev = await _wait_with_delivery(
            t, reg, "inbox", {"sender": "peer", "content": "first"}
        )
        assert ev.content == "first"
        return t

    async def test_drains_the_whole_backlog(self):
        reg = _broadcast_registry()
        t = await self._primed(reg)
        ch = reg.get_or_create("inbox", channel_type="broadcast")
        await ch.send(ChannelMessage(sender="peer", content="second"))
        await ch.send(ChannelMessage(sender="peer", content="third"))
        extras = t.drain_ready()
        assert [e.content for e in extras] == ["second", "third"]
        # Each drained event keeps its own sender/metadata.
        assert all(e.context["sender"] == "peer" for e in extras)
        # The backlog is consumed — a second drain finds nothing.
        assert t.drain_ready() == []
        # Channel history keeps a row per send regardless of the drain.
        assert [m.content for m in ch.history] == ["first", "second", "third"]

    async def test_drain_applies_ignore_sender(self):
        reg = _broadcast_registry()
        t = await self._primed(reg, ignore_sender="me")
        ch = reg.get_or_create("inbox", channel_type="broadcast")
        await ch.send(ChannelMessage(sender="me", content="self-talk"))
        await ch.send(ChannelMessage(sender="peer", content="real"))
        extras = t.drain_ready()
        assert [e.content for e in extras] == ["real"]

    async def test_drain_empty_when_not_running(self):
        reg = _broadcast_registry()
        t = await self._primed(reg)
        await t.stop()
        assert t.drain_ready() == []

    async def test_listens_from_its_start(self):
        reg = _broadcast_registry()
        ch = reg.get_or_create("inbox", channel_type="broadcast")
        t = ChannelTrigger(channel_name="inbox", registry=reg)
        await t.start()
        assert t.drain_ready() == []
        await ch.send(ChannelMessage(sender="peer", content="at once"))
        assert [e.content for e in t.drain_ready()] == ["at once"]

    async def test_each_of_two_watchers_gets_every_message(self):
        reg = _broadcast_registry()
        ch = reg.get_or_create("inbox", channel_type="broadcast")
        watchers = [ChannelTrigger(channel_name="inbox", registry=reg) for _ in "ab"]
        for watcher in watchers:
            await watcher.start()
        await ch.send(ChannelMessage(sender="peer", content="for both"))
        for watcher in watchers:
            assert [e.content for e in watcher.drain_ready()] == ["for both"]

    async def test_release_returns_the_unread_and_ends_the_subscription(self):
        reg = _broadcast_registry()
        ch = reg.get_or_create("inbox", channel_type="broadcast")
        t = ChannelTrigger(channel_name="inbox", registry=reg)
        t.subscribe()
        await ch.send(ChannelMessage(sender="peer", content="unread"))
        assert [e.content for e in t.release()] == ["unread"]
        assert ch.subscriber_count == 0
        # A queue channel is shared, so its messages stay for the others.
        queue = reg.get_or_create("jobs", channel_type="queue")
        await queue.send(ChannelMessage(sender="peer", content="job"))
        assert ChannelTrigger(channel_name="jobs", registry=reg).release() == []
        assert queue.try_receive().content == "job"


class TestFiltering:
    async def test_filter_sender_whitelists(self):
        reg = _broadcast_registry()
        t = ChannelTrigger(channel_name="inbox", registry=reg, filter_sender="bob")
        await t.start()
        # alice is filtered out; bob passes.
        ev = await _wait_with_delivery(
            t,
            reg,
            "inbox",
            {"sender": "alice", "content": "ignored"},
            {"sender": "bob", "content": "kept"},
        )
        assert ev.context["sender"] == "bob"
        assert ev.content == "kept"

    async def test_ignore_sender_skips_self_messages(self):
        reg = _broadcast_registry()
        t = ChannelTrigger(channel_name="inbox", registry=reg, ignore_sender="me")
        await t.start()
        ev = await _wait_with_delivery(
            t,
            reg,
            "inbox",
            {"sender": "me", "content": "self-talk"},
            {"sender": "other", "content": "real"},
        )
        assert ev.context["sender"] == "other"

    async def test_ignore_sender_id_skips_by_stable_identity(self):
        reg = _broadcast_registry()
        t = ChannelTrigger(channel_name="inbox", registry=reg, ignore_sender_id="cid-1")
        await t.start()
        # Same display name, but sender_id distinguishes them.
        ev = await _wait_with_delivery(
            t,
            reg,
            "inbox",
            {"sender": "dup", "content": "from self", "sender_id": "cid-1"},
            {"sender": "dup", "content": "from peer", "sender_id": "cid-2"},
        )
        assert ev.content == "from peer"


class TestPromptRendering:
    async def test_template_placeholders_substituted(self):
        reg = _broadcast_registry()
        t = ChannelTrigger(
            channel_name="inbox",
            registry=reg,
            prompt="[{channel}] {sender}: {content}",
        )
        await t.start()
        ev = await _wait_with_delivery(
            t, reg, "inbox", {"sender": "carol", "content": "ping"}
        )
        assert ev.content == "[inbox] carol: ping"
        # prompt_override must be the *rendered* string, not the raw template
        # — otherwise the controller shows the unfilled {placeholders}.
        assert ev.prompt_override == "[inbox] carol: ping"

    async def test_metadata_placeholders_available(self):
        reg = _broadcast_registry()
        t = ChannelTrigger(
            channel_name="inbox",
            registry=reg,
            prompt="urgency={urgency}",
        )
        await t.start()
        ev = await _wait_with_delivery(
            t,
            reg,
            "inbox",
            {"sender": "x", "content": "c", "metadata": {"urgency": "high"}},
        )
        assert ev.content == "urgency=high"

    async def test_image_message_keeps_its_image_out_of_the_prompt_text(self):
        reg = _broadcast_registry()
        t = ChannelTrigger(
            channel_name="inbox", registry=reg, prompt="[{channel}] {sender}: {content}"
        )
        await t.start()
        ev = await _wait_with_delivery(
            t, reg, "inbox", {"sender": "carol", "content": _IMAGE_MESSAGE}
        )
        assert ev.prompt_override == "[inbox] carol: look"
        assert [part.url for part in ev.content] == [_IMAGE_URL]
        formatted = format_events_for_context([ev])
        texts = [part.text for part in formatted if isinstance(part, TextPart)]
        assert len(texts) == 1 and texts[0].startswith("[inbox] carol: look")
        assert "AAAA" not in texts[0]
        assert [p.url for p in formatted if isinstance(p, ImagePart)] == [_IMAGE_URL]

    async def test_image_message_without_template_keeps_text_and_image_parts(self):
        reg = _broadcast_registry()
        t = ChannelTrigger(channel_name="inbox", registry=reg)
        await t.start()
        ev = await _wait_with_delivery(
            t, reg, "inbox", {"sender": "carol", "content": _IMAGE_MESSAGE}
        )
        assert ev.prompt_override is None
        assert [part.text for part in ev.content if isinstance(part, TextPart)] == [
            "look"
        ]
        assert [p.url for p in ev.content if isinstance(p, ImagePart)] == [_IMAGE_URL]


class TestLifecycle:
    async def test_stop_unsubscribes_broadcast_subscription(self):
        reg = _broadcast_registry()
        # Pre-create the channel as broadcast so the trigger goes through
        # the AgentChannel subscription path.
        reg.get_or_create("inbox", channel_type="broadcast")
        t = ChannelTrigger(channel_name="inbox", registry=reg)
        await t.start()
        # Force subscription creation by waiting once.
        await _wait_with_delivery(t, reg, "inbox", {"sender": "a", "content": "msg"})
        assert t._subscription is not None
        await t.stop()
        # Subscription cleared on stop.
        assert t._subscription is None

    async def test_on_start_resolves_registry_from_session(self):
        reg = _broadcast_registry()

        class _Session:
            channels = reg

        # No explicit registry — _on_start resolves it from the session.
        t = ChannelTrigger(channel_name="inbox", session=_Session())
        await t.start()
        assert t._registry is reg

    async def test_on_start_falls_back_to_global_registry(self):
        # No registry, no session → _on_start uses the global singleton.
        from kohakuterrarium.core.session import get_channel_registry

        t = ChannelTrigger(channel_name="inbox")
        await t.start()
        assert t._registry is get_channel_registry()

    def test_resume_dict_round_trip(self):
        original = ChannelTrigger(
            channel_name="inbox",
            prompt="p",
            filter_sender="bob",
            ignore_sender_id="cid",
        )
        clone = ChannelTrigger.from_resume_dict(original.to_resume_dict())
        assert clone.channel_name == "inbox"
        assert clone.filter_sender == "bob"
        assert clone.ignore_sender_id == "cid"

    def test_class_metadata(self):
        assert ChannelTrigger.universal is True
        assert ChannelTrigger.resumable is True
        assert ChannelTrigger.setup_tool_name == "watch_channel"


class TestPostSetup:
    """post_setup wires registry + self-ignore from the invoking context."""

    def test_registry_resolved_from_environment_shared_channels(self):
        reg = _broadcast_registry()

        class _Env:
            shared_channels = reg

        class _Agent:
            environment = _Env()

        class _Ctx:
            agent = _Agent()
            agent_name = "watcher"

        trigger = ChannelTrigger(channel_name="inbox")
        ChannelTrigger.post_setup(trigger, _Ctx())
        assert trigger._registry is reg
        # The invoking agent's name becomes the self-ignore sender.
        assert trigger.ignore_sender == "watcher"

    def test_registry_resolved_from_session_channels(self):
        reg = _broadcast_registry()

        class _Session:
            channels = reg

        class _Agent:
            environment = None
            session = _Session()

        class _Ctx:
            agent = _Agent()
            agent_name = "watcher"

        trigger = ChannelTrigger(channel_name="inbox")
        ChannelTrigger.post_setup(trigger, _Ctx())
        assert trigger._registry is reg

    def test_ignore_sender_id_set_from_creature_id(self):
        class _Agent:
            environment = None
            session = None
            _creature_id = "cid-99"

        class _Ctx:
            agent = _Agent()
            agent_name = "watcher"

        trigger = ChannelTrigger(channel_name="inbox")
        ChannelTrigger.post_setup(trigger, _Ctx())
        # The stable creature id is wired as the self-ignore id.
        assert trigger.ignore_sender_id == "cid-99"

    def test_post_setup_with_no_agent_is_a_noop(self):
        class _Ctx:
            agent = None
            agent_name = None

        trigger = ChannelTrigger(channel_name="inbox")
        ChannelTrigger.post_setup(trigger, _Ctx())
        # Nothing to wire — registry stays None, no crash.
        assert trigger._registry is None
        assert trigger.ignore_sender is None

    def test_post_setup_preserves_explicit_ignore_sender(self):
        class _Agent:
            environment = None
            session = None

        class _Ctx:
            agent = _Agent()
            agent_name = "watcher"

        # An explicitly-set ignore_sender must NOT be overwritten.
        trigger = ChannelTrigger(channel_name="inbox", ignore_sender="explicit")
        ChannelTrigger.post_setup(trigger, _Ctx())
        assert trigger.ignore_sender == "explicit"


class TestAnswers:
    async def _read(self, quote, sender="human", prompt="{content}", content="and?"):
        trigger = ChannelTrigger(
            channel_name="room", prompt=prompt, ignore_sender_id="me_1"
        )
        return trigger._message_to_event(
            ChannelMessage(sender, content, reply_to="m1", quote=quote)
        )

    async def test_the_reader_learns_whose_message_was_answered(self):
        mine = {"sender": "me", "sender_id": "me_1", "text": "done"}
        other = {"sender": "bob", "sender_id": "bob_1", "text": "done"}
        own = {"sender": "human", "sender_id": None, "text": "go"}
        for quote, words in (
            (mine, '(in reply to your message: "done")\nand?'),
            (other, '(in reply to bob\'s message: "done")\nand?'),
            (own, '(in reply to their own message: "go")\nand?'),
            (None, "and?"),
        ):
            event = await self._read(quote)
            assert event.prompt_override == words
            assert event.context["raw_content"] == "and?"
            assert event.context["reply_to"] == "m1"

    async def test_a_picture_answer_keeps_picture_and_quote(self):
        quote = {"sender": "bob", "sender_id": "bob_1", "text": "which?"}
        event = await self._read(quote, prompt=None, content=_IMAGE_MESSAGE)
        text, image = event.content
        assert text.text == '(in reply to bob\'s message: "which?")\nlook'
        assert isinstance(image, ImagePart)
