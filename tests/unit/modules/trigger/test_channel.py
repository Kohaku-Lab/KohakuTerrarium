"""What a listener of a channel hears, and how the message reads."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.channel import ChannelMessage, ChannelRegistry
from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.core.events import EventType
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.trigger.channel import ChannelTrigger

IMAGE_URL = "data:image/png;base64," + "A" * 4000
WITH_IMAGE = [
    {"type": "text", "text": "look"},
    {"type": "image_url", "image_url": {"url": IMAGE_URL}},
]


def _room(**settings):
    """A channel and a trigger that listens to it."""
    registry = ChannelRegistry()
    channel = registry.get_or_create("inbox", channel_type="broadcast")
    trigger = ChannelTrigger("inbox", registry=registry, **settings)
    trigger.subscribe()
    return channel, trigger


async def _heard(message, **settings):
    channel, trigger = _room(**settings)
    await channel.send(message)
    [event] = trigger.drain_ready()
    return event


async def test_a_waiting_listener_wakes_and_then_takes_the_whole_backlog():
    channel, trigger = _room()
    assert await trigger.wait_for_trigger() is None, "not started"
    await trigger.start()
    waiting = asyncio.create_task(trigger.wait_for_trigger())
    await asyncio.sleep(0)
    for text in ("first", "second", "third"):
        await channel.send(ChannelMessage(sender="peer", content=text))
    event = await asyncio.wait_for(waiting, 30)
    assert (event.type, event.content) == (EventType.CHANNEL_MESSAGE, "first")
    assert (event.context["sender"], event.context["channel"]) == ("peer", "inbox")
    assert [e.content for e in trigger.drain_ready()] == ["second", "third"]
    assert trigger.drain_ready() == [] and len(channel.history) == 3
    await trigger.stop()
    assert channel.subscriber_count == 0


@pytest.mark.parametrize("ending", ["stop", "release"])
async def test_a_listener_that_waits_ends_at_once_when_it_is_told_to(ending):
    _, trigger = _room()
    await trigger.start()
    waiting = asyncio.create_task(trigger.wait_for_trigger())
    await asyncio.sleep(0)
    if ending == "stop":
        await trigger.stop()
    else:
        assert trigger.release() == []
    # Within a few steps of the loop, and not at its next look.
    for _ in range(5):
        await asyncio.sleep(0)
    assert waiting.done() and waiting.result() is None


async def test_every_listener_gets_every_message():
    channel, first = _room()
    second = ChannelTrigger("inbox", registry=first._registry)
    second.subscribe()
    await channel.send(ChannelMessage(sender="peer", content="for both"))
    for listener in (first, second):
        assert [e.content for e in listener.drain_ready()] == ["for both"]


async def test_a_released_listener_hands_back_what_it_did_not_read():
    channel, trigger = _room()
    await channel.send(ChannelMessage(sender="peer", content="unread"))
    assert [e.content for e in trigger.release()] == ["unread"]
    assert channel.subscriber_count == 0
    # what lies in a queue was not received by the listener
    registry = ChannelRegistry()
    queue = registry.get_or_create("jobs", channel_type="queue")
    await queue.send(ChannelMessage(sender="peer", content="job"))
    assert ChannelTrigger("jobs", registry=registry).release() == []
    assert queue.try_receive().content == "job"


@pytest.mark.parametrize(
    "settings, heard",
    [
        ({}, ["mine", "twin", "bob"]),
        ({"filter_sender": "bob"}, ["bob"]),
        ({"ignore_sender": "me"}, ["bob"]),
        # an id says more than a name that two creatures can have
        ({"ignore_sender_id": "me_1", "ignore_sender": "me"}, ["twin", "bob"]),
    ],
)
async def test_whose_messages_are_heard(settings, heard):
    channel, trigger = _room(**settings)
    for name, sender_id, text in (
        ("me", "me_1", "mine"),
        ("me", "me_2", "twin"),
        ("bob", "bob_1", "bob"),
    ):
        await channel.send(ChannelMessage(name, text, sender_id=sender_id))
    assert [event.content for event in trigger.drain_ready()] == heard


async def test_a_template_takes_the_message_and_its_metadata():
    message = ChannelMessage("carol", "ping", metadata={"urgency": "high"})
    template = "[{channel}] {sender}: {content} ({urgency}{unknown})"
    event = await _heard(message, prompt=template)
    assert event.content == event.prompt_override == "[inbox] carol: ping (high)"


async def test_a_picture_stays_a_picture_beside_the_text():
    message = ChannelMessage("carol", WITH_IMAGE)
    event = await _heard(message, prompt="[{channel}] {sender}: {content}")
    assert event.prompt_override == "[inbox] carol: look"
    shown = format_events_for_context([event])
    texts = [part.text for part in shown if isinstance(part, TextPart)]
    assert len(texts) == 1 and "AAAA" not in texts[0]
    assert [p.url for p in shown if isinstance(p, ImagePart)] == [IMAGE_URL]
    quote = {"sender": "bob", "sender_id": "bob_1", "text": "which?"}
    message = ChannelMessage("carol", WITH_IMAGE, reply_to="m1", quote=quote)
    text, image = (await _heard(message)).content
    assert text.text == '(in reply to bob\'s message: "which?")\nlook'
    assert image.url == IMAGE_URL


@pytest.mark.parametrize(
    "answered, words",
    [
        (("me", "me_1"), '(in reply to your message: "done")\nand?'),
        (("bob", "bob_1"), '(in reply to bob\'s message: "done")\nand?'),
        (("human", None), '(in reply to their own message: "done")\nand?'),
        (None, "and?"),
    ],
)
async def test_the_reader_learns_whose_message_was_answered(answered, words):
    quote = answered and dict(zip(("sender", "sender_id"), answered), text="done")
    event = await _heard(
        ChannelMessage("human", "and?", reply_to="m1", quote=quote),
        prompt="{content}",
        ignore_sender_id="me_1",
    )
    assert event.prompt_override == words
    assert (event.context["raw_content"], event.context["reply_to"]) == ("and?", "m1")


@pytest.mark.parametrize("where", ["environment", "session"])
def test_a_creature_that_watches_a_channel_listens_in_its_graph_and_not_to_itself(
    where,
):
    registry = ChannelRegistry()
    shared = where == "environment"
    agent = SimpleNamespace(
        environment=SimpleNamespace(shared_channels=registry if shared else None),
        session=SimpleNamespace(channels=ChannelRegistry() if shared else registry),
        _creature_id="cid-99",
    )
    trigger = ChannelTrigger("inbox")
    ChannelTrigger.post_setup(
        trigger, SimpleNamespace(agent=agent, agent_name="watcher")
    )
    assert trigger._registry is registry
    assert (trigger.ignore_sender, trigger.ignore_sender_id) == ("watcher", "cid-99")
    chosen = ChannelTrigger("inbox", ignore_sender="explicit")
    ChannelTrigger.post_setup(chosen, SimpleNamespace(agent=None, agent_name="watcher"))
    assert chosen.ignore_sender == "explicit"
