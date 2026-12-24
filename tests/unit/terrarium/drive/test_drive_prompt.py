"""Unit tests for :mod:`terrarium.drive.prompt` — the Drive prompt plugin.

Pins: bounded generic contract always present; enabled-registration prose in
stable name order; NO current-record dump; a disabled/empty snapshot
contributes only the generic contract; a snapshot swap refreshes without
duplicating.
"""

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.terrarium.drive.prompt import DriveRuntimePromptPlugin
from kohakuterrarium.terrarium.drive.snapshot.snapshot import EnabledRegistrySnapshot
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.terrarium.drive.registration.registration import (
    DriveRegistrationDescriptor,
)


class _AltRegistration:
    """A second enabled registration whose name sorts after ``generic``."""

    name = "zzz_alt"
    kind = "alt"
    schema_version = 1

    def descriptor(self) -> DriveRegistrationDescriptor:
        return DriveRegistrationDescriptor(
            name=self.name,
            kind=self.kind,
            schema_version=1,
            required_roles=frozenset({"spec"}),
            prompt_contribution="ALT-KIND-PROSE",
        )

    def validate_spec(self, spec):
        return None

    def prompt_contribution(self):
        return "ALT-KIND-PROSE"


def _ctx() -> PluginContext:
    return PluginContext(agent_name="c1")


async def test_a_user_input_event_runs_the_user_turn_callback():
    plugin = DriveRuntimePromptPlugin()
    calls: list[str] = []

    async def note() -> None:
        calls.append("user turn")

    await plugin.on_event(TriggerEvent(type="user_input", content="hi"))
    plugin.set_user_turn_callback(note)
    await plugin.on_event(TriggerEvent(type="drive_ready", content="go"))
    assert calls == []
    await plugin.on_event(TriggerEvent(type="user_input", content="hi"))
    assert calls == ["user turn"]


def test_snapshot_swap_refreshes_without_duplication():
    plugin = DriveRuntimePromptPlugin(EnabledRegistrySnapshot.build([]))
    before = plugin.get_prompt_content(_ctx())
    assert "ALT-KIND-PROSE" not in before
    plugin.set_snapshot(EnabledRegistrySnapshot.build([_AltRegistration()]))
    after = plugin.get_prompt_content(_ctx())
    assert after.count("ALT-KIND-PROSE") == 1
    # The generic contract is still present exactly once.
    assert after.count("## Drive runtime") == 1
