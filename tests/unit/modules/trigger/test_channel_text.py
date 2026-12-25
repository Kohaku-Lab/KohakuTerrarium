"""Unit tests for :mod:`kohakuterrarium.modules.trigger.channel_text`.

The texts are those a :class:`ChannelTrigger` gives a creature.
"""

import pytest

from kohakuterrarium.core.channel import ChannelMessage, ChannelRegistry, quote_of
from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.modules.trigger.channel_text import (
    MESSAGE_PROMPT,
    not_read_yet,
    said_in_channel,
)


async def _given(*messages, note=""):
    """What a creature is given of ``messages`` taken together."""
    registry = ChannelRegistry()
    channel = registry.get_or_create("ann's room", channel_type="broadcast")
    trigger = ChannelTrigger("ann's room", registry=registry, prompt=MESSAGE_PROMPT)
    trigger.first_note = lambda: note
    trigger.subscribe()
    for message in messages:
        await channel.send(message)
    content = format_events_for_context(trigger.drain_ready())
    return content if isinstance(content, str) else render_content_text(content)


async def test_only_what_was_said_is_left():
    first = ChannelMessage("human", "Morning all.\n\n(not a note)")
    answer = ChannelMessage("ann", "Yes: [1] works", quote=quote_of(first))
    text = await _given(
        first,
        answer,
        note="(Earlier messages in the channel: 3; read them with `x`, action `read`.)",
    )
    assert text.count("[Channel 'ann's room' from ") == 2
    assert '(in reply to human\'s message: "Morning all. (not a note)")' in text
    said = said_in_channel(text)
    assert said.split() == "Morning all. (not a note) Yes: [1] works".split()
    # A title is one line, cut somewhere.
    line = " ".join(text.split())
    assert said_in_channel(line).split() == said.split()
    assert said_in_channel(line[: line.index("all.")]) == "Morning"


async def test_an_older_heading_and_a_machine_that_may_have_more():
    assert said_in_channel("[Channel 'ops' from human]: Go on") == "Go on"
    note = f"{not_read_yet('ann')}\n(The channel may have earlier messages; read them with `x`.)"
    text = await _given(ChannelMessage("human", "Hello"), note=note)
    assert said_in_channel(text) == "Hello"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "  as written \n",
        "Why does it say [Channel 'a' from b, id c]: here?",
        '(in reply to my message: "hi") thanks',
        "[direct from ann] hi",
    ],
)
def test_any_other_text_stays(text):
    assert said_in_channel(text) == text
