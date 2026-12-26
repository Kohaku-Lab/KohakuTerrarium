"""Unit tests for :mod:`kohakuterrarium.terrarium.observer`."""

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.session import Session
from kohakuterrarium.terrarium.observer import ChannelObserver
from tests.helpers.waiting import wait_until

# ── ChannelObserver ────────────────────────────────────────────


async def test_an_observer_keeps_the_last_messages_of_what_it_watches():
    session = Session(key="test-session")
    rooms = [session.channels.get_or_create(n, channel_type="broadcast") for n in "ab"]
    observer = ChannelObserver(session, max_history=3)
    heard = []

    def breaks(_message):
        raise RuntimeError("a listener that fails")

    observer.on_message(breaks)
    observer.on_message(lambda message: heard.append(message.content))
    for name in ("a", "b", "nowhere"):
        await observer.observe(name)
    try:
        for number, room in enumerate(rooms * 2):
            await room.send(
                ChannelMessage(sender="ann", content=str(number), channel=room.name)
            )
            await wait_until(
                lambda: str(number) in [m.content for m in observer.get_messages()]
            )
        assert [m.content for m in observer.get_messages()] == ["1", "2", "3"]
        assert [m.content for m in observer.get_messages(channel="b")] == ["1", "3"]
        # What an API sent on a queue is told to it by who sent it.
        observer.record("queue", ChannelMessage(sender="ann", content="4"))
        assert [m.content for m in observer.get_messages(channel="queue")] == ["4"]
        assert heard == ["0", "1", "2", "3", "4"]
        # After an end it hears nothing, and can begin again.
        await observer.stop()
        await rooms[0].send(ChannelMessage(sender="ann", content="unheard"))
        await observer.observe("a")
        await rooms[0].send(ChannelMessage(sender="ann", content="5"))
        await wait_until(lambda: "5" in heard)
        assert "unheard" not in heard
    finally:
        await observer.stop()
