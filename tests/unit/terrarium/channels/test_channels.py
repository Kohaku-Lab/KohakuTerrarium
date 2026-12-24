"""Unit tests for :mod:`kohakuterrarium.terrarium.channels.channels`."""

from types import SimpleNamespace


from kohakuterrarium.core.environment import Environment
from kohakuterrarium.terrarium.channels import channels as channels_mod
from kohakuterrarium.terrarium.graph.topology import ChannelInfo

# ── _ensure_channel_persistence ───────────────────────────────


class _FakeEngine:
    def __init__(self, store=None):
        self._session_stores = {"g1": store} if store else {}


class TestEnsureChannelPersistence:

    def test_refreshes_graph_id_on_subsequent_calls(self):
        class _Ch:
            _terrarium_persistence_installed = False

            def on_send(self, fn):
                pass

        ch = _Ch()
        channels_mod._ensure_channel_persistence(ch, _FakeEngine(), "g1")
        channels_mod._ensure_channel_persistence(ch, _FakeEngine(), "g2")
        assert ch._terrarium_graph_id == "g2"


# ── inject_channel_trigger ────────────────────────────────────


class _FakeTriggerManager:
    def __init__(self):
        self._triggers = {}
        self._created_at = {}
        self._tasks = {}


class _FakeAgent:
    def __init__(self):
        self.trigger_manager = _FakeTriggerManager()
        # _creature_id is read as a fallback ignore_sender_id.
        self._creature_id = "alice"


class TestInjectChannelTrigger:

    def test_reinjection_tears_down(self):
        env = Environment(env_id="e")
        info = ChannelInfo(name="chat")
        channels_mod.register_channel_in_environment(env.shared_channels, info)
        agent = _FakeAgent()
        # First inject.
        tid = channels_mod.inject_channel_trigger(
            agent,
            subscriber_id="alice",
            channel_name="chat",
            registry=env.shared_channels,
        )
        first_trigger = agent.trigger_manager._triggers[tid]
        # Second inject — same id, but trigger object replaced.
        tid2 = channels_mod.inject_channel_trigger(
            agent,
            subscriber_id="alice",
            channel_name="chat",
            registry=env.shared_channels,
        )
        assert tid == tid2
        assert agent.trigger_manager._triggers[tid] is not first_trigger


# ── restore_listen_triggers ───────────────────────────────────


def _listening_creature(env, *listen):
    agent = _FakeAgent()
    agent.environment = env
    return SimpleNamespace(
        agent=agent, name="bob", creature_id="bob_1", listen_channels=list(listen)
    )


class TestRestoreListenTriggers:
    def test_reinstalls_only_missing_triggers(self):
        env = Environment(env_id="e")
        for name in ("ops", "chat"):
            channels_mod.register_channel_in_environment(
                env.shared_channels, ChannelInfo(name=name)
            )
        creature = _listening_creature(env, "ops", "chat")
        channels_mod.inject_channel_trigger(
            creature.agent,
            subscriber_id="bob",
            channel_name="chat",
            registry=env.shared_channels,
        )
        live = creature.agent.trigger_manager._triggers["channel_bob_chat"]

        assert channels_mod.restore_listen_triggers(creature) == ["ops"]
        triggers = creature.agent.trigger_manager._triggers
        assert set(triggers) == {"channel_bob_ops", "channel_bob_chat"}
        # A live trigger is kept, not torn down and re-subscribed.
        assert triggers["channel_bob_chat"] is live
        assert triggers["channel_bob_ops"].ignore_sender_id == "bob_1"
