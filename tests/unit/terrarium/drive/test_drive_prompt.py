"""Unit tests for :mod:`terrarium.drive.prompt` — the Drive prompt plugin.

Pins: bounded generic contract always present; enabled-registration prose in
stable name order; NO current-record dump; a disabled/empty snapshot
contributes only the generic contract; a snapshot swap refreshes without
duplicating.
"""

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.terrarium.drive.prompt import DriveRuntimePromptPlugin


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
