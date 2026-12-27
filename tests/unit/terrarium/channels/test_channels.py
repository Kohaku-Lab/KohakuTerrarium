"""Unit tests for :mod:`kohakuterrarium.terrarium.channels.channels`."""

from types import SimpleNamespace

from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.terrarium.channels import channels as channels_mod
from kohakuterrarium.terrarium.graph.topology import ChannelInfo

# ── inject_channel_trigger ────────────────────────────────────


async def _process(event):
    pass


class _FakeAgent:
    def __init__(self):
        self.trigger_manager = TriggerManager(_process)
        # _creature_id is read as a fallback ignore_sender_id.
        self._creature_id = "alice"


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
