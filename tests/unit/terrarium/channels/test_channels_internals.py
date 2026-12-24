"""Branch-coverage tests for the lower-level helpers in
:mod:`kohakuterrarium.terrarium.channels.channels` — the trigger spawn/teardown
machinery and the persistence callback's loop-less fallback.

These exercise the concurrency-sensitive arms the engine-level tests in
``test_channels`` / ``test_channels_more`` don't reach.
"""

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.terrarium.channels import channels as channels_mod
from kohakuterrarium.terrarium.graph.topology import ChannelInfo
import asyncio
from types import SimpleNamespace


def _make_channel():
    env = Environment(env_id="env-1")
    info = ChannelInfo(name="chat", description="d")
    return channels_mod.register_channel_in_environment(env.shared_channels, info)


# ---------------------------------------------------------------------------
# _persist callback — timestamp + loop-less forward fallback
# ---------------------------------------------------------------------------


class _CapturingEngine:
    def __init__(self, broadcast=None):
        self._session_stores = {}
        self._broadcast_adapter = broadcast
        self.emitted = []

    def _emit(self, ev):
        self.emitted.append(ev)


def _persist_callback(channel):
    """Extract the single on_send persistence callback installed on a
    channel by ``_ensure_channel_persistence``."""
    for attr in ("_on_send_callbacks", "_send_callbacks", "_on_send"):
        cbs = getattr(channel, attr, None)
        if cbs:
            return list(cbs)[-1]
    raise AssertionError("could not locate the channel's on_send callbacks")


class TestPersistTimestampFallback:
    def test_message_without_a_time_uses_walltime(self):
        """A message whose ``timestamp`` is no time still persists — the
        callback falls back to ``time.time()``."""
        eng = _CapturingEngine()

        class _Store:
            def __init__(self):
                self.saved = []

            def save_channel_message(self, name, payload):
                self.saved.append(payload)

        store = _Store()
        eng._session_stores["g1"] = store
        ch = _make_channel()
        channels_mod._ensure_channel_persistence(ch, eng, "g1")
        cb = _persist_callback(ch)
        cb("chat", ChannelMessage(sender="a", content="x", timestamp=None))
        assert store.saved
        assert isinstance(store.saved[0]["ts"], float)

    def test_forward_silently_dropped_without_running_loop(self, monkeypatch):
        """When peers exist but there's no running loop, the broadcast
        forward is silently dropped (can't schedule a task)."""

        class _Broadcast:
            def __init__(self):
                self.forwarded = []

            def peers_for(self, gid, name):
                return True

            async def forward_send(self, gid, name, payload):
                self.forwarded.append(payload)

        bc = _Broadcast()
        eng = _CapturingEngine(broadcast=bc)
        ch = _make_channel()
        channels_mod._ensure_channel_persistence(ch, eng, "g1")
        cb = _persist_callback(ch)

        def _no_loop():
            raise RuntimeError("no running loop")

        monkeypatch.setattr(channels_mod.asyncio, "get_running_loop", _no_loop)
        msg = ChannelMessage(sender="a", content="x")
        # Must not raise — the RuntimeError is caught and the send dropped.
        cb("chat", msg)
        assert bc.forwarded == []
        # The engine event still fired.
        assert eng.emitted


class TestTeardownExistingTrigger:

    async def test_cancels_live_task(self):
        """A live (not-done) trigger task in the manager's ``_tasks`` is
        cancelled when its trigger is torn down."""

        async def _forever():
            await asyncio.sleep(100)

        task = asyncio.create_task(_forever())

        class _Trigger:
            async def stop(self):
                pass

        manager = SimpleNamespace(
            _triggers={"t1": _Trigger()},
            _tasks={"t1": task},
        )
        agent = SimpleNamespace(trigger_manager=manager)
        channels_mod._teardown_existing_trigger(agent, "t1")
        # Trigger removed and its run-loop task cancelled.
        assert "t1" not in manager._triggers
        await asyncio.sleep(0)
        assert task.cancelled()
